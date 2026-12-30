"""약봉투에서 읽은 약 이름을 의약품 DB와 대조한다 (REG-09, #37 4단계).

기준: data/mapping/tables/drug_name_normalization.yaml match (#69, 12/21 협의)
1. 후보는 이름 검색(REG-10)과 같은 방법으로 찾는다: 완전 일치 → 시작·포함 → 함량을 떼고 → 오타 보정.
   허가가 끝난 약과 수출용은 뒤로 간다. 함량이 이름 중간에 있는 약('글루코파지엑스알1000밀리그램서방정')은
   이 검색에 걸리지 않아, 함량을 뗀 이름이 약봉투와 같은 약을 한 번 더 찾아 더한다.
2. 이름과 함량을 나눠 비교한다. 이름은 양쪽에서 함량을 떼고 pg_trgm으로, 함량은 후보마다
   네 필드(품목명, 성분정보 '○○으로서', 분량, drug_ingredient.amount) 중 하나라도 같으면 맞다.
3. 자동 확정은 이름과 함량이 모두 맞는 후보가 하나이고, 이름 유사도 0.6 이상, 2위와 0.1 이상 차이일 때만.
   그 밖에는 사용자가 확인한다 (SCR-012).

판정 (REG-09 nameStatus)
- MATCHED: 자동 확정. 함량을 뗀 이름이 그대로 같다.
- CORRECTED: 자동 확정 조건을 채웠지만 이름이 다르다(오타 보정). 또는 가장 가까운 후보가 하나로 뚜렷하지만
  함량을 확인할 수 없거나 허가가 끝난 약이다. itemSeq를 채우고 사용자가 [맞아요]로 확인한다.
- NOT_FOUND: 하나로 정할 수 없다(후보 여럿, 함량 불일치, 약봉투에 함량이 없는데 함량이 다른 같은 이름 약이 있음).
  itemSeq는 비우고 후보만 보낸다. 잘못된 함량이 미리 채워지지 않게 한다.

약 이름과 판정 내용은 로그에 남기지 않는다 (NFR-002).
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Literal

import psycopg
from psycopg_pool import ConnectionPool

from app.core.exceptions import DependencyUnavailableError
from app.schemas.drug_search import DrugSearchType
from app.schemas.prescription import DrugCandidate, ExtractedMedication, NameStatus
from app.services.drug_name_normalizer import normalize_drug_name
from app.services.drug_search_service import DrugRow, DrugSearchService
from app.services.drug_strength import (
    STRENGTH_PATTERN,
    TRAILING_NUMBER,
    IngredientAmounts,
    Strength,
    base_name,
    has_number_without_unit,
    name_strengths,
    read_material_blocks,
    read_strengths,
    strip_brackets,
    to_strength,
)

logger = logging.getLogger(__name__)

# drug_name_normalization.yaml match
AUTO_ACCEPT_SIMILARITY = 0.6
AUTO_ACCEPT_MARGIN = 0.1
MIN_CANDIDATE_SIMILARITY = 0.3
CANDIDATE_LIMIT = 3
# 이름 검색에서 가져와 함량을 볼 후보 수. 같은 이름에 함량이 다른 약을 놓치지 않을 만큼 넉넉히
SEARCH_LIMIT = 20
# 함량을 뗀 이름이 같은 약을 다시 찾을 때 볼 수 (같은 브랜드의 다른 제품까지 넉넉히)
SAME_NAME_SEARCH_LIMIT = 60
# 약봉투 이름 끝의 제형. 떼고 남은 이름으로 찾아야 함량이 제형 앞에 있는 약('디페렐린피알3.75mg주')도 걸린다
DOSAGE_FORM_SUFFIX = re.compile(
    "(연질캡슐|경질캡슐|장용캡슐|서방캡슐|캡슐|서방정|장용정|설하정|츄어블정|구강붕해정|발포정|"
    "필름코팅정|확산정|정|시럽|현탁액|건조시럽|내용액|액|과립|산|주사액|주사|주|연고|크림|겔|"
    "점안액|패취|패치|좌제|캅셀)$"
)

DETAIL_SQL = """
SELECT d.item_seq, d.material_name,
       ARRAY(SELECT i.amount::text FROM drug_ingredient i
             WHERE i.item_seq = d.item_seq ORDER BY i.id) AS amounts,
       ARRAY(SELECT coalesce(i.unit, '') FROM drug_ingredient i
             WHERE i.item_seq = d.item_seq ORDER BY i.id) AS units
FROM drug d
WHERE d.item_seq = ANY(%(item_seqs)s)
"""
ETC_OTC_SQL = "SELECT etc_otc FROM drug WHERE item_seq = %(item_seq)s"
NAME_SIMILARITY_SQL = """
SELECT candidate, similarity(%(name)s, candidate)
FROM unnest(%(candidates)s::text[]) AS candidate
"""


class StrengthCheck(Enum):
    MATCH = "MATCH"  # 약봉투 함량이 후보의 어느 필드와 같다
    MISMATCH = "MISMATCH"  # 비교할 수 있었지만 어느 필드와도 다르다
    UNKNOWN = "UNKNOWN"  # 후보 필드가 비었거나 단위를 알 수 없거나 환산할 수 없다
    NOT_WRITTEN = "NOT_WRITTEN"  # 약봉투에 함량이 없다


@dataclass(frozen=True)
class Candidate:
    item_seq: str
    item_name: str
    base: str
    name_similarity: float
    strength: StrengthCheck
    is_demoted: bool  # 허가가 끝났거나 수출용
    name_strengths: tuple[Strength, ...] = ()


@dataclass(frozen=True)
class DrugMatch:
    name_status: NameStatus
    item_seq: str | None = None
    item_name: str | None = None
    candidates: tuple[DrugCandidate, ...] = ()


NO_NAME = DrugMatch(NameStatus.NOT_FOUND)


def envelope_strengths(medication: ExtractedMedication) -> list[Strength] | None:
    """약봉투 함량. 따로 적힌 칸이 있으면 그것을, 없으면 이름에 붙은 함량을 쓴다.

    단위 없이 숫자만 적혀 있으면 None (단위 확인 불가). 이름 끝의 '부루펜정400'도 같다.
    괄호 안(성분 설명)은 품목명과 같이 보지 않는다.
    """
    if medication.strength:
        if has_number_without_unit(medication.strength):
            return None
        return read_strengths(medication.strength)
    name = strip_brackets(medication.recognized_name or "")
    if TRAILING_NUMBER.search(STRENGTH_PATTERN.sub("", name)):
        return None
    return read_strengths(name)


def _ingredients(
    material_name: str | None, amounts: Sequence[str | None], units: Sequence[str]
) -> list[IngredientAmounts]:
    """성분마다 함량 후보. 원본(material_name)의 성분 블록을 쓰고, 성분 수가 같으면 drug_ingredient.amount를 더한다."""
    blocks = read_material_blocks(material_name)
    table = [
        to_strength(amount, unit) if amount is not None else None
        for amount, unit in zip(amounts, units, strict=True)
    ]
    if not blocks:
        return [IngredientAmounts(frozenset({s})) for s in table if s is not None]
    if len(blocks) == len(table):
        return [
            IngredientAmounts(block.values | ({s} if s else set()))
            for block, s in zip(blocks, table, strict=True)
        ]
    return blocks


def check_strength(
    wanted: list[Strength] | None,
    in_name: list[Strength],
    ingredients: list[IngredientAmounts],
) -> StrengthCheck:
    """약봉투 함량이 후보와 맞는지 (yaml match.strength_sources, unit, multi_ingredient)."""
    if wanted is None:
        return StrengthCheck.UNKNOWN
    if not wanted:
        return StrengthCheck.NOT_WRITTEN
    if sorted(wanted, key=_order) == sorted(in_name, key=_order):
        return StrengthCheck.MATCH
    if len(wanted) == 1 and len(ingredients) <= 1:
        values = set(in_name) | (ingredients[0].values if ingredients else set())
        comparable = {value for value in values if value.unit == wanted[0].unit}
        if not comparable:
            return StrengthCheck.UNKNOWN
        return (
            StrengthCheck.MATCH if wanted[0] in comparable else StrengthCheck.MISMATCH
        )
    # 성분이 여럿: 적힌 함량마다 서로 다른 성분 하나와 맞아야 한다. 성분 수가 다르면 비교할 수 없다
    if len(wanted) != len(ingredients) or any(not i.values for i in ingredients):
        return StrengthCheck.UNKNOWN
    if any(
        not {v.unit for v in i.values} & {w.unit for w in wanted} for i in ingredients
    ):
        return StrengthCheck.UNKNOWN
    return (
        StrengthCheck.MATCH
        if _can_pair(wanted, ingredients)
        else StrengthCheck.MISMATCH
    )


def _order(strength: Strength) -> tuple[str, Decimal]:
    return strength.unit, strength.value


def _can_pair(wanted: list[Strength], ingredients: list[IngredientAmounts]) -> bool:
    """적힌 함량을 서로 다른 성분에 하나씩 짝지을 수 있는가 (성분은 많아야 몇 개라 모두 시도한다)."""
    if not wanted:
        return True
    first, rest = wanted[0], wanted[1:]
    return any(
        first in ingredient.values
        and _can_pair(rest, ingredients[:index] + ingredients[index + 1 :])
        for index, ingredient in enumerate(ingredients)
    )


def decide(envelope_base: str, candidates: list[Candidate]) -> DrugMatch:
    """후보를 보고 판정한다 (DB 없이 테스트할 수 있게 나눔). candidates는 이름 검색 순서 그대로."""
    near = [c for c in candidates if c.name_similarity >= MIN_CANDIDATE_SIMILARITY]
    if not near:
        return DrugMatch(NameStatus.NOT_FOUND)
    shown = tuple(
        DrugCandidate(
            item_seq=c.item_seq,
            item_name=c.item_name,
            similarity=round(c.name_similarity, 4),
        )
        for c in sorted(near, key=_display_order)[:CANDIDATE_LIMIT]
    )
    undecided = DrugMatch(NameStatus.NOT_FOUND, candidates=shown)

    # 국내에서 파는 정상 약이 있으면 허가가 끝난 약·수출용은 경쟁 후보로 보지 않는다 (같은 이름의 수출용이 흔하다)
    active = [c for c in near if not c.is_demoted] or near

    # 약봉투에 함량이 없는데 함량을 뗀 이름이 같고 품목명 함량이 다른 약이 있으면 정할 수 없다 (아피토정 10·20·40mg)
    if any(c.strength is StrengthCheck.NOT_WRITTEN for c in near):
        same_name = {c.name_strengths for c in active if c.base == envelope_base}
        if len(same_name) > 1:
            return undecided

    possible = [c for c in active if c.strength is not StrengthCheck.MISMATCH]
    if not possible:
        return undecided
    best = max(possible, key=lambda c: c.name_similarity)
    rivals = [
        c
        for c in possible
        if c is not best
        and c.name_similarity > best.name_similarity - AUTO_ACCEPT_MARGIN
    ]
    if rivals or best.name_similarity < AUTO_ACCEPT_SIMILARITY:
        return undecided

    confirmed = best.strength in (StrengthCheck.MATCH, StrengthCheck.NOT_WRITTEN)
    if confirmed and not best.is_demoted and best.base == envelope_base:
        status = NameStatus.MATCHED
    else:
        status = NameStatus.CORRECTED
    return DrugMatch(status, best.item_seq, best.item_name, shown)


def _display_order(candidate: Candidate) -> tuple[int, int, float]:
    strength_rank = {
        StrengthCheck.MATCH: 0,
        StrengthCheck.NOT_WRITTEN: 0,
        StrengthCheck.UNKNOWN: 1,
        StrengthCheck.MISMATCH: 2,
    }[candidate.strength]
    return strength_rank, candidate.is_demoted, -candidate.name_similarity


def _strength_of(
    wanted: list[Strength] | None,
    row: DrugRow,
    *,
    is_exact: bool,
    has_separate_strength: bool,
    name_number: Decimal | None,
    details: tuple[str | None, Sequence[str | None], Sequence[str]],
) -> StrengthCheck:
    checked = check_strength(
        wanted, name_strengths(row.item_name), _ingredients(*details)
    )
    # 함량이 이름과 따로 적혀 있으면 그 함량으로만 판단한다
    # ('리피토정10밀리그램' + 함량 칸 '20'을 이름만 보고 10mg으로 확정하면 안 된다)
    if checked is StrengthCheck.MISMATCH or has_separate_strength:
        return checked
    # 정규화 이름이 품목명과 완전히 같으면 이름에 붙은 함량도 품목명 그대로다 ('마도파확산정125')
    if is_exact:
        return StrengthCheck.MATCH
    # 품목명에 함량이 적힌 후보는 품목명 함량으로 가린다. 같은 이름에 함량만 다른 제품(크라몬정625 / 375밀리그램,
    # 위고비프리필드펜0.5 / 1.0)이 함께 후보에 오는데, 복합제는 성분별 비교가 '확인 불가'라 경쟁 후보로 남기 때문이다
    labeled = name_strengths(row.item_name)
    same_unit = bool(wanted and {w.unit for w in wanted} & {s.unit for s in labeled})
    if checked is StrengthCheck.UNKNOWN and same_unit:
        return StrengthCheck.MISMATCH  # 같다면 check_strength가 이미 MATCH로 봤다
    # 이름 끝에 단위 없이 붙은 숫자('부루펜정400')는 품목명 함량이나 품목명 끝 숫자와 비교한다
    if name_number is not None:
        numbers = {strength.value for strength in labeled}
        if (row_number := trailing_number(row.item_name)) is not None:
            numbers.add(row_number)
        if numbers:
            if name_number in numbers:
                return StrengthCheck.MATCH
            return StrengthCheck.MISMATCH
    return checked


def trailing_number(name: str | None) -> Decimal | None:
    """약봉투 이름 끝에 단위 없이 붙은 숫자 ('부루펜정400' → 400). 없으면 None."""
    found = TRAILING_NUMBER.search(STRENGTH_PATTERN.sub("", strip_brackets(name or "")))
    return Decimal(found.group().strip().replace(",", "")) if found else None


class DrugMatchingService:
    def __init__(self, pool: ConnectionPool) -> None:
        self._search = DrugSearchService(pool)
        self._pool = pool

    def match_all(self, medications: Sequence[ExtractedMedication]) -> list[DrugMatch]:
        """약마다 판정한다. DB 실패는 DependencyUnavailableError → 503 AI_UNAVAILABLE."""
        try:
            with self._pool.connection() as conn:
                matches = [self._match(conn, item) for item in medications]
        except psycopg.Error as exc:
            logger.warning("약봉투 매칭 실패: type=%s", type(exc).__name__)
            raise DependencyUnavailableError("database") from exc
        counts = {status: 0 for status in NameStatus}
        for match in matches:
            counts[match.name_status] += 1
        logger.info(
            "약봉투 매칭 완료: matched=%d, corrected=%d, notFound=%d",
            counts[NameStatus.MATCHED],
            counts[NameStatus.CORRECTED],
            counts[NameStatus.NOT_FOUND],
        )
        return matches

    def etc_otc_of(self, item_seq: str) -> Literal["OTC", "ETC"] | None:
        """대조한 약의 일반·전문 구분 (약 상자 인식 REG-08). 다른 값이면 None."""
        try:
            with self._pool.connection() as conn:
                row = conn.execute(ETC_OTC_SQL, {"item_seq": item_seq}).fetchone()
        except psycopg.Error as exc:
            logger.warning("의약품 구분 조회 실패: type=%s", type(exc).__name__)
            raise DependencyUnavailableError("database") from exc
        value = row[0] if row else None
        return value if value in ("OTC", "ETC") else None

    def _match(
        self, conn: psycopg.Connection, medication: ExtractedMedication
    ) -> DrugMatch:
        name = medication.recognized_name
        if not name:
            return NO_NAME
        rows, _corrected = self._search.find_rows(
            conn, name, DrugSearchType.ALL, SEARCH_LIMIT
        )
        envelope_base = base_name(name)
        if not rows or not envelope_base:
            return DrugMatch(NameStatus.NOT_FOUND)
        rows = rows + self._same_name_rows(conn, name, envelope_base, rows)
        return decide(
            envelope_base, self._candidates(conn, medication, envelope_base, rows)
        )

    @staticmethod
    def _same_name_rows(
        conn: psycopg.Connection, name: str, envelope_base: str, rows: list[DrugRow]
    ) -> list[DrugRow]:
        """함량을 뗀 이름이 약봉투와 같은데 아직 후보에 없는 약.

        이름 검색은 시작·포함 일치라 함량이 이름 중간에 있는 약을 놓친다. 그러면 약봉투에 함량이 없을 때
        같은 이름에 함량이 다른 약이 있는지 알 수 없어 한 제품으로 확정하게 된다 ('글루코파지엑스알서방정' →
        500mg만 보이고 1000mg은 안 보임). 끝의 제형을 뗀 이름으로 다시 찾아 함량을 뗀 이름이 같은 약만 더한다.
        """
        stem = DOSAGE_FORM_SUFFIX.sub("", envelope_base)
        if len(stem) < 2:
            stem = envelope_base
        seen = {row.item_seq for row in rows}
        return [
            row
            for row in DrugSearchService.select_rows(
                conn,
                stem,
                normalize_drug_name(name),
                DrugSearchType.ALL,
                SAME_NAME_SEARCH_LIMIT,
            )
            if row.item_seq not in seen and base_name(row.item_name) == envelope_base
        ]

    @staticmethod
    def _candidates(
        conn: psycopg.Connection,
        medication: ExtractedMedication,
        envelope_base: str,
        rows: list[DrugRow],
    ) -> list[Candidate]:
        details = {
            item_seq: (material_name, amounts, units)
            for item_seq, material_name, amounts, units in conn.execute(
                DETAIL_SQL, {"item_seqs": [row.item_seq for row in rows]}
            ).fetchall()
        }
        bases = [base_name(row.item_name) for row in rows]
        similarity = dict(
            conn.execute(
                NAME_SIMILARITY_SQL,
                {"name": envelope_base, "candidates": list(set(bases))},
            ).fetchall()
        )
        wanted = envelope_strengths(medication)
        exact_name = normalize_drug_name(medication.recognized_name or "")
        name_number = trailing_number(medication.recognized_name)
        return [
            Candidate(
                item_seq=row.item_seq,
                item_name=row.item_name,
                base=base,
                name_similarity=float(similarity.get(base, 0.0)),
                strength=_strength_of(
                    wanted,
                    row,
                    is_exact=bool(exact_name)
                    and normalize_drug_name(row.item_name) == exact_name,
                    has_separate_strength=bool(medication.strength),
                    name_number=name_number,
                    details=details.get(row.item_seq, (None, [], [])),
                ),
                is_demoted=row.demotion > 0,
                name_strengths=tuple(sorted(name_strengths(row.item_name), key=_order)),
            )
            for row, base in zip(rows, bases, strict=True)
        ]
