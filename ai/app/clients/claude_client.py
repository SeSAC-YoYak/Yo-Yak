"""Claude(Anthropic) 공통 호출 모듈. Claude는 이 파일로만 부른다 (git-convention Python 규칙).

openai_client와 같은 규칙을 따른다.
- 자동 재시도는 하지 않는다. 제한 시간은 호출마다 받는다 (연결부터 응답을 다 읽을 때까지).
- 실패는 모두 DependencyUnavailableError("claude")로 바꾼다 (503 AI_UNAVAILABLE).
- 사용자가 쓴 글(user_input, history)은 보내기 전에 마스킹하고, 참고 자료와 도구 실행 결과는
  주민번호·연락처만 안전망으로 한 번 더 가린다.
- 로그에는 실패 종류만 남긴다 (코드 컨벤션 8번). Langfuse에는 모델 이름과 토큰 수만 남긴다.

OpenAI와 다른 점
- OpenAI의 store=False 같은 요청 옵션이 없다. 보관 기간은 Anthropic 조직 설정을 따른다.
- 최신 모델(Opus 5.5·Sonnet 5.5 등)은 도구를 강제로 고르게 하는 tool_choice(any)를 받지 않는다
  (400). 그래서 "required"는 auto로 보내고, 도구를 고르지 않은 응답을 실패로 본다.
  도구를 꼭 써야 하는 호출은 프롬프트에도 그렇게 적는다.
- Opus 5.5는 생각(thinking)을 끌 수 없다. 생각하는 양은 effort(ANTHROPIC_EFFORT)로 줄인다.
  응답의 생각 블록은 provider_items에 그대로 담아 이어 부를 때 바꾸지 않고 돌려준다.
"""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from functools import lru_cache
from typing import Any

from anthropic import AnthropicError, APIStatusError, AsyncAnthropic
from anthropic.types import Message, MessageParam, ToolChoiceParam, ToolParam

from app.clients.masking import PiiType, mask_text, mask_types
from app.clients.openai_client import ChatTurn
from app.clients.tool_calling import (
    ToolCall,
    ToolChoice,
    ToolSpec,
    ToolStep,
    ToolTurn,
)
from app.core.config import ClaudeEffort, get_settings
from app.core.exceptions import DependencyUnavailableError
from app.core.tracing import get_langfuse

logger = logging.getLogger(__name__)

DEPENDENCY = "claude"

# context 안전망이 가리는 유형. openai_client와 같다
CONTEXT_GUARD_TYPES = frozenset({PiiType.RESIDENT_ID, PiiType.CONTACT})

# 응답 한 번의 최대 출력 토큰. 생각 토큰도 여기에 들어간다.
# 스트리밍 없이 받는 요청의 권장값 (Anthropic 문서). 비용 상한이 아니라 잘림 방지용이다
MAX_TOKENS = 16000

# Claude가 만든 응답 블록 종류. provider_items에 다른 회사의 값이 들어오면 거부한다
CLAUDE_BLOCK_TYPES = frozenset({"text", "thinking", "redacted_thinking", "tool_use"})

# 끝까지 만들어진 응답의 stop_reason. max_tokens(잘림)·refusal(거절) 등은 쓰지 않는다
COMPLETE_STOP_REASONS = frozenset({"end_turn", "tool_use", "stop_sequence"})


@lru_cache
def get_claude_client() -> AsyncAnthropic:
    """처음 부를 때 한 번 만들고 다시 쓴다. 키가 없어도 서버는 떠야 하므로 미리 만들지 않는다."""
    api_key = get_settings().anthropic_api_key
    if api_key is None:
        logger.error("Claude 설정 없음: ANTHROPIC_API_KEY")
        raise DependencyUnavailableError(DEPENDENCY)
    # open_telemetry=False: SDK가 따로 남기는 기록을 끈다. 켜 두면 Langfuse에 같은 호출이 두 번
    # 잡히고(비용 중복), 환경변수 하나로 질문·답변 글까지 남길 수 있다 (코드 컨벤션 8번)
    return AsyncAnthropic(
        api_key=api_key.get_secret_value(), max_retries=0, open_telemetry=False
    )


async def close_claude_client() -> None:
    """만든 클라이언트가 있으면 연결을 닫는다. 이후 호출은 새 클라이언트를 만든다."""
    if get_claude_client.cache_info().currsize == 0:
        return
    client = get_claude_client()
    get_claude_client.cache_clear()
    await client.close()


def _resolve_model(model: str | None) -> str:
    """호출할 때 정한 모델이 없으면 ANTHROPIC_MODEL을 쓴다."""
    resolved = model or get_settings().anthropic_model
    if resolved is None:
        logger.error("Claude 설정 없음: ANTHROPIC_MODEL")
        raise DependencyUnavailableError(DEPENDENCY)
    return resolved


async def _request(
    operation: str,
    timeout: float,
    send: Callable[[AsyncAnthropic], Awaitable[Message]],
    model: str,
) -> Message:
    """send를 제한 시간 안에 한 번 실행하고, 실패를 공통 예외로 바꾼다 (openai_client와 같음)."""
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
            # 예외 메시지(원문이 섞일 수 있음)는 남기지 않고 타입 이름만 남긴다
            generation.update(level="ERROR", status_message=type(exc).__name__)
            failure = exc
        else:
            usage = response.usage
            generation.update(
                usage_details={
                    "input": usage.input_tokens,
                    "output": usage.output_tokens,
                }
            )
    if failure is not None:
        raise failure
    return response


async def _send_once(
    operation: str,
    timeout: float,
    send: Callable[[AsyncAnthropic], Awaitable[Message]],
) -> Message:
    client = get_claude_client()
    started = time.perf_counter()
    try:
        async with asyncio.timeout(timeout):
            return await send(client)
    except (AnthropicError, TimeoutError) as exc:
        _log_failure(operation, exc, time.perf_counter() - started)
        # from None: 원래 예외의 메시지가 traceback으로 남지 않게 한다
        raise DependencyUnavailableError(DEPENDENCY) from None


def _log_failure(operation: str, exc: Exception, elapsed: float) -> None:
    status = request_id = None
    if isinstance(exc, APIStatusError):
        status, request_id = exc.status_code, exc.request_id
    # 4xx(키·모델·요청 형식 오류)는 다시 불러도 풀리지 않으므로 ERROR. 408·409·429는 일시적이다.
    needs_fix = (
        status is not None and 400 <= status < 500 and status not in (408, 409, 429)
    )
    logger.log(
        logging.ERROR if needs_fix else logging.WARNING,
        "Claude 호출 실패: operation=%s, type=%s, status=%s, requestId=%s, "
        "elapsedMs=%d",
        operation,
        type(exc).__name__,
        status,
        request_id,
        elapsed * 1000,
    )


def _reject_response(operation: str, reason: str) -> DependencyUnavailableError:
    logger.warning("Claude 응답 사용 불가: operation=%s, reason=%s", operation, reason)
    return DependencyUnavailableError(DEPENDENCY)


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


def _build_messages(
    operation: str,
    user_input: str,
    context: str | None,
    history: Sequence[ChatTurn],
) -> list[MessageParam]:
    """이전 대화 → 참고 자료 → 이번 질문 순서로 만든다 (openai_client._build_input과 같은 순서).

    같은 역할의 메시지가 이어지면 Claude가 한 차례로 합쳐 읽는다.
    """
    messages: list[MessageParam] = [
        {"role": turn.role, "content": mask_text(turn.content)} for turn in history
    ]
    if context:
        guarded = _guard_context(operation, context)
        messages.append({"role": "user", "content": f"[참고 자료]\n{guarded}"})
    messages.append({"role": "user", "content": mask_text(user_input)})
    return messages


def _to_tool_param(spec: ToolSpec) -> ToolParam:
    return {
        "name": spec.name,
        "description": spec.description,
        "input_schema": spec.parameters,
        "strict": True,
    }


def _to_tool_choice(tool_choice: ToolChoice) -> ToolChoiceParam:
    # required도 auto로 보낸다 (모듈 설명 참고). 도구를 골랐는지는 응답에서 확인한다
    if tool_choice == "none":
        return {"type": "none"}
    return {"type": "auto"}


def _to_step_messages(operation: str, step: ToolStep) -> list[MessageParam]:
    """모델이 고른 내용(생각 블록 포함)을 받은 그대로 돌려준 뒤 실행 결과를 붙인다.

    Claude가 만든 값이 아니거나, 고른 도구와 맞지 않으면 보내기 전에 거부한다.
    """
    items = step.turn.provider_items
    if not items or any(item.get("type") not in CLAUDE_BLOCK_TYPES for item in items):
        raise ValueError("provider_items가 Claude 응답이 아니다")
    sent_ids = [item.get("id") for item in items if item.get("type") == "tool_use"]
    if sent_ids != [call.call_id for call in step.turn.calls]:
        raise ValueError("provider_items의 도구 호출이 calls와 다르다")
    results = [
        {
            "type": "tool_result",
            "tool_use_id": call.call_id,
            "content": _guard_context(operation, output),
        }
        for call, output in zip(step.turn.calls, step.outputs, strict=True)
    ]
    return [
        {"role": "assistant", "content": list(items)},
        # 결과는 한 메시지에 모아 보낸다. 나눠 보내면 여러 도구를 한 번에 고르지 않게 된다
        {"role": "user", "content": results},
    ]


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
    effort: ClaudeEffort | None = None,
) -> ToolTurn:
    """모델이 도구를 고르거나 답을 쓴다. openai_client.call_with_tools와 입력·출력이 같다.

    tool_choice="required"인데 도구를 고르지 않으면 DependencyUnavailableError를 낸다.
    steps의 turn은 이 모듈이 돌려준 ToolTurn이어야 한다 (다른 회사 것은 ValueError).
    effort: 생각하는 양. 비우면 ANTHROPIC_EFFORT (Claude에만 있는 인자, 비교 실험용).
    """
    operation = "call_with_tools"
    resolved_model = _resolve_model(model)
    resolved_effort = effort or get_settings().anthropic_effort
    messages = _build_messages(operation, user_input, context, history)
    for step in steps:
        messages.extend(_to_step_messages(operation, step))

    async def send(client: AsyncAnthropic) -> Message:
        return await client.messages.create(
            model=resolved_model,
            max_tokens=MAX_TOKENS,
            system=instructions,
            messages=messages,
            tools=[_to_tool_param(spec) for spec in tools],
            tool_choice=_to_tool_choice(tool_choice),
            output_config={"effort": resolved_effort},
        )

    response = await _request(operation, timeout, send, model=resolved_model)
    if response.stop_reason not in COMPLETE_STOP_REASONS:
        raise _reject_response(operation, str(response.stop_reason))
    calls = tuple(
        ToolCall(block.id, block.name, json.dumps(block.input, ensure_ascii=False))
        for block in response.content
        if block.type == "tool_use"
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    if not calls and not text:
        raise _reject_response(operation, "empty")
    if tool_choice == "required" and not calls:
        raise _reject_response(operation, "no_tool_call")
    provider_items: tuple[dict[str, Any], ...] = tuple(
        block.to_dict(mode="json") for block in response.content
    )
    return ToolTurn(text, calls, provider_items)
