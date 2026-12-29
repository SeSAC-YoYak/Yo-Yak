"""벡터 검색 테스트.

DB·OpenAI 없이 도는 단위 테스트 + 로컬 DB가 있을 때만 도는 통합 테스트.
통합 테스트: SEARCH_TEST_DATABASE_URL에 embedding까지 채운 DB 주소를 넣으면 실행된다.
OpenAI를 부르지 않도록 검색어 대신 DB에 있는 조각 벡터로 찾는다.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
import pytest

from app.core.exceptions import DependencyUnavailableError
from app.retrieval import vector_search
from app.retrieval.models import SearchFilters, SourceType
from app.retrieval.vector_search import (
    OpenAIQueryEmbedder,
    VectorSearcher,
    to_vector_literal,
)

ROW = (
    10231,
    "202106092",
    "타이레놀정500밀리그람(아세트아미노펜)",
    "OTC",
    "EASY",
    "효능",
    "이 약은 해열…",
    0.61,
)


class FakePool:
    """ConnectionPool 대신. 받은 SQL 인자를 남기고 정해 둔 행을 돌려준다."""

    def __init__(
        self, rows: list[tuple[Any, ...]] | None = None, error: Exception | None = None
    ) -> None:
        self.rows = rows or []
        self.error = error
        self.params: dict[str, Any] | None = None
        self.prepare: bool | None = None

    @contextmanager
    def connection(self) -> Iterator["FakePool"]:
        yield self

    def execute(
        self, sql: str, params: dict[str, Any], *, prepare: bool | None = None
    ) -> "FakePool":
        if self.error:
            raise self.error
        self.params = params
        self.prepare = prepare
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


class FakeEmbedder:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[str] = []

    async def embed_query(self, text: str) -> list[float]:
        self.calls.append(text)
        if self.error:
            raise self.error
        return [0.5, -0.25, 1.0]


def test_vector_literal() -> None:
    assert to_vector_literal([0.5, -0.25, 1]) == "[0.5,-0.25,1.0]"


@pytest.mark.asyncio
async def test_search_embeds_query_and_passes_filters() -> None:
    pool, embedder = FakePool(rows=[ROW]), FakeEmbedder()
    filters = SearchFilters(
        etc_otc="OTC",
        item_seqs=("202106092",),
        sections=("효능",),
        source_types=("EASY",),
    )
    hits = await VectorSearcher(pool, embedder).search("열이 나요", filters, limit=20)  # type: ignore[arg-type]

    assert embedder.calls == ["열이 나요"]
    assert pool.params is not None
    assert pool.params["vector"] == "[0.5,-0.25,1.0]"
    assert pool.params["etc_otc"] == "OTC"
    assert pool.params["item_seqs"] == ["202106092"]
    assert pool.params["sections"] == ["효능"]
    assert pool.params["source_types"] == ["EASY"]
    assert pool.params["limit"] == 20
    # 계획을 재사용하면 반복할 때 느려진다 (vector_search.py)
    assert pool.prepare is False
    assert hits[0].chunk_id == 10231
    assert hits[0].source_type is SourceType.EASY
    assert hits[0].score == pytest.approx(0.61)


@pytest.mark.asyncio
async def test_blank_query_skips_embedding_and_db() -> None:
    pool, embedder = FakePool(rows=[ROW]), FakeEmbedder()
    assert (
        await VectorSearcher(pool, embedder).search("  ", SearchFilters(), limit=5)
        == ()
    )  # type: ignore[arg-type]
    assert embedder.calls == []
    assert pool.params is None


@pytest.mark.asyncio
async def test_embedding_error_passes_through_without_db() -> None:
    # 임베딩 실패는 "openai"로 그대로 올려 하이브리드 검색이 키워드 결과만 쓰게 한다 (SRC-01)
    pool = FakePool(rows=[ROW])
    embedder = FakeEmbedder(error=DependencyUnavailableError("openai"))
    with pytest.raises(DependencyUnavailableError) as exc_info:
        await VectorSearcher(pool, embedder).search(
            "열이 나요", SearchFilters(), limit=5
        )  # type: ignore[arg-type]
    assert exc_info.value.dependency == "openai"
    assert pool.params is None


def test_db_error_becomes_search_unavailable() -> None:
    pool = FakePool(error=psycopg.OperationalError("connection refused"))
    with pytest.raises(DependencyUnavailableError) as exc_info:
        VectorSearcher(pool, FakeEmbedder()).search_by_vector(
            [0.1], SearchFilters(), limit=5
        )  # type: ignore[arg-type]
    assert exc_info.value.dependency == "search"


@pytest.mark.asyncio
async def test_openai_embedder_masks_and_uses_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []

    async def fake_embed_texts(
        texts: list[str], *, timeout: float, mask: bool = True
    ) -> list[list[float]]:
        calls.append({"texts": texts, "timeout": timeout, "mask": mask})
        return [[0.1, 0.2]]

    monkeypatch.setattr(vector_search, "embed_texts", fake_embed_texts)
    assert await OpenAIQueryEmbedder(timeout=3.0).embed_query("열이 나요") == [0.1, 0.2]
    # 검색어는 사용자 문장이므로 마스킹을 끄지 않는다
    assert calls == [{"texts": ["열이 나요"], "timeout": 3.0, "mask": True}]


# --- 통합 테스트 (로컬 DB) ---

TEST_DB = os.environ.get("SEARCH_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_DB, reason="SEARCH_TEST_DATABASE_URL 없음")

NORVASC = "200610660"


@pytest.fixture(scope="module")
def db_pool() -> Iterator[Any]:
    from psycopg_pool import ConnectionPool

    with ConnectionPool(TEST_DB, min_size=1, max_size=2, open=True) as pool:  # type: ignore[arg-type]
        yield pool


def chunk_vector(pool: Any, item_seq: str, section: str) -> tuple[int, list[float]]:
    with pool.connection() as conn:
        chunk_id, text = conn.execute(
            "SELECT id, embedding::text FROM doc_chunk WHERE item_seq = %s AND section = %s ORDER BY id LIMIT 1",
            (item_seq, section),
        ).fetchone()
    return chunk_id, [float(v) for v in text.strip("[]").split(",")]


@needs_db
def test_db_same_vector_is_top_hit(db_pool: Any) -> None:
    chunk_id, vector = chunk_vector(db_pool, NORVASC, "상호작용")
    hits = VectorSearcher(db_pool, FakeEmbedder()).search_by_vector(
        vector, SearchFilters(), limit=3
    )  # type: ignore[arg-type]
    assert hits[0].chunk_id == chunk_id
    assert hits[0].score == pytest.approx(1.0, abs=1e-3)


@needs_db
def test_db_item_filter_fills_limit(db_pool: Any) -> None:
    # 다른 약 조각 벡터로 찾아도 노바스크 조각(13개)만, limit만큼 나와야 한다 (HNSW 반복 탐색)
    _, vector = chunk_vector(db_pool, "202106092", "효능")
    filters = SearchFilters(item_seqs=(NORVASC,))
    hits = VectorSearcher(db_pool, FakeEmbedder()).search_by_vector(
        vector, filters, limit=10
    )  # type: ignore[arg-type]
    assert len(hits) == 10
    assert all(h.item_seq == NORVASC for h in hits)


@needs_db
def test_db_etc_filter_fills_limit(db_pool: Any) -> None:
    # ETC 조각은 99개뿐이라 HNSW 첫 후보(40개)에 거의 없다
    _, vector = chunk_vector(db_pool, "202106092", "효능")
    filters = SearchFilters(etc_otc="ETC", sections=("부작용",))
    hits = VectorSearcher(db_pool, FakeEmbedder()).search_by_vector(
        vector, filters, limit=5
    )  # type: ignore[arg-type]
    assert len(hits) == 5
    assert all(h.etc_otc == "ETC" and h.section == "부작용" for h in hits)
