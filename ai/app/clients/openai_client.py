"""OpenAI 공통 호출 모듈. OpenAI는 이 파일로만 부른다 (git-convention Python 규칙).

- 자동 재시도는 하지 않는다. 재시도와 대체 동작은 부르는 서비스가 정한다.
- 제한 시간은 호출마다 받는다. 연결부터 응답을 다 읽을 때까지의 전체 시간이다.
- 실패는 모두 DependencyUnavailableError("openai")로 바꾼다 (503 AI_UNAVAILABLE).
- 사용자가 쓴 글(user_input, history)은 보내기 전에 마스킹한다.
- context에는 필요한 정보만 골라 개인정보 보호 처리를 끝낸 자료만 넣는다. 여기서 주민번호·
  연락처를 한 번 더 가리지만, 부르는 쪽이 빠뜨렸을 때를 위한 안전망일 뿐이다.
- 마스킹이 모든 개인정보를 지우지는 못한다 (한계는 clients/masking.py).
- 응답은 OpenAI에 저장하지 않는다 (store=False).
- 로그에는 실패 종류만 남긴다. 예외 메시지에는 입력 내용이나 키 일부가 섞일 수 있어
  남기지 않는다 (코드 컨벤션 8번).
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from openai import APIStatusError, AsyncOpenAI, OpenAIError, omit
from openai.types.responses import EasyInputMessageParam, Response

from app.clients.masking import PiiType, mask_text, mask_types
from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError

logger = logging.getLogger(__name__)

DEPENDENCY = "openai"

# context 안전망이 가리는 유형. 이름·병원명은 공공 의약품 문서를 잘못 바꿀 수 있어 넣지 않는다.
CONTEXT_GUARD_TYPES = frozenset({PiiType.RESIDENT_ID, PiiType.CONTACT})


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
    operation: str, timeout: float, send: Callable[[AsyncOpenAI], Awaitable[T]]
) -> T:
    """send를 제한 시간 안에 한 번 실행하고, 실패를 공통 예외로 바꾼다.

    operation은 로그에 남길 고정된 이름이다 (예: "generate_text").
    부르는 쪽이 작업을 취소하면(상담 10초 제한 등) 취소를 그대로 전달한다.
    """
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
    operation: str, user_input: str, context: str | None, history: Sequence[ChatTurn]
) -> list[EasyInputMessageParam]:
    """이전 대화 → 참고 자료 → 이번 질문 순서로 만든다."""
    messages: list[EasyInputMessageParam] = [
        {"role": turn.role, "content": mask_text(turn.content)} for turn in history
    ]
    if context:
        guarded = _guard_context(operation, context)
        messages.append({"role": "user", "content": f"[참고 자료]\n{guarded}"})
    messages.append({"role": "user", "content": mask_text(user_input)})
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

    response = await _request(operation, timeout, send)
    if reason := _unusable_reason(response):
        raise _reject_response(operation, reason)
    text = response.output_text.strip()
    if not text:
        raise _reject_response(operation, "empty")
    return text
