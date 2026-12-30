"""SAF-01 POST /ai/v1/safety-check 요청·응답 (docs/api/SAF-01.md)."""

from enum import StrEnum

from pydantic import Field

from app.schemas.chat import Profile
from app.schemas.common import CamelModel
from app.schemas.search import ItemSeq

# 한 번에 받을 수 있는 약 수. 그래프 조회가 약 쌍을 모두 보므로 끝없이 받지 않는다
MAX_ITEMS = 100

SAFETY_NOTICE = "참고 정보예요. 최종 판단은 약사에게 확인하세요."


class SafetyCheckType(StrEnum):
    """checks 값. 순서는 명세의 표시 순서다."""

    CONTRAINDICATION = "CONTRAINDICATION"
    DUPLICATE_INGREDIENT = "DUPLICATE_INGREDIENT"
    ALLERGY = "ALLERGY"
    DISEASE = "DISEASE"
    AGE = "AGE"
    ELDERLY = "ELDERLY"
    PREGNANCY = "PREGNANCY"
    LACTATION = "LACTATION"


class WarningType(StrEnum):
    CONTRAINDICATION = "CONTRAINDICATION"
    DUPLICATE_INGREDIENT = "DUPLICATE_INGREDIENT"
    ALLERGY_INGREDIENT = "ALLERGY_INGREDIENT"
    ALLERGY_CLASS = "ALLERGY_CLASS"
    AGE = "AGE"
    ELDERLY = "ELDERLY"
    PREGNANCY = "PREGNANCY"


class EvidenceSourceType(StrEnum):
    DUR_INGREDIENT = "DUR_INGREDIENT"
    PERMIT_INGREDIENT = "PERMIT_INGREDIENT"


class UncheckedReason(StrEnum):
    DRUG_NOT_FOUND = "DRUG_NOT_FOUND"
    NO_INGREDIENT_DATA = "NO_INGREDIENT_DATA"


class NoticeType(StrEnum):
    """등록은 되지만 알려야 할 안내. 순서는 명세의 표시 순서다."""

    PARTIALLY_CHECKED = "PARTIALLY_CHECKED"
    PERMIT_ENDED = "PERMIT_ENDED"
    CURRENT_DRUG_PARTIALLY_CHECKED = "CURRENT_DRUG_PARTIALLY_CHECKED"


class SafetyCheckRequest(CamelModel):
    profile: Profile
    current_item_seqs: list[ItemSeq] = Field(default_factory=list, max_length=MAX_ITEMS)
    candidate_item_seqs: list[ItemSeq] = Field(min_length=1, max_length=MAX_ITEMS)
    checks: list[SafetyCheckType] | None = Field(
        default=None, description="확인할 항목. 없거나 비었으면 전체"
    )

    @property
    def requested_checks(self) -> frozenset[SafetyCheckType]:
        return frozenset(self.checks or SafetyCheckType)


class WarningEvidence(CamelModel):
    source_type: EvidenceSourceType
    source_name: str
    text: str | None = None


class SafetyWarning(CamelModel):
    warning_type: WarningType
    title: str
    message: str
    related_item_seq: str | None = None
    related_item_name: str | None = None
    ingredient_names: list[str] = Field(default_factory=list)
    evidence: WarningEvidence


class SafetyNotice(CamelModel):
    notice_type: NoticeType
    message: str
    ingredient_names: list[str] | None = Field(
        default=None, description="확인하지 못한 성분명 전체. PARTIALLY_CHECKED일 때만"
    )


class SafetyCheckResult(CamelModel):
    item_seq: str
    item_name: str | None = Field(description="DB에 없는 약이면 null")
    checked: bool
    warnings: list[SafetyWarning]
    notices: list[SafetyNotice]


class UncheckedItem(CamelModel):
    item_seq: str
    reason: UncheckedReason


class SafetyCheckData(CamelModel):
    has_warning: bool
    results: list[SafetyCheckResult]
    unchecked_items: list[UncheckedItem]
    unchecked_checks: list[SafetyCheckType] = Field(
        description="요청했지만 확인하지 못한 항목. 경고가 없어도 문제없다는 뜻이 아니다"
    )
    notice: str = SAFETY_NOTICE
