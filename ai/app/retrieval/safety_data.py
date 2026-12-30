"""등록 전 확인(SAF-01)과 약 서랍 경고(SAF-02)에 쓰는 약·성분 정보를 PostgreSQL에서 읽는다.

병용금기 규칙은 그래프(dur_graph.py)에서 찾고, 여기서는 약의 성분 구성·허가 상태·ATC 코드와
그래프에 없는 규칙(비고, 연령·노인·임부 주의)을 읽는다.
"""

import csv
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

import psycopg
from psycopg_pool import ConnectionPool

from app.core.exceptions import DependencyUnavailableError
from app.services.drug_name_normalizer import MAPPING_DIR

logger = logging.getLogger(__name__)

EXTRA_MAP_FILE = MAPPING_DIR / "dur_ingredient_map_extra.csv"
PENDING_STATUS = "PENDING"
ACTIVE_PERMIT_STATUS = "정상"

# 허가정보 API는 단위를 한글로 준다. 근거 문구에는 SAF-01 예시처럼 기호로 보여준다
UNIT_SYMBOLS = {
    "밀리그램": "mg",
    "그램": "g",
    "마이크로그램": "µg",
    "밀리리터": "mL",
}

# 주성분 하나가 DUR 성분 여러 개와 이어질 수 있어 (약, M코드, D코드)마다 한 행이 나온다
ITEMS_SQL = """
SELECT d.item_seq, d.item_name, d.atc_code, d.permit_status,
       i.mtral_code, i.ingredient_name, i.amount, i.unit,
       r.ingredient_code, r.name_kr, r.series_name
FROM drug d
LEFT JOIN drug_ingredient i ON i.item_seq = d.item_seq
LEFT JOIN dur_ingredient_map m ON m.mtral_code = i.mtral_code
LEFT JOIN dur_ingredient r ON r.ingredient_code = m.ingredient_code
WHERE d.item_seq = ANY(%s)
ORDER BY d.item_seq, i.id, r.ingredient_code
"""

SERIES_SQL = """
SELECT ingredient_code, series_name
FROM dur_ingredient
WHERE ingredient_code = ANY(%s) AND series_name IS NOT NULL
"""

REMARKS_SQL = """
SELECT ingredient_code, partner_ingredient_code, prohibit_content, remark
FROM dur_rule
WHERE id = ANY(%s) AND rule_type = 'CONTRAINDICATION' AND remark IS NOT NULL
"""

CAUTIONS_SQL = """
SELECT rule_type, ingredient_code,
       coalesce(string_to_array(mix_ingredients, ','), '{}') AS mix_codes,
       form_name, age_value, age_unit, age_condition, age_base_text,
       prohibit_content, remark
FROM dur_rule
WHERE rule_type IN ('AGE', 'ELDERLY', 'PREGNANCY') AND ingredient_code = ANY(%s)
ORDER BY id
"""


@dataclass(frozen=True)
class DurIngredient:
    code: str
    name: str
    series_name: str | None


@dataclass(frozen=True)
class ItemIngredient:
    """약의 주성분 하나와 이어진 DUR 성분들."""

    mtral_code: str
    name: str
    amount: Decimal | None
    unit: str | None
    dur_ingredients: tuple[DurIngredient, ...]

    @property
    def amount_text(self) -> str:
        """허가정보에 적힌 대로: '아세트아미노펜 325mg'. 함량이 없으면 이름만."""
        if self.amount is None:
            return self.name
        # normalize()만 쓰면 100이 1E+2로 나온다
        unit = UNIT_SYMBOLS.get(self.unit or "", self.unit or "")
        return f"{self.name} {self.amount.normalize():f}{unit}"


@dataclass(frozen=True)
class SafetyItem:
    item_seq: str
    item_name: str
    atc_code: str | None
    permit_status: str | None
    ingredients: tuple[ItemIngredient, ...]

    @property
    def dur_ingredients(self) -> dict[str, DurIngredient]:
        return {d.code: d for i in self.ingredients for d in i.dur_ingredients}

    @property
    def unlinked_names(self) -> list[str]:
        """DUR 성분과 이어지지 않아 병용금기를 확인하지 못한 성분."""
        return list(
            dict.fromkeys(i.name for i in self.ingredients if not i.dur_ingredients)
        )

    @property
    def is_permit_ended(self) -> bool:
        return self.permit_status not in (None, ACTIVE_PERMIT_STATUS)

    @property
    def has_pending_ingredient(self) -> bool:
        return any(i.mtral_code in load_pending_codes() for i in self.ingredients)


@dataclass(frozen=True)
class RuleRemark:
    ingredient_code: str
    partner_code: str
    prohibit_content: str | None
    remark: str


@dataclass(frozen=True)
class CautionRule:
    """연령·노인·임부 규칙 하나. rule_type 값은 SAF-01 checks 값과 같다."""

    rule_type: str
    ingredient_code: str
    mix_codes: Sequence[str] = ()
    form_name: str | None = None
    age_value: int | None = None
    age_unit: str | None = None
    age_condition: str | None = None
    age_base_text: str | None = None
    prohibit_content: str | None = None
    remark: str | None = None


@lru_cache
def load_pending_codes() -> frozenset[str]:
    """DUR 성분과의 연결을 확정하지 못해 보류한 M코드. DB에는 적재되지 않아 매핑표에서 읽는다."""
    with EXTRA_MAP_FILE.open(encoding="utf-8-sig", newline="") as file:
        return frozenset(
            row["mtral_code"]
            for row in csv.DictReader(file)
            if row["review_status"] == PENDING_STATUS
        )


class SafetyDataReader:
    """동기 함수다. 부르는 쪽이 asyncio.to_thread로 실행한다 (core/db.py)."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def load_items(self, item_seqs: Sequence[str]) -> dict[str, SafetyItem]:
        """DB에 없는 약은 결과에 없다."""
        return _to_items(self._fetch(ITEMS_SQL, item_seqs))

    def load_series(self, ingredient_codes: Sequence[str]) -> dict[str, str]:
        return dict(self._fetch(SERIES_SQL, ingredient_codes))

    def load_remarks(self, rule_ids: Sequence[int]) -> list[RuleRemark]:
        return [RuleRemark(*row) for row in self._fetch(REMARKS_SQL, rule_ids)]

    def load_cautions(self, ingredient_codes: Sequence[str]) -> list[CautionRule]:
        return [
            CautionRule(*row) for row in self._fetch(CAUTIONS_SQL, ingredient_codes)
        ]

    def _fetch(self, sql: str, values: Sequence[str] | Sequence[int]) -> list[tuple]:
        if not values:
            return []
        try:
            with self._pool.connection() as conn:
                return conn.execute(sql, (list(values),)).fetchall()
        except psycopg.Error as exc:
            # 품목기준코드·성분 코드는 남기지 않는다 (코드 컨벤션 8번)
            logger.warning("안전 확인 DB 조회 실패: type=%s", type(exc).__name__)
            raise DependencyUnavailableError("database") from exc


def _to_items(rows: list[tuple]) -> dict[str, SafetyItem]:
    drugs: dict[str, tuple] = {}
    ingredients: dict[str, dict[str, tuple]] = {}
    links: dict[tuple[str, str], list[DurIngredient]] = {}
    for item_seq, name, atc, permit, mtral, *ingredient, code, name_kr, series in rows:
        drugs[item_seq] = (name, atc, permit)
        of_item = ingredients.setdefault(item_seq, {})
        if mtral is None:
            continue
        of_item[mtral] = tuple(ingredient)
        found = links.setdefault((item_seq, mtral), [])
        if code is not None:
            found.append(DurIngredient(code, name_kr, series))
    return {
        item_seq: SafetyItem(
            item_seq,
            *drug,
            ingredients=tuple(
                ItemIngredient(mtral, *values, tuple(links[item_seq, mtral]))
                for mtral, values in ingredients[item_seq].items()
            ),
        )
        for item_seq, drug in drugs.items()
    }
