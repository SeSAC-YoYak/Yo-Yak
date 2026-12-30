"""SRC-01 벡터 검색: 검색어 임베딩 + doc_chunk.embedding(pgvector) 코사인 거리.

흐름: 검색어 → 임베딩(clients/ 공통 모듈, 마스킹 포함) → HNSW 색인으로 가까운 조각 → 필터 → 유사도순
문서 조각은 data/load/embed_doc_chunk.py가 같은 모델·차원(text-embedding-3-large, 1536, 12/14 결정)으로 채운다.

임베딩은 QueryEmbedder 인터페이스로 분리한다 (12/15 유지수님 합의). 테스트는 가짜 임베딩으로 돈다.
pgvector 1.0의 HNSW는 필터로 후보가 모자라면 색인을 더 훑는다(hnsw.iterative_scan 기본 strict_order).
그래서 OTC·약 필터를 걸어도 limit만큼 채워진다.

실패는 둘로 나뉜다. 임베딩 실패는 DependencyUnavailableError("openai")(embed_texts가 냄),
DB 실패는 DependencyUnavailableError("search")다. SRC-01은 임베딩 실패 때 키워드 결과만 돌려준다.
"""

import asyncio
import logging
from collections.abc import Sequence
from typing import Protocol

import psycopg
from psycopg_pool import ConnectionPool

from app.clients.openai_client import embed_texts
from app.core.exceptions import DependencyUnavailableError
from app.retrieval.models import ChunkHit, SearchFilters, SourceType

logger = logging.getLogger(__name__)

# 검색어 임베딩 제한 시간. 상담 전체 제한(10초) 안에서 검색 뒤 답변 생성 시간을 남긴다
QUERY_EMBED_TIMEOUT = 5.0

SEARCH_SQL = """
SELECT c.id, c.item_seq, d.item_name, d.etc_otc, c.source_type, c.section, c.content,
       1 - (c.embedding <=> %(vector)s::vector) AS score
FROM doc_chunk c
JOIN drug d USING (item_seq)
WHERE c.embedding IS NOT NULL
  AND (%(etc_otc)s::text IS NULL OR d.etc_otc = %(etc_otc)s)
  AND (cardinality(%(item_seqs)s::text[]) = 0 OR c.item_seq = ANY(%(item_seqs)s))
  AND (cardinality(%(sections)s::text[]) = 0 OR c.section = ANY(%(sections)s))
  AND (cardinality(%(source_types)s::text[]) = 0 OR c.source_type = ANY(%(source_types)s))
ORDER BY c.embedding <=> %(vector)s::vector
LIMIT %(limit)s
"""
# ORDER BY에 거리 말고 다른 열(c.id 등)을 붙이면 HNSW 색인을 못 쓰고 전체 조각을 계산한다
# (12/18 측정: 44ms → 2.1초, 캐시가 비면 statement_timeout 5초 초과). 같은 거리의 순서는 파이썬에서 정한다


class QueryEmbedder(Protocol):
    async def embed_query(self, text: str) -> list[float]:
        """검색어 하나를 문서 조각과 같은 모델·차원의 벡터로 바꾼다."""
        ...


class OpenAIQueryEmbedder:
    """clients/ 공통 모듈(embed_texts)로 검색어를 임베딩한다.

    검색어는 사용자 문장이라 마스킹을 켠 채로 보낸다 (SRC-01: 메인 서버가 이미 가렸어도 한 번 더).
    """

    def __init__(self, timeout: float = QUERY_EMBED_TIMEOUT) -> None:
        self._timeout = timeout

    async def embed_query(self, text: str) -> list[float]:
        (vector,) = await embed_texts([text], timeout=self._timeout)
        return vector


def to_vector_literal(vector: Sequence[float]) -> str:
    """pgvector 입력 형식 '[0.1,0.2,...]'."""
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"


class VectorSearcher:
    def __init__(self, pool: ConnectionPool, embedder: QueryEmbedder) -> None:
        self._pool = pool
        self._embedder = embedder

    async def search(
        self, text: str, filters: SearchFilters, limit: int
    ) -> tuple[ChunkHit, ...]:
        if not text.strip():
            return ()
        vector = await self._embedder.embed_query(text)
        return await asyncio.to_thread(self.search_by_vector, vector, filters, limit)

    def search_by_vector(
        self, vector: Sequence[float], filters: SearchFilters, limit: int
    ) -> tuple[ChunkHit, ...]:
        params = {
            "vector": to_vector_literal(vector),
            "etc_otc": filters.etc_otc,
            "item_seqs": list(filters.item_seqs),
            "sections": list(filters.sections),
            "source_types": list(filters.source_types),
            "limit": limit,
        }
        try:
            with self._pool.connection() as conn:
                # 같은 SQL을 반복하면 필터 값을 모르는 공통 계획으로 바뀌어 0.1초가 2초로 느려진다
                # (item_seqs 1,875개, 11번째 실행부터. 12/29 실측). 매번 값에 맞는 계획을 세운다
                rows = conn.execute(SEARCH_SQL, params, prepare=False).fetchall()
        except psycopg.Error as exc:
            # 검색어·벡터·접속 문자열은 남기지 않는다 (코드 컨벤션 8번)
            logger.warning("벡터 검색 실패: type=%s", type(exc).__name__)
            raise DependencyUnavailableError("search") from exc
        return tuple(
            ChunkHit(
                chunk_id=chunk_id,
                item_seq=item_seq,
                item_name=item_name,
                etc_otc=etc_otc,
                source_type=SourceType(source_type),
                section=section,
                content=content,
                score=float(score),
            )
            # 유사도 높은 순, 같으면 id 순 (실행마다 같은 순서)
            for chunk_id, item_seq, item_name, etc_otc, source_type, section, content, score in sorted(
                rows, key=lambda row: (-float(row[7]), row[0])
            )
        )
