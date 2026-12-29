"""SRC-01 POST /ai/v1/search. 서버 간 인증·입력 검증(400)·응답 형식(camelCase)·503을 확인한다."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.main import create_app
from app.retrieval.hybrid_search import HybridHit, HybridSearchResult
from app.retrieval.models import ChunkHit, SearchFilters, SearchType, SourceType
from tests.conftest import TEST_INTERNAL_KEY, make_settings

HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}

CHUNK = ChunkHit(
    chunk_id=10231,
    item_seq="202106092",
    item_name="타이레놀정500밀리그람(아세트아미노펜)",
    etc_otc="OTC",
    source_type=SourceType.EASY,
    section="효능",
    content="이 약은 두통, 치통, 발열 등에 사용합니다.",
    score=0.5,
)
RESULT = HybridSearchResult(
    search_type_used=SearchType.SYMPTOM,
    expanded_terms=("두통", "해열"),
    has_evidence=True,
    hits=(
        HybridHit(chunk=CHUNK, score=0.0328, keyword_score=0.007, vector_score=0.51),
    ),
)


class FakeHybridSearcher:
    def __init__(
        self, result: HybridSearchResult = RESULT, error: Exception | None = None
    ) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def search(
        self,
        text: str,
        filters: SearchFilters,
        top_k: int,
        search_type: SearchType,
        *,
        combination_filter: object = None,
    ) -> HybridSearchResult:
        assert combination_filter is None  # API로는 켤 수 없다
        self.calls.append(
            {
                "text": text,
                "filters": filters,
                "top_k": top_k,
                "search_type": search_type,
            }
        )
        if self.error:
            raise self.error
        return self.result


def make_client(searcher: FakeHybridSearcher | None) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    if searcher is not None:
        app.state.hybrid_searcher = searcher
    return TestClient(app, raise_server_exceptions=False)


def test_search_returns_camel_case_body() -> None:
    searcher = FakeHybridSearcher()
    body = {
        "query": "머리가 아프고 열이 나요",
        "searchType": "SYMPTOM",
        "filters": {
            "etcOtc": "OTC",
            "itemSeqs": [],
            "sections": ["효능"],
            "sourceTypes": ["EASY"],
        },
        "topK": 5,
        "useRerank": True,
    }
    response = make_client(searcher).post("/ai/v1/search", json=body, headers=HEADERS)

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["message"] == "검색을 마쳤어요."
    data = payload["data"]
    assert data["searchTypeUsed"] == "SYMPTOM"
    assert data["expandedTerms"] == ["두통", "해열"]
    assert data["hasEvidence"] is True
    assert data["results"] == [
        {
            "chunkId": 10231,
            "itemSeq": "202106092",
            "itemName": "타이레놀정500밀리그람(아세트아미노펜)",
            "etcOtc": "OTC",
            "sourceType": "EASY",
            "sourceName": "식약처 의약품개요정보(e약은요)",
            "section": "효능",
            "content": "이 약은 두통, 치통, 발열 등에 사용합니다.",
            "score": 0.0328,
            "keywordScore": 0.007,
            "vectorScore": 0.51,
            "rerankScore": None,
        }
    ]
    assert searcher.calls == [
        {
            "text": "머리가 아프고 열이 나요",
            "filters": SearchFilters(
                etc_otc="OTC", sections=("효능",), source_types=("EASY",)
            ),
            "top_k": 5,
            "search_type": SearchType.SYMPTOM,
        }
    ]


def test_defaults() -> None:
    searcher = FakeHybridSearcher()
    response = make_client(searcher).post(
        "/ai/v1/search", json={"query": "노바스크"}, headers=HEADERS
    )
    assert response.status_code == 200
    assert searcher.calls[0]["top_k"] == 5
    assert searcher.calls[0]["search_type"] is SearchType.AUTO
    assert searcher.calls[0]["filters"] == SearchFilters()


def test_no_evidence_is_200_with_empty_results() -> None:
    empty = HybridSearchResult(SearchType.AUTO, (), has_evidence=False, hits=())
    response = make_client(FakeHybridSearcher(result=empty)).post(
        "/ai/v1/search", json={"query": "그거 괜찮아요?"}, headers=HEADERS
    )
    assert response.status_code == 200
    assert response.json()["data"] == {
        "searchTypeUsed": "AUTO",
        "expandedTerms": [],
        "hasEvidence": False,
        "results": [],
    }


@pytest.mark.parametrize(
    "body",
    [
        {},  # query 없음
        {"query": ""},
        {"query": "   "},  # 공백만
        {"query": "가" * 501},
        {"query": "노바스크", "topK": 0},
        {"query": "노바스크", "topK": 21},
        {"query": "노바스크", "searchType": "VECTOR"},
        {"query": "노바스크", "filters": {"etcOtc": "BOTH"}},
        {"query": "노바스크", "filters": {"sections": ["보관"]}},
        {"query": "노바스크", "filters": {"sourceTypes": ["DUR"]}},
        {"query": "노바스크", "filters": {"itemSeqs": ["12345"]}},
    ],
)
def test_invalid_input_is_400(body: dict[str, Any]) -> None:
    searcher = FakeHybridSearcher()
    response = make_client(searcher).post("/ai/v1/search", json=body, headers=HEADERS)
    assert response.status_code == 400
    assert response.json()["errorCode"] == "INVALID_INPUT"
    assert searcher.calls == []


def test_query_of_500_chars_is_allowed() -> None:
    response = make_client(FakeHybridSearcher()).post(
        "/ai/v1/search", json={"query": "가" * 500}, headers=HEADERS
    )
    assert response.status_code == 200


def test_missing_internal_key_is_401() -> None:
    searcher = FakeHybridSearcher()
    response = make_client(searcher).post("/ai/v1/search", json={"query": "노바스크"})
    assert response.status_code == 401
    assert response.json()["errorCode"] == "INTERNAL_KEY_INVALID"
    assert searcher.calls == []


def test_db_failure_is_503() -> None:
    searcher = FakeHybridSearcher(error=DependencyUnavailableError("search"))
    response = make_client(searcher).post(
        "/ai/v1/search", json={"query": "노바스크"}, headers=HEADERS
    )
    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"
    assert response.json()["message"] == "잠시 후 다시 시도해 주세요."


def test_searcher_not_ready_is_503() -> None:
    response = make_client(None).post(
        "/ai/v1/search", json={"query": "노바스크"}, headers=HEADERS
    )
    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"
