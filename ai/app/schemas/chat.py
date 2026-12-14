"""CHT-06 상담 답변 생성 요청/응답 모델"""

from datetime import date, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import Field

from app.schemas.common import CamelModel

# ---------------------------------------------------------------- 상태값 (테이블 정의서와 같은 값)


class Topic(str, Enum):
    MANAGE_MED = "MANAGE_MED"  # 약 등록·바꾸기·그만 먹기
    RECORD_DOSE = "RECORD_DOSE"  # 먹었어요 기록
    COMBINATION = "COMBINATION"  # 같이 먹어도 돼요?
    EXTRA_DOSE = "EXTRA_DOSE"  # 더 먹어도 돼요?
    SYMPTOM = "SYMPTOM"  # 몸이 안 좋아요
    OTHER = "OTHER"  # 기타


class ResponseType(str, Enum):
    ANSWER = "ANSWER"
    NO_EVIDENCE = "NO_EVIDENCE"
    REFUSAL = "REFUSAL"
    EMERGENCY = "EMERGENCY"
    OFF_TOPIC = "OFF_TOPIC"
    ACTION_CARD = "ACTION_CARD"


class CardType(str, Enum):
    CHECK_RESULT = "CHECK_RESULT"
    EMERGENCY = "EMERGENCY"
    TOPIC_SWITCH = "TOPIC_SWITCH"
    LINK = "LINK"  # [확장] 화면으로 가는 버튼. 새 약 등록 요청 → [약 추가하기] → SCR-010
    CHOICES = "CHOICES"  # [확장] 약 후보가 여러 개일 때 고르기


class ActionType(str, Enum):
    """확인 카드 종류 = chat_action.action_type CHECK 값
    지금 카드로 만드는 것은 RECORD_DOSE·CORRECT_DOSE·UPDATE_MEDICATION·STOP_MEDICATION"""

    RECORD_DOSE = "RECORD_DOSE"
    CORRECT_DOSE = "CORRECT_DOSE"
    UPDATE_MEDICATION = "UPDATE_MEDICATION"
    STOP_MEDICATION = "STOP_MEDICATION"


class Intent(str, Enum):
    """분류된 의도. chat_message.intent 에 그대로 저장"""

    COMBINATION_CHECK = "COMBINATION_CHECK"  # 같이 먹어도 돼? (병용·같은 성분·알레르기·질환)
    ALCOHOL_CHECK = "ALCOHOL_CHECK"  # 술 마셔도 돼?
    EXTRA_DOSE_CHECK = "EXTRA_DOSE_CHECK"  # 하나 더 먹어도 돼?
    SYMPTOM_INQUIRY = "SYMPTOM_INQUIRY"  # 머리 아픈데 먹을 약 있어?
    SIDE_EFFECT_REPORT = "SIDE_EFFECT_REPORT"  # 약 먹고 어지러워
    REGISTER_MEDICATION = "REGISTER_MEDICATION"  # (사진)이 약 먹으려고
    RECORD_DOSE = "RECORD_DOSE"  # 점심 약 먹었어
    CORRECT_DOSE = "CORRECT_DOSE"  # 어제 저녁 약 못 먹었어
    UPDATE_MEDICATION = "UPDATE_MEDICATION"  # 감기약 저녁에만 먹으래
    STOP_MEDICATION = "STOP_MEDICATION"  # 감기약 이제 안 먹어
    DRUG_INFO = "DRUG_INFO"  # 이 약 뭐야? (Should)
    DISEASE_INFO = "DISEASE_INFO"  # 고혈압에 조심할 약? (Should)
    RECOMMENDATION = "RECOMMENDATION"  # 어떤 영양제 먹으면 좋아? → 추천 거절
    GENERAL = "GENERAL"  # 그 밖의 약 관련 질문 → 에이전트형 RAG
    UNKNOWN = "UNKNOWN"  # 알아듣지 못함 → 다시 묻기


class SlotType(str, Enum):
    BREAKFAST = "BREAKFAST"
    LUNCH = "LUNCH"
    DINNER = "DINNER"
    BEDTIME = "BEDTIME"


class DoseStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    REMINDING = "REMINDING"
    TAKEN = "TAKEN"
    MISSED = "MISSED"
    NOT_TAKEN = "NOT_TAKEN"


class MedicationType(str, Enum):
    PRESCRIPTION = "PRESCRIPTION"
    OTC = "OTC"
    SUPPLEMENT = "SUPPLEMENT"


class TimingType(str, Enum):
    AFTER_MEAL = "AFTER_MEAL"
    BEFORE_MEAL = "BEFORE_MEAL"
    BEDTIME = "BEDTIME"


class DurationType(str, Enum):
    TODAY = "TODAY"
    THREE_DAYS = "THREE_DAYS"
    CUSTOM = "CUSTOM"
    CONTINUOUS = "CONTINUOUS"
    AS_NEEDED = "AS_NEEDED"


# ---------------------------------------------------------------- 요청


class HistoryItem(CamelModel):
    role: Literal["USER", "ASSISTANT"]
    content: str


class DrugAllergy(CamelModel):
    input_name: str
    ingredient_code: str | None = None
    atc_code: str | None = None


class Profile(CamelModel):
    """SAF-01 profile 과 같은 구조"""

    birth_date: date | None = None
    is_pregnant: bool | None = None
    is_lactating: bool | None = None
    disease_codes: list[str] = Field(default_factory=list)
    drug_allergies: list[DrugAllergy] = Field(default_factory=list)
    food_allergen_codes: list[str] = Field(
        default_factory=list
    )  # [확장] SUP-01 원재료 알레르기용

    def age_on(self, today: date) -> int | None:
        """정책정의서 5번: 연령은 생년월일로 계산한 만 나이."""
        if self.birth_date is None:
            return None
        b = self.birth_date
        return today.year - b.year - ((today.month, today.day) < (b.month, b.day))


class ScheduleCtx(CamelModel):
    timing_type: TimingType
    slot_type: SlotType
    offset_minutes: int = 0


class MedicationCtx(CamelModel):
    medication_id: int
    item_seq: str | None = None
    report_no: str | None = None  # [확장] 영양제 품목보고번호 (SUP-01)
    display_name: str
    medication_type: MedicationType
    prescription_name: str | None = None
    dose_amount: float
    dose_unit: str
    daily_frequency: int | None = None
    duration_type: DurationType
    schedules: list[ScheduleCtx] = Field(default_factory=list)


class DoseCtx(CamelModel):
    dose_record_id: int
    medication_id: int
    slot_id: int | None = None
    slot_type: SlotType | None = None
    dose_status: DoseStatus
    taken_at: datetime | None = None
    dose_amount: float
    dose_unit: str
    scheduled_at: datetime | None = (
        None  # [확장] 회차 첫 알림 시각 (남은 일정·지금 시간대 판단)
    )


class LastAction(CamelModel):
    """직전 확인 카드가 거절/만료됐을 때만 메인 서버가 채운다
    같은 종류 카드를 다시 낼 때 "아까 카드는 저장하지 않았어요"처럼 이어 말하는 데만 쓴다
    """

    action_type: ActionType
    action_status: Literal["REJECTED", "EXPIRED"]


class ChatContext(CamelModel):
    now: datetime
    profile: Profile = Field(default_factory=Profile)
    medications: list[MedicationCtx] = Field(default_factory=list)
    today_doses: list[DoseCtx] = Field(default_factory=list)
    yesterday_doses: list[DoseCtx] = Field(default_factory=list)
    last_action: LastAction | None = None

    def medication(self, medication_id: int) -> MedicationCtx | None:
        return next(
            (m for m in self.medications if m.medication_id == medication_id), None
        )


class ChatRequest(CamelModel):
    session_id: int
    topic: Topic
    content: str = Field(min_length=1, max_length=500)
    history: list[HistoryItem] = Field(default_factory=list, max_length=10)
    context: ChatContext


# ---------------------------------------------------------------- 응답


class Source(CamelModel):
    item_seq: str | None = None
    item_name: str | None = None
    source_name: str
    section: str | None = None


class Choice(CamelModel):
    label: str
    value: str


class Card(CamelModel):
    """화면 카드 하나. 메인 서버는 그대로 프론트에 넘긴다"""

    card_type: CardType
    title: str | None = None
    warnings: list[dict[str, Any]] | None = None  # CHECK_RESULT: SAF-01 warnings 그대로
    rows: list[dict[str, Any]] | None = None  # 표 형태 (label, value, level)
    choices: list[Choice] | None = None
    data: dict[str, Any] | None = None


class ActionCard(CamelModel):
    """확인 카드(actionCard). AI 서버는 DB에 쓰지 않고 이것만 돌려준다 (CHT-06)

    12/14 확인 카드 회의 결정
    - 1-1 카드 문구(title)는 메인 서버가 정해진 틀에 DB 값을 채워 만든다 → AI 는 title 을 보내지 않는다
    - 1-2 바뀌기 전·후는 종류별 구조: payload.before / payload.after (저장값 = 표시값)
          before 는 AI 가 context 로 채워 보내고, 메인 서버가 카드를 저장할 때 DB 에서 다시 읽어 덮어쓴다
    - 1-3 대상: medicationId(약이 하나일 때)는 그대로, 회차·날짜 등 나머지는 payload 에
    - 1-4 경고: warnings (예: 처방약 중단은 의사·약사와 상의, 하루 최대 용량에 가까움)
    - 1-5 한 답변에 카드는 1장
    - 1-6 이름: proposedAction → actionCard
    """

    action_type: ActionType
    medication_id: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    warnings: list[dict[str, Any]] = Field(
        default_factory=list
    )  # [{warningType, message}]


class ChatResponseData(CamelModel):
    masked_content: str
    intent: str
    response_type: ResponseType
    content: str
    sources: list[Source] = Field(default_factory=list)
    cards: list[Card] = Field(default_factory=list)
    action_card: ActionCard | None = None
    trace_id: str | None = None
