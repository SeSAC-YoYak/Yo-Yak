"""의약품 정보(DRG-01)와 허가 용법·하루 최대 용량(DRG-02) 조회."""

import asyncio
from collections.abc import Collection, Sequence

from app.core.exceptions import AppException, ErrorCode
from app.retrieval.drug_data import DosageRow, DrugDataReader, DrugDocs, DrugRow
from app.retrieval.models import SOURCE_NAMES, SourceType
from app.schemas.drug_info import (
    DosageLimitsData,
    DosageRange,
    DrugField,
    DrugInfoData,
    DrugInfoSource,
    DrugInfoText,
    DrugSource,
)
from app.services.ingredient_amount import build_amounts
from app.services.ingredient_daily_max import build_daily_max

# 용법에 '성인'만 있거나 나이가 없으면 age_from·age_to가 NULL이다 (schema.sql).
# 아이에게 성인 용량을 내리지 않도록 만 19세부터 맞춘다 (적재 코드 dosage_limit.py의 성인 기준과 같음)
ADULT_AGE = 19


class DrugInfoService:
    def __init__(self, reader: DrugDataReader) -> None:
        self._reader = reader

    async def get_info(
        self, item_seq: str, fields: Collection[DrugField]
    ) -> DrugInfoData:
        return await asyncio.to_thread(self._get_info, item_seq, fields)

    async def get_dosage_limits(
        self, item_seq: str, age: int | None
    ) -> DosageLimitsData:
        return await asyncio.to_thread(self._get_dosage_limits, item_seq, age)

    def _load_drug(self, item_seq: str) -> DrugRow:
        drug = self._reader.load_drug(item_seq)
        if drug is None:
            raise AppException(ErrorCode.DRUG_NOT_FOUND)
        return drug

    def _get_info(self, item_seq: str, fields: Collection[DrugField]) -> DrugInfoData:
        drug = self._load_drug(item_seq)
        ingredients = info = source = None
        if DrugField.INGREDIENTS in fields:
            rows = self._reader.load_ingredients(item_seq)
            ingredients = build_amounts(drug.item_name, drug.material_name, rows)
        if DrugField.INFO in fields:
            docs = self._reader.load_docs(item_seq)
            if docs is None:
                raise AppException(ErrorCode.DRUG_NOT_FOUND)
            info, source = to_info(drug.etc_otc, docs)
        return DrugInfoData(
            item_seq=drug.item_seq,
            item_name=drug.item_name,
            entp_name=drug.entp_name,
            etc_otc=drug.etc_otc,
            atc_code=drug.atc_code,
            ingredients=ingredients,
            info=info,
            source=source,
        )

    def _get_dosage_limits(self, item_seq: str, age: int | None) -> DosageLimitsData:
        drug = self._load_drug(item_seq)
        dosages = self._reader.load_dosages(item_seq)
        ingredients = self._reader.load_ingredients(item_seq)
        codes = sorted({code for i in ingredients for code in i.dur_codes})
        rules = self._reader.load_capacity_rules(codes)
        applied = find_applied(dosages, age) if age is not None else None
        return DosageLimitsData(
            item_seq=drug.item_seq,
            item_name=drug.item_name,
            applied=to_range(applied) if applied else None,
            limits=[to_range(d) for d in dosages] if age is None else [],
            ingredient_daily_max=build_daily_max(drug.item_name, ingredients, rules),
        )


def to_info(etc_otc: str, docs: DrugDocs) -> tuple[DrugInfoText, DrugSource]:
    """일반의약품은 e약은요, 처방약은 허가정보. e약은요에 없는 일반의약품은 허가정보로 대신한다."""
    if etc_otc == "OTC" and docs.has_easy:
        return (
            DrugInfoText(
                efficacy=docs.efcy,
                usage=docs.use_method,
                caution="\n".join(filter(None, (docs.atpn_warn, docs.atpn))) or None,
                interaction=docs.intrc,
                side_effect=docs.se,
            ),
            DrugSource(
                source_type=DrugInfoSource.EASY,
                source_name=SOURCE_NAMES[SourceType.EASY],
                updated_date=docs.update_de,
            ),
        )
    return (
        DrugInfoText(
            efficacy=docs.efficacy_doc or None,
            usage=docs.usage_doc or None,
            caution=docs.caution_doc or None,
        ),
        DrugSource(
            source_type=DrugInfoSource.PERMIT,
            source_name=SOURCE_NAMES[SourceType.PERMIT_UD],
        ),
    )


def find_applied(dosages: Sequence[DosageRow], age: int) -> DosageRow | None:
    """나이가 적힌 범위를 먼저 보고, 없으면 성인 범위를 본다."""
    numbered = [d for d in dosages if d.age_from is not None or d.age_to is not None]
    for dosage in numbered:
        if (dosage.age_from or 0) <= age and (
            dosage.age_to is None or age <= dosage.age_to
        ):
            return dosage
    if age < ADULT_AGE:
        return None
    return next((d for d in dosages if d not in numbered), None)


def to_range(row: DosageRow) -> DosageRange:
    return DosageRange.model_validate(row, from_attributes=True)
