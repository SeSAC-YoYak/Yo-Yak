"""REG-10 의약품 이름 검색. 약봉투 이름 대조(REG-09)도 이 검색을 함께 쓴다.

순서 (앞 단계에서 찾으면 거기서 끝낸다)
1. 정규화한 검색어가 품목명과 같거나, 품목명이 검색어로 시작하거나, 검색어를 포함
2. 검색어 끝의 함량을 떼고 다시 1번 ('코자정50mg' → '코자정'). 이름은 그대로라 보정으로 치지 않는다
   (isCorrected=false, correctedQuery=null). 화면이 isCorrected를 보고 '비슷한 이름으로 찾았어요'라고 안내한다
3. 오타 보정: pg_trgm으로 비슷한 품목을 뽑고 브랜드 이름끼리 비교. 둘 다 자모 단위.
   일반 낱말이나 증상 표현('두통')이면 보정하지 않는다. 일반의약품만 찾을 때 전문의약품에 그 이름이
   있으면('무코스타정') 오타가 아니므로 보정하지 않는다 (#63). 1·2에서 먼저 찾으므로 '안정'처럼
   일반 낱말과 같은 실제 약은 그대로 나온다. 비슷한 브랜드가 여럿이면 모두 보여 주고, correctedQuery에는
   목록 맨 앞에 나오는 약의 브랜드를 넣는다 ('타이래놀' → '타이레놀')

허가가 끝난 약과 수출용은 빼지 않고 뒤로 미룬다 (#37, 수출용은 잠정). 1·2에서는 같은 순위 안에서,
3에서는 비슷한 브랜드를 모두 합친 목록 전체에서 미룬다.
어느 약인지 정하는 일(MATCHED 등)은 하지 않는다. 후보만 돌려주고 사용자가 고른다.
"""

import asyncio
import logging
import re
import unicodedata
from itertools import chain, zip_longest
from typing import NamedTuple

import psycopg
from psycopg_pool import ConnectionPool

from app.core.exceptions import DependencyUnavailableError
from app.retrieval.query_expansion import extract_brand
from app.schemas.drug_search import DrugSearchData, DrugSearchItem, DrugSearchType
from app.services.common_words import is_common_word
from app.services.drug_name_normalizer import normalize_drug_name

logger = logging.getLogger(__name__)

TRAILING_STRENGTH = re.compile(r"\d+(\.\d+)?(mg|mcg|g|ml|%)?$")
MIN_NAME_LENGTH = 2  # 함량을 떼고 남은 이름이 이보다 짧으면 쓰지 않는다

# 오타 보정. 글자 그대로 비교하면 '타이래놀'과 '타이레놀'의 pg_trgm 유사도가 0.25뿐이라,
# 자모로 풀어(NFD) 가까운 순으로 뽑는다 (0.54). 모음 하나를 틀린 이름 150개 중 맞는 약이 후보 100개에
# 든 수: 글자 그대로 약 130개, 자모 150개 (12/21 전체 DB 실측, 0.1초). 판단은 브랜드 이름끼리 다시 비교한다.
TYPO_CANDIDATE_LIMIT = 100
# 잠정값 (팀 협의 전). 검색 결과를 사용자가 고르는 REG-10 기준이며, 약봉투 자동 판정 기준으로 쓰지 않는다.
# 12/21 전체 DB 실측 (오타 570개): 0.8로 올리면 찾는 비율이 95.8% → 90.9%로 준다.
# 약 이름이 아닌 말의 오보정은 기준을 올리는 대신 is_common_word로 막는다 (14.3% → 0%)
# 응답의 similarity와 다르다. 이 값은 브랜드 이름끼리의 자모 편집 거리, similarity는 품목명 전체의 pg_trgm 유사도다
MIN_BRAND_SIMILARITY = 0.7
# 점수가 거의 같은 약은 하나로 정하지 않고 함께 보여 준다 ('알파쿠' → 알파카·알파키·알파코). 임시값
BRAND_TIE_MARGIN = 0.1
MAX_SIMILAR_BRANDS = 5
# 제품군 이름이 붙은 약('콜대원콜드시럽', '사리돈에이정')은 브랜드의 앞부분하고도 비교한다 ('콜대웜' → '콜대원').
# 앞부분만 보면 우연히 비슷하기 쉬워 기준을 더 높게 잡는다 (세 글자에서 자모 하나 차이까지).
# 12/21 전체 DB 실측: 제품군 오타 149개 중 찾은 수 32 → 146. 두 글자까지 넓히면 일반 낱말 오타의 오보정이 크게 는다
MIN_PREFIX_SIMILARITY = 0.8
MIN_PREFIX_LENGTH = 3

# 수출용 품목. '수출명'만 함께 적힌 약은 국내에서 파는 약이라 넣지 않는다. 낱말 사이에 줄바꿈이 낀 품목명이 있다
EXPORT_ONLY_PATTERN = r"수\s*출\s*용"

_TYPE_FILTER = "(%(type)s = 'ALL' OR d.etc_otc = 'OTC')"

SEARCH_SQL = f"""
SELECT d.item_seq, d.item_name, d.entp_name, d.etc_otc,
       similarity(d.item_name_norm, %(original)s) AS sim,
       ARRAY(SELECT i.ingredient_name FROM drug_ingredient i
             WHERE i.item_seq = d.item_seq ORDER BY i.id) AS ingredient_names,
       -- 뒤로 미룰 정도: 0 국내 정상, 1 수출용, 2 허가 끝남, 3 둘 다. 비어 있으면 시드 행이라 정상으로 본다
       (COALESCE(d.permit_status, '정상') <> '정상')::int * 2
         + (d.item_name ~ '{EXPORT_ONLY_PATTERN}')::int AS demotion
FROM drug d
WHERE d.item_name_norm LIKE %(pattern)s AND {_TYPE_FILTER}
ORDER BY CASE WHEN d.item_name_norm = %(name)s THEN 0
              WHEN starts_with(d.item_name_norm, %(name)s) THEN 1
              ELSE 2 END,
         demotion,
         -- 보정해서 찾은 약도 처음 검색어와 가까운 순으로 놓이게 자모로 비교한다 ('진쿠엑스' → 진코엑스)
         similarity(normalize(d.item_name_norm, NFD), normalize(%(original)s, NFD)) DESC,
         d.item_seq
LIMIT %(limit)s
"""

# 안쪽은 거리(<->)로만 정렬한다. 그래야 ix_drug_name_nfd_trgm(schema.sql)을 쓴다. 보조 정렬까지 안쪽에 두면
# PostgreSQL 16은 인덱스를 쓰지 않는다 (12/21 실측). 인덱스가 없는 DB에서는 전체 행을 읽어 느리다
TYPO_SQL = f"""
SELECT nearest.item_name
FROM (
    SELECT d.item_name, d.item_seq,
           normalize(d.item_name_norm, NFD) <-> normalize(%(original)s, NFD) AS distance
    FROM drug d
    WHERE {_TYPE_FILTER}
    ORDER BY distance
    LIMIT %(limit)s
) nearest
ORDER BY nearest.distance, nearest.item_seq
"""


# 이 이름(또는 이 이름으로 시작하는 이름)의 전문의약품이 있는가. 일반의약품 검색에서 보정 여부를 정할 때 쓴다 (#63).
# '포함'까지 넓히면 실제 오타도 막혀서(12/22 실측: 오타 801개 중 5개 → 11개) 시작 일치까지만 본다
PRESCRIPTION_NAME_SQL = """
SELECT 1
FROM drug d
WHERE d.etc_otc = 'ETC'
  AND (d.item_name_norm LIKE %(name_prefix)s OR d.item_name_norm LIKE %(stripped_prefix)s)
LIMIT 1
"""


def _escape_like(name: str) -> str:
    return re.sub(r"([\\%_])", r"\\\1", name)


def _like_pattern(name: str) -> str:
    """검색어의 %, _ 를 글자 그대로 찾게 한다 ('5%포도당')."""
    return "%" + _escape_like(name) + "%"


def strip_strength(name: str) -> str | None:
    """정규화한 이름 끝의 함량을 뗀다. 함량이 없거나 이름이 거의 남지 않으면 None."""
    stripped = TRAILING_STRENGTH.sub("", name)
    return stripped if stripped != name and len(stripped) >= MIN_NAME_LENGTH else None


def jamo_similarity(left: str, right: str) -> float:
    """한글을 자모로 풀어 비교한 유사도 (1 - 편집 거리 / 긴 쪽 길이). 같으면 1.0."""
    a = unicodedata.normalize("NFD", left)
    b = unicodedata.normalize("NFD", right)
    if not a or not b:
        return 0.0
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[-1] + 1,
                    previous[j - 1] + (char_a != char_b),
                )
            )
        previous = current
    return 1 - previous[-1] / max(len(a), len(b))


def _brand_of(item_name: str) -> str | None:
    """브랜드 이름. 하이픈·겹친 괄호가 있으면 원래 이름에서 못 뽑아 정규화한 이름에서 뽑는다."""
    return extract_brand(item_name) or extract_brand(normalize_drug_name(item_name))


def pick_similar_brands(query: str, item_names: list[str]) -> list[str]:
    """후보 품목명 중 검색어와 비슷한 브랜드 이름을 가까운 순으로. 기준에 못 미치면 빈 목록.

    1위와 점수가 거의 같은 브랜드도 함께 돌려준다. 어느 약인지는 사용자가 고른다 (REG-10).

    브랜드끼리 비교한다. 품목명 전체끼리 비교하면 '현탁액' 같은 제형만 같아도 비슷하게 나온다.
    검색어에서 제형을 떼지 못했으면 제형에 오타가 있을 수 있어('조인업찹부제') 품목명 전체와도 비교한다.
    """
    name = normalize_drug_name(query)
    query_brand = normalize_drug_name(_brand_of(query) or query)
    may_have_typo_in_form = query_brand == name
    scores: dict[str, float] = {}
    prefix_scores: dict[str, float] = {}
    for item_name in item_names:
        brand = _brand_of(item_name)
        if brand is None:
            continue
        brand_name = normalize_drug_name(brand)
        score = jamo_similarity(query_brand, brand_name)
        if may_have_typo_in_form:
            score = max(score, jamo_similarity(name, normalize_drug_name(item_name)))
        scores[brand] = max(score, scores.get(brand, 0.0))

        prefix = brand_name[: len(query_brand)]
        if len(query_brand) >= MIN_PREFIX_LENGTH and prefix != brand_name:
            prefix_score = jamo_similarity(query_brand, prefix)
            if prefix_score >= MIN_PREFIX_SIMILARITY:
                prefix_scores[prefix] = prefix_score
    # 점수가 같으면 브랜드 전체가 비슷한 쪽, 그다음 먼저 온 후보(품목명 전체가 더 비슷한 쪽)가 앞이다
    scores |= {p: score for p, score in prefix_scores.items() if p not in scores}
    ranked = sorted(scores, key=lambda brand: -scores[brand])
    if not ranked:
        return []
    threshold = max(MIN_BRAND_SIMILARITY, scores[ranked[0]] - BRAND_TIE_MARGIN)
    return [b for b in ranked if scores[b] >= threshold][:MAX_SIMILAR_BRANDS]


class DrugRow(NamedTuple):
    """SEARCH_SQL 한 행. 칸 순서가 SELECT와 같다."""

    item_seq: str
    item_name: str
    entp_name: str | None
    etc_otc: str
    similarity: float
    ingredient_names: list[str]
    demotion: int


class DrugSearchService:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    async def search(
        self, query: str, search_type: DrugSearchType, limit: int
    ) -> DrugSearchData:
        data = await asyncio.to_thread(self.search_sync, query, search_type, limit)
        # 검색어·약 이름은 남기지 않는다 (코드 컨벤션 8번)
        logger.info(
            "의약품 이름 검색 완료: type=%s, isCorrected=%s, results=%d",
            search_type.value,
            data.is_corrected,
            len(data.results),
        )
        return data

    def search_sync(
        self, query: str, search_type: DrugSearchType, limit: int
    ) -> DrugSearchData:
        try:
            with self._pool.connection() as conn:
                results, corrected = self.find_rows(conn, query, search_type, limit)
        except psycopg.Error as exc:
            # 검색어·접속 문자열은 남기지 않는다 (코드 컨벤션 8번)
            logger.warning("의약품 이름 검색 실패: type=%s", type(exc).__name__)
            raise DependencyUnavailableError("database") from exc
        return DrugSearchData(
            query=query,
            is_corrected=corrected is not None,
            corrected_query=corrected,
            results=[
                DrugSearchItem(
                    item_seq=row.item_seq,
                    item_name=row.item_name,
                    entp_name=row.entp_name,
                    etc_otc=row.etc_otc,
                    similarity=round(float(row.similarity), 4),
                    ingredient_names=list(dict.fromkeys(row.ingredient_names)),
                )
                for row in results
            ],
        )

    def find_rows(
        self,
        conn: psycopg.Connection,
        query: str,
        search_type: DrugSearchType,
        limit: int,
    ) -> tuple[list[DrugRow], str | None]:
        """(검색 결과 행, 오타를 보정한 이름). 약봉투 매칭이 같은 연결로 이어서 조회할 때도 쓴다.

        DB 오류(psycopg.Error)는 그대로 올린다.
        """
        # PostgreSQL 글자 칸은 NUL을 받지 않는다. API는 400으로 막지만 상담·약봉투 인식은 이 함수를 바로 부른다
        query = query.replace("\0", "")
        name = normalize_drug_name(query)
        # 괄호 안 글자나 기호뿐인 검색어는 정규화하면 빈다. 그대로 찾으면 모든 약이 걸린다
        if not name:
            return [], None
        return self._find(conn, query, name, search_type, limit)

    def _find(
        self,
        conn: psycopg.Connection,
        query: str,
        name: str,
        search_type: DrugSearchType,
        limit: int,
    ) -> tuple[list[DrugRow], str | None]:
        """(검색 결과, 오타를 보정한 이름). 함량만 뗐거나 결과가 없으면 보정한 이름은 None."""
        results = self._select(conn, name, name, search_type, limit)
        if results:
            return results, None

        without_strength = strip_strength(name)
        if without_strength:
            results = self._select(conn, without_strength, name, search_type, limit)
            if results:
                return results, None

        if is_common_word(query):
            return [], None
        if search_type is DrugSearchType.OTC and self._is_prescription_name(
            conn, name, without_strength
        ):
            # 맞게 쓴 전문의약품 이름이다. 비슷한 일반의약품으로 바꾸면 다른 약을 안내하게 된다
            return [], None

        rows = conn.execute(
            TYPO_SQL,
            {
                "original": name,
                "type": search_type.value,
                "limit": TYPO_CANDIDATE_LIMIT,
            },
        ).fetchall()
        brands = pick_similar_brands(query, [item_name for (item_name,) in rows])
        found = [
            [
                (brand, row)
                for row in self._select(
                    conn, normalize_drug_name(brand), name, search_type, limit
                )
            ]
            for brand in brands
        ]
        # 한 브랜드가 목록을 다 채우지 않게 브랜드마다 하나씩 번갈아 담는다
        by_seq: dict[str, tuple[str, DrugRow]] = {}
        for brand, row in filter(None, chain.from_iterable(zip_longest(*found))):
            by_seq.setdefault(row.item_seq, (brand, row))
        # 번갈아 담으면 허가가 끝난 약·수출용이 앞에 올 수 있어, 합친 목록에서 다시 뒤로 미룬다
        merged = sorted(by_seq.values(), key=lambda pair: pair[1].demotion)[:limit]
        return [row for _, row in merged], merged[0][0] if merged else None

    @staticmethod
    def select_rows(
        conn: psycopg.Connection,
        name: str,
        original: str,
        search_type: DrugSearchType,
        limit: int,
    ) -> list[DrugRow]:
        """정규화한 이름을 포함하는 약을 이름 검색과 같은 순서로. 약봉투 매칭이 같은 연결로 쓴다."""
        return DrugSearchService._select(conn, name, original, search_type, limit)

    @staticmethod
    def _is_prescription_name(
        conn: psycopg.Connection, name: str, without_strength: str | None
    ) -> bool:
        stripped = without_strength or name
        rows = conn.execute(
            PRESCRIPTION_NAME_SQL,
            {
                "name_prefix": _escape_like(name) + "%",
                "stripped_prefix": _escape_like(stripped) + "%",
            },
        ).fetchall()
        return bool(rows)

    @staticmethod
    def _select(
        conn: psycopg.Connection,
        name: str,
        original: str,
        search_type: DrugSearchType,
        limit: int,
    ) -> list[DrugRow]:
        rows = conn.execute(
            SEARCH_SQL,
            {
                "name": name,
                "pattern": _like_pattern(name),
                "original": original,
                "type": search_type.value,
                "limit": limit,
            },
        ).fetchall()
        return [DrugRow(*row) for row in rows]
