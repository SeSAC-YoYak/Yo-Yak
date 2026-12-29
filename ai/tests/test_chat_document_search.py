"""SRC-01 검색 어댑터(SearchDocumentSearcher) 테스트. DB 없이 가짜 검색 서비스로 본다."""

from dataclasses import replace

import pytest

from app.graph.adapters.document_search import (
    DOCUMENT_TOP_K,
    SYMPTOM_TOP_K,
    SearchDocumentSearcher,
)
from app.graph.state import Evidence, RetrievalRoute, SubQuestion
from app.retrieval.models import SearchType, SourceType
from app.schemas.chat import Source
from app.schemas.search import SearchRequest, SearchResponseData, SearchResultItem


class FakeSearchService:
    def __init__(
        self, has_evidence: bool = True, no_evidence_queries: tuple[str, ...] = ()
    ) -> None:
        self.has_evidence = has_evidence
        self.no_evidence_queries = no_evidence_queries
        self.requests: list[SearchRequest] = []
        self.by_combination: list[bool] = []

    async def search(
        self, request: SearchRequest, *, by_combination: bool = False
    ) -> SearchResponseData:
        self.requests.append(request)
        self.by_combination.append(by_combination)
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
)


@pytest.mark.asyncio
async def test_symptom_search_keeps_filters_and_asks_for_more_results() -> None:
    service = FakeSearchService()

    found = await SearchDocumentSearcher(service).search(SYMPTOM_SEARCH)

    (request,) = service.requests
    assert request.query == "두통 편두통"
    assert request.search_type == SearchType.SYMPTOM
    assert request.filters.etc_otc == "OTC"
    assert request.filters.sections == ["효능"]
    assert request.top_k == SYMPTOM_TOP_K
    assert service.by_combination == [True]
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

    await SearchDocumentSearcher(service).search(question)

    (request,) = service.requests
    assert request.filters.item_seqs == ["200000001"]
    assert request.filters.etc_otc is None
    assert request.top_k == DOCUMENT_TOP_K
    assert service.by_combination == [False]


@pytest.mark.asyncio
async def test_results_without_evidence_are_not_used() -> None:
    service = FakeSearchService(has_evidence=False)

    assert await SearchDocumentSearcher(service).search(SYMPTOM_SEARCH) == []


@pytest.mark.asyncio
async def test_terms_are_searched_one_by_one_when_joined_terms_find_nothing() -> None:
    service = FakeSearchService(no_evidence_queries=("구역 구토 메스꺼", "메스꺼"))
    question = replace(
        SYMPTOM_SEARCH,
        text="구역 구토 메스꺼",
        fallback_texts=("구역", "구토", "메스꺼"),
    )

    found = await SearchDocumentSearcher(service).search(question)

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

    await SearchDocumentSearcher(service).search(question)

    assert [r.query for r in service.requests] == ["두통 편두통"]
