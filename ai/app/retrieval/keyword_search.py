"""SRC-01 키워드 검색: doc_chunk.content_tsv(Kiwi 토큰) + PostgreSQL 전문 검색.

흐름: 검색어 → 확장(제품명→성분명, 일상어→효능 용어) → Kiwi 토큰 + 브랜드 토큰 → OR 검색 → 필터 → 점수순
점수는 ts_rank(..., 1)(길이의 로그로 나눔)다. BM25와 달리 IDF(흔한 단어 감점)가 없어 불용어로 보완한다.
12/16 비교: ts_rank_cd(길이 보정 없음)는 긴 주의사항 조각이, 길이로 그대로 나누면(정규화 2) 아주 짧은
조각이 위로 올라왔다. 로그 보정이 '타이레놀 술'·'노바스크 자몽'·'리피토 부작용'에서 그 약 조각을 1위로 올렸다.

psycopg 비동기 연결은 Windows 기본 이벤트 루프에서 동작하지 않아 (services/health_service.py)
동기 연결 풀을 스레드에서 쓴다.
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool

from app.core.exceptions import DependencyUnavailableError
from app.retrieval.models import ChunkHit, SearchFilters, SourceType
from app.retrieval.query_expansion import (
    BRAND_SQL,
    QueryExpander,
    build_brand_map,
    load_symptom_map,
    sort_brand_rows,
)
from app.retrieval.tokenizer import USER_WORDS_SQL, KoreanTokenizer

logger = logging.getLogger(__name__)

STARTUP_STATEMENT_TIMEOUT_MS = 60_000
SYMPTOM_CSV = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "mapping"
    / "tables"
    / "symptom_efficacy.csv"
)
# to_tsquery 문법 글자(& | ! : ' 괄호)가 든 토큰을 막는다. Kiwi 토큰은 보통 이 범위 안이다
SAFE_TOKEN = re.compile(r"[0-9A-Za-z가-힣一-鿿]+")

SEARCH_SQL = """
SELECT c.id, c.item_seq, d.item_name, d.etc_otc, c.source_type, c.section, c.content,
       ts_rank(c.content_tsv, q, 1) AS score,
       CASE WHEN %(key_tsquery)s = '' THEN false
            ELSE c.content_tsv @@ to_tsquery('simple', %(key_tsquery)s) END AS key_match
FROM doc_chunk c
JOIN drug d USING (item_seq),
     to_tsquery('simple', %(tsquery)s) AS q
WHERE c.content_tsv @@ q
  AND (%(etc_otc)s::text IS NULL OR d.etc_otc = %(etc_otc)s)
  AND (cardinality(%(item_seqs)s::text[]) = 0 OR c.item_seq = ANY(%(item_seqs)s))
  AND (cardinality(%(sections)s::text[]) = 0 OR c.section = ANY(%(sections)s))
  AND (cardinality(%(source_types)s::text[]) = 0 OR c.source_type = ANY(%(source_types)s))
ORDER BY score DESC, c.id
LIMIT %(limit)s
"""


@dataclass(frozen=True)
class KeywordQuery:
    tokens: tuple[str, ...]  # 실제로 검색한 토큰
    expanded_terms: tuple[str, ...]  # 확장으로 덧붙인 단어 (SRC-01 expandedTerms)
    # 검색어에서 찾은 제품 브랜드. 하이브리드 AUTO의 키워드 가중치와 hasEvidence에 쓴다
    brands: tuple[str, ...] = ()
    # 핵심어: 브랜드·성분명·확장으로 붙인 효능 용어의 토큰. 키워드만 쓸 때 hasEvidence에 쓴다
    key_terms: tuple[str, ...] = ()

    @property
    def tsquery(self) -> str:
        """토큰을 OR로 잇는다. 모두 맞아야 하는 AND는 문장형 질문에서 거의 아무것도 못 찾는다."""
        return " | ".join(self.tokens)

    @property
    def key_tsquery(self) -> str:
        return " | ".join(self.key_terms)


@dataclass(frozen=True)
class KeywordSearchResult:
    query: KeywordQuery
    hits: tuple[ChunkHit, ...]
    # 핵심어가 하나라도 맞은 조각 ID. '오늘'·'밥'처럼 흔한 단어만 맞은 조각은 들어가지 않는다
    key_matched_ids: frozenset[int] = frozenset()


class KeywordSearcher:
    """만들 때 Kiwi 모델·사전을 읽는다 (12/18 로컬 측정 약 5초). 서버 시작 때 한 번 만들어 재사용한다."""

    def __init__(
        self, pool: ConnectionPool, tokenizer: KoreanTokenizer, expander: QueryExpander
    ) -> None:
        self._pool = pool
        self._tokenizer = tokenizer
        self._expander = expander

    def build_query(self, text: str) -> KeywordQuery:
        expanded = self._expander.expand(text)
        tokens = self._tokenizer.tokenize_query(" ".join([text, *expanded]))
        # 브랜드는 Kiwi가 조사와 붙여 한 덩어리로 둘 수 있어 따로 넣는다 (적재 쪽도 같은 브랜드 토큰을 붙임)
        brands = self._expander.find_brands(text)
        tokens += brands
        safe = tuple(dict.fromkeys(t for t in tokens if SAFE_TOKEN.fullmatch(t)))
        expanded_tokens = set(self._tokenizer.tokenize_query(" ".join(expanded)))
        key_terms = tuple(
            t
            for t in safe
            if t in brands or t in expanded_tokens or self._tokenizer.is_user_word(t)
        )
        return KeywordQuery(
            tokens=safe,
            expanded_terms=tuple(expanded),
            brands=tuple(brands),
            key_terms=key_terms,
        )

    async def search(
        self, text: str, filters: SearchFilters, limit: int
    ) -> KeywordSearchResult:
        return await asyncio.to_thread(self.search_sync, text, filters, limit)

    def search_sync(
        self, text: str, filters: SearchFilters, limit: int
    ) -> KeywordSearchResult:
        query = self.build_query(text)
        if not query.tokens:
            # '그거 괜찮아요?'처럼 불용어만 남은 검색어. 결과 없음 = 근거 없음으로 처리된다
            return KeywordSearchResult(query=query, hits=())
        params = {
            "tsquery": query.tsquery,
            "key_tsquery": query.key_tsquery,
            "etc_otc": filters.etc_otc,
            "item_seqs": list(filters.item_seqs),
            "sections": list(filters.sections),
            "source_types": list(filters.source_types),
            "limit": limit,
        }
        try:
            with self._pool.connection() as conn:
                rows = conn.execute(SEARCH_SQL, params).fetchall()
        except psycopg.Error as exc:
            # 검색어·접속 문자열은 남기지 않는다 (코드 컨벤션 8번)
            logger.warning("키워드 검색 실패: type=%s", type(exc).__name__)
            raise DependencyUnavailableError("search") from exc
        hits = tuple(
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
            for chunk_id, item_seq, item_name, etc_otc, source_type, section, content, score, _ in rows
        )
        key_matched_ids = frozenset(row[0] for row in rows if row[8])
        return KeywordSearchResult(
            query=query, hits=hits, key_matched_ids=key_matched_ids
        )


def create_keyword_searcher(
    pool: ConnectionPool, symptom_csv: Path = SYMPTOM_CSV
) -> KeywordSearcher:
    """DB에서 성분명 사전·브랜드 사전을 읽어 검색기를 만든다.

    사전은 적재(data/load/load_doc_chunk.py)와 같은 SQL로 읽어야 토큰이 맞는다.
    """
    with pool.connection() as conn:
        # 요청용 제한(core/db.py STATEMENT_TIMEOUT_MS, 5초)은 시작 때 한 번 읽는 사전에는 짧다. 이 트랜잭션에서만 늘린다
        conn.execute(f"SET LOCAL statement_timeout = {STARTUP_STATEMENT_TIMEOUT_MS}")
        user_words = [name for (name,) in conn.execute(USER_WORDS_SQL)]
        brand_map = build_brand_map(sort_brand_rows(conn.execute(BRAND_SQL).fetchall()))
    logger.info(
        "키워드 검색 준비: userWords=%d, brands=%d", len(user_words), len(brand_map)
    )
    return KeywordSearcher(
        pool=pool,
        tokenizer=KoreanTokenizer(user_words),
        expander=QueryExpander(brand_map, load_symptom_map(symptom_csv)),
    )
