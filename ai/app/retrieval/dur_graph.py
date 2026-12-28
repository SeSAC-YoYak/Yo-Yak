"""DUR 병용금기·같은 성분 그래프 조회 (#50, #51, #102). SAF-01·SAF-02의 CONTRAINDICATION·DUPLICATE_INGREDIENT 판정 재료.

그래프는 data/load/load_graph.py가 PostgreSQL dur_rule에서 만든다 (data/README.md 'DUR 성분 그래프 적재').
    (:Ingredient {code})-[:CONTRAINDICATED {ruleId, selfMix, partnerMix, prohibitContent}]->(:Ingredient)
dur_rule 병용금기 한 행이 관계 하나이고, 방향은 원본(ingredient_code → partner_ingredient_code) 그대로다.

이 모듈은 성분 코드 목록 안에서 금기 규칙을 찾아 원본 그대로 돌려준다.
MIX 조건(selfMix·partnerMix: 그 성분이 이 성분들과 함께 든 복합제일 때만 금기)을
실제 약의 성분 구성과 맞춰 보는 판단은 부르는 쪽(확인 API)이 한다. 약 단위 성분 정보가 거기 있기 때문이다.

그래프에는 dur_ingredient의 성분이 모두 노드로 있다. 그래서 요청한 D코드가 그래프에 없으면 '금기 없음'이 아니라
적재가 빠졌거나 어긋난 것이다. 이런 코드는 missing_codes로 따로 돌려주고, 부르는 쪽은 그 성분이 든 약을
확인하지 못한 약(SAF-01 uncheckedItems)으로 다룬다. 빈 결과만으로는 '금기 없음'과 구분할 수 없기 때문이다.

약 단위 조회 (#51)
    (:Drug {itemSeq, itemName, permitStatus, mtralCodes})-[:CONTAINS {mtralCodes}]->(:Ingredient)
    Drug는 허가가 끝난 약(취하·유효기간만료 등)도 있다 (#102). 성분은 똑같이 확인하고 허가 상태는
    permit_statuses로 함께 돌려준다. 등록을 막을지는 부르는 쪽이 정한다 (#86).
    DB에 없는 약은 DRUG_NOT_FOUND, 성분 행이 없는 약은 NO_INGREDIENT_DATA로 돌려준다 (SAF-01 uncheckedItems.reason).
    같은 성분 중복은 D코드(염·표기 차이까지 묶음)와 D코드로 이어지지 않는 M코드를 둘 다 본다 (12/22 결정).
"""

import asyncio
import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations, product
from typing import Any, Literal

from neo4j import AsyncDriver, Query, Record, RoutingControl
from neo4j.exceptions import DriverError, Neo4jError

from app.core.exceptions import DependencyUnavailableError

logger = logging.getLogger(__name__)

# 조회 하나의 최대 실행 시간. 로컬 실측은 수십 ms. 상담 전체 제한(10초) 안에서 다른 확인 시간을 남긴다
QUERY_TIMEOUT_SECONDS = 3.0

# Neo4j를 켠 직후 첫 조회는 실행 계획을 만드느라 12초쯤 걸렸다 (12/28 로컬, 부하가 높을 때). 3초에 끊으면 계획이 남지 않아
# 다음 조회도 계속 실패한다. 서버 시작 때 뒤에서 길게 기다려 미리 만들어 둔다
WARM_UP_TIMEOUT_SECONDS = 60.0
WARM_UP_RETRY_SECONDS = 10.0
# 실행 계획은 목록 길이에 따라 따로 만들어진다. 약이 10개를 넘으면 새로 만들어 4~5초가 걸렸다 (12/28 측정)
WARM_UP_ITEM_COUNTS = (2, 40)

# 요청한 코드 중 그래프에 있는 것. 없는 코드는 확인하지 못한 성분이다
EXISTING_CODES_QUERY = """
MATCH (i:Ingredient)
WHERE i.code IN $codes
RETURN i.code AS code
"""

# 출발·도착 모두 목록 안에 있는 관계만 찾는다. 방향을 넣어 찾으므로 한 규칙이 한 번만 나오고 원본 방향이 유지된다
FIND_CONTRAINDICATIONS_QUERY = """
MATCH (a:Ingredient)-[r:CONTRAINDICATED]->(b:Ingredient)
WHERE a.code IN $codes AND b.code IN $codes
RETURN r.ruleId AS ruleId,
       a.code AS ingredientCode,
       a.nameKr AS ingredientName,
       b.code AS partnerCode,
       b.nameKr AS partnerName,
       r.selfMix AS selfMix,
       r.partnerMix AS partnerMix,
       r.prohibitContent AS prohibitContent
ORDER BY ingredientCode, partnerCode, ruleId
"""

# 약마다 이름·M코드와 이어진 DUR 성분을 한 행으로 읽는다. CONTAINS가 없는 약도 행이 나오도록 OPTIONAL MATCH
ITEM_INGREDIENTS_QUERY = """
MATCH (d:Drug)
WHERE d.itemSeq IN $itemSeqs
OPTIONAL MATCH (d)-[c:CONTAINS]->(i:Ingredient)
WITH d, c, i
ORDER BY i.code
RETURN d.itemSeq AS itemSeq,
       d.itemName AS itemName,
       d.permitStatus AS permitStatus,
       d.mtralCodes AS mtralCodes,
       [x IN collect({code: i.code, name: i.nameKr, mtralCodes: c.mtralCodes}) WHERE x.code IS NOT NULL]
           AS ingredients
"""

# 서로 다른 두 약 사이의 금기만 찾는다. 같은 약 안의 성분끼리는 허가받은 한 제품이라 경고하지 않는다 (12/22).
# 방향을 넣어 찾으므로 (약 A, 약 B, 규칙) 하나가 한 번만 나온다
FIND_ITEM_CONTRAINDICATIONS_QUERY = """
MATCH (da:Drug)-[:CONTAINS]->(a:Ingredient)-[r:CONTRAINDICATED]->(b:Ingredient)<-[:CONTAINS]-(db:Drug)
WHERE da.itemSeq IN $itemSeqs AND db.itemSeq IN $itemSeqs AND da <> db
RETURN da.itemSeq AS itemSeq,
       da.itemName AS itemName,
       db.itemSeq AS relatedItemSeq,
       db.itemName AS relatedItemName,
       r.ruleId AS ruleId,
       a.code AS ingredientCode,
       a.nameKr AS ingredientName,
       b.code AS partnerCode,
       b.nameKr AS partnerName,
       r.selfMix AS selfMix,
       r.partnerMix AS partnerMix,
       r.prohibitContent AS prohibitContent
ORDER BY itemSeq, relatedItemSeq, ingredientCode, partnerCode, ruleId
"""

UncheckedReason = Literal["DRUG_NOT_FOUND", "NO_INGREDIENT_DATA"]


@dataclass(frozen=True)
class Contraindication:
    """병용금기 규칙 하나 (dur_rule 병용금기 한 행).

    self_mix가 있으면 ingredient가, partner_mix가 있으면 partner가 그 성분들과 함께 든 복합제일 때만 금기다.
    같은 두 성분 사이에 규칙이 여러 개일 수 있다 (사유나 MIX 조건이 다른 별개 규칙).
    """

    rule_id: int
    ingredient_code: str
    ingredient_name: str | None
    partner_code: str
    partner_name: str | None
    self_mix: tuple[str, ...]
    partner_mix: tuple[str, ...]
    prohibit_content: str | None  # 원본에 사유가 없는 규칙이 있다 (33행)

    @property
    def is_conditional(self) -> bool:
        """복합제 조건이 붙은 규칙인지."""
        return bool(self.self_mix or self.partner_mix)


@dataclass(frozen=True)
class ContraindicationResult:
    """병용금기 조회 결과.

    missing_codes가 있으면 그 성분은 확인하지 못한 것이다. contraindications가 비어 있어도
    '금기 없음'으로 보면 안 된다 (그래프가 비었거나 적재가 빠짐).
    """

    contraindications: tuple[Contraindication, ...] = ()
    missing_codes: tuple[str, ...] = ()

    @property
    def is_fully_checked(self) -> bool:
        """요청한 성분을 모두 그래프에서 확인했는지."""
        return not self.missing_codes


async def find_contraindications(
    driver: AsyncDriver, ingredient_codes: Sequence[str]
) -> ContraindicationResult:
    """성분 코드(D코드) 목록 안에서 서로 병용금기인 규칙을 모두 찾는다.

    그래프에 없는 코드는 missing_codes로 돌려준다. 성분이 2개 미만이면 쌍이 없으므로 조회하지 않는다.
    Neo4j 연결·조회 실패는 DependencyUnavailableError("neo4j") → 503 AI_UNAVAILABLE (SAF-01 오류 표).
    """
    codes = sorted(set(ingredient_codes))
    if len(codes) < 2:
        return ContraindicationResult()
    existing = {
        record["code"]
        for record in await _read(driver, EXISTING_CODES_QUERY, {"codes": codes})
    }
    missing = tuple(code for code in codes if code not in existing)
    if missing:
        # 코드 값은 남기지 않고 개수만 남긴다. 적재 누락을 운영에서 알아차리기 위한 로그
        logger.warning(
            "병용금기 그래프에 없는 성분: missingCount=%d, codeCount=%d",
            len(missing),
            len(codes),
        )
    found = sorted(existing)
    if len(found) < 2:
        return ContraindicationResult(missing_codes=missing)
    records = await _read(driver, FIND_CONTRAINDICATIONS_QUERY, {"codes": found})
    return ContraindicationResult(
        contraindications=tuple(_to_contraindication(record) for record in records),
        missing_codes=missing,
    )


async def warm_up_graph(
    driver: AsyncDriver, retry_seconds: float = WARM_UP_RETRY_SECONDS
) -> None:
    """확인 API가 쓰는 조회를 한 번씩 실행해 둔다. Neo4j가 늦게 떠도 될 때까지 다시 시도한다."""
    while True:
        try:
            for query, count in product(
                (ITEM_INGREDIENTS_QUERY, FIND_ITEM_CONTRAINDICATIONS_QUERY),
                WARM_UP_ITEM_COUNTS,
            ):
                await driver.execute_query(
                    Query(query, timeout=WARM_UP_TIMEOUT_SECONDS),
                    # 없는 코드라 결과는 비지만 실행 계획은 똑같이 만들어진다
                    {"itemSeqs": [f"-{n}" for n in range(count)]},
                    routing_=RoutingControl.READ,
                )
        except (Neo4jError, DriverError, OSError) as exc:
            logger.warning(
                "그래프 준비 실패, %.0f초 뒤 다시 시도: type=%s",
                retry_seconds,
                type(exc).__name__,
            )
            await asyncio.sleep(retry_seconds)
            continue
        logger.info("그래프 준비 완료")
        return


async def _read(
    driver: AsyncDriver, query: str, parameters: Mapping[str, list[str]]
) -> list[Record]:
    try:
        records, _summary, _keys = await driver.execute_query(
            Query(query, timeout=QUERY_TIMEOUT_SECONDS),
            dict(parameters),
            routing_=RoutingControl.READ,
        )
    except (Neo4jError, DriverError, OSError) as exc:
        # 성분 코드·품목기준코드도 건강 정보와 이어질 수 있어 로그에 남기지 않는다 (코드 컨벤션 8번)
        count = sum(len(values) for values in parameters.values())
        logger.warning(
            "그래프 조회 실패: codeCount=%d, type=%s", count, type(exc).__name__
        )
        raise DependencyUnavailableError("neo4j") from exc
    return records


# ---------------------------------------------------------------------------
# 약 단위 조회 (#51)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class IngredientLink:
    """약 하나가 가진 DUR 성분 하나. mtral_codes는 이 D코드로 이어진 그 약의 M코드들."""

    code: str
    name: str | None
    mtral_codes: tuple[str, ...]


@dataclass(frozen=True)
class ItemIngredients:
    """그래프에 있는 약 하나의 성분 구성."""

    item_seq: str
    item_name: str | None
    mtral_codes: tuple[str, ...]
    ingredients: tuple[IngredientLink, ...]

    @property
    def ingredient_codes(self) -> frozenset[str]:
        """이 약의 D코드."""
        return frozenset(link.code for link in self.ingredients)

    @property
    def unlinked_mtral_codes(self) -> frozenset[str]:
        """D코드로 이어지지 않은 M코드. 같은 성분 중복에서 M코드로 비교하는 몫이다."""
        linked = {code for link in self.ingredients for code in link.mtral_codes}
        return frozenset(self.mtral_codes) - linked


@dataclass(frozen=True)
class UncheckedItem:
    """확인하지 못한 약 (SAF-01 uncheckedItems)."""

    item_seq: str
    reason: UncheckedReason


@dataclass(frozen=True)
class ItemPermitStatus:
    """약 하나의 허가 상태 (drug.permit_status: 정상 / 유효기간만료 / 취하 등). 원본에 값이 없으면 None."""

    item_seq: str
    permit_status: str | None


@dataclass(frozen=True)
class ItemContraindication:
    """서로 다른 두 약 사이의 병용금기 규칙 하나.

    rule의 방향은 원본 그대로다: rule.ingredient_code는 item_seq 약에, rule.partner_code는 related_item_seq 약에 있다.
    MIX 조건(rule.self_mix·partner_mix)을 약의 성분 구성과 맞춰 보는 판단은 부르는 쪽이 한다.
    """

    item_seq: str
    item_name: str | None
    related_item_seq: str
    related_item_name: str | None
    rule: Contraindication


@dataclass(frozen=True)
class DuplicateIngredient:
    """같은 성분이 든 두 약 (item_seq < related_item_seq).

    ingredient_codes는 겹치는 D코드, mtral_codes는 D코드로 이어지지 않으면서 겹치는 M코드다.
    M코드 성분명은 그래프에 없으니 화면 문구는 drug_ingredient에서 이름을 찾아 쓴다.
    """

    item_seq: str
    item_name: str | None
    related_item_seq: str
    related_item_name: str | None
    ingredient_codes: tuple[str, ...]
    ingredient_names: tuple[str, ...]
    mtral_codes: tuple[str, ...]


@dataclass(frozen=True)
class ItemContraindicationResult:
    """약 목록의 병용금기 조회 결과. unchecked가 있으면 그 약은 확인하지 못한 것이다.

    permit_statuses에는 그래프에 있는 약이 모두 들어간다 (성분 행이 없어 unchecked인 약 포함).
    """

    contraindications: tuple[ItemContraindication, ...] = ()
    unchecked: tuple[UncheckedItem, ...] = ()
    permit_statuses: tuple[ItemPermitStatus, ...] = ()


@dataclass(frozen=True)
class DuplicateIngredientResult:
    """약 목록의 같은 성분 중복 조회 결과. unchecked가 있으면 그 약은 확인하지 못한 것이다.

    permit_statuses에는 그래프에 있는 약이 모두 들어간다 (성분 행이 없어 unchecked인 약 포함).
    """

    duplicates: tuple[DuplicateIngredient, ...] = ()
    unchecked: tuple[UncheckedItem, ...] = ()
    permit_statuses: tuple[ItemPermitStatus, ...] = ()


async def find_contraindications_by_items(
    driver: AsyncDriver, item_seqs: Sequence[str]
) -> ItemContraindicationResult:
    """약 목록(품목기준코드) 안에서 서로 다른 두 약 사이의 병용금기 규칙을 모두 찾는다.

    같은 품목기준코드가 여러 번 오면 하나로 본다. 약이 2개 미만이면 조회하지 않는다.
    Neo4j 연결·조회 실패는 DependencyUnavailableError("neo4j") → 503 AI_UNAVAILABLE.
    """
    seqs = sorted(set(item_seqs))
    if len(seqs) < 2:
        return ItemContraindicationResult()
    items, unchecked, permit_statuses = await _load_items(driver, seqs)
    checked = sorted(items)
    if len(checked) < 2:
        return ItemContraindicationResult(
            unchecked=unchecked, permit_statuses=permit_statuses
        )
    records = await _read(
        driver, FIND_ITEM_CONTRAINDICATIONS_QUERY, {"itemSeqs": checked}
    )
    return ItemContraindicationResult(
        contraindications=tuple(
            _to_item_contraindication(record) for record in records
        ),
        unchecked=unchecked,
        permit_statuses=permit_statuses,
    )


async def find_duplicate_ingredients(
    driver: AsyncDriver, item_seqs: Sequence[str]
) -> DuplicateIngredientResult:
    """약 목록 안에서 같은 성분이 든 약 쌍을 모두 찾는다 (SAF-01 DUPLICATE_INGREDIENT).

    같은 품목기준코드가 여러 번 오면 하나로 본다 (같은 약을 두 번 등록하는지는 부르는 쪽이 본다).
    """
    seqs = sorted(set(item_seqs))
    if len(seqs) < 2:
        return DuplicateIngredientResult()
    items, unchecked, permit_statuses = await _load_items(driver, seqs)
    return DuplicateIngredientResult(
        duplicates=find_duplicates(items.values()),
        unchecked=unchecked,
        permit_statuses=permit_statuses,
    )


def find_duplicates(
    items: Iterable[ItemIngredients],
) -> tuple[DuplicateIngredient, ...]:
    """약 쌍마다 겹치는 D코드와, D코드로 이어지지 않으면서 겹치는 M코드를 찾는다.

    D코드로 이어진 M코드는 M코드 쪽에서 다시 비교하지 않는다. 같은 M코드는 같은 D코드로 이어지므로
    D코드 비교에서 이미 잡힌다.
    """
    duplicates = []
    for a, b in combinations(sorted(items, key=lambda item: item.item_seq), 2):
        shared_codes = sorted(a.ingredient_codes & b.ingredient_codes)
        shared_mtral = sorted(a.unlinked_mtral_codes & b.unlinked_mtral_codes)
        if not shared_codes and not shared_mtral:
            continue
        names = {link.code: link.name for link in a.ingredients}
        duplicates.append(
            DuplicateIngredient(
                item_seq=a.item_seq,
                item_name=a.item_name,
                related_item_seq=b.item_seq,
                related_item_name=b.item_name,
                ingredient_codes=tuple(shared_codes),
                ingredient_names=tuple(names[code] or code for code in shared_codes),
                mtral_codes=tuple(shared_mtral),
            )
        )
    return tuple(duplicates)


async def _load_items(
    driver: AsyncDriver, item_seqs: list[str]
) -> tuple[
    dict[str, ItemIngredients],
    tuple[UncheckedItem, ...],
    tuple[ItemPermitStatus, ...],
]:
    """그래프에서 약의 성분 구성과 허가 상태를 읽는다.

    성분 행이 없는 약은 확인할 수 없어 items에서 빼지만, 허가 상태는 알 수 있어 함께 돌려준다.
    """
    records = await _read(driver, ITEM_INGREDIENTS_QUERY, {"itemSeqs": item_seqs})
    found = {record["itemSeq"]: _to_item_ingredients(record) for record in records}
    permit_statuses = tuple(
        ItemPermitStatus(record["itemSeq"], record["permitStatus"])
        for record in sorted(records, key=lambda record: record["itemSeq"])
    )
    unchecked = []
    for seq in item_seqs:
        item = found.get(seq)
        if item is None:
            unchecked.append(UncheckedItem(seq, "DRUG_NOT_FOUND"))
        elif not item.mtral_codes:
            unchecked.append(UncheckedItem(seq, "NO_INGREDIENT_DATA"))
            del found[seq]
    if unchecked:
        # 품목기준코드는 남기지 않고 개수만 남긴다
        logger.info(
            "그래프에서 확인하지 못한 약: uncheckedCount=%d, itemCount=%d",
            len(unchecked),
            len(item_seqs),
        )
    return found, tuple(unchecked), permit_statuses


def _to_item_ingredients(record: Record) -> ItemIngredients:
    links: list[dict[str, Any]] = record["ingredients"] or []
    return ItemIngredients(
        item_seq=record["itemSeq"],
        item_name=record["itemName"],
        mtral_codes=tuple(record["mtralCodes"] or ()),
        ingredients=tuple(
            IngredientLink(
                code=link["code"],
                name=link["name"],
                mtral_codes=tuple(link["mtralCodes"] or ()),
            )
            for link in links
        ),
    )


def _to_item_contraindication(record: Record) -> ItemContraindication:
    return ItemContraindication(
        item_seq=record["itemSeq"],
        item_name=record["itemName"],
        related_item_seq=record["relatedItemSeq"],
        related_item_name=record["relatedItemName"],
        rule=_to_contraindication(record),
    )


def _to_contraindication(record: Record) -> Contraindication:
    return Contraindication(
        rule_id=record["ruleId"],
        ingredient_code=record["ingredientCode"],
        ingredient_name=record["ingredientName"],
        partner_code=record["partnerCode"],
        partner_name=record["partnerName"],
        # 적재 때 조건이 없으면 []로 넣지만, 속성이 빠진 관계가 있어도 조건 없음으로 본다
        self_mix=tuple(record["selfMix"] or ()),
        partner_mix=tuple(record["partnerMix"] or ()),
        prohibit_content=record["prohibitContent"],
    )
