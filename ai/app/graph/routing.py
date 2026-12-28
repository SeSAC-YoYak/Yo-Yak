"""주제/의도/담당 Agent 표와 조건 분기 함수

주제별 담당 의도와 Agent는 '상담 라우팅 Agent'의 질문 주제 표를 따른다
"""

from app.graph.state import Agent, ChatState, GuardVerdict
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

# 어느 주제에서든 같은 처리 (되묻기, 추천 거절, 답변 범위 안내)
ALWAYS_ALLOWED_INTENTS = frozenset(
    {Intent.UNKNOWN, Intent.RECOMMENDATION, Intent.OUT_OF_SCOPE}
)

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

# 의도마다 담당 Agent ('상담 라우팅 Agent' 질문 주제와 담당 Agent 표)
INTENT_AGENT: dict[Intent, Agent] = {
    # 약 등록·바꾸기·그만 먹기
    Intent.REGISTER_MEDICATION: Agent.GUIDE,  # 정책정의서 4번: [약 추가하기] 안내
    Intent.UPDATE_MEDICATION: Agent.DOSE_RECORD,
    Intent.STOP_MEDICATION: Agent.DOSE_RECORD,
    # 먹었어요 기록
    Intent.RECORD_DOSE: Agent.DOSE_RECORD,
    Intent.CORRECT_DOSE: Agent.DOSE_RECORD,
    # 같이 먹어도 돼요?
    Intent.COMBINATION_CHECK: Agent.COMBINATION,
    Intent.ALCOHOL_CHECK: Agent.COMBINATION,
    # 더 먹어도 돼요?
    Intent.EXTRA_DOSE_CHECK: Agent.EXTRA_DOSE,
    # 몸이 안 좋아요
    Intent.SYMPTOM_INQUIRY: Agent.SYMPTOM,
    Intent.SIDE_EFFECT_REPORT: Agent.SIDE_EFFECT,
    # 기타
    Intent.DRUG_INFO: Agent.INFO_SEARCH,
    Intent.DISEASE_INFO: Agent.INFO_SEARCH,
    Intent.GENERAL: Agent.INFO_SEARCH,
    # 어느 주제에서든
    Intent.RECOMMENDATION: Agent.GUIDE,
    Intent.UNKNOWN: Agent.GUIDE,
    Intent.OUT_OF_SCOPE: Agent.GUIDE,
}

# 담당 Agent마다 처음 들어가는 노드
AGENT_ENTRY_NODES: dict[Agent, str] = {
    Agent.GUIDE: "reply_guide",
    Agent.DOSE_RECORD: "propose_action",
    Agent.COMBINATION: "resolve_drug_names",
    # 약을 확정해야 처방약인지(거절), 어느 성분을 비교할지 안다
    Agent.EXTRA_DOSE: "resolve_drug_names",
    # 증상을 허가 효능 용어로 바꿔야 검색할 수 있다
    Agent.SYMPTOM: "match_symptoms",
    Agent.SIDE_EFFECT: "plan_retrieval",
    Agent.INFO_SEARCH: "plan_retrieval",
}

# 확인 카드로 돌려주는 의도 = 복약 기록·변경 Agent가 맡는 의도
ACTION_INTENTS = frozenset(
    intent for intent, agent in INTENT_AGENT.items() if agent == Agent.DOSE_RECORD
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
    # 주제 이탈 안내면 담당 Agent를 고르지 않고 끝낸다
    if state.get("response_type") is not None:
        return "build_response"
    return "select_agent"


def route_to_agent(state: ChatState) -> str:
    return AGENT_ENTRY_NODES[state["agent"]]


def route_after_drug_names(state: ChatState) -> str:
    # 약을 확정하지 못해 되묻거나 처방약이라 거절하면 검색하지 않고 끝낸다
    if state.get("response_type") is not None:
        return "build_response"
    # 추가 복용은 문서 검색 대신 하루 최대 용량을 코드로 비교한다 (추가 복용 Agent)
    if state["intent"] == Intent.EXTRA_DOSE_CHECK:
        return "compare_daily_dose"
    return "plan_retrieval"


def route_after_symptoms(state: ChatState) -> str:
    # 매핑표에 없는 증상이면 검색하지 않고 끝낸다 (증상 문의 Agent 예외 상황)
    if state.get("response_type") is not None:
        return "build_response"
    return "plan_retrieval"


def route_after_retrieval(state: ChatState) -> str:
    # 근거가 하나도 없으면 답변을 만들지 않는다 (OpenAI 호출 절약)
    if state.get("response_type") is not None:
        return "build_response"
    # 증상 문의는 찾은 약을 그대로 답하지 않고 알레르기·병용금기 성분부터 뺀다
    if state["intent"] == Intent.SYMPTOM_INQUIRY:
        return "filter_symptom_ingredients"
    return "generate_answer"


def route_after_check(state: ChatState) -> str:
    # 하루 최대 용량 비교·성분 거르기 뒤에 남은 근거가 없으면 답변을 만들지 않는다
    if state.get("response_type") is not None:
        return "build_response"
    return "generate_answer"
