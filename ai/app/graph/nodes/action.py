"""확인 카드(actionCard). AI 서버는 DB에 쓰지 않고 카드만 돌려준다 (CHT-06, 12/14 회의)."""

from typing import Any

from langgraph.runtime import Runtime

from app.graph.deps import ChatDeps
from app.graph.messages import ACTION_CARD_REPLY, ACTION_TARGET_UNKNOWN_REPLY
from app.graph.state import ChatState
from app.schemas.chat import ResponseType


async def propose_action(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    card = await runtime.context.action_planner.plan(
        state["intent"], state["request"], state["masked_content"]
    )
    if card is None:
        return {
            "response_type": ResponseType.ANSWER,
            "content": ACTION_TARGET_UNKNOWN_REPLY,
        }
    return {
        "response_type": ResponseType.ACTION_CARD,
        "content": ACTION_CARD_REPLY,
        "action_card": card,
    }
