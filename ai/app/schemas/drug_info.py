"""DRG-01 GET /ai/v1/drugs/{itemSeq}, DRG-02 GET .../dosage-limits 응답 (docs/api/DRG-01.md, DRG-02.md)."""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel


class DrugField(StrEnum):
    """DRG-01 fields 값."""

    INGREDIENTS = "ingredients"
    INFO = "info"


class DrugInfoSource(StrEnum):
    EASY = "EASY"
    PERMIT = "PERMIT"


class MaxBasis(StrEnum):
    """최대량이 어느 함량 기준으로 적혔는지."""

    SALT = "SALT"
    ACTIVE = "ACTIVE"
    UNKNOWN = "UNKNOWN"


class MaxPeriod(StrEnum):
    DAY = "DAY"
    WEEK = "WEEK"


class DrugIngredientAmount(CamelModel):
    mtral_code: str
    dur_codes: list[str] = Field(
        description="이어진 DUR 성분 코드(D코드) 전부. 없으면 빈 배열"
    )
    ingredient_name: str
    active_amount: float | None = Field(description="유효성분 기준 함량")
    salt_amount: float | None = Field(description="염 기준 원료 함량")
    item_name_amount: float | None = Field(
        description="품목명에 적힌 함량. 기준을 알 수 없어 합산에 쓰지 않는다"
    )
    unit: str | None = Field(description="세 값의 공통 단위. 환산할 수 있으면 mg")
    per_amount: float | None = Field(
        description="함량의 기준 분량 (1정 → 1). 하나로 정할 수 없으면 null"
    )
    per_unit: str | None = Field(description="정 / 캡슐 / 포 / mL / g / 회")


class DrugInfoText(CamelModel):
    efficacy: str | None = None
    usage: str | None = None
    caution: str | None = Field(default=None, description="경고 포함")
    interaction: str | None = Field(default=None, description="e약은요만")
    side_effect: str | None = Field(default=None, description="e약은요만")


class DrugSource(CamelModel):
    source_type: DrugInfoSource
    source_name: str
    updated_date: date | None = None


class DrugInfoData(CamelModel):
    item_seq: str
    item_name: str
    entp_name: str | None
    etc_otc: Literal["ETC", "OTC"]
    atc_code: str | None
    ingredients: list[DrugIngredientAmount] | None = Field(
        description="fields로 요청하지 않았으면 null"
    )
    info: DrugInfoText | None = Field(description="fields로 요청하지 않았으면 null")
    source: DrugSource | None = Field(description="info의 출처. info가 null이면 null")


class DosageRange(CamelModel):
    age_from: int | None
    age_to: int | None
    dose_min: float
    dose_max: float
    dose_unit: str
    freq_min: int
    freq_max: int
    daily_max: float | None
    daily_max_unit: str | None
    limit_source: Literal[
        "DUR_CAPACITY", "UD_DOC", "CALCULATED", "EASY_DOC", "EASY_CALCULATED"
    ]
    source_text: str | None


class IngredientDailyMaxItem(CamelModel):
    ingredient_name: str = Field(
        description="DRG-01 ingredients[].ingredientName과 같은 이름"
    )
    max_daily_qty: str | None = Field(description="DUR 원문")
    max_amount: float | None = Field(description="null이면 판정에 쓰지 않는다")
    max_unit: str | None
    basis: MaxBasis
    period: MaxPeriod
    condition: str | None = Field(description="적용 조건 원문. 있으면 '확인 필요'")
    form_name: str | None
    source_name: str


class DosageLimitsData(CamelModel):
    item_seq: str
    item_name: str
    applied: DosageRange | None = Field(description="age에 맞는 범위")
    limits: list[DosageRange] = Field(description="age가 없을 때 나이별 범위 전체")
    ingredient_daily_max: list[IngredientDailyMaxItem]
