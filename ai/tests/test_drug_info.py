"""DRG-01·DRG-02 서비스와 라우터. DB 대신 가짜 reader를 쓴다."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.main import create_app
from app.retrieval.drug_data import (
    CapacityRule,
    DosageRow,
    DrugDataReader,
    DrugDocs,
    DrugRow,
    IngredientRow,
)
from app.routers.drugs import get_drug_info_service
from app.services.drug_info_service import DrugInfoService
from tests.conftest import TEST_INTERNAL_KEY, make_settings

ITEM_SEQ = "202106092"
URL = f"/ai/v1/drugs/{ITEM_SEQ}"
HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}


def dosage(age_from: int | None, age_to: int | None, dose_max: str) -> DosageRow:
    return DosageRow(
        age_from,
        age_to,
        Decimal(1),
        Decimal(dose_max),
        "정",
        3,
        4,
        Decimal(8),
        "정",
        "UD_DOC",
        "원문",
    )


class FakeReader:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.etc_otc = "OTC"
        self.docs = DrugDocs(
            "허가 효능",
            "허가 용법",
            "허가 주의",
            has_easy=True,
            efcy="쉬운 효능",
            use_method="쉬운 용법",
            atpn_warn="경고",
            atpn="주의",
            intrc="상호작용",
            se="부작용",
            update_de=date(2026, 6, 29),
        )
        self.dosages = [dosage(None, None, "2"), dosage(8, 14, "1")]

    def load_drug(self, item_seq: str) -> DrugRow | None:
        if self.error:
            raise self.error
        if item_seq != ITEM_SEQ:
            return None
        return DrugRow(
            item_seq,
            "타이레놀정500밀리그람(아세트아미노펜)",
            None,
            self.etc_otc,
            None,
            None,
        )

    def load_docs(self, item_seq: str) -> DrugDocs:
        return self.docs

    def load_ingredients(self, item_seq: str) -> list[IngredientRow]:
        name = "아세트아미노펜"
        return [
            IngredientRow(
                "M1",
                name,
                Decimal(500),
                "밀리그램",
                ["D000147"],
                [name],
                Decimal(1),
                "정",
            )
        ]

    def load_dosages(self, item_seq: str) -> list[DosageRow]:
        return self.dosages

    def load_capacity_rules(self, codes: list[str]) -> list[CapacityRule]:
        assert codes == ["D000147"]
        text = "아세트아미노펜 4,000밀리그램"
        return [CapacityRule("D000147", False, [], "고형제/반고형제/액제", text)]


@pytest.fixture
def reader() -> FakeReader:
    return FakeReader()


@pytest.fixture
def client(reader: FakeReader) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    app.dependency_overrides[get_drug_info_service] = lambda: DrugInfoService(reader)
    with TestClient(app, headers=HEADERS, raise_server_exceptions=False) as test_client:
        yield test_client


def get_data(client: TestClient, url: str) -> dict:
    response = client.get(url)
    assert response.status_code == 200
    assert response.json()["message"] == "조회했어요."
    return response.json()["data"]


def test_otc_uses_easy_info(client: TestClient) -> None:
    data = get_data(client, URL)
    assert data["info"] == {
        "efficacy": "쉬운 효능",
        "usage": "쉬운 용법",
        "caution": "경고\n주의",
        "interaction": "상호작용",
        "sideEffect": "부작용",
    }
    assert data["source"] == {
        "sourceType": "EASY",
        "sourceName": "식약처 의약품개요정보(e약은요)",
        "updatedDate": "2026-06-29",
    }
    assert data["ingredients"] == [
        {
            "mtralCode": "M1",
            "durCodes": ["D000147"],
            "ingredientName": "아세트아미노펜",
            "activeAmount": 500,
            "saltAmount": 500,
            "itemNameAmount": 500,
            "unit": "mg",
            "perAmount": 1,
            "perUnit": "정",
        }
    ]


@pytest.mark.parametrize(("etc_otc", "has_easy"), [("ETC", True), ("OTC", False)])
def test_permit_document(
    client: TestClient, reader: FakeReader, etc_otc: str, has_easy: bool
) -> None:
    reader.etc_otc = etc_otc
    reader.docs = DrugDocs("허가 효능", "허가 용법", "", has_easy=has_easy)
    data = get_data(client, URL)
    assert data["source"]["sourceType"] == "PERMIT"
    assert data["info"]["usage"] == "허가 용법"
    assert data["info"]["caution"] is None


def test_fields_select_parts(client: TestClient) -> None:
    only_ingredients = get_data(client, f"{URL}?fields=ingredients")
    assert only_ingredients["info"] is None
    assert only_ingredients["source"] is None
    assert len(only_ingredients["ingredients"]) == 1
    assert get_data(client, f"{URL}?fields=info")["ingredients"] is None
    both = get_data(client, f"{URL}?fields=ingredients,%20info")
    assert both == get_data(client, URL)


def test_dosage_limits_without_age(client: TestClient) -> None:
    data = get_data(client, f"{URL}/dosage-limits")
    assert data["applied"] is None
    assert [r["doseMax"] for r in data["limits"]] == [2, 1]
    assert data["ingredientDailyMax"] == [
        {
            "ingredientName": "아세트아미노펜",
            "maxDailyQty": "아세트아미노펜 4,000밀리그램",
            "maxAmount": 4000,
            "maxUnit": "mg",
            "basis": "ACTIVE",
            "period": "DAY",
            "condition": None,
            "formName": "고형제/반고형제/액제",
            "sourceName": "식약처 DUR 성분정보(용량주의)",
        }
    ]


@pytest.mark.parametrize(
    ("age", "dose_max"), [(7, None), (8, 1), (14, 1), (15, None), (18, None), (19, 2)]
)
def test_applied_follows_age(
    client: TestClient, age: int, dose_max: int | None
) -> None:
    data = get_data(client, f"{URL}/dosage-limits?age={age}")
    assert (data["applied"] and data["applied"]["doseMax"]) == dose_max
    assert data["limits"] == []


@pytest.mark.parametrize("source", ["EASY_DOC", "EASY_CALCULATED"])
def test_easy_limit_sources(
    client: TestClient, reader: FakeReader, source: str
) -> None:
    reader.dosages = [replace(dosage(None, None, "2"), limit_source=source)]
    data = get_data(client, f"{URL}/dosage-limits?age=30")
    assert data["applied"]["limitSource"] == source


def test_no_dosage_rows(client: TestClient, reader: FakeReader) -> None:
    reader.dosages = []
    data = get_data(client, f"{URL}/dosage-limits?age=30")
    assert (data["applied"], data["limits"]) == (None, [])


@pytest.mark.parametrize(
    "path",
    [
        "12345",
        "12345678a",
        f"{ITEM_SEQ}?fields=price",
        "12345/dosage-limits",
        f"{ITEM_SEQ}/dosage-limits?age=-1",
        f"{ITEM_SEQ}/dosage-limits?age=abc",
    ],
)
def test_invalid_input(client: TestClient, path: str) -> None:
    response = client.get(f"/ai/v1/drugs/{path}")
    assert response.status_code == 400
    assert response.json()["errorCode"] == "INVALID_INPUT"


@pytest.mark.parametrize("suffix", ["", "/dosage-limits"])
def test_unknown_drug(client: TestClient, suffix: str) -> None:
    response = client.get(f"/ai/v1/drugs/999999999{suffix}")
    assert response.status_code == 404
    assert response.json()["errorCode"] == "DRUG_NOT_FOUND"


@pytest.mark.parametrize("suffix", ["", "/dosage-limits"])
def test_database_failure(client: TestClient, reader: FakeReader, suffix: str) -> None:
    reader.error = DependencyUnavailableError("database")
    response = client.get(URL + suffix)
    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"


@pytest.mark.parametrize("suffix", ["", "/dosage-limits"])
def test_requires_internal_key(client: TestClient, suffix: str) -> None:
    response = client.get(URL + suffix, headers={"X-Internal-Api-Key": "wrong"})
    assert response.status_code == 401


def test_search_path_is_not_read_as_item_seq(client: TestClient) -> None:
    # DB가 없어 503이면 이름 검색 라우트로 간 것이다. 품목기준코드로 읽으면 400이다
    assert client.get("/ai/v1/drugs/search?q=타이레놀").status_code == 503


def test_reader_hides_database_error() -> None:
    class BrokenPool:
        def connection(self) -> None:
            raise psycopg.OperationalError("host=secret")

    with pytest.raises(DependencyUnavailableError):
        DrugDataReader(BrokenPool()).load_drug(ITEM_SEQ)
