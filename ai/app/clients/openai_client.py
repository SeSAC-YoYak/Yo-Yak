"""OpenAI 공통 호출 모듈. OpenAI는 이 파일로만 부른다 (git-convention Python 규칙).

- 자동 재시도는 하지 않는다. 재시도와 대체 동작은 부르는 서비스가 정한다.
- 제한 시간은 호출마다 받는다. 연결부터 응답을 다 읽을 때까지의 전체 시간이다.
- 실패는 모두 DependencyUnavailableError("openai")로 바꾼다 (503 AI_UNAVAILABLE).
- 사용자가 쓴 글(user_input, history)은 보내기 전에 마스킹한다.
- context에는 필요한 정보만 골라 개인정보 보호 처리를 끝낸 자료만 넣는다. 여기서 주민번호·
  연락처를 한 번 더 가리지만, 부르는 쪽이 빠뜨렸을 때를 위한 안전망일 뿐이다.
- 마스킹이 모든 개인정보를 지우지는 못한다 (한계는 clients/masking.py).
- 사진 속 개인정보는 여기서 가리지 못한다. 개인정보를 제거한 사진만 넘긴다.
- 응답은 OpenAI에 저장하지 않는다 (store=False). 임베딩 API에는 이 설정이 없다.
- 로그에는 실패 종류만 남긴다. 예외 메시지에는 입력 내용이나 키 일부가 섞일 수 있어
  남기지 않는다 (코드 컨벤션 8번).
"""

import asyncio
import base64
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, get_args

from openai import (
    APIStatusError,
    AsyncOpenAI,
    OpenAIError,
    omit,
    pydantic_function_tool,
)
from openai.types import CreateEmbeddingResponse
from openai.types.responses import (
    EasyInputMessageParam,
    FunctionToolParam,
    Response,
    ResponseFormatTextJSONSchemaConfigParam,
    ResponseInputMessageContentListParam,
    ResponseUsage,
)
from pydantic import BaseModel, ValidationError

from app.clients.masking import PiiType, mask_text, mask_types
from app.clients.tool_calling import (
    ToolCall,
    ToolChoice,
    ToolSpec,
    ToolStep,
    ToolTurn,
)
from app.core.config import ReasoningEffort, get_settings
from app.core.exceptions import DependencyUnavailableError
from app.core.tracing import get_langfuse

logger = logging.getLogger(__name__)

DEPENDENCY = "openai"

# context 안전망이 가리는 유형. 이름·병원명은 공공 의약품 문서를 잘못 바꿀 수 있어 넣지 않는다.
CONTEXT_GUARD_TYPES = frozenset({PiiType.RESIDENT_ID, PiiType.CONTACT})

ImageMediaType = Literal["image/jpeg", "image/png"]


@dataclass(frozen=True)
class ChatTurn:
    """이전 대화 한 마디. 상담의 HistoryItem은 어댑터에서 이 타입으로 바꿔 넘긴다."""

    role: Literal["user", "assistant"]
    content: str


@lru_cache
def get_openai_client() -> AsyncOpenAI:
    """처음 부를 때 한 번 만들고 다시 쓴다. 키가 없어도 서버는 떠야 하므로 미리 만들지 않는다."""
    api_key = get_settings().openai_api_key
    if api_key is None:
        logger.error("OpenAI 설정 없음: OPENAI_API_KEY")
        raise DependencyUnavailableError(DEPENDENCY)
    return AsyncOpenAI(api_key=api_key.get_secret_value(), max_retries=0)


async def close_openai_client() -> None:
    """만든 클라이언트가 있으면 연결을 닫는다. 이후 호출은 새 클라이언트를 만든다."""
    if get_openai_client.cache_info().currsize == 0:
        return
    client = get_openai_client()
    get_openai_client.cache_clear()
    await client.close()


def _resolve_model(model: str | None) -> str:
    """호출할 때 정한 모델이 없으면 OPENAI_MODEL을 쓴다."""
    resolved = model or get_settings().openai_model
    if resolved is None:
        logger.error("OpenAI 설정 없음: OPENAI_MODEL")
        raise DependencyUnavailableError(DEPENDENCY)
    return resolved


async def _request[T](
    operation: str,
    timeout: float,
    send: Callable[[AsyncOpenAI], Awaitable[T]],
    model: str | None = None,
) -> T:
    """send를 제한 시간 안에 한 번 실행하고, 실패를 공통 예외로 바꾼다.

    operation은 로그에 남길 고정된 이름이다 (예: "generate_text").
    부르는 쪽이 작업을 취소하면(상담 10초 제한 등) 취소를 그대로 전달한다.
    Langfuse 키가 있으면 호출마다 모델 이름과 토큰 수만 기록한다 (NFR-013 비용 기록).
    입력·응답 글은 남기지 않는다 (코드 컨벤션 8번). 상담 중이면 chat_reply 기록 아래에 붙는다.
    """
    langfuse = get_langfuse()
    if langfuse is None:
        return await _send_once(operation, timeout, send)
    failure: Exception | None = None
    with langfuse.start_as_current_observation(
        name=operation, as_type="generation", model=model
    ) as generation:
        try:
            response = await _send_once(operation, timeout, send)
        except Exception as exc:  # noqa: BLE001 - 기록만 남기고 아래에서 그대로 다시 올린다
            # 예외가 기록 밖으로 그대로 나가면 메시지(원문이 섞일 수 있음)가 Langfuse에 남는다.
            # 타입 이름만 남기고, 기록을 닫은 뒤 다시 올린다 (코드 컨벤션 8번)
            generation.update(level="ERROR", status_message=type(exc).__name__)
            failure = exc
        else:
            generation.update(usage_details=_usage_details(response))
    if failure is not None:
        raise failure
    return response


def _usage_details(response: object) -> dict[str, int] | None:
    """응답의 토큰 수. Langfuse가 모델 이름과 이 값으로 비용을 계산한다."""
    usage = getattr(response, "usage", None)
    if isinstance(usage, ResponseUsage):
        return {"input": usage.input_tokens, "output": usage.output_tokens}
    if isinstance(response, CreateEmbeddingResponse) and usage is not None:
        return {"input": usage.prompt_tokens}
    return None


async def _send_once[T](
    operation: str, timeout: float, send: Callable[[AsyncOpenAI], Awaitable[T]]
) -> T:
    client = get_openai_client()
    started = time.perf_counter()
    try:
        async with asyncio.timeout(timeout):
            return await send(client)
    except (OpenAIError, TimeoutError) as exc:
        _log_failure(operation, exc, time.perf_counter() - started)
        # from None: 원래 예외의 메시지가 traceback으로 남지 않게 한다
        raise DependencyUnavailableError(DEPENDENCY) from None


def _log_failure(operation: str, exc: Exception, elapsed: float) -> None:
    status = code = request_id = None
    if isinstance(exc, APIStatusError):
        status, code, request_id = exc.status_code, exc.code, exc.request_id
    # 4xx(키·모델·요청 형식 오류)는 다시 불러도 풀리지 않으므로 ERROR. 408·409·429는 일시적이다.
    needs_fix = (
        status is not None and 400 <= status < 500 and status not in (408, 409, 429)
    )
    logger.log(
        logging.ERROR if needs_fix else logging.WARNING,
        "OpenAI 호출 실패: operation=%s, type=%s, status=%s, code=%s, requestId=%s, "
        "elapsedMs=%d",
        operation,
        type(exc).__name__,
        status,
        code,
        request_id,
        elapsed * 1000,
    )


def _guard_context(operation: str, context: str) -> str:
    """context에 남은 주민번호·연락처를 가리고, 가린 일이 있으면 유형과 개수만 로그에 남긴다."""
    guarded, counts = mask_types(context, CONTEXT_GUARD_TYPES)
    if counts:
        logger.warning(
            "context에서 개인정보를 가림: operation=%s, types=%s",
            operation,
            ", ".join(f"{t.name}:{n}" for t, n in counts.items()),
        )
    return guarded


def _build_input(
    operation: str,
    user_input: str | None,
    context: str | None,
    history: Sequence[ChatTurn],
    image_url: str | None = None,
) -> list[EasyInputMessageParam]:
    """이전 대화 → 참고 자료 → 이번 질문(글, 사진) 순서로 만든다."""
    messages: list[EasyInputMessageParam] = [
        {"role": turn.role, "content": mask_text(turn.content)} for turn in history
    ]
    if context:
        guarded = _guard_context(operation, context)
        messages.append({"role": "user", "content": f"[참고 자료]\n{guarded}"})
    masked_input = mask_text(user_input or "")
    if image_url is None:
        messages.append({"role": "user", "content": masked_input})
        return messages

    content: ResponseInputMessageContentListParam = []
    if masked_input.strip():
        content.append({"type": "input_text", "text": masked_input})
    content.append({"type": "input_image", "image_url": image_url, "detail": "auto"})
    messages.append({"role": "user", "content": content})
    return messages


def _unusable_reason(response: Response) -> str | None:
    """끝까지 만들어진 답변이 아니면 이유를 돌려준다. 거절 문구 같은 응답 내용은 담지 않는다."""
    if response.status != "completed":
        details = response.incomplete_details
        return f"{response.status}:{details.reason if details else None}"
    for item in response.output:
        if item.type == "message" and any(c.type == "refusal" for c in item.content):
            return "refusal"
    return None


def _final_text(response: Response) -> str:
    """최종 답변만 모은다. 모델이 중간에 쓴 설명(commentary)은 뺀다."""
    return "".join(
        content.text
        for item in response.output
        if item.type == "message" and item.phase in (None, "final_answer")
        for content in item.content
        if content.type == "output_text"
    ).strip()


def _reject_response(operation: str, reason: str) -> DependencyUnavailableError:
    logger.warning("OpenAI 응답 사용 불가: operation=%s, reason=%s", operation, reason)
    return DependencyUnavailableError(DEPENDENCY)


async def generate_text(
    *,
    instructions: str,
    user_input: str,
    timeout: float,
    context: str | None = None,
    history: Sequence[ChatTurn] = (),
    model: str | None = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
) -> str:
    """글을 생성한다. 빈 응답·잘린 응답·답변 거절도 DependencyUnavailableError로 바꾼다.

    instructions: 프롬프트. 사용자가 쓴 글을 섞지 않는다 (마스킹하지 않음).
    user_input, history: 자동으로 마스킹한다.
    context: 근거 문서. 주민번호·연락처만 안전망으로 가린다. 사용자가 직접 쓴 처방 이름이나
        복용 기록으로 만든 글은 부르는 쪽에서 필요한 것만 골라 mask_text를 적용해 넣는다.
    timeout: 이 호출의 전체 제한 시간(초).
    model: 비우면 OPENAI_MODEL.
    temperature, max_output_tokens: 비우면 보내지 않는다 (모델 기본값 적용).
    """
    operation = "generate_text"
    resolved_model = _resolve_model(model)
    messages = _build_input(operation, user_input, context, history)

    async def send(client: AsyncOpenAI) -> Response:
        return await client.responses.create(
            model=resolved_model,
            instructions=instructions,
            input=messages,
            # None을 그대로 넘기면 null로 전송되므로 omit으로 뺀다
            temperature=omit if temperature is None else temperature,
            max_output_tokens=omit if max_output_tokens is None else max_output_tokens,
            store=False,
        )

    response = await _request(operation, timeout, send, model=resolved_model)
    if reason := _unusable_reason(response):
        raise _reject_response(operation, reason)
    text = _final_text(response)
    if not text:
        raise _reject_response(operation, "empty")
    return text


def _to_image_url(image: bytes | None, media_type: ImageMediaType | None) -> str | None:
    if image is None:
        if media_type is not None:
            raise ValueError("image_media_type은 image와 함께 넘겨야 한다")
        return None
    if not image:
        raise ValueError("image가 비어 있다")
    if media_type not in get_args(ImageMediaType):
        raise ValueError("image_media_type은 image/jpeg 또는 image/png여야 한다")
    return f"data:{media_type};base64,{base64.b64encode(image).decode()}"


def _to_output_format(
    schema: type[BaseModel],
) -> ResponseFormatTextJSONSchemaConfigParam:
    """schema를 Structured Outputs(strict) 형식으로 바꾼다. 변환은 SDK의 공개 함수를 쓴다."""
    function = pydantic_function_tool(schema)["function"]
    return {
        "type": "json_schema",
        "name": function["name"],
        "schema": function["parameters"],
        "strict": True,
    }


async def parse_structured[T: BaseModel](
    *,
    instructions: str,
    schema: type[T],
    timeout: float,
    user_input: str | None = None,
    image: bytes | None = None,
    image_media_type: ImageMediaType | None = None,
    context: str | None = None,
    history: Sequence[ChatTurn] = (),
    model: str | None = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
    reasoning_effort: ReasoningEffort | None = None,
) -> T:
    """글이나 사진을 읽어 schema 객체로 돌려준다.

    형식이 맞지 않거나 잘린 응답, 답변 거절은 DependencyUnavailableError로 바꾼다.
    입력을 잘못 넘긴 것은 부르는 코드의 실수이므로 OpenAI를 부르지 않고 ValueError를 낸다.

    schema: 모든 칸을 필수로 두고, 없을 수 있는 값은 None을 허용하는 타입으로 표시한다.
    user_input, image: 둘 중 하나는 필수.
    image: 개인정보를 제거한 사진만 넘긴다. image_media_type을 함께 넘긴다.
    reasoning_effort: 비우면 보내지 않는다 (모델 기본값 적용).
    나머지는 generate_text와 같다.
    """
    operation = "parse_structured"
    image_url = _to_image_url(image, image_media_type)
    if image_url is None and not (user_input and user_input.strip()):
        raise ValueError("user_input과 image 중 하나는 있어야 한다")
    resolved_model = _resolve_model(model)
    messages = _build_input(operation, user_input, context, history, image_url)
    output_format = _to_output_format(schema)

    async def send(client: AsyncOpenAI) -> Response:
        # responses.parse는 응답을 바로 schema로 바꿔, 잘린 응답이 형식 오류로만 보인다.
        # create로 받아 잘림·거절을 먼저 확인하고 아래에서 검증한다.
        return await client.responses.create(
            model=resolved_model,
            instructions=instructions,
            input=messages,
            text={"format": output_format},
            temperature=omit if temperature is None else temperature,
            max_output_tokens=omit if max_output_tokens is None else max_output_tokens,
            reasoning=omit
            if reasoning_effort is None
            else {"effort": reasoning_effort},
            store=False,
        )

    response = await _request(operation, timeout, send, model=resolved_model)
    if reason := _unusable_reason(response):
        raise _reject_response(operation, reason)
    text = _final_text(response)
    if not text:
        raise _reject_response(operation, "empty")
    try:
        return schema.model_validate_json(text)
    except ValidationError as exc:
        # 오류 메시지에는 응답 내용이 들어 있어 오류 종류만 남긴다
        kinds = ",".join(sorted({error["type"] for error in exc.errors()}))
        raise _reject_response(operation, f"invalid_format:{kinds}") from None


def _to_tool_param(spec: ToolSpec) -> FunctionToolParam:
    return {
        "type": "function",
        "name": spec.name,
        "description": spec.description,
        "parameters": spec.parameters,
        "strict": True,
    }


def _to_step_items(operation: str, step: ToolStep) -> list[dict[str, Any]]:
    """모델이 고른 내용을 받은 그대로 돌려준 뒤 실행 결과를 붙인다."""
    outputs = [
        {
            "type": "function_call_output",
            "call_id": call.call_id,
            "output": _guard_context(operation, output),
        }
        for call, output in zip(step.turn.calls, step.outputs, strict=True)
    ]
    return [*step.turn.provider_items, *outputs]


async def call_with_tools(
    *,
    instructions: str,
    user_input: str,
    tools: Sequence[ToolSpec],
    tool_choice: ToolChoice,
    timeout: float,
    steps: Sequence[ToolStep] = (),
    context: str | None = None,
    history: Sequence[ChatTurn] = (),
    model: str | None = None,
) -> ToolTurn:
    """모델이 도구를 고르거나 답을 쓴다. 도구 실행과 호출 횟수 제한은 부르는 쪽이 맡는다.

    steps: 같은 질문에서 이미 고른 도구와 실행 결과. 순서대로 질문 뒤에 붙인다.
        실행 결과(outputs)는 context처럼 주민번호·연락처만 안전망으로 가린다.
        부르는 쪽에서 필요한 것만 골라 넣는다.
    나머지는 generate_text와 같다.
    """
    operation = "call_with_tools"
    resolved_model = _resolve_model(model)
    items: list[Any] = [*_build_input(operation, user_input, context, history)]
    for step in steps:
        items.extend(_to_step_items(operation, step))

    async def send(client: AsyncOpenAI) -> Response:
        return await client.responses.create(
            model=resolved_model,
            instructions=instructions,
            input=items,
            tools=[_to_tool_param(spec) for spec in tools],
            tool_choice=tool_choice,
            store=False,
        )

    response = await _request(operation, timeout, send, model=resolved_model)
    if reason := _unusable_reason(response):
        raise _reject_response(operation, reason)
    calls = tuple(
        ToolCall(item.call_id, item.name, item.arguments)
        for item in response.output
        if item.type == "function_call"
    )
    text = _final_text(response)
    if not calls and not text:
        raise _reject_response(operation, "empty")
    provider_items = tuple(item.to_dict(mode="json") for item in response.output)
    return ToolTurn(text, calls, provider_items)


async def embed_texts(
    texts: Sequence[str], *, timeout: float, mask: bool = True
) -> list[list[float]]:
    """글마다 벡터 하나를 입력 순서대로 돌려준다. 모델과 차원은 설정값을 쓴다.

    빈 목록이면 OpenAI를 부르지 않는다. 글이 많으면 부르는 쪽에서 나눠 부른다
    (한 번에 2,048개, 글 하나에 8,192토큰, 합계 300,000토큰까지).

    mask: 기본은 자동 마스킹. False는 개인정보가 없는 것으로 확인된 공공데이터
        (식약처 의약품 문서 등)에만 쓴다. 이때는 context 같은 안전망도 없이 그대로 보낸다.
    """
    operation = "embed_texts"
    if isinstance(texts, str):
        # 글자 하나하나를 따로 임베딩하는 실수를 막는다
        raise TypeError("texts는 문자열 하나가 아니라 목록이어야 한다")
    for position, text in enumerate(texts):
        if not text.strip():
            raise ValueError(f"texts[{position}]가 비어 있다")
    if not texts:
        return []

    settings = get_settings()
    inputs = [mask_text(text) if mask else text for text in texts]

    async def send(client: AsyncOpenAI) -> CreateEmbeddingResponse:
        return await client.embeddings.create(
            model=settings.openai_embedding_model,
            input=inputs,
            dimensions=settings.openai_embedding_dimensions,
            encoding_format="float",
        )

    response = await _request(
        operation, timeout, send, model=settings.openai_embedding_model
    )
    # 응답 순서를 믿지 않고 index로 입력 순서에 맞춘다
    data = response.data or []
    positions = range(len(inputs))
    by_index = {item.index: item.embedding for item in data}
    if len(data) != len(inputs) or by_index.keys() != set(positions):
        raise _reject_response(operation, "index_mismatch")
    ordered = [by_index[position] for position in positions]
    if any(
        vector is None or len(vector) != settings.openai_embedding_dimensions
        for vector in ordered
    ):
        raise _reject_response(operation, "dimension_mismatch")
    return ordered
