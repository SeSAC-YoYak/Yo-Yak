"""상담 agent가 고르는 도구의 입출력 형식.

모델은 도구와 입력만 고르고, 실행·확인·안내 문구는 코드가 맡는다.
- 입력: 약은 사용자가 말한 이름으로만 받는다. 품목기준코드·medicationId는 모델이 지어낼 수 있어 받지 않는다
- 출력: 모든 도구가 ToolResult 하나로 돌려준다
- 확인하지 못한 약·항목: notices에 담고, 모델을 거치지 않고 답변 끝에 코드가 그대로 붙인다

| 도구 | 쓰는 데이터 | 연결 (WBS) |
| --- | --- | --- |
| reply_guide | 고정 문구 | 12/30 |
| check_combination | REG-10, SAF-01, SRC-01 | 12/31 |
| find_symptom_ingredients | SRC-01, DRG-01, SAF-01 | 12/31 |
| search_drug_info | REG-10, SRC-01 | 12/31 |
| get_today_records | CHT-06 context | 12/30 |
| check_extra_dose | REG-10, DRG-01, DRG-02 | 1/4 |
| check_alcohol | SAF-03 | 1/5 |
| check_side_effect | SRC-01 | 1/5 |
| propose_action | CHT-06 context, CHT-04 | 1/5 |

입력 클래스의 docstring과 칸 설명은 모델이 읽는다. 개발 메모는 docstring이 아니라 주석으로 적는다.
"""

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.clients.tool_calling import to_tool_spec
from app.graph.adapters.base import SafetyCheckOutcome
from app.graph.messages import (
    UNCHECKED_CHECK_LABELS,
    UNKNOWN_DRUG_NAME,
    unchecked_checks_notice,
    unchecked_drugs_notice,
)
from app.graph.state import Evidence
from app.schemas.chat import ActionCard, ActionType, Card, Intent, ResponseType
from app.schemas.safety_check import NoticeType
from app.services.safety_check_service import shorten_names

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- 도구 입력


class ToolName(StrEnum):
    CHECK_COMBINATION = "check_combination"
    CHECK_EXTRA_DOSE = "check_extra_dose"
    FIND_SYMPTOM_INGREDIENTS = "find_symptom_ingredients"
    CHECK_SIDE_EFFECT = "check_side_effect"
    CHECK_ALCOHOL = "check_alcohol"
    SEARCH_DRUG_INFO = "search_drug_info"
    GET_TODAY_RECORDS = "get_today_records"
    PROPOSE_ACTION = "propose_action"
    REPLY_GUIDE = "reply_guide"


class DocumentSection(StrEnum):
    # SRC-01 filters.sections 값
    EFFICACY = "효능"
    USAGE = "용법"
    CAUTION = "주의"
    INTERACTION = "상호작용"
    SIDE_EFFECT = "부작용"


# 부작용·상호작용 설명이 '주의' 조각에 들어 있는 약이 많아 '주의'도 함께 찾는다 (#132 리뷰)
SECTIONS_ALSO_IN_CAUTION = frozenset(
    {DocumentSection.INTERACTION, DocumentSection.SIDE_EFFECT}
)


def to_search_sections(section: DocumentSection) -> tuple[str, ...]:
    """도구가 찾을 항목을 SRC-01 filters.sections로 바꾼다."""
    if section in SECTIONS_ALSO_IN_CAUTION:
        return section.value, DocumentSection.CAUTION.value
    return (section.value,)


class GuideKind(StrEnum):
    # 값은 Intent와 같다
    REGISTER_MEDICATION = "REGISTER_MEDICATION"
    RECOMMENDATION = "RECOMMENDATION"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    UNKNOWN = "UNKNOWN"


class ToolInput(BaseModel):
    # strict 모드 규칙: 모든 칸이 필수이고 정하지 않은 칸은 받지 않는다. 없을 수 있는 값은 None이나 빈 배열
    model_config = ConfigDict(extra="forbid")


class SaidDrug(ToolInput):
    """사용자가 말한 약 하나"""

    name: str = Field(
        description="사용자가 쓴 글자 그대로의 약 이름. 고치거나 정식 이름으로 바꾸지 않는다"
    )
    is_product_name: bool = Field(
        description="제품 이름이면 true, 감기약 같은 종류나 성분 이름이면 false"
    )


class CheckCombination(ToolInput):
    """약과 약을 같이 먹어도 되는지 물을 때 쓴다. 함께 먹으면 안 되는 약인지, 같은 성분이 있는지 확인한다."""

    drugs: list[SaidDrug] = Field(
        description="같이 먹는지 물은 약 모두. 말하지 않았으면 빈 배열"
    )


class CheckExtraDose(ToolInput):
    """이미 먹은 약을 더 먹어도 되는지 물을 때 쓴다. 오늘 먹은 양과 하루 최대 용량을 비교한다."""

    drugs: list[SaidDrug] = Field(description="더 먹으려는 약. 말하지 않았으면 빈 배열")
    extra_amount: str | None = Field(
        description="이번에 더 먹으려는 양. 사용자가 쓴 그대로 (예: 두 알). 말하지 않았으면 null"
    )


class FindSymptomIngredients(ToolInput):
    """몸의 증상에 쓰는 약을 물을 때 쓴다. 그 증상에 허가된 일반의약품 성분을 찾는다."""

    # 증상은 받지 않는다. 모델이 '두통은 없는데'에서 '두통'만 넘기면 없는 증상을 찾게 된다.
    # 코드가 사용자 문장에서 직접 찾는다 (symptom_match.find_symptoms)


class CheckSideEffect(ToolInput):
    """약을 먹은 뒤 생긴 증상을 말할 때 쓴다. 먹는 약의 알려진 부작용에 있는지 찾는다."""

    drugs: list[SaidDrug] = Field(
        description="의심하는 약. 말하지 않았으면 빈 배열 (먹는 약 전체에서 찾는다)"
    )
    symptom: str = Field(description="약을 먹은 뒤 생긴 증상. 사용자가 쓴 표현 그대로")


class CheckAlcohol(ToolInput):
    """약과 술을 같이 물을 때 쓴다. 먹는 약 전체의 음주 주의를 찾는다."""


class SearchDrugInfo(ToolInput):
    """약 하나의 설명서 내용을 물을 때 쓴다. 약을 먹은 뒤 생긴 증상에는 쓰지 않는다."""

    drugs: list[SaidDrug] = Field(description="궁금한 약. 말하지 않았으면 빈 배열")
    query: str = Field(description="찾을 내용. 사용자가 쓴 표현을 쓴다")
    section: DocumentSection = Field(description="설명서에서 찾을 항목")


class GetTodayRecords(ToolInput):
    """오늘 약을 먹었는지, 무엇을 먹었는지 물을 때 쓴다."""


class ProposeAction(ToolInput):
    """복용 기록이나 먹는 약 정보를 바꾸려 할 때 쓴다. 저장하지 않고 확인 카드만 만든다."""

    # 회차·시간·용량 칸은 CHT-04 payload가 정해지면 더한다 (1/5)
    action_type: ActionType = Field(
        description=(
            "RECORD_DOSE: 약을 먹었다고 알림. "
            "CORRECT_DOSE: 이미 남긴 기록이나 지난 회차를 고침. "
            "UPDATE_MEDICATION: 먹는 약의 시간·양·횟수·기간이 바뀜. "
            "STOP_MEDICATION: 먹는 약을 그만 먹음"
        )
    )
    drugs: list[SaidDrug] = Field(description="대상 약. 말하지 않았으면 빈 배열")


class ReplyGuide(ToolInput):
    """다른 도구로 답할 수 없을 때 정해진 안내로 끝낸다."""

    kind: GuideKind = Field(
        description=(
            "REGISTER_MEDICATION: 새 약을 등록하려 함. "
            "RECOMMENDATION: 증상 없이 어떤 약·영양제를 먹을지 골라 달라고 함. "
            "OUT_OF_SCOPE: 약과 관계없는 말. "
            "UNKNOWN: 약 이야기 같지만 무엇을 묻는지 알 수 없음"
        )
    )


TOOL_INPUTS: dict[ToolName, type[ToolInput]] = {
    ToolName.CHECK_COMBINATION: CheckCombination,
    ToolName.CHECK_EXTRA_DOSE: CheckExtraDose,
    ToolName.FIND_SYMPTOM_INGREDIENTS: FindSymptomIngredients,
    ToolName.CHECK_SIDE_EFFECT: CheckSideEffect,
    ToolName.CHECK_ALCOHOL: CheckAlcohol,
    ToolName.SEARCH_DRUG_INFO: SearchDrugInfo,
    ToolName.GET_TODAY_RECORDS: GetTodayRecords,
    ToolName.PROPOSE_ACTION: ProposeAction,
    ToolName.REPLY_GUIDE: ReplyGuide,
}
# 모델에 보내는 도구 목록
TOOL_SPECS = tuple(
    to_tool_spec(name.value, schema) for name, schema in TOOL_INPUTS.items()
)


def parse_tool_input(name: str, arguments: str) -> ToolInput | None:
    """모델이 고른 도구 이름과 입력(JSON 문자열)을 확인한다. 형식이 맞지 않으면 None"""
    try:
        return TOOL_INPUTS[ToolName(name)].model_validate_json(arguments)
    except ValueError as exc:
        # 예외 메시지에는 약 이름·증상이 섞일 수 있어 종류만 남긴다 (코드 컨벤션 8번)
        logger.warning("도구 입력 형식 오류: type=%s", type(exc).__name__)
        return None


# 도구 → 의도. propose_action과 reply_guide는 입력 값으로 정한다
TOOL_INTENTS: dict[type[ToolInput], Intent] = {
    CheckCombination: Intent.COMBINATION_CHECK,
    CheckExtraDose: Intent.EXTRA_DOSE_CHECK,
    FindSymptomIngredients: Intent.SYMPTOM_INQUIRY,
    CheckSideEffect: Intent.SIDE_EFFECT_REPORT,
    CheckAlcohol: Intent.ALCOHOL_CHECK,
    SearchDrugInfo: Intent.DRUG_INFO,
    GetTodayRecords: Intent.GENERAL,
}


def find_intent(tool_input: ToolInput) -> Intent:
    """고른 도구를 의도로 바꾼다. CHT-06 intent와 주제 확인(OFF_TOPIC)에 쓴다."""
    if isinstance(tool_input, ProposeAction):
        return Intent(tool_input.action_type.value)
    if isinstance(tool_input, ReplyGuide):
        return Intent(tool_input.kind.value)
    return TOOL_INTENTS[type(tool_input)]


# ---------------------------------------------------------------- 도구 출력


class ToolStatus(StrEnum):
    FOUND = "FOUND"  # 근거를 찾았다 → 모델이 근거로 답을 쓴다
    NO_EVIDENCE = "NO_EVIDENCE"  # 찾아봤지만 근거가 없다. 문제없다는 뜻이 아니다
    # 아래는 모델을 거치지 않고 reply를 그대로 보여주고 끝낸다
    ASK_USER = "ASK_USER"  # 약 이름·양을 되묻는다
    GUIDED = "GUIDED"  # 화면 안내 (약 추가하기 등)
    REFUSED = "REFUSED"  # 답하지 않는 질문 (처방약 용량, 추천)
    PROPOSED = "PROPOSED"  # 확인 카드를 만들었다


# 끝내는 상태 → CHT-06 responseType
FINISHED_RESPONSE_TYPES: dict[ToolStatus, ResponseType] = {
    ToolStatus.ASK_USER: ResponseType.ANSWER,
    ToolStatus.GUIDED: ResponseType.ANSWER,
    ToolStatus.REFUSED: ResponseType.REFUSAL,
    ToolStatus.PROPOSED: ResponseType.ACTION_CARD,
}


@dataclass(frozen=True)
class ToolResult:
    """모든 도구의 출력. 근거로 답할 결과는 from_evidence로, 끝낼 결과는 status와 reply로 만든다."""

    status: ToolStatus
    evidence: tuple[Evidence, ...] = ()
    # 답변 끝에 그대로 붙일 문장. 확인하지 못한 약·항목, SAF-01 notices
    notices: tuple[str, ...] = ()
    cards: tuple[Card, ...] = ()
    reply: str | None = None
    action_card: ActionCard | None = None

    def __post_init__(self) -> None:
        if (self.status in FINISHED_RESPONSE_TYPES) != bool(self.reply):
            raise ValueError("reply는 끝내는 상태에만, 반드시 있어야 한다")

    @classmethod
    def from_evidence(
        cls,
        evidence: Iterable[Evidence],
        notices: Iterable[str] = (),
        cards: Iterable[Card] = (),
    ) -> "ToolResult":
        found = tuple(evidence)
        status = ToolStatus.FOUND if found else ToolStatus.NO_EVIDENCE
        return cls(status, found, tuple(notices), tuple(cards))

    @property
    def response_type(self) -> ResponseType | None:
        """끝내는 상태가 아니면 None"""
        return FINISHED_RESPONSE_TYPES.get(self.status)


def to_notices(
    outcome: SafetyCheckOutcome, item_names: Mapping[str, str]
) -> tuple[str, ...]:
    """SAF-01 결과에서 사용자에게 꼭 알려야 할 안내 문장을 모은다.

    item_names: 품목기준코드 → 이름 (먹는 약 + 확정한 약). uncheckedItems에는 이름이 없다.
    """
    notices: list[str] = []
    if outcome.unchecked_items:
        names = [
            item_names.get(item.item_seq, UNKNOWN_DRUG_NAME)
            for item in outcome.unchecked_items
        ]
        notices.append(
            unchecked_drugs_notice(shorten_names(list(dict.fromkeys(names))))
        )
    for notice in outcome.notices:
        message = notice["message"]
        # SAF-01 문구는 '이 약은 ~'처럼 약 이름이 없다. 지금 먹는 약 안내에만 이름이 들어 있다
        if notice["noticeType"] != NoticeType.CURRENT_DRUG_PARTIALLY_CHECKED:
            name = item_names.get(notice["itemSeq"], UNKNOWN_DRUG_NAME)
            message = f"{name}: {message}"
        notices.append(message)
    if outcome.unchecked_checks:
        labels = [UNCHECKED_CHECK_LABELS[check] for check in outcome.unchecked_checks]
        notices.append(unchecked_checks_notice(", ".join(labels)))
    return tuple(dict.fromkeys(notices))


def to_model_output(result: ToolResult) -> str:
    """모델에게 돌려줄 글. 값의 뜻과 지킬 것은 agent 프롬프트에 적는다.

    답을 쓰는 데 필요한 것만 보낸다. 품목기준코드·기록 번호가 든 근거 id는 빼고,
    안내 문장은 있다는 것만 알린다. 모델이 고쳐 쓰지 못하고, 건강 정보도 덜 보낸다.
    """
    lines = [
        f"[상태] {result.status.value}",
        f"[따로 붙는 안내] {'있음' if result.notices else '없음'}",
    ]
    lines.extend(f"<근거>{e.text}</근거>" for e in result.evidence)
    return "\n".join(lines)
