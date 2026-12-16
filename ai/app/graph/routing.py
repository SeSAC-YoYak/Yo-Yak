"""주제/의도 표와 조건 분기 함수

주제별 담당 의도는 '상담 라우팅 Agent'의 질문 주제 표를 따른다
"""

from app.graph.state import ChatState, GuardVerdict
from app.schemas.chat import Intent, Topic

# 주제마다 그 주제 안에서 답하는 의도
TOPIC_INTENTS: dict[Topic, frozenset[Intent]] = {
    Topic.MANAGE_MED: frozenset(
        {
            Intent.REGISTER_MEDICATION,
            Intent.UPDATE_MEDICATION,
            Intent.STOP_MEDICATION,
        }
    ),
    Topic.RECORD_DOSE: frozenset({Intent.RECORD_DOSE, Intent.CORRECT_DOSE}),
    # 음주 질문은 병용 확인 Agent가 같이 맡는다
    Topic.COMBINATION: frozenset({Intent.COMBINATION_CHECK, Intent.ALCOHOL_CHECK}),
    Topic.EXTRA_DOSE: frozenset({Intent.EXTRA_DOSE_CHECK}),
    # 부작용 의심은 기록하지 않고 알려진 부작용 대조만 답한다
    Topic.SYMPTOM: frozenset({Intent.SYMPTOM_INQUIRY, Intent.SIDE_EFFECT_REPORT}),
    Topic.OTHER: frozenset({Intent.DRUG_INFO, Intent.DISEASE_INFO, Intent.GENERAL}),
}

# 어느 주제에서든 같은 처리 (되묻기, 추천 거절)
ALWAYS_ALLOWED_INTENTS = frozenset({Intent.UNKNOWN, Intent.RECOMMENDATION})

# 의도 분류가 실패했을 때 고른 주제만으로 정하는 의도
# 약 관리(MANAGE_MED)는 종류가 여럿이라 되묻는다
TOPIC_DEFAULT_INTENT: dict[Topic, Intent] = {
    Topic.MANAGE_MED: Intent.UNKNOWN,
    Topic.RECORD_DOSE: Intent.RECORD_DOSE,
    Topic.COMBINATION: Intent.COMBINATION_CHECK,
    Topic.EXTRA_DOSE: Intent.EXTRA_DOSE_CHECK,
    Topic.SYMPTOM: Intent.SYMPTOM_INQUIRY,
    Topic.OTHER: Intent.GENERAL,
}

# 확인 카드로 돌려주는 의도
ACTION_INTENTS = frozenset(
    {
        Intent.RECORD_DOSE,
        Intent.CORRECT_DOSE,
        Intent.UPDATE_MEDICATION,
        Intent.STOP_MEDICATION,
    }
)

# 검색 없이 고정 안내로 답하는 의도
GUIDE_INTENTS = frozenset(
    {Intent.REGISTER_MEDICATION, Intent.RECOMMENDATION, Intent.UNKNOWN}
)


def is_intent_allowed(topic: Topic, intent: Intent) -> bool:
    return intent in ALWAYS_ALLOWED_INTENTS or intent in TOPIC_INTENTS[topic]


def suggest_topic(intent: Intent) -> Topic:
    """의도를 맡는 주제. 표에 없으면 [기타]"""
    for topic, intents in TOPIC_INTENTS.items():
        if intent in intents:
            return topic
    return Topic.OTHER


def route_after_guard(state: ChatState) -> str:
    # 위험 증상·거절이면 의도 분류 없이 끝낸다 (GRD-01)
    if state["guard_verdict"] == GuardVerdict.PASS:
        return "classify_intent"
    return "build_response"


def route_after_topic(state: ChatState) -> str:
    if state.get("response_type") is not None:  # 주제 이탈 안내
        return "build_response"
    intent = state["intent"]
    if intent in GUIDE_INTENTS:
        return "reply_guide"
    if intent in ACTION_INTENTS:
        return "propose_action"
    return "plan_retrieval"


def route_after_retrieval(state: ChatState) -> str:
    # 근거가 하나도 없으면 답변을 만들지 않는다 (OpenAI 호출 절약)
    if state.get("response_type") is not None:
        return "build_response"
    return "generate_answer"
