"""SRC-01 검색 서비스: API 요청을 하이브리드 검색 입력으로, 검색 결과를 응답 형식으로 바꾼다.

검색기는 서버 시작 때 뒤에서 준비한다 (start_search_preparation). Kiwi 모델·사전 로딩에
5초쯤(12/18 로컬 측정) 걸려 서버 시작을 막지 않으려는 것이다. 준비 전 검색 요청은 503이다.
"""

import asyncio
import logging
import time
from collections.abc import Callable

from fastapi import FastAPI
from psycopg_pool import ConnectionPool

from app.retrieval.hybrid_search import (
    HybridSearcher,
    HybridSearchResult,
    create_hybrid_searcher,
)
from app.retrieval.models import ChunkHit, SearchFilters
from app.schemas.search import SearchRequest, SearchResponseData, SearchResultItem

logger = logging.getLogger(__name__)

# 검색기 준비가 실패하면(DB 꺼짐 등) 이만큼 쉬고 다시 시도한다
PREPARE_RETRY_SECONDS = 30.0
# 기다려도 풀리지 않는 설정 오류 (배포에 data/ 매핑표가 빠지는 등). 다시 시도하지 않고 error로 남긴다
NON_RETRYABLE_ERRORS: tuple[type[Exception], ...] = (FileNotFoundError,)


def to_filters(request: SearchRequest) -> SearchFilters:
    filters = request.filters
    return SearchFilters(
        etc_otc=filters.etc_otc,
        item_seqs=tuple(filters.item_seqs),
        sections=tuple(filters.sections),
        source_types=tuple(filters.source_types),
    )


def to_response(result: HybridSearchResult) -> SearchResponseData:
    return SearchResponseData(
        search_type_used=result.search_type_used,
        expanded_terms=list(result.expanded_terms),
        has_evidence=result.has_evidence,
        results=[
            SearchResultItem(
                chunk_id=hit.chunk.chunk_id,
                item_seq=hit.chunk.item_seq,
                item_name=hit.chunk.item_name,
                etc_otc=hit.chunk.etc_otc,
                source_type=hit.chunk.source_type,
                source_name=hit.chunk.source_name,
                section=hit.chunk.section,
                content=hit.chunk.content,
                score=hit.score,
                keyword_score=hit.keyword_score,
                vector_score=hit.vector_score,
            )
            for hit in result.hits
        ],
    )


class SearchService:
    def __init__(self, searcher: HybridSearcher) -> None:
        self._searcher = searcher

    async def search(
        self,
        request: SearchRequest,
        *,
        combination_filter: Callable[[ChunkHit], bool] | None = None,
    ) -> SearchResponseData:
        """combination_filter는 상담의 증상 문의만 쓴다. SRC-01 API 요청 형식에는 없다."""
        result = await self._searcher.search(
            request.query,
            to_filters(request),
            request.top_k,
            request.search_type,
            combination_filter=combination_filter,
        )
        # 검색어·결과 본문은 남기지 않는다 (코드 컨벤션 8번)
        logger.info(
            "검색 완료: searchType=%s, used=%s, hasEvidence=%s, results=%d",
            request.search_type.value,
            result.search_type_used.value,
            result.has_evidence,
            len(result.hits),
        )
        return to_response(result)


async def prepare_hybrid_searcher(
    app: FastAPI, pool: ConnectionPool, retry_seconds: float = PREPARE_RETRY_SECONDS
) -> None:
    """검색기를 만들어 app.state.hybrid_searcher에 둔다. 일시적인 실패는 될 때까지 다시 시도한다."""
    attempt = 0
    while True:
        attempt += 1
        started = time.perf_counter()
        try:
            searcher = await asyncio.to_thread(create_hybrid_searcher, pool)
        except NON_RETRYABLE_ERRORS as exc:
            # 파일 경로는 남기지 않는다. 검색은 서버를 다시 띄울 때까지 503이다
            logger.error(
                "검색기 준비 실패(설정 오류), 다시 시도하지 않음: attempt=%d, type=%s",
                attempt,
                type(exc).__name__,
            )
            return
        except Exception as exc:  # noqa: BLE001 - DB 꺼짐 등 일시적인 실패는 다시 시도한다
            logger.warning(
                "검색기 준비 실패, %.0f초 뒤 다시 시도: attempt=%d, type=%s",
                retry_seconds,
                attempt,
                type(exc).__name__,
            )
            await asyncio.sleep(retry_seconds)
            continue
        app.state.hybrid_searcher = searcher
        logger.info(
            "검색기 준비 완료: attempt=%d, elapsedMs=%d",
            attempt,
            (time.perf_counter() - started) * 1000,
        )
        return


def start_search_preparation(app: FastAPI) -> asyncio.Task[None] | None:
    """DB 연결 풀이 있으면 검색기 준비를 뒤에서 시작한다. 풀이 없으면 검색은 계속 503이다."""
    # 미리 넣어 둔 검색기(테스트의 가짜 등)는 지우지 않는다
    app.state.hybrid_searcher = getattr(app.state, "hybrid_searcher", None)
    pool: ConnectionPool | None = getattr(app.state, "db_pool", None)
    if pool is None:
        return None
    return asyncio.create_task(
        prepare_hybrid_searcher(app, pool), name="prepare-hybrid-searcher"
    )
