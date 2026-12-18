"""키워드 검색 테스트.

DB 없이 도는 단위 테스트 + 로컬 DB가 있을 때만 도는 통합 테스트.
통합 테스트: SEARCH_TEST_DATABASE_URL에 doc_chunk가 적재된 DB 주소를 넣으면 실행된다
(예: postgresql://yoyak:yoyak@localhost:5432/yoyak).
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
import pytest

from app.core.exceptions import DependencyUnavailableError
from app.retrieval.keyword_search import KeywordSearcher, create_keyword_searcher
from app.retrieval.models import SearchFilters, SourceType
from app.retrieval.query_expansion import QueryExpander
from app.retrieval.tokenizer import KoreanTokenizer

ROW = (
    10231,
    "202106092",
    "타이레놀정500밀리그람(아세트아미노펜)",
    "OTC",
    "EASY",
    "주의",
    "술을 마시면…",
    0.12,
    True,  # key_match
)


class FakePool:
    """ConnectionPool 대신. 받은 SQL 인자를 남기고 정해 둔 행을 돌려준다."""

    def __init__(
        self, rows: list[tuple[Any, ...]] | None = None, error: Exception | None = None
    ) -> None:
        self.rows = rows or []
        self.error = error
        self.params: dict[str, Any] | None = None

    @contextmanager
    def connection(self) -> Iterator["FakePool"]:
        yield self

    def execute(self, sql: str, params: dict[str, Any]) -> "FakePool":
        if self.error:
            raise self.error
        self.params = params
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


@pytest.fixture(scope="module")
def tokenizer() -> KoreanTokenizer:
    return KoreanTokenizer(user_words=["아세트아미노펜"])


def make_searcher(tokenizer: KoreanTokenizer, pool: FakePool) -> KeywordSearcher:
    expander = QueryExpander(
        {"타이레놀": ("아세트아미노펜",), "베아제": ("가", "나", "다", "라")},
        {"머리가 아파": ("두통", "편두통")},
    )
    return KeywordSearcher(pool, tokenizer, expander)  # type: ignore[arg-type]


def test_build_query_expands_and_adds_brand(tokenizer: KoreanTokenizer) -> None:
    query = make_searcher(tokenizer, FakePool()).build_query(
        "타이레놀 먹고 술 마셔도 되나요"
    )
    assert query.expanded_terms == ("아세트아미노펜",)
    assert {"타이레놀", "술", "아세트아미노펜"} <= set(query.tokens)
    assert "먹" not in query.tokens  # 불용어
    assert query.tsquery == " | ".join(query.tokens)


def test_brand_token_added_even_when_kiwi_keeps_particle(
    tokenizer: KoreanTokenizer,
) -> None:
    # 성분이 많은 브랜드는 성분명 확장 없이 브랜드 토큰만 넣는다
    query = make_searcher(tokenizer, FakePool()).build_query("베아제를 하루에 몇 번")
    assert "베아제" in query.tokens
    assert query.brands == ("베아제",)
    assert query.expanded_terms == ()


def test_key_terms_are_brand_ingredient_and_expanded(
    tokenizer: KoreanTokenizer,
) -> None:
    searcher = make_searcher(tokenizer, FakePool())
    # 브랜드·확장한 성분명은 핵심어, '술'은 아님
    query = searcher.build_query("타이레놀 먹고 술 마셔도 되나요")
    assert set(query.key_terms) == {"타이레놀", "아세트아미노펜"}
    # 성분명 사전 단어를 직접 물어도 핵심어
    assert (
        "아세트아미노펜" in searcher.build_query("아세트아미노펜 하루 최대").key_terms
    )
    # 증상 확장어(두통)는 핵심어
    assert "두통" in searcher.build_query("머리가 아파요").key_terms
    # 흔한 단어만 있으면 핵심어 없음 → SQL에 빈 문자열을 넘겨 key_match는 모두 false
    assert searcher.build_query("오늘 날씨 어때").key_tsquery == ""


def test_symptom_expansion(tokenizer: KoreanTokenizer) -> None:
    query = make_searcher(tokenizer, FakePool()).build_query("머리가 아파요")
    assert query.expanded_terms == ("두통", "편두통")


def test_search_passes_filters_and_maps_rows(tokenizer: KoreanTokenizer) -> None:
    pool = FakePool(rows=[ROW])
    filters = SearchFilters(
        etc_otc="OTC",
        item_seqs=("202106092",),
        sections=("주의",),
        source_types=("EASY",),
    )
    result = make_searcher(tokenizer, pool).search_sync(
        "타이레놀 술", filters, limit=20
    )

    assert pool.params is not None
    assert pool.params["etc_otc"] == "OTC"
    assert pool.params["item_seqs"] == ["202106092"]
    assert pool.params["sections"] == ["주의"]
    assert pool.params["source_types"] == ["EASY"]
    assert pool.params["limit"] == 20
    assert pool.params["key_tsquery"] == result.query.key_tsquery
    assert result.key_matched_ids == frozenset({10231})
    hit = result.hits[0]
    assert hit.chunk_id == 10231
    assert hit.source_type is SourceType.EASY
    assert hit.source_name == "식약처 의약품개요정보(e약은요)"


def test_stopwords_only_query_skips_db(tokenizer: KoreanTokenizer) -> None:
    pool = FakePool(rows=[ROW])
    result = make_searcher(tokenizer, pool).search_sync(
        "먹어도 되나요", SearchFilters(), limit=5
    )
    assert result.hits == ()
    assert pool.params is None


def test_db_error_becomes_dependency_unavailable(tokenizer: KoreanTokenizer) -> None:
    pool = FakePool(error=psycopg.OperationalError("connection refused"))
    with pytest.raises(DependencyUnavailableError) as exc_info:
        make_searcher(tokenizer, pool).search_sync("타이레놀", SearchFilters(), limit=5)
    assert exc_info.value.dependency == "search"


@pytest.mark.asyncio
async def test_async_search(tokenizer: KoreanTokenizer) -> None:
    result = await make_searcher(tokenizer, FakePool(rows=[ROW])).search(
        "타이레놀", SearchFilters(), limit=5
    )
    assert len(result.hits) == 1


# --- 통합 테스트 (로컬 DB) ---

TEST_DB = os.environ.get("SEARCH_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_DB, reason="SEARCH_TEST_DATABASE_URL 없음")


@pytest.fixture(scope="module")
def db_searcher() -> Iterator[KeywordSearcher]:
    from psycopg_pool import ConnectionPool

    with ConnectionPool(TEST_DB, min_size=1, max_size=2, open=True) as pool:  # type: ignore[arg-type]
        yield create_keyword_searcher(pool)


@needs_db
@pytest.mark.parametrize(
    ("question", "item_seq"),
    [
        ("타이레놀 먹고 술 마셔도 되나요", None),  # 1위가 타이레놀 계열 (품목이 여럿)
        ("노바스크랑 자몽 같이 먹어도 돼요", "200610660"),
        ("리피토 부작용 근육통", "200410090"),
        (
            "베아제 하루에 몇 번 먹어요",
            "198700405",
        ),  # 브랜드 토큰이 없으면 못 찾던 질문
    ],
)
def test_db_top_hit_is_asked_drug(
    db_searcher: KeywordSearcher, question: str, item_seq: str | None
) -> None:
    top = db_searcher.search_sync(question, SearchFilters(), limit=3).hits[0]
    if item_seq:
        assert top.item_seq == item_seq
    else:
        assert "타이레놀" in top.item_name


@needs_db
def test_db_filters(db_searcher: KeywordSearcher) -> None:
    filters = SearchFilters(etc_otc="OTC", sections=("효능",))
    hits = db_searcher.search_sync("머리가 아프고 열이 나요", filters, limit=10).hits
    assert hits
    assert all(h.etc_otc == "OTC" and h.section == "효능" for h in hits)
