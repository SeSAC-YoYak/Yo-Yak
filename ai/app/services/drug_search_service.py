"""REG-10 의약품 이름 검색. 약봉투 이름 대조(REG-09)도 이 검색을 함께 쓴다.

순서 (앞 단계에서 찾으면 거기서 끝낸다)
1. 정규화한 검색어가 품목명과 같거나, 품목명이 검색어로 시작하거나, 검색어를 포함
2. 검색어 끝의 함량을 떼고 다시 1번 ('코자정50mg' → '코자정')
3. 오타 보정: pg_trgm으로 비슷한 품목을 뽑고 브랜드 이름끼리 비교. 둘 다 자모 단위.
   일반 낱말이나 증상 표현('두통')이면 보정하지 않는다. 1·2에서 먼저 찾으므로 '안정'처럼
   일반 낱말과 같은 실제 약은 그대로 나온다. 비슷한 브랜드가 여럿이면 모두 보여 주고, correctedQuery에는 가장 가까운 것을 넣는다 ('타이래놀' → '타이레놀')

허가가 끝난 약과 수출용은 빼지 않고 같은 순위 안에서 뒤로 미룬다 (#37, 수출용은 잠정).
어느 약인지 정하는 일(MATCHED 등)은 하지 않는다. 후보만 돌려주고 사용자가 고른다.
"""

import asyncio
import logging
import re
import unicodedata
from itertools import zip_longest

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

# 수출용 품목. '수출명'만 함께 적힌 약은 국내에서 파는 약이라 넣지 않는다. 낱말 사이에 줄바꿈이 낀 품목명이 있다
EXPORT_ONLY_PATTERN = r"수\s*출\s*용"

_TYPE_FILTER = "(%(type)s = 'ALL' OR d.etc_otc = 'OTC')"

SEARCH_SQL = f"""
SELECT d.item_seq, d.item_name, d.entp_name, d.etc_otc,
       similarity(d.item_name_norm, %(original)s) AS sim,
       ARRAY(SELECT i.ingredient_name FROM drug_ingredient i
             WHERE i.item_seq = d.item_seq ORDER BY i.id) AS ingredient_names
FROM drug d
WHERE d.item_name_norm LIKE %(pattern)s AND {_TYPE_FILTER}
ORDER BY CASE WHEN d.item_name_norm = %(name)s THEN 0
              WHEN starts_with(d.item_name_norm, %(name)s) THEN 1
              ELSE 2 END,
         -- 비어 있으면 시드 행이라 정상으로 본다
         COALESCE(d.permit_status, '정상') <> '정상',
         d.item_name ~ '{EXPORT_ONLY_PATTERN}',
         -- 보정해서 찾은 약도 처음 검색어와 가까운 순으로 놓이게 자모로 비교한다 ('진쿠엑스' → 진코엑스)
         similarity(normalize(d.item_name_norm, NFD), normalize(%(original)s, NFD)) DESC,
         d.item_seq
LIMIT %(limit)s
"""

TYPO_SQL = f"""
SELECT d.item_name
FROM drug d
WHERE {_TYPE_FILTER}
ORDER BY similarity(normalize(d.item_name_norm, NFD), normalize(%(original)s, NFD)) DESC,
         d.item_seq
LIMIT %(limit)s
"""


def _like_pattern(name: str) -> str:
    """검색어의 %, _ 를 글자 그대로 찾게 한다 ('5%포도당')."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", name) + "%"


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
    for item_name in item_names:
        brand = _brand_of(item_name)
        if brand is None:
            continue
        score = jamo_similarity(query_brand, normalize_drug_name(brand))
        if may_have_typo_in_form:
            score = max(score, jamo_similarity(name, normalize_drug_name(item_name)))
        scores[brand] = max(score, scores.get(brand, 0.0))
    # 점수가 같으면 먼저 온 후보(품목명 전체가 더 비슷한 쪽)가 앞이다
    ranked = sorted(scores, key=lambda brand: -scores[brand])
    if not ranked:
        return []
    threshold = max(MIN_BRAND_SIMILARITY, scores[ranked[0]] - BRAND_TIE_MARGIN)
    return [b for b in ranked if scores[b] >= threshold][:MAX_SIMILAR_BRANDS]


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
        name = normalize_drug_name(query)
        corrected: str | None = None
        results: list[DrugSearchItem] = []
        # 괄호 안 글자나 기호뿐인 검색어는 정규화하면 빈다. 그대로 찾으면 모든 약이 걸린다
        if name:
            try:
                with self._pool.connection() as conn:
                    results, corrected = self._find(
                        conn, query, name, search_type, limit
                    )
            except psycopg.Error as exc:
                # 검색어·접속 문자열은 남기지 않는다 (코드 컨벤션 8번)
                logger.warning("의약품 이름 검색 실패: type=%s", type(exc).__name__)
                raise DependencyUnavailableError("database") from exc
        return DrugSearchData(
            query=query,
            is_corrected=corrected is not None,
            corrected_query=corrected,
            results=results,
        )

    def _find(
        self,
        conn: psycopg.Connection,
        query: str,
        name: str,
        search_type: DrugSearchType,
        limit: int,
    ) -> tuple[list[DrugSearchItem], str | None]:
        """(검색 결과, 보정한 검색어). 보정하지 않았거나 결과가 없으면 보정한 검색어는 None."""
        results = self._select(conn, name, name, search_type, limit)
        if results:
            return results, None

        without_strength = strip_strength(name)
        if without_strength:
            results = self._select(conn, without_strength, name, search_type, limit)
            if results:
                return results, without_strength

        if is_common_word(query):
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
            self._select(conn, normalize_drug_name(brand), name, search_type, limit)
            for brand in brands
        ]
        # 한 브랜드가 목록을 다 채우지 않게 브랜드마다 하나씩 번갈아 담는다
        by_seq = {
            item.item_seq: item
            for group in zip_longest(*found)
            for item in group
            if item is not None
        }
        return list(by_seq.values())[:limit], brands[0] if by_seq else None

    @staticmethod
    def _select(
        conn: psycopg.Connection,
        name: str,
        original: str,
        search_type: DrugSearchType,
        limit: int,
    ) -> list[DrugSearchItem]:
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
        return [
            DrugSearchItem(
                item_seq=item_seq,
                item_name=item_name,
                entp_name=entp_name,
                etc_otc=etc_otc,
                similarity=round(float(similarity), 4),
                ingredient_names=list(dict.fromkeys(ingredient_names)),
            )
            for item_seq, item_name, entp_name, etc_otc, similarity, ingredient_names in rows
        ]
