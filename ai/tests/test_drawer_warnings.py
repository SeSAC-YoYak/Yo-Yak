"""SAF-02 약 서랍 경고 요약 (#165). 실제 DB·Neo4j 없이 가짜로 돈다. 품목기준코드는 가상 값이다."""

import asyncio
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.main import create_app
from app.retrieval import safety_data
from app.retrieval.dur_graph import ItemContraindicationResult
from app.retrieval.dur_graph import UncheckedItem as GraphUncheckedItem
from app.retrieval.safety_data import DurIngredient, RuleRemark
from app.routers.safety_check import get_drawer_warnings_service
from app.schemas.drawer_warnings import DrawerWarningsRequest
from app.services import drawer_warnings_service
from app.services.drawer_warnings_service import DrawerWarningsService
from tests.conftest import TEST_INTERNAL_KEY, make_settings
from tests.test_safety_check import (
    ACETAMINOPHEN,
    COLD,
    ITRA_ITEM,
    ITRACONAZOLE,
    SIMVA_ITEM,
    SIMVASTATIN,
    TYLENOL,
    A,
    B,
    C,
    FakeReader,
    ingredient,
    item,
    rule,
)

URL = "/ai/v1/drawer-warnings"
HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}
OLMESARTAN = DurIngredient("D000972", "올메사르탄", None)
OLMESARTAN_ESTER = DurIngredient("D000358", "올메사르탄메독소밀", None)


@pytest.fixture
def summarize(monkeypatch: pytest.MonkeyPatch) -> Any:
    def run(
        reader: FakeReader,
        medications: list[tuple[int, str]],
        graph: ItemContraindicationResult | None = None,
    ) -> dict[str, Any]:
        async def fake_graph(driver: Any, seqs: list[str]) -> Any:
            return graph or ItemContraindicationResult()

        monkeypatch.setattr(
            drawer_warnings_service, "find_contraindications_by_items", fake_graph
        )
        request = DrawerWarningsRequest.model_validate(
            {"medications": [{"medicationId": i, "itemSeq": s} for i, s in medications]}
        )
        service = DrawerWarningsService(reader, None)  # type: ignore[arg-type]
        data = asyncio.run(service.summarize(request))
        return data.model_dump(by_alias=True, mode="json")

    return run


def types_of(data: dict[str, Any]) -> dict[int, list[str]]:
    return {m["medicationId"]: m["warningTypes"] for m in data["byMedication"]}


def unchecked_of(data: dict[str, Any]) -> dict[int, list[str]]:
    return {m["medicationId"]: m["uncheckedChecks"] for m in data["byMedication"]}


def test_contraindication_pair_merges_rules_in_request_order(summarize: Any) -> None:
    # 규칙 방향(A → B)과 상관없이 먼저 보낸 약이 A다
    data = summarize(
        FakeReader(
            ITRA_ITEM,
            SIMVA_ITEM,
            remarks=(RuleRemark("D000762", "D000027", "횡문근융해증", "48시간 이내"),),
        ),
        [(32, B), (31, A)],
        ItemContraindicationResult((rule(), rule(reason="근병증", rule_id=2))),
    )
    assert data["contraindication"] == {
        "count": 1,
        "pairs": [
            {
                "medicationIdA": 32,
                "itemNameA": "약2",
                "medicationIdB": 31,
                "itemNameB": "약1",
                "reason": "횡문근융해증 / 48시간 이내\n근병증",
                "sourceName": "식약처 DUR 성분정보",
            }
        ],
    }
    assert types_of(data) == {32: ["CONTRAINDICATION"], 31: ["CONTRAINDICATION"]}


def test_mix_condition_is_applied(summarize: Any) -> None:
    graph = ItemContraindicationResult((rule(self_mix=("D000893",)),))
    data = summarize(FakeReader(ITRA_ITEM, SIMVA_ITEM), [(1, A), (2, B)], graph)
    assert data["contraindication"] == {"count": 0, "pairs": []}


def test_duplicate_group_lists_every_drug_with_ingredient(summarize: Any) -> None:
    third = item(C, ingredient("M7", "가", ACETAMINOPHEN))
    other = item("900000004", ingredient("M2", "나", SIMVASTATIN))
    data = summarize(
        FakeReader(TYLENOL, COLD, third, other),
        [(31, A), (32, "900000004"), (35, B), (36, C)],
    )
    assert data["duplicateIngredient"] == {
        "count": 1,
        "groups": [
            {
                "ingredientName": "아세트아미노펜",
                "medications": [
                    {"medicationId": 31, "itemName": "약1"},
                    {"medicationId": 35, "itemName": "약2"},
                    {"medicationId": 36, "itemName": "약3"},
                ],
            }
        ],
    }
    assert types_of(data) == {
        31: ["DUPLICATE_INGREDIENT"],
        32: [],
        35: ["DUPLICATE_INGREDIENT"],
        36: ["DUPLICATE_INGREDIENT"],
    }


def test_unlinked_ingredient_is_compared_by_mtral_code(summarize: Any) -> None:
    other = item(A, ingredient("M9", "비타민", amount=None))
    data = summarize(FakeReader(other, COLD), [(1, A), (2, B)])
    (group,) = data["duplicateIngredient"]["groups"]
    assert group["ingredientName"] == "비타민"


def test_ingredient_with_two_dur_codes_is_counted_once(summarize: Any) -> None:
    ester = ingredient("M1", "가", OLMESARTAN_ESTER, OLMESARTAN)
    data = summarize(
        FakeReader(item(A, ester), item(B, ester)),
        [(1, A), (2, B)],
    )
    assert data["duplicateIngredient"]["count"] == 1
    (group,) = data["duplicateIngredient"]["groups"]
    assert group["ingredientName"] == "올메사르탄메독소밀"


def test_ingredient_with_two_dur_codes_joins_drug_sharing_one(summarize: Any) -> None:
    ester = ingredient("M1", "가", OLMESARTAN_ESTER, OLMESARTAN)
    plain = item(C, ingredient("M2", "나", OLMESARTAN))
    data = summarize(
        FakeReader(item(A, ester), item(B, ester), plain),
        [(1, A), (2, B), (3, C)],
    )
    (group,) = data["duplicateIngredient"]["groups"]
    assert group["ingredientName"] == "올메사르탄"
    assert [m["medicationId"] for m in group["medications"]] == [1, 2, 3]


def test_same_drug_registered_twice(summarize: Any) -> None:
    # 같은 약이면 모든 성분이 겹치고, 상대 약과의 병용금기는 등록한 약마다 한 쌍이다
    data = summarize(
        FakeReader(ITRA_ITEM, SIMVA_ITEM),
        [(1, A), (2, B), (3, A)],
        ItemContraindicationResult((rule(),)),
    )
    (group,) = data["duplicateIngredient"]["groups"]
    assert group["ingredientName"] == "이트라코나졸"
    assert [m["medicationId"] for m in group["medications"]] == [1, 3]
    pairs = data["contraindication"]["pairs"]
    assert [(p["medicationIdA"], p["medicationIdB"]) for p in pairs] == [(1, 2), (3, 2)]
    assert types_of(data) == {
        1: ["DUPLICATE_INGREDIENT", "CONTRAINDICATION"],
        2: ["CONTRAINDICATION"],
        3: ["DUPLICATE_INGREDIENT", "CONTRAINDICATION"],
    }


def test_unchecked_drugs_do_not_stop_the_rest(
    summarize: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(safety_data, "load_pending_codes", lambda: {"MPENDING"})
    no_ingredient, not_found, unlinked, pending, not_in_graph = (
        f"90000001{n}" for n in range(5)
    )
    reader = FakeReader(
        TYLENOL,
        item(B, ingredient("M3", "가", ACETAMINOPHEN)),
        item(no_ingredient),
        item(unlinked, ingredient("M9", "비타민")),
        item(pending, ingredient("MPENDING", "보류", SIMVASTATIN)),
        item(not_in_graph, ingredient("M1", "나", ITRACONAZOLE)),
    )
    graph = ItemContraindicationResult(
        unchecked=(GraphUncheckedItem(not_in_graph, "DRUG_NOT_FOUND"),)
    )
    seqs = [A, B, no_ingredient, not_found, unlinked, pending, not_in_graph]
    data = summarize(reader, list(enumerate(seqs, start=1)), graph)
    assert data["uncheckedItems"] == [
        {"medicationId": 3, "itemSeq": no_ingredient, "reason": "NO_INGREDIENT_DATA"},
        {"medicationId": 4, "itemSeq": not_found, "reason": "DRUG_NOT_FOUND"},
        {"medicationId": 5, "itemSeq": unlinked, "reason": "NO_INGREDIENT_DATA"},
        {"medicationId": 6, "itemSeq": pending, "reason": "NO_INGREDIENT_DATA"},
        {"medicationId": 7, "itemSeq": not_in_graph, "reason": "NO_INGREDIENT_DATA"},
    ]
    assert data["duplicateIngredient"]["count"] == 1
    assert list(types_of(data)) == [1, 2, 3, 4, 5, 6, 7]
    # 확인하지 못한 약은 약 이름(uncheckedItems)과 항목(uncheckedChecks)을 모두 알린다
    every = ["DUPLICATE_INGREDIENT", "ALCOHOL", "CONTRAINDICATION"]
    assert data["uncheckedChecks"] == every
    assert unchecked_of(data) == {
        i: ["ALCOHOL"] if i in (1, 2) else every for i in range(1, 8)
    }


def test_single_unchecked_drug_has_no_duplicate_to_check(summarize: Any) -> None:
    data = summarize(FakeReader(), [(1, A)])
    assert [i["reason"] for i in data["uncheckedItems"]] == ["DRUG_NOT_FOUND"]
    assert data["uncheckedChecks"] == ["ALCOHOL", "CONTRAINDICATION"]
    assert unchecked_of(data) == {1: ["ALCOHOL", "CONTRAINDICATION"]}


def test_partially_linked_drug_marks_checks_unchecked(summarize: Any) -> None:
    # 전체에는 하나라도 있으면 넣고, 약별로는 그 약에만 넣는다
    data = summarize(FakeReader(ITRA_ITEM, COLD), [(1, A), (2, B)])
    every = ["DUPLICATE_INGREDIENT", "ALCOHOL", "CONTRAINDICATION"]
    assert data["uncheckedItems"] == []
    assert data["uncheckedChecks"] == every
    assert unchecked_of(data) == {1: ["ALCOHOL"], 2: every}


def test_same_name_with_unlinked_code_marks_duplicate_unchecked(summarize: Any) -> None:
    # 트라젠타정 + 트라케이듀오정: 둘 다 리나글립틴이지만 한쪽 M코드만 DUR과 이어진다
    linagliptin = DurIngredient("D000117", "리나글립틴", None)
    metformin = DurIngredient("D000718", "메트포르민", None)
    single = item(A, ingredient("M252996", "리나글립틴", linagliptin))
    combined = item(
        B,
        ingredient("M244179", "메트포르민염산염", metformin),
        ingredient("M268745", "리나글립틴"),
    )
    data = summarize(FakeReader(single, combined), [(1, A), (2, B)])
    assert data["duplicateIngredient"]["count"] == 0
    assert "DUPLICATE_INGREDIENT" in data["uncheckedChecks"]


def test_single_drug_has_no_duplicate_to_check(summarize: Any) -> None:
    data = summarize(FakeReader(COLD), [(1, B)])
    assert data["uncheckedChecks"] == ["ALCOHOL", "CONTRAINDICATION"]


def test_fully_linked_drugs_leave_only_alcohol_unchecked(summarize: Any) -> None:
    data = summarize(FakeReader(ITRA_ITEM, SIMVA_ITEM), [(1, A), (2, B)])
    assert data["uncheckedChecks"] == ["ALCOHOL"]


def test_log_has_only_counts(summarize: Any, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        summarize(
            FakeReader(ITRA_ITEM, SIMVA_ITEM),
            [(1, A), (2, B)],
            ItemContraindicationResult((rule(),)),
        )
    assert "약 서랍 경고 요약 완료" in caplog.text
    for value in (A, B, "D000762", "이트라코나졸", "약1", "CONTRAINDICATION"):
        assert value not in caplog.text


# --- 라우터 ---
@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    app.dependency_overrides[get_drawer_warnings_service] = lambda: (
        DrawerWarningsService(FakeReader(), None)  # type: ignore[arg-type]
    )
    with TestClient(app) as test_client:
        yield test_client


def test_router_empty_drawer(client: TestClient) -> None:
    response = client.post(URL, json={"medications": []}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "확인을 마쳤어요.",
        "data": {
            "duplicateIngredient": {"count": 0, "groups": []},
            "alcoholCaution": {"count": 0, "medications": []},
            "contraindication": {"count": 0, "pairs": []},
            "byMedication": [],
            "uncheckedItems": [],
            "uncheckedChecks": [],
            "notice": "참고 정보예요. 최종 판단은 약사에게 확인하세요.",
        },
    }


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"medications": [{"medicationId": 1, "itemSeq": "123"}]},
        {"medications": [{"itemSeq": A}]},
        {
            "medications": [
                {"medicationId": 1, "itemSeq": A},
                {"medicationId": 1, "itemSeq": B},
            ]
        },
    ],
)
def test_router_rejects_invalid_input(client: TestClient, body: dict) -> None:
    response = client.post(URL, json=body, headers=HEADERS)
    assert (response.status_code, response.json()["errorCode"]) == (
        400,
        "INVALID_INPUT",
    )


def test_router_needs_internal_key(client: TestClient) -> None:
    assert client.post(URL, json={"medications": []}).status_code == 401


@pytest.mark.parametrize("dependency", ["database", "neo4j"])
def test_router_is_503_when_dependency_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, dependency: str
) -> None:
    async def fake_graph(driver: Any, seqs: list[str]) -> ItemContraindicationResult:
        if dependency == "neo4j":
            raise DependencyUnavailableError("neo4j")
        return ItemContraindicationResult()

    class BrokenReader(FakeReader):
        def load_items(self, item_seqs: list[str]) -> Any:
            raise DependencyUnavailableError("database")

    reader = BrokenReader() if dependency == "database" else FakeReader()
    monkeypatch.setattr(
        drawer_warnings_service, "find_contraindications_by_items", fake_graph
    )
    client.app.dependency_overrides[get_drawer_warnings_service] = (  # type: ignore[attr-defined]
        lambda: DrawerWarningsService(reader, None)  # type: ignore[arg-type]
    )
    body = {"medications": [{"medicationId": 1, "itemSeq": A}]}
    response = client.post(URL, json=body, headers=HEADERS)
    assert (response.status_code, response.json()["errorCode"]) == (
        503,
        "AI_UNAVAILABLE",
    )
