"""SAF-02 POST /ai/v1/drawer-warnings 요청·응답 (docs/api/SAF-02.md)."""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from app.schemas.common import CamelModel
from app.schemas.safety_check import MAX_ITEMS, SAFETY_NOTICE, UncheckedReason
from app.schemas.search import ItemSeq


class DrawerWarningType(StrEnum):
    """약 카드에 붙는 경고 종류. 순서는 명세의 표시 순서다."""

    DUPLICATE_INGREDIENT = "DUPLICATE_INGREDIENT"
    ALCOHOL = "ALCOHOL"
    CONTRAINDICATION = "CONTRAINDICATION"


class DrawerMedication(CamelModel):
    medication_id: int
    item_seq: ItemSeq


class DrawerWarningsRequest(CamelModel):
    medications: list[DrawerMedication] = Field(max_length=MAX_ITEMS)

    @model_validator(mode="after")
    def check_unique_ids(self) -> Self:
        # 응답을 medicationId로 카드에 붙이므로 겹치면 어느 약의 경고인지 알 수 없다
        ids = {m.medication_id for m in self.medications}
        if len(ids) != len(self.medications):
            raise ValueError("medicationId가 중복되었습니다.")
        return self


class MedicationName(CamelModel):
    medication_id: int
    item_name: str


class DuplicateGroup(CamelModel):
    ingredient_name: str
    medications: list[MedicationName]


class DuplicateIngredientSummary(CamelModel):
    count: int = Field(description="겹치는 성분 개수")
    groups: list[DuplicateGroup]


class AlcoholMedication(MedicationName):
    sentence: str
    source_name: str


class AlcoholCautionSummary(CamelModel):
    count: int = Field(
        description="uncheckedChecks에 ALCOHOL이 있으면 0이어도 주의할 약이 없다는 뜻이 아니다"
    )
    medications: list[AlcoholMedication]


class ContraindicationPair(CamelModel):
    medication_id_a: int
    item_name_a: str
    medication_id_b: int
    item_name_b: str
    reason: str | None = Field(description="원본에 사유가 없는 규칙이면 null")
    source_name: str


class ContraindicationSummary(CamelModel):
    count: int = Field(description="병용금기인 약 쌍 개수")
    pairs: list[ContraindicationPair]


class MedicationWarningTypes(CamelModel):
    medication_id: int
    warning_types: list[DrawerWarningType]
    unchecked_checks: list[DrawerWarningType] = Field(
        description="이 약에서 모두 확인하지는 못한 항목. 약 상세(DRW-02)에서 쓴다"
    )


class UncheckedMedication(CamelModel):
    medication_id: int
    item_seq: str
    reason: UncheckedReason


class DrawerWarningsData(CamelModel):
    duplicate_ingredient: DuplicateIngredientSummary
    alcohol_caution: AlcoholCautionSummary
    contraindication: ContraindicationSummary
    by_medication: list[MedicationWarningTypes]
    unchecked_items: list[UncheckedMedication]
    unchecked_checks: list[DrawerWarningType] = Field(
        description="약별 uncheckedChecks를 모은 것. count가 0이어도 문제없다는 뜻이 아니다"
    )
    notice: str = SAFETY_NOTICE
