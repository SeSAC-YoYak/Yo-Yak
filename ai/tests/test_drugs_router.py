"""REG-10 GET /ai/v1/drugs/search. 서버 간 인증·입력 검증(400)·응답 형식(camelCase)·503을 확인한다."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.main import create_app
from app.routers.drugs import get_drug_search_service
from app.schemas.drug_search import DrugSearchData, DrugSearchItem, DrugSearchType
from tests.conftest import TEST_INTERNAL_KEY, make_settings

URL = "/ai/v1/drugs/search"
HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}


class FakeService:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls: list[tuple[str, DrugSearchType, int]] = []

    async def search(
        self, query: str, search_type: DrugSearchType, limit: int
    ) -> DrugSearchData:
        self.calls.append((query, search_type, limit))
        if self.error:
            raise self.error
        return DrugSearchData(
            query=query,
            is_corrected=True,
            corrected_query="타이레놀",
            results=[
                DrugSearchItem(
                    item_seq="200000004",
                    item_name="타이레놀정500밀리그람(아세트아미노펜)",
                    entp_name=None,
                    etc_otc="OTC",
                    ingredient_names=["아세트아미노펜"],
                    similarity=0.14,
                )
            ],
        )


@pytest.fixture
def service() -> FakeService:
    return FakeService()


@pytest.fixture
def client(service: FakeService) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    app.dependency_overrides[get_drug_search_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client


def test_response_shape_and_defaults(client: TestClient, service: FakeService) -> None:
    response = client.get(URL, params={"q": " 타이래놀 "}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "검색했어요.",
        "data": {
            "query": "타이래놀",
            "isCorrected": True,
            "correctedQuery": "타이레놀",
            "results": [
                {
                    "itemSeq": "200000004",
                    "itemName": "타이레놀정500밀리그람(아세트아미노펜)",
                    "entpName": None,
                    "etcOtc": "OTC",
                    "ingredientNames": ["아세트아미노펜"],
                    "similarity": 0.14,
                }
            ],
        },
    }
    assert service.calls == [("타이래놀", DrugSearchType.OTC, 10)]


def test_type_and_limit_are_passed(client: TestClient, service: FakeService) -> None:
    params = {"q": "가" * 50, "type": "ALL", "limit": 20}
    assert client.get(URL, params=params, headers=HEADERS).status_code == 200
    assert service.calls == [("가" * 50, DrugSearchType.ALL, 20)]


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": ""},
        {"q": "   "},
        {"q": "가" * 51},
        {"q": "\0"},
        {"q": "타\0이"},
        {"q": "타이레놀\x07"},
        {"q": "타이\x7f레놀"},
        {"q": "타이레놀", "type": "ETC"},
        {"q": "타이레놀", "limit": 0},
        {"q": "타이레놀", "limit": 21},
    ],
)
def test_invalid_input(
    client: TestClient, service: FakeService, params: dict[str, Any]
) -> None:
    response = client.get(URL, params=params, headers=HEADERS)
    assert response.status_code == 400
    assert response.json()["errorCode"] == "INVALID_INPUT"
    assert service.calls == []


@pytest.mark.parametrize("query", ["타이레놀\t정", "타이레놀\n정", "5%포도당", "A·B-C"])
def test_ordinary_characters_are_allowed(
    client: TestClient, service: FakeService, query: str
) -> None:
    assert client.get(URL, params={"q": query}, headers=HEADERS).status_code == 200
    assert service.calls[0][0] == query


def test_internal_key_required(client: TestClient, service: FakeService) -> None:
    response = client.get(URL, params={"q": "타이레놀"})
    assert response.status_code == 401
    assert response.json()["errorCode"] == "INTERNAL_KEY_INVALID"
    assert service.calls == []


def test_db_failure_is_503(client: TestClient, service: FakeService) -> None:
    service.error = DependencyUnavailableError("database")
    response = client.get(URL, params={"q": "타이레놀"}, headers=HEADERS)
    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"


def test_without_db_setting_is_503(client: TestClient) -> None:
    # conftest가 DATABASE_URL을 비워 둔다. 검색기(Kiwi) 준비와는 상관없이 풀만 본다
    client.app.dependency_overrides.pop(get_drug_search_service)  # type: ignore[attr-defined]
    response = client.get(URL, params={"q": "타이레놀"}, headers=HEADERS)
    assert response.status_code == 503
