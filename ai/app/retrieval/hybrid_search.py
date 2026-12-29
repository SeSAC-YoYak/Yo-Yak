"""SRC-01 하이브리드 검색: 키워드 검색 + 벡터 검색을 RRF로 합친다.

흐름: 키워드·벡터 검색을 동시에 → 순위로 합침(RRF) → 근거 기준(hasEvidence) → 상위 topK
- 점수 단위가 달라(키워드 ts_rank, 벡터 코사인 유사도) 점수 대신 순위로 섞는다.
  score = Σ 가중치 / (RRF_K + 순위). 두 검색 모두에서 위에 있는 조각이 올라온다
- 리랭커(useRerank)는 #15에서 하지 않는다. 평가 후 별도 이슈 (12/18 결정)
- 임베딩 실패는 키워드 결과만으로 답하고 searchTypeUsed를 NAME으로 표시한다 (SRC-01 예외 상황).
  DB 실패는 DependencyUnavailableError("search")를 그대로 올린다 (503)

기준값(RRF_K, 가중치, MIN_VECTOR_SCORE)은 김성은님 평가(RAGAS) 결과로 조정한다.
"""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace

from psycopg_pool import ConnectionPool

from app.core.exceptions import DependencyUnavailableError
from app.retrieval.checkable_items import load_checkable_items
from app.retrieval.keyword_search import (
    STARTUP_STATEMENT_TIMEOUT_MS,
    KeywordSearcher,
    KeywordSearchResult,
    create_keyword_searcher,
)
from app.retrieval.models import ChunkHit, SearchFilters, SearchType
from app.retrieval.query_expansion import brand_token
from app.retrieval.vector_search import OpenAIQueryEmbedder, VectorSearcher

logger = logging.getLogger(__name__)

RRF_K = 60  # RRF 순위 완화 상수 (널리 쓰는 기본값)
CANDIDATE_LIMIT = 50  # 검색마다 가져오는 후보 수. topK(최대 20)보다 넉넉히
# 성분 구성별 검색에서 가져오는 후보 수. 상위 50개가 성분 구성 4가지뿐인 증상(발열)이 있어 대상을 모두 비교한다.
# 12/29 실측: 대상 효능 조각 3,451개, 벡터 검색 약 0.1초
COMBINATION_CANDIDATE_LIMIT = 5000
NAME_KEYWORD_WEIGHT = 2.0  # AUTO에서 약 이름이 보일 때 키워드 가중치 (나머지는 1.0)
# hasEvidence: 벡터 유사도가 이 값 이상이거나, 키워드·벡터 양쪽에 모두 걸린 결과가 있거나,
# 질문의 약 이름(브랜드)과 같은 약을 키워드로 찾았으면 근거 있음.
# 임시값. 12/18 전체 조각(67,421개) 실측, OTC 최고 유사도: 증상 질문 10개 0.34~0.54, 무관한 질문 10개 0.21~0.38.
# 0.4면 증상 7/10·무관 0/10 통과. 김성은님 평가로 조정한다
MIN_VECTOR_SCORE = 0.4


@dataclass(frozen=True)
class HybridHit:
    chunk: ChunkHit
    score: float  # RRF 합산 점수 (SRC-01 results[].score)
    keyword_score: float | None  # 키워드에 안 걸렸으면 None
    vector_score: float | None  # 벡터에 안 걸렸거나 벡터를 안 썼으면 None


@dataclass(frozen=True)
class HybridSearchResult:
    search_type_used: SearchType
    expanded_terms: tuple[str, ...]
    has_evidence: bool
    hits: tuple[HybridHit, ...]  # has_evidence가 False면 빈 목록 (SRC-01)


def fuse(
    keyword_hits: tuple[ChunkHit, ...],
    vector_hits: tuple[ChunkHit, ...],
    keyword_weight: float = 1.0,
    vector_weight: float = 1.0,
) -> list[HybridHit]:
    """두 결과를 RRF로 합쳐 점수순으로 돌려준다. 같은 점수면 조각 ID순 (결과를 매번 같게)."""
    scores: dict[int, float] = {}
    chunks: dict[int, ChunkHit] = {}
    keyword_scores: dict[int, float] = {}
    vector_scores: dict[int, float] = {}
    for weight, hits, raw in (
        (keyword_weight, keyword_hits, keyword_scores),
        (vector_weight, vector_hits, vector_scores),
    ):
        for rank, hit in enumerate(hits, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + weight / (
                RRF_K + rank
            )
            chunks.setdefault(hit.chunk_id, hit)
            raw[hit.chunk_id] = hit.score
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return [
        HybridHit(
            chunk=chunks[chunk_id],
            score=scores[chunk_id],
            keyword_score=keyword_scores.get(chunk_id),
            vector_score=vector_scores.get(chunk_id),
        )
        for chunk_id in ordered
    ]


def keep_one_per_combination(
    hits: list[HybridHit],
    combinations: Mapping[str, frozenset[str]],
    key_matched_ids: frozenset[int] = frozenset(),
) -> list[HybridHit]:
    """성분 구성이 같은 약 중 순위가 가장 높은 조각만 남긴다.

    핵심어(효능 용어)가 적힌 조각을 앞에 둔다. 같은 성분이어도 약마다 효능 문장이 달라, 순위만 보면
    물어본 증상이 적히지 않은 약이 대표가 된다 (시메티콘: '복부팽만'이 없는 약이 남음, 12/29 실측).
    """
    best: dict[frozenset[str], HybridHit] = {}
    for hit in sorted(hits, key=lambda h: h.chunk.chunk_id not in key_matched_ids):
        best.setdefault(combinations[hit.chunk.item_seq], hit)
    return list(best.values())


def has_evidence(
    hits: list[HybridHit],
    used_vector: bool,
    brands: tuple[str, ...] = (),
    key_matched_ids: frozenset[int] = frozenset(),
) -> bool:
    """근거로 쓸 만한 결과가 있는가 (12/18 결정 (b)).

    벡터를 못 쓴 경우(NAME·임베딩 실패)는 핵심어(브랜드·성분명·확장한 효능 용어)가 맞은 키워드 결과가
    있어야 근거 있음으로 본다. 키워드 검색은 OR라 '오늘 날씨 어때?'도 '오늘'로 조각을 찾고,
    ts_rank는 무관한 질문(0.005~0.008)과 증상 질문(0.007)이 겹쳐 점수로는 가를 수 없다 (12/18 실측).
    엉뚱한 근거로 답하는 것을 더 피한다 (12/18 김성은님).
    약 이름 질문('타이레놀')은 벡터가 제품명을 잘 못 잡아(12/18 실측 최고 0.31, 겹침 0개) 키워드만 맞는다.
    그래서 질문의 브랜드와 같은 약을 키워드로 찾았으면 근거 있음으로 본다.
    """
    if not used_vector:
        return any(hit.chunk.chunk_id in key_matched_ids for hit in hits)
    if brands and any(
        hit.keyword_score is not None and brand_token(hit.chunk.item_name) in brands
        for hit in hits
    ):
        return True
    return any(
        (hit.vector_score is not None and hit.vector_score >= MIN_VECTOR_SCORE)
        or (hit.vector_score is not None and hit.keyword_score is not None)
        for hit in hits
    )


class HybridSearcher:
    def __init__(
        self,
        keyword: KeywordSearcher,
        vector: VectorSearcher,
        checkable_items: Mapping[str, frozenset[str]] | None = None,
    ) -> None:
        self._keyword = keyword
        self._vector = vector
        # {품목기준코드: 성분 구성}. by_combination 검색의 대상
        self._checkable_items = checkable_items or {}

    async def search(
        self,
        text: str,
        filters: SearchFilters,
        top_k: int,
        search_type: SearchType | str = SearchType.AUTO,
        *,
        by_combination: bool = False,
    ) -> HybridSearchResult:
        """by_combination: 성분을 모두 확인할 수 있는 일반의약품만 성분 구성마다 하나씩 찾는다 (증상 문의)."""
        # 문자열 "NAME"도 받는다. StrEnum은 == 비교는 되지만 is 비교는 문자열과 다르다.
        # 잘못된 값은 여기서 ValueError로 바로 드러나게 한다
        search_type = SearchType(search_type)
        limit = CANDIDATE_LIMIT
        combinations = None
        if by_combination:
            if not self._checkable_items:
                # 빈 item_seqs는 '거르지 않음'이라 그대로 검색하면 확인할 수 없는 약이 나온다
                return HybridSearchResult(search_type, (), False, ())
            combinations = self._checkable_items
            filters = replace(filters, item_seqs=tuple(combinations))
            limit = COMBINATION_CANDIDATE_LIMIT
        keyword_task = self._keyword.search(text, filters, limit)
        if search_type is SearchType.NAME:
            keyword = await keyword_task
            return self._finish(
                SearchType.NAME,
                keyword,
                (),
                top_k,
                used_vector=False,
                combinations=combinations,
            )

        # 두 검색을 동시에 부른다. 하나가 실패해도 다른 하나를 기다린 뒤 실패 종류를 본다
        keyword_outcome, vector_outcome = await asyncio.gather(
            keyword_task,
            self._vector.search(text, filters, limit),
            return_exceptions=True,
        )
        if isinstance(keyword_outcome, BaseException):
            raise keyword_outcome
        if (
            isinstance(vector_outcome, DependencyUnavailableError)
            and vector_outcome.dependency == "openai"
        ):
            # 임베딩만 실패: 키워드 결과로 답한다 (실패 로그는 clients/ 공통 모듈이 남김)
            logger.info("벡터 검색 건너뜀(임베딩 실패): 키워드 결과만 사용")
            return self._finish(
                SearchType.NAME,
                keyword_outcome,
                (),
                top_k,
                used_vector=False,
                combinations=combinations,
            )
        if isinstance(vector_outcome, BaseException):
            raise vector_outcome

        keyword_weight = 1.0
        if search_type is SearchType.AUTO and keyword_outcome.query.brands:
            keyword_weight = NAME_KEYWORD_WEIGHT
        return self._finish(
            search_type,
            keyword_outcome,
            vector_outcome,
            top_k,
            used_vector=True,
            keyword_weight=keyword_weight,
            combinations=combinations,
        )

    @staticmethod
    def _finish(
        search_type_used: SearchType,
        keyword: KeywordSearchResult,
        vector_hits: tuple[ChunkHit, ...],
        top_k: int,
        *,
        used_vector: bool,
        keyword_weight: float = 1.0,
        combinations: Mapping[str, frozenset[str]] | None = None,
    ) -> HybridSearchResult:
        fused = fuse(keyword.hits, vector_hits, keyword_weight=keyword_weight)
        # 근거 기준은 후보 50개로 정했다. 대상을 모두 가져오면 무관한 조각도 양쪽에 걸려 늘 '근거 있음'이 된다
        evidence = has_evidence(
            fuse(
                keyword.hits[:CANDIDATE_LIMIT],
                vector_hits[:CANDIDATE_LIMIT],
                keyword_weight=keyword_weight,
            ),
            used_vector,
            keyword.query.brands,
            keyword.key_matched_ids,
        )
        if combinations is not None:
            fused = keep_one_per_combination(
                fused, combinations, keyword.key_matched_ids
            )
        return HybridSearchResult(
            search_type_used=search_type_used,
            expanded_terms=keyword.query.expanded_terms,
            has_evidence=evidence,
            hits=tuple(fused[:top_k]) if evidence else (),
        )


def create_hybrid_searcher(pool: ConnectionPool) -> HybridSearcher:
    """서버 시작 때 한 번 만든다 (Kiwi 모델·사전 로딩, 12/18 로컬 측정 약 5초). 키워드·벡터 검색이 같은 연결 풀을 쓴다."""
    with pool.connection() as conn:
        # 요청용 제한(5초)은 시작 때 한 번 읽는 자료에는 짧다 (keyword_search.py와 같은 이유)
        conn.execute(f"SET LOCAL statement_timeout = {STARTUP_STATEMENT_TIMEOUT_MS}")
        checkable_items = load_checkable_items(conn)
    logger.info("성분 구성별 검색 준비: items=%d", len(checkable_items))
    return HybridSearcher(
        create_keyword_searcher(pool),
        VectorSearcher(pool, OpenAIQueryEmbedder()),
        checkable_items,
    )
