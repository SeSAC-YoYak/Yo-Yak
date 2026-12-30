"""모든 경로가 모이는 마지막 노드."""

import logging
import re
from typing import Any

from app.graph.messages import VISIT_CLINIC_NOTICE
from app.graph.state import ChatState
from app.schemas.chat import Intent, ResponseType

logger = logging.getLogger(__name__)

# [임시] 증상이 며칠 이어진다는 말: 며칠째, 3일 전부터, 일주일 넘게, 계속, 안 낫는데
LASTING_SYMPTOM = re.compile(
    r"(?:며칠|몇\s*[일주달]|이틀|사흘|나흘|열흘|보름|일주일|한\s*달|\d+\s*(?:일|주일?|달|개월))"
    r"\s*(?:째|동안|넘|이상|전부터|내내)"
    r"|계속(?!\s*(?:먹|복용))|오래(?!된)|안\s*낫|안\s*나아|낫지\s*않"
)


def _add_visit_notice(state: ChatState, intent: Intent) -> str:
    """증상 문의 Agent: 며칠 이어지는 증상이면 성분을 찾았는지와 관계없이 진료를 권한다"""
    content = state["content"]
    if (
        intent == Intent.SYMPTOM_INQUIRY
        and state["response_type"] in (ResponseType.ANSWER, ResponseType.NO_EVIDENCE)
        and LASTING_SYMPTOM.search(state["masked_content"])
    ):
        return f"{content} {VISIT_CLINIC_NOTICE}"
    return content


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
        # 확인하지 못한 약 안내는 모델이나 근거 검증을 거치지 않고 그대로 붙인다 (12/29 확인)
        "content": " ".join(
            [_add_visit_notice(state, intent), *state.get("notices", [])]
        ),
        "sources": state.get("sources", []),
        "cards": state.get("cards", []),
        "action_card": state.get("action_card"),
    }
