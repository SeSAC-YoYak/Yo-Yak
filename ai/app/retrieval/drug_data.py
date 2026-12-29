"""의약품 정보(DRG-01)와 용법·하루 최대 용량(DRG-02)에 쓰는 값을 PostgreSQL에서 읽는다."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from app.core.exceptions import DependencyUnavailableError

logger = logging.getLogger(__name__)

DRUG_SQL = """
SELECT item_seq, item_name, entp_name, etc_otc, atc_code, material_name
FROM drug
WHERE item_seq = %s
"""

# 문서는 길어서 info를 요청했을 때만 읽는다
DOCS_SQL = """
SELECT d.efficacy_doc, d.usage_doc, d.caution_doc,
       e.item_seq IS NOT NULL AS has_easy, e.efcy, e.use_method, e.atpn_warn, e.atpn,
       e.intrc, e.se, e.update_de
FROM drug d
LEFT JOIN drug_easy_info e USING (item_seq)
WHERE d.item_seq = %s
"""

# 주성분 하나가 DUR 성분 여러 개와 이어질 수 있어 배열로 모은다
INGREDIENTS_SQL = """
SELECT i.mtral_code, i.ingredient_name, i.amount, i.unit, i.per_amount, i.per_unit,
       coalesce(array_agg(r.ingredient_code ORDER BY r.ingredient_code) FILTER (WHERE r.ingredient_code IS NOT NULL), '{}') AS dur_codes,
       coalesce(array_agg(r.name_kr ORDER BY r.ingredient_code) FILTER (WHERE r.ingredient_code IS NOT NULL), '{}') AS dur_names
FROM drug_ingredient i
LEFT JOIN dur_ingredient_map m ON m.mtral_code = i.mtral_code
LEFT JOIN dur_ingredient r ON r.ingredient_code = m.ingredient_code
WHERE i.item_seq = %s
GROUP BY i.id
ORDER BY i.id
"""

DOSAGE_SQL = """
SELECT age_from, age_to, dose_min, dose_max, dose_unit, freq_min, freq_max,
       daily_max, daily_max_unit, limit_source, source_text
FROM drug_dosage_limit
WHERE item_seq = %s
ORDER BY age_from NULLS FIRST, id
"""

CAPACITY_SQL = """
SELECT ingredient_code, mix_type = 'MIX' AS is_mix,
       coalesce(string_to_array(mix_ingredients, ','), '{}') AS mix_codes,
       form_name, max_daily_qty, remark
FROM dur_rule
WHERE rule_type = 'CAPACITY' AND ingredient_code = ANY(%s)
ORDER BY id
"""


@dataclass(frozen=True)
class DrugRow:
    item_seq: str
    item_name: str
    entp_name: str | None
    etc_otc: str
    atc_code: str | None
    material_name: str | None


@dataclass(frozen=True)
class DrugDocs:
    efficacy_doc: str | None
    usage_doc: str | None
    caution_doc: str | None
    has_easy: bool = False
    efcy: str | None = None
    use_method: str | None = None
    atpn_warn: str | None = None
    atpn: str | None = None
    intrc: str | None = None
    se: str | None = None
    update_de: date | None = None


@dataclass(frozen=True)
class IngredientRow:
    mtral_code: str
    ingredient_name: str
    amount: Decimal | None
    unit: str | None
    dur_codes: Sequence[str] = ()
    dur_names: Sequence[str] = ()
    per_amount: Decimal | None = None
    per_unit: str | None = None


@dataclass(frozen=True)
class DosageRow:
    age_from: int | None
    age_to: int | None
    dose_min: Decimal
    dose_max: Decimal
    dose_unit: str
    freq_min: int
    freq_max: int
    daily_max: Decimal | None
    daily_max_unit: str | None
    limit_source: str
    source_text: str | None


@dataclass(frozen=True)
class CapacityRule:
    """DUR 용량주의 한 행. 복합제 규칙은 mix_codes에 함께 든 성분이 있다."""

    ingredient_code: str
    is_mix: bool
    mix_codes: Sequence[str]
    form_name: str | None
    max_daily_qty: str | None
    remark: str | None = None


class DrugDataReader:
    """동기 함수다. 부르는 쪽이 asyncio.to_thread로 실행한다 (core/db.py)."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def load_drug(self, item_seq: str) -> DrugRow | None:
        rows = self._fetch(DrugRow, DRUG_SQL, item_seq)
        return rows[0] if rows else None

    def load_docs(self, item_seq: str) -> DrugDocs | None:
        rows = self._fetch(DrugDocs, DOCS_SQL, item_seq)
        return rows[0] if rows else None

    def load_ingredients(self, item_seq: str) -> list[IngredientRow]:
        return self._fetch(IngredientRow, INGREDIENTS_SQL, item_seq)

    def load_dosages(self, item_seq: str) -> list[DosageRow]:
        return self._fetch(DosageRow, DOSAGE_SQL, item_seq)

    def load_capacity_rules(
        self, ingredient_codes: Sequence[str]
    ) -> list[CapacityRule]:
        if not ingredient_codes:
            return []
        return self._fetch(CapacityRule, CAPACITY_SQL, list(ingredient_codes))

    def _fetch[T](self, row_type: type[T], sql: str, value: str | list[str]) -> list[T]:
        try:
            with (
                self._pool.connection() as conn,
                conn.cursor(row_factory=class_row(row_type)) as cur,
            ):
                return cur.execute(sql, (value,)).fetchall()
        except psycopg.Error as exc:
            # 품목기준코드·성분 코드는 남기지 않는다 (코드 컨벤션 8번)
            logger.warning("의약품 정보 DB 조회 실패: type=%s", type(exc).__name__)
            raise DependencyUnavailableError("database") from exc
