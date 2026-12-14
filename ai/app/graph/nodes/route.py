"""CHT-06 ③ 의도 분류·주제 확인, 그리고 검색 없이 끝나는 고정 안내."""

from typing import Any

from langgraph.runtime import Runtime

from app.graph.deps import ChatDeps
from app.graph.messages import (
    CLARIFY_REPLY,
    RECOMMENDATION_REFUSAL_REPLY,
    REGISTER_GUIDE_REPLY,
    off_topic_reply,
)
from app.graph.routing import is_intent_allowed, suggest_topic
from app.graph.state import ChatState
from app.schemas.chat import Card, CardType, Intent, ResponseType

# [임시] 약 추가하기 화면 (12/11 결정, SCR-010). 화면 경로는 프론트와 맞춘다
REGISTER_SCREEN = {"screenId": "SCR-010", "path": "/meds/new"}


async def classify_intent(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    request = state["request"]
    intent = await runtime.context.intent_classifier.classify(
        state["masked_content"], request.topic, request.history
    )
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
        "cards": [
            Card(
                card_type=CardType.TOPIC_SWITCH,
                data={"suggestedTopic": suggested.value},
            )
        ],
    }


def reply_guide(state: ChatState) -> dict[str, Any]:
    """검색·생성 없이 고정 문구로 답한다."""
    intent = state["intent"]
    if intent == Intent.REGISTER_MEDICATION:
        # 상담에서는 등록하지 않는다. 사진 등록은 Could (12/11)
        return {
            "response_type": ResponseType.ANSWER,
            "content": REGISTER_GUIDE_REPLY,
            "cards": [Card(card_type=CardType.LINK, data=REGISTER_SCREEN)],
        }
    if intent == Intent.RECOMMENDATION:
        return {
            "response_type": ResponseType.REFUSAL,
            "content": RECOMMENDATION_REFUSAL_REPLY,
        }
    return {"response_type": ResponseType.ANSWER, "content": CLARIFY_REPLY}
