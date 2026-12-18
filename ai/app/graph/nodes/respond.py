"""모든 경로가 모이는 마지막 노드."""

import logging
from typing import Any

from app.graph.state import ChatState
from app.schemas.chat import Intent

logger = logging.getLogger(__name__)


def build_response(state: ChatState) -> dict[str, Any]:
    """빈 칸을 기본값으로 채운다. 로그에는 식별자와 처리 결과만 남긴다 (코드 컨벤션 8번)."""
    intent = state.get("intent", Intent.UNKNOWN)
    agent = state.get("agent")  # 위험 증상·거절·주제 이탈이면 담당 Agent가 없다
    logger.info(
        "상담 그래프 완료: sessionId=%s, topic=%s, intent=%s, agent=%s, "
        "responseType=%s, evidenceCount=%s",
        state["request"].session_id,
        state["request"].topic.value,
        intent.value,
        agent.value if agent else "-",
        state["response_type"].value,
        len(state.get("evidence", [])),
    )
    return {
        "intent": intent,
        "sources": state.get("sources", []),
        "cards": state.get("cards", []),
        "action_card": state.get("action_card"),
    }
