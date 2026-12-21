"""DUR 병용금기 그래프 조회 (#50). SAF-01·SAF-02의 병용금기(CONTRAINDICATION) 판정 재료.

그래프는 data/load/load_graph.py가 PostgreSQL dur_rule에서 만든다 (data/README.md 'DUR 성분 그래프 적재').
    (:Ingredient {code})-[:CONTRAINDICATED {ruleId, selfMix, partnerMix, prohibitContent}]->(:Ingredient)
dur_rule 병용금기 한 행이 관계 하나이고, 방향은 원본(ingredient_code → partner_ingredient_code) 그대로다.

이 모듈은 성분 코드 목록 안에서 금기 규칙을 찾아 원본 그대로 돌려준다.
MIX 조건(selfMix·partnerMix: 그 성분이 이 성분들과 함께 든 복합제일 때만 금기)을
실제 약의 성분 구성과 맞춰 보는 판단은 부르는 쪽(확인 API)이 한다. 약 단위 성분 정보가 거기 있기 때문이다.

그래프에는 dur_ingredient의 성분이 모두 노드로 있다. 그래서 요청한 D코드가 그래프에 없으면 '금기 없음'이 아니라
적재가 빠졌거나 어긋난 것이다. 이런 코드는 missing_codes로 따로 돌려주고, 부르는 쪽은 그 성분이 든 약을
확인하지 못한 약(SAF-01 uncheckedItems)으로 다룬다. 빈 결과만으로는 '금기 없음'과 구분할 수 없기 때문이다.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from neo4j import AsyncDriver, Query, Record, RoutingControl
from neo4j.exceptions import DriverError, Neo4jError

from app.core.exceptions import DependencyUnavailableError

logger = logging.getLogger(__name__)

# 조회 하나의 최대 실행 시간. 로컬 실측은 수십 ms. 상담 전체 제한(10초) 안에서 다른 확인 시간을 남긴다
QUERY_TIMEOUT_SECONDS = 3.0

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
        record["code"] for record in await _read(driver, EXISTING_CODES_QUERY, codes)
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
    records = await _read(driver, FIND_CONTRAINDICATIONS_QUERY, found)
    return ContraindicationResult(
        contraindications=tuple(_to_contraindication(record) for record in records),
        missing_codes=missing,
    )


async def _read(driver: AsyncDriver, query: str, codes: list[str]) -> list[Record]:
    try:
        records, _summary, _keys = await driver.execute_query(
            Query(query, timeout=QUERY_TIMEOUT_SECONDS),
            {"codes": codes},
            routing_=RoutingControl.READ,
        )
    except (Neo4jError, DriverError, OSError) as exc:
        # 성분 코드도 건강 정보와 이어질 수 있어 로그에 남기지 않는다 (코드 컨벤션 8번)
        logger.warning(
            "병용금기 조회 실패: codeCount=%d, type=%s", len(codes), type(exc).__name__
        )
        raise DependencyUnavailableError("neo4j") from exc
    return records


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
