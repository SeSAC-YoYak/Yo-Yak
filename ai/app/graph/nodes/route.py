"""CHT-06 ③ 의도 분류·주제 확인, 그리고 검색 없이 끝나는 고정 안내."""

import logging
from typing import Any

from langgraph.runtime import Runtime

from app.core.exceptions import DependencyUnavailableError
from app.graph.deps import ChatDeps
from app.graph.messages import (
    CLARIFY_REPLY,
    RECOMMENDATION_REFUSAL_REPLY,
    REGISTER_GUIDE_REPLY,
    off_topic_reply,
)
from app.graph.routing import TOPIC_DEFAULT_INTENT, is_intent_allowed, suggest_topic
from app.graph.state import ChatState
from app.schemas.chat import Card, CardType, Intent, ResponseType

logger = logging.getLogger(__name__)


async def classify_intent(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """고른 주제를 참고해 의도를 고른다. 실패하면 고른 주제의 기본 의도로 대신한다."""
    request = state["request"]
    try:
        intent = await runtime.context.intent_classifier.classify(
            state["masked_content"], request.topic, request.history
        )
    except DependencyUnavailableError:
        # 주제는 사용자가 직접 골랐으니 그 주제로 답을 이어 간다 (상담 라우팅 Agent)
        logger.warning(
            "의도 분류 실패, 주제 기본 의도 사용: sessionId=%s, topic=%s",
            request.session_id,
            request.topic.value,
        )
        intent = TOPIC_DEFAULT_INTENT[request.topic]
    return {"intent": intent}


def check_topic_match(state: ChatState) -> dict[str, Any]:
    """고른 주제와 다른 질문이면 답하지 않고 주제 바꾸기를 안내한다 (정책정의서 4번, REQ-028)."""
    topic = state["request"].topic
    intent = state["intent"]
    if is_intent_allowed(topic, intent):
        return {}
    suggested = suggest_topic(intent)
    return {
        "response_type": ResponseType.OFF_TOPIC,
        "content": off_topic_reply(suggested),
        "cards": [Card(card_type=CardType.TOPIC_SWITCH, topic=suggested)],
    }


def reply_guide(state: ChatState) -> dict[str, Any]:
    """검색·생성 없이 고정 문구로 답한다."""
    intent = state["intent"]
    if intent == Intent.REGISTER_MEDICATION:
        # 상담에서는 등록하지 않는다. 사진 등록은 Could (12/11)
        return {
            "response_type": ResponseType.ANSWER,
            "content": REGISTER_GUIDE_REPLY,
            "cards": [Card(card_type=CardType.ADD_MEDICATION)],
        }
    if intent == Intent.RECOMMENDATION:
        return {
            "response_type": ResponseType.REFUSAL,
            "content": RECOMMENDATION_REFUSAL_REPLY,
        }
    return {"response_type": ResponseType.ANSWER, "content": CLARIFY_REPLY}
