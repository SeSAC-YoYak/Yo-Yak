"""SRC-01 검색 어댑터(SearchDocumentSearcher) 테스트. DB 없이 가짜 검색 서비스로 본다."""

from collections.abc import Callable
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.exceptions import DependencyUnavailableError
from app.graph.adapters.document_search import (
    DOCUMENT_TOP_K,
    SYMPTOM_TOP_K,
    SearchDocumentSearcher,
)
from app.graph.state import Evidence, RetrievalRoute, SubQuestion
from app.retrieval.hybrid_search import HybridSearcher
from app.retrieval.keyword_search import KeywordSearcher, KeywordSearchResult
from app.retrieval.models import ChunkHit, SearchFilters, SearchType, SourceType
from app.retrieval.query_expansion import QueryExpander
from app.retrieval.tokenizer import KoreanTokenizer
from app.routers.chat import get_chat_service
from app.schemas.chat import Source
from app.schemas.search import SearchRequest, SearchResponseData, SearchResultItem
from app.services.search_service import SearchService


class FakeSearchService:
    def __init__(
        self, has_evidence: bool = True, no_evidence_queries: tuple[str, ...] = ()
    ) -> None:
        self.has_evidence = has_evidence
        self.no_evidence_queries = no_evidence_queries
        self.requests: list[SearchRequest] = []
        self.filters: list[Callable[[ChunkHit], bool] | None] = []

    async def search(
        self,
        request: SearchRequest,
        *,
        combination_filter: Callable[[ChunkHit], bool] | None = None,
    ) -> SearchResponseData:
        self.requests.append(request)
        self.filters.append(combination_filter)
        return SearchResponseData(
            search_type_used=request.search_type,
            expanded_terms=[],
            has_evidence=self.has_evidence
            and request.query not in self.no_evidence_queries,
            results=[
                SearchResultItem(
                    chunk_id=10231,
                    item_seq="200000004",
                    item_name="○○정",
                    etc_otc="OTC",
                    source_type=SourceType.EASY,
                    source_name="식약처 의약품개요정보(e약은요)",
                    section="효능",
                    content="이 약은 두통에 사용합니다.",
                    score=0.03,
                )
            ],
        )


SYMPTOM_SEARCH = SubQuestion(
    "두통 편두통",
    RetrievalRoute.DOCUMENT_SEARCH,
    search_type="SYMPTOM",
    sections=("효능",),
    etc_otc="OTC",
    efficacy_terms=("두통", "편두통"),
)


def chunk(content: str, item_seq: str = "200000004") -> ChunkHit:
    return ChunkHit(
        chunk_id=1,
        item_seq=item_seq,
        item_name="○○정",
        etc_otc="OTC",
        source_type=SourceType.EASY,
        section="효능",
        content=content,
        score=0.5,
    )


@pytest.mark.asyncio
async def test_symptom_search_keeps_filters_and_asks_for_more_results() -> None:
    service = FakeSearchService()

    found = await SearchDocumentSearcher(lambda: service).search(SYMPTOM_SEARCH)

    (request,) = service.requests
    assert request.query == "두통 편두통"
    assert request.search_type == SearchType.SYMPTOM
    assert request.filters.etc_otc == "OTC"
    assert request.filters.sections == ["효능"]
    assert request.top_k == SYMPTOM_TOP_K
    assert service.filters[0] is not None
    assert found == [
        Evidence(
            "SRC:10231",
            "이 약은 두통에 사용합니다.",
            Source(
                item_seq="200000004",
                item_name="○○정",
                source_name="식약처 의약품개요정보(e약은요)",
                section="효능",
            ),
        )
    ]


@pytest.mark.asyncio
async def test_search_in_own_medicines_uses_default_size() -> None:
    service = FakeSearchService()
    question = SubQuestion(
        "같이 먹을 때 주의",
        RetrievalRoute.DOCUMENT_SEARCH,
        search_type="NAME",
        sections=("상호작용",),
        item_seqs=("200000001",),
    )

    await SearchDocumentSearcher(lambda: service).search(question)

    (request,) = service.requests
    assert request.filters.item_seqs == ["200000001"]
    assert request.filters.etc_otc is None
    assert request.top_k == DOCUMENT_TOP_K
    assert service.filters == [None]


@pytest.mark.asyncio
async def test_results_without_evidence_are_not_used() -> None:
    service = FakeSearchService(has_evidence=False)

    assert await SearchDocumentSearcher(lambda: service).search(SYMPTOM_SEARCH) == []


@pytest.mark.asyncio
async def test_terms_are_searched_one_by_one_when_joined_terms_find_nothing() -> None:
    service = FakeSearchService(no_evidence_queries=("구역 구토 메스꺼", "메스꺼"))
    question = replace(
        SYMPTOM_SEARCH,
        text="구역 구토 메스꺼",
        fallback_texts=("구역", "구토", "메스꺼"),
    )

    found = await SearchDocumentSearcher(lambda: service).search(question)

    assert [r.query for r in service.requests] == [
        "구역 구토 메스꺼",
        "구역",
        "구토",
        "메스꺼",
    ]
    # 같은 문서 조각은 한 번만
    assert [e.evidence_id for e in found] == ["SRC:10231"]


@pytest.mark.asyncio
async def test_terms_are_not_searched_again_when_joined_terms_find_evidence() -> None:
    service = FakeSearchService()
    question = replace(SYMPTOM_SEARCH, fallback_texts=("두통", "편두통"))

    await SearchDocumentSearcher(lambda: service).search(question)

    assert [r.query for r in service.requests] == ["두통 편두통"]


@pytest.mark.asyncio
async def test_symptom_filter_matches_written_efficacy_only() -> None:
    service = FakeSearchService()
    question = replace(SYMPTOM_SEARCH, exclude_item_seqs=("200000009",))

    await SearchDocumentSearcher(lambda: service).search(question)

    (is_match,) = service.filters
    assert is_match is not None
    assert is_match(chunk("두통, 치통에 사용합니다."))
    assert not is_match(chunk("치통에 사용합니다."))
    assert not is_match(chunk("멀미에 의한 두통에 사용합니다."))
    # 처방약으로 등록한 약은 뒤에서 빠지므로 그 성분의 대표로 뽑지 않는다
    assert not is_match(chunk("두통에 사용합니다.", item_seq="200000009"))


@pytest.mark.asyncio
async def test_planned_symptom_question_uses_normal_search() -> None:
    # 질문 분해(LLM)도 SYMPTOM을 고를 수 있다. 일반 질문에서 처방약 문서를 빼지 않는다
    service = FakeSearchService()
    question = replace(SYMPTOM_SEARCH, etc_otc=None, efficacy_terms=())

    await SearchDocumentSearcher(lambda: service).search(question)

    assert service.filters == [None]
    assert service.requests[0].filters.etc_otc is None


class RealQueryKeyword(KeywordSearcher):
    """검색어는 실제 build_query로 만들고, DB 대신 정해 둔 조각을 돌려준다."""

    def __init__(self, hits: tuple[ChunkHit, ...]) -> None:
        super().__init__(
            None,  # type: ignore[arg-type]
            KoreanTokenizer(user_words=["아세트아미노펜"]),
            QueryExpander({}, {"머리가 아파": ("두통", "편두통")}),
        )
        self.hits = hits
        self.key_terms: list[tuple[str, ...]] = []

    async def search(
        self, text: str, filters: SearchFilters, limit: int
    ) -> KeywordSearchResult:
        query = self.build_query(text)
        self.key_terms.append(query.key_terms)
        return KeywordSearchResult(query=query, hits=self.hits)


class NoVector:
    async def search(
        self, text: str, filters: SearchFilters, limit: int
    ) -> tuple[ChunkHit, ...]:
        return ()


@pytest.mark.asyncio
async def test_symptom_in_efficacy_wins_even_when_query_has_no_key_terms() -> None:
    # 증상 문의는 효능 용어를 그대로 검색해 build_query의 key_terms가 비어 있다 (#145 리뷰)
    keyword = RealQueryKeyword(
        (
            replace(chunk("치통에 사용합니다.", "200000001"), chunk_id=1),
            replace(chunk("두통에 사용합니다.", "200000002"), chunk_id=2),
        )
    )
    same = frozenset({"D000147"})
    searcher = HybridSearcher(
        keyword,
        NoVector(),  # type: ignore[arg-type]
        {"200000001": same, "200000002": same},
    )

    service = SearchService(searcher)
    found = await SearchDocumentSearcher(lambda: service).search(SYMPTOM_SEARCH)

    assert keyword.key_terms == [()]
    # 순위가 낮아도 두통이 적힌 약이 그 성분 구성의 대표가 된다
    assert [e.source.item_seq for e in found if e.source] == ["200000002"]


@pytest.mark.asyncio
async def test_chat_uses_real_searcher_and_fails_before_it_is_ready() -> None:
    state = SimpleNamespace(hybrid_searcher=None)
    request: Any = SimpleNamespace(app=SimpleNamespace(state=state))
    # 검색기가 준비되지 않아도 상담 서비스는 만들어진다 (119 안내)
    searcher = get_chat_service(request).deps.document_searcher

    with pytest.raises(DependencyUnavailableError) as raised:
        await searcher.search(SYMPTOM_SEARCH)

    assert raised.value.dependency == "search"
