"""CHT-06 ①·② 마스킹, 위험 증상·답변 범위 확인."""

from typing import Any

from langgraph.runtime import Runtime

from app.core.tracing import record_step
from app.graph.deps import ChatDeps
from app.graph.messages import EMERGENCY_REPLY, REFUSAL_REPLY
from app.graph.state import ChatState, GuardVerdict
from app.schemas.chat import Card, CardType, Intent, ResponseType


async def mask_input(state: ChatState, runtime: Runtime[ChatDeps]) -> dict[str, Any]:
    """① 이후 노드는 원문 대신 masked_content만 쓴다. 메인 서버는 이 값만 저장한다 (CHT-06)."""
    content = state["request"].content
    masked = await runtime.context.masker.mask(content)
    # 원문은 남기지 않고 가린 것이 있었는지만 남긴다
    record_step(masked=masked != content)
    return {"masked_content": masked}


async def check_danger_symptom(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """② GRD-01. 어느 주제에서든 의도 분류 전에 먼저 본다 (정책정의서 4번)."""
    request = state["request"]
    result = await runtime.context.guardrail.check_input(
        state["masked_content"], request.topic, request.history
    )
    if result.verdict == GuardVerdict.EMERGENCY:
        # 위험 증상이면 약 정보·기록을 덧붙이지 않고 119 안내만 한다
        return {
            "guard_verdict": result.verdict,
            "intent": Intent.UNKNOWN,
            "response_type": ResponseType.EMERGENCY,
            "content": result.reply or EMERGENCY_REPLY,
            "cards": [Card(card_type=CardType.EMERGENCY)],
        }
    if result.verdict == GuardVerdict.REFUSE:
        return {
            "guard_verdict": result.verdict,
            "intent": Intent.UNKNOWN,
            "response_type": ResponseType.REFUSAL,
            "content": result.reply or REFUSAL_REPLY,
        }
    return {"guard_verdict": GuardVerdict.PASS}
