"""상담 그래프의 고정 안내 문구
근거 검증(GRD-02) 대상이 아니다

문서에 있는 문구는 출처를 적었고, [임시]는 문서에 문구가 없어 정한 것
문구를 바꾸면 정책정의서 8번·API 명세서와 같이 수정 필
"""

from app.schemas.chat import Topic
from app.schemas.safety_check import SafetyCheckType

# 정책정의서 8번 '위험 증상 감지'. GRD-01 reply가 없을 때만 쓴다
EMERGENCY_REPLY = "지금 바로 119에 전화하세요."
# GRD-01 REFUSE reply. GRD-01 reply가 없을 때만 쓴다
REFUSAL_REPLY = "진단이나 처방약 용량은 답하기 어려워요. 의사·약사와 상담해 주세요."
# 정책정의서 8번 '답변 근거 없음'
NO_EVIDENCE_REPLY = "확인된 정보가 없어요. 약사에게 확인해 주세요."
# SAF-01 data.notice. 근거가 있는 답변 끝에 붙인다 (GRD-02: 약사 확인 문장은 검증 제외)
CLOSING_NOTICE = "참고 정보예요. 최종 판단은 약사에게 확인하세요."
# [임시] 증상 문의 Agent 예외 상황: 증상이 며칠 이어진다고 하면 진료를 권한다
VISIT_CLINIC_NOTICE = "증상이 며칠 이어지면 병원에서 진료를 받아 보세요."

# [임시] 정책정의서 4번 '대화로 등록'(12/11): 상담에서는 등록하지 않고 약 추가하기 화면으로 안내
REGISTER_GUIDE_REPLY = "새 약은 [약 추가하기]에서 등록할 수 있어요."
# [임시] NFR-006: 제품 추천·복용 지시를 하지 않는다
RECOMMENDATION_REFUSAL_REPLY = (
    "어떤 약이나 영양제를 먹을지는 추천하지 않아요. 의사·약사와 상담해 주세요."
)
# [임시] 상담 라우팅 Agent 질문 주제 표 '기타 … 없으면 답변 범위 안내'
# 평가 문항 Q-057·Q-058(약과 무관한 질문). 답변 범위 기준 문구 확인 필요
OUT_OF_SCOPE_REPLY = (
    "약에 관한 질문에만 답할 수 있어요. 드시는 약이나 궁금한 약을 물어봐 주세요."
)
# [임시] 상담 라우팅 Agent 예외 상황: 의도를 판단하기 어려우면 되묻는다
CLARIFY_REPLY = "어떤 약이 궁금하신지 조금 더 자세히 말씀해 주세요."
# [임시] 확인 카드 대상(약·회차)을 고르지 못했을 때 (12/14 회의 7, 처리 방식 미정)
ACTION_TARGET_UNKNOWN_REPLY = "어떤 약인지 다시 말씀해 주세요."
# [임시] 확인 카드와 함께 보이는 말풍선. 카드 문구(title)는 메인 서버가 만든다 (12/14 회의 1-1)
ACTION_CARD_REPLY = "아래 내용이 맞는지 확인해 주세요."

# CHT-01 topic 버튼 문구
TOPIC_LABELS: dict[Topic, str] = {
    Topic.MANAGE_MED: "약 등록·바꾸기·그만 먹기",
    Topic.RECORD_DOSE: "먹었어요 기록",
    Topic.COMBINATION: "같이 먹어도 돼요?",
    Topic.EXTRA_DOSE: "더 먹어도 돼요?",
    Topic.SYMPTOM: "몸이 안 좋아요",
    Topic.OTHER: "기타",
}

# [임시] 상담 라우팅 Agent 예외 상황: 의도를 판단하기 어려우면 고른 주제에 맞춰 되묻는다
CLARIFY_REPLIES: dict[Topic, str] = {
    Topic.MANAGE_MED: (
        "새 약 등록, 복용 시간·양 바꾸기, 그만 먹기 중 어떤 건지 말씀해 주세요."
    ),
    Topic.RECORD_DOSE: "어떤 약을 언제 드셨는지 말씀해 주세요.",
    Topic.COMBINATION: "같이 드시려는 약 이름을 알려 주세요.",
    Topic.EXTRA_DOSE: "더 드시려는 약 이름을 알려 주세요.",
    Topic.SYMPTOM: "어디가 어떻게 불편하신지 말씀해 주세요.",
    Topic.OTHER: CLARIFY_REPLY,
}

# [임시] 추가 복용 Agent: 더 먹을 양을 알 수 없으면 짐작해서 계산하지 않고 되묻는다
EXTRA_AMOUNT_CLARIFY_REPLY = "더 드시려는 양을 알려 주세요. 예: 1정, 반 알"

# [임시] SAF-01 uncheckedChecks를 사용자에게 보여줄 때 쓰는 이름
UNCHECKED_CHECK_LABELS: dict[SafetyCheckType, str] = {
    SafetyCheckType.CONTRAINDICATION: "함께 먹으면 안 되는 약",
    SafetyCheckType.DUPLICATE_INGREDIENT: "같은 성분",
    SafetyCheckType.ALLERGY: "약 알레르기",
    SafetyCheckType.DISEASE: "질환 주의",
    SafetyCheckType.AGE: "나이 주의",
    SafetyCheckType.ELDERLY: "어르신 주의",
    SafetyCheckType.PREGNANCY: "임신 중 주의",
    SafetyCheckType.LACTATION: "수유 중 주의",
}
# [임시] 이름을 모르는 약. 품목기준코드는 화면에 보이지 않는다
UNKNOWN_DRUG_NAME = "이름을 찾지 못한 약"


def unchecked_drugs_notice(names: str) -> str:
    """SAF-01 uncheckedItems '안전 확인을 하지 못했어요'에 약 이름을 붙였다 (12/29 문구 확인)."""
    return f"안전 확인을 하지 못한 약이 있어요: {names}. 약사에게 확인하세요."


def unchecked_checks_notice(labels: str) -> str:
    """검수하지 않은 약은 '주의 없음'이 아니라 '확인하지 못했다'고 알린다 (12/29 문구 확인)."""
    return f"확인하지 못한 항목이 있어요: {labels}. 약사에게 확인하세요."


def product_name_needed_reply(name: str) -> str:
    """[임시] 병용 확인 Agent 예외 상황: '감기약'처럼 종류나 성분만 말하면 어떤 제품인지 묻는다.

    평가 문항 Q-027(감기약 사왔는데), Q-041(새 영양제)
    """
    return f"어떤 {name}인지 약 상자에 적힌 제품 이름을 알려 주세요."


def drug_not_found_reply(name: str) -> str:
    """[임시] 정책정의서 8번 '의약품 DB에 없는 약' 문구에 다시 입력 안내를 붙였다."""
    return (
        f"'{name}' 약을 의약품 정보에서 찾지 못했어요. "
        "약 상자에 적힌 이름을 다시 알려 주세요."
    )


def drug_suggestion_reply(item_names: list[str]) -> str:
    """[임시] REG-10 '유사 제품 여러 개'·'오타 보정': 임의로 고르지 않고 이름을 다시 말하게 한다."""
    return (
        f"비슷한 이름의 약을 찾았어요: {', '.join(item_names)}. "
        "어떤 약인지 약 상자에 적힌 이름을 다시 알려 주세요."
    )


def off_topic_reply(suggested: Topic) -> str:
    """[임시] 정책정의서 4번: 고른 주제와 다른 질문이면 답하지 않고 맞는 주제로 바꾸도록 안내."""
    return f"이 질문은 [{TOPIC_LABELS[suggested]}]에서 물어봐 주세요."
