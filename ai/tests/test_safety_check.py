"""SAF-01 등록 전 안전 확인 (#86). 실제 DB·Neo4j 없이 가짜로 돈다. 품목기준코드는 가상 값이다."""

import asyncio
import logging
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any, Self

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.main import create_app
from app.retrieval import safety_data
from app.retrieval.dur_graph import (
    Contraindication,
    ItemContraindication,
    ItemContraindicationResult,
)
from app.retrieval.dur_graph import UncheckedItem as GraphUncheckedItem
from app.retrieval.safety_data import (
    CautionRule,
    DurIngredient,
    ItemIngredient,
    RuleRemark,
    SafetyDataReader,
    SafetyItem,
    load_pending_codes,
)
from app.routers.safety_check import get_safety_check_service
from app.schemas.chat import Profile
from app.schemas.safety_check import SafetyCheckRequest, SafetyCheckType
from app.services import safety_check_service
from app.services.safety_check_service import SafetyCheckService, find_unchecked_checks
from tests.conftest import TEST_INTERNAL_KEY, make_settings

URL = "/ai/v1/safety-check"
HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}
NSAID = "비스테로이드성 소염제"

SIMVASTATIN = DurIngredient("D000027", "심바스타틴", None)
ITRACONAZOLE = DurIngredient("D000762", "이트라코나졸", None)
ACETAMINOPHEN = DurIngredient("D000893", "아세트아미노펜", "아닐리드계 해열진통제")
ASPIRIN = DurIngredient("D000452", "아스피린", NSAID)
IBUPROFEN = DurIngredient("D000363", "이부프로펜", NSAID)


def ingredient(
    mtral: str, name: str, *durs: DurIngredient, amount: str | None = "10.0000"
) -> ItemIngredient:
    value = Decimal(amount) if amount else None
    return ItemIngredient(mtral, name, value, "밀리그램", durs)


def item(
    seq: str,
    *ingredients: ItemIngredient,
    atc: str | None = "A01",
    permit: str = "정상",
) -> SafetyItem:
    return SafetyItem(seq, f"약{seq[-1]}", atc, permit, ingredients)


A = "900000001"
B = "900000002"
C = "900000003"


class FakeReader:
    def __init__(
        self,
        *items: SafetyItem,
        remarks: tuple[RuleRemark, ...] = (),
        cautions: tuple[CautionRule, ...] = (),
    ) -> None:
        self.items = {i.item_seq: i for i in items}
        self.remarks = remarks
        self.cautions = cautions

    def load_items(self, item_seqs: list[str]) -> dict[str, SafetyItem]:
        return {s: self.items[s] for s in item_seqs if s in self.items}

    def load_series(self, codes: list[str]) -> dict[str, str]:
        return {code: NSAID for code in codes if code in ("D000452", "D000363")}

    def load_remarks(self, rule_ids: list[int]) -> list[RuleRemark]:
        return list(self.remarks) if rule_ids else []

    def load_cautions(self, codes: list[str]) -> list[CautionRule]:
        return [r for r in self.cautions if r.ingredient_code in codes]


def rule(
    seq: str = A,
    related: str = B,
    self_mix: tuple[str, ...] = (),
    partner_mix: tuple[str, ...] = (),
    reason: str | None = "횡문근융해증",
    rule_id: int = 1,
) -> ItemContraindication:
    return ItemContraindication(
        seq,
        None,
        related,
        None,
        Contraindication(
            rule_id,
            "D000762",
            "이트라코나졸",
            "D000027",
            "심바스타틴",
            self_mix,
            partner_mix,
            reason,
        ),
    )


@pytest.fixture
def check(monkeypatch: pytest.MonkeyPatch) -> Any:
    async def run_async(
        reader: FakeReader,
        candidates: list[str],
        current: list[str] | None = None,
        graph: ItemContraindicationResult | None = None,
        **body: Any,
    ) -> dict[str, Any]:
        async def fake_graph(driver: Any, seqs: list[str]) -> Any:
            return graph or ItemContraindicationResult()

        monkeypatch.setattr(
            safety_check_service, "find_contraindications_by_items", fake_graph
        )
        request = SafetyCheckRequest.model_validate(
            {
                "profile": {},
                "candidateItemSeqs": candidates,
                "currentItemSeqs": current or [],
                **body,
            }
        )
        service = SafetyCheckService(reader, None)  # type: ignore[arg-type]
        return (await service.check(request)).model_dump(by_alias=True, mode="json")

    def run(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return asyncio.run(run_async(*args, **kwargs))

    return run


ITRA_ITEM = item(A, ingredient("M1", "이트라코나졸", ITRACONAZOLE))
SIMVA_ITEM = item(B, ingredient("M2", "심바스타틴", SIMVASTATIN))
TYLENOL = item(A, ingredient("M3", "아세트아미노펜", ACETAMINOPHEN, amount="500.0000"))
COLD = item(
    B,
    ingredient("M3", "아세트아미노펜", ACETAMINOPHEN, amount="162.5000"),
    ingredient("M9", "비타민", amount=None),
)


@pytest.mark.parametrize(
    ("candidate", "current", "related"), [(A, B, "약2"), (B, A, "약1")]
)
def test_contraindication_is_attached_to_candidate_in_both_directions(
    check: Any, candidate: str, current: str, related: str
) -> None:
    data = check(
        FakeReader(ITRA_ITEM, SIMVA_ITEM),
        [candidate],
        [current],
        ItemContraindicationResult((rule(),)),
    )
    assert data["hasWarning"] is True
    (result,) = data["results"]
    (warning,) = result["warnings"]
    assert (result["itemSeq"], result["checked"]) == (candidate, True)
    assert warning["warningType"] == "CONTRAINDICATION"
    assert (warning["relatedItemSeq"], warning["relatedItemName"]) == (current, related)
    assert warning["ingredientNames"] == ["이트라코나졸", "심바스타틴"]
    assert warning["evidence"] == {
        "sourceType": "DUR_INGREDIENT",
        "sourceName": "식약처 DUR 성분정보",
        "text": "횡문근융해증",
    }


def test_candidates_are_compared_with_each_other(check: Any) -> None:
    data = check(
        FakeReader(ITRA_ITEM, SIMVA_ITEM),
        [A, B],
        graph=ItemContraindicationResult((rule(),)),
    )
    assert [len(r["warnings"]) for r in data["results"]] == [1, 1]


def test_warnings_between_current_drugs_are_not_sent(check: Any) -> None:
    other = item(C, ingredient("M4", "다른성분", ACETAMINOPHEN))
    data = check(
        FakeReader(ITRA_ITEM, SIMVA_ITEM, other),
        [C],
        [A, B],
        ItemContraindicationResult((rule(),)),
    )
    assert data["hasWarning"] is False


@pytest.mark.parametrize(
    ("self_mix", "partner_mix", "expected"),
    [
        (("D000893",), (), 0),
        (("D000363",), (), 1),
        (("D000363", "D000893"), (), 0),  # 조건 성분이 일부만 있으면 해당하지 않는다
        ((), ("D000893",), 1),
        (("D000363",), ("D000452",), 0),
    ],
)
def test_mix_condition_needs_every_ingredient(
    check: Any, self_mix: tuple[str, ...], partner_mix: tuple[str, ...], expected: int
) -> None:
    first = item(
        A, ingredient("M1", "가", ITRACONAZOLE), ingredient("M5", "나", IBUPROFEN)
    )
    second = item(
        B, ingredient("M2", "다", SIMVASTATIN), ingredient("M3", "라", ACETAMINOPHEN)
    )
    data = check(
        FakeReader(first, second),
        [A],
        [B],
        ItemContraindicationResult((rule(self_mix=self_mix, partner_mix=partner_mix),)),
    )
    assert len(data["results"][0]["warnings"]) == expected


@pytest.mark.parametrize("is_reversed", [False, True])
@pytest.mark.parametrize("has_caffeine", [True, False])
def test_mix_condition_matches_anhydrous_caffeine(
    check: Any, is_reversed: bool, has_caffeine: bool
) -> None:
    # 크래밍정(에르고타민·카페인무수물) ↔ 클래리트로마이신. 규칙 조건의 카페인무수물은 D001266,
    # 약의 카페인무수물은 카페인(D000852)으로 이어진다. 규칙은 어느 방향으로든 적혀 있다
    ergotamine = ingredient("M1", "가", DurIngredient("D000747", "에르고타민", None))
    caffeine = ingredient("M2", "나", DurIngredient("D000852", "카페인", None))
    cramming = item(A, ergotamine, *([caffeine] if has_caffeine else []))
    clarithromycin = item(
        B, ingredient("M3", "다", DurIngredient("D000373", "클래리트로마이신", None))
    )
    mix = ("D001266",)
    found = rule(B, A, partner_mix=mix) if is_reversed else rule(A, B, self_mix=mix)
    data = check(
        FakeReader(cramming, clarithromycin),
        [B],
        [A],
        ItemContraindicationResult((found,)),
    )
    assert data["hasWarning"] is has_caffeine


def test_mix_condition_is_not_met_by_ingredient_of_other_drug(check: Any) -> None:
    # 에르고타민 단일제 ↔ 카페인무수물이 든 약. 조건 성분은 규칙이 가리키는 약에 있어야 한다
    caffeine = ingredient("M2", "나", DurIngredient("D000852", "카페인", None))
    single = item(
        A, ingredient("M1", "가", DurIngredient("D000747", "에르고타민", None))
    )
    partner = item(
        B,
        ingredient("M3", "다", DurIngredient("D000373", "클래리트로마이신", None)),
        caffeine,
    )
    data = check(
        FakeReader(single, partner),
        [B],
        [A],
        ItemContraindicationResult((rule(A, B, self_mix=("D001266",)),)),
    )
    assert data["hasWarning"] is False


def test_rules_of_same_pair_are_merged_and_remark_is_shown(check: Any) -> None:
    remarks = (
        RuleRemark("D000762", "D000027", "횡문근융해증", "48시간 이내 병용금기"),
        # 다시 적재해 id가 다른 규칙을 가리키게 된 행은 쓰지 않는다
        RuleRemark("D000001", "D000002", "횡문근융해증", "다른 규칙"),
    )
    data = check(
        FakeReader(ITRA_ITEM, SIMVA_ITEM, remarks=remarks),
        [A],
        [B],
        ItemContraindicationResult((rule(), rule(reason="근병증", rule_id=2))),
    )
    (warning,) = data["results"][0]["warnings"]
    assert warning["evidence"]["text"] == "횡문근융해증 / 48시간 이내 병용금기\n근병증"


def test_duplicate_ingredient_message_and_evidence(check: Any) -> None:
    data = check(FakeReader(TYLENOL, COLD), [B], [A])
    (warning,) = data["results"][0]["warnings"]
    assert warning["warningType"] == "DUPLICATE_INGREDIENT"
    assert warning["message"] == (
        "지금 드시는 약(약1)과 같은 성분(아세트아미노펜)이 들어 있어요. "
        "약사에게 확인하세요."
    )
    assert warning["evidence"]["text"] == "아세트아미노펜 162.5mg"


def test_duplicate_of_unlinked_ingredient_is_found(check: Any) -> None:
    other = item(
        A, ingredient("M1", "가", ITRACONAZOLE), ingredient("M9", "비타민", amount=None)
    )
    data = check(FakeReader(other, COLD), [A, B])
    warning = data["results"][0]["warnings"][0]
    assert warning["ingredientNames"] == ["비타민"]
    assert warning["message"].startswith("함께 등록하는 약(약2)과")
    assert warning["evidence"]["text"] == "비타민"


@pytest.mark.parametrize(
    ("candidates", "current", "count"), [([A], [A], 1), ([A, A], [], 1), ([A], [], 0)]
)
def test_same_product_is_duplicate(
    check: Any, candidates: list[str], current: list[str], count: int
) -> None:
    data = check(FakeReader(TYLENOL), candidates, current)
    (result,) = data["results"]
    assert len(result["warnings"]) == count
    if count:
        assert result["warnings"][0]["relatedItemSeq"] == A
        assert result["warnings"][0]["evidence"]["text"] == "아세트아미노펜 500mg"


def allergy(name: str, code: str | None = None, atc: str | None = None) -> dict:
    drug_allergy = {"inputName": name, "ingredientCode": code, "atcCode": atc}
    return {"profile": {"drugAllergies": [drug_allergy]}}


@pytest.mark.parametrize(
    ("dur", "atc", "profile", "expected"),
    [
        (ASPIRIN, "N02BA01", allergy("소염진통제", "D000452"), "ALLERGY_INGREDIENT"),
        (IBUPROFEN, "M01AE01", allergy("소염진통제", "D000452"), "ALLERGY_CLASS"),
        (ACETAMINOPHEN, "N02BE01", allergy("소염진통제", "D000452"), None),
        (SIMVASTATIN, "J01CA04", allergy("페니실린계", atc="J01C"), "ALLERGY_CLASS"),
        (SIMVASTATIN, "J01DB01", allergy("페니실린계", atc="J01C"), "ALLERGY_CLASS"),
        (SIMVASTATIN, "J01CA04", allergy("세팔로스포린계", atc="J01D"), None),
        (SIMVASTATIN, "J01CA04", allergy("빈 값", atc=""), None),
    ],
)
def test_allergy_rules(
    check: Any, dur: DurIngredient, atc: str, profile: dict, expected: str | None
) -> None:
    drug = item(A, ingredient("M1", dur.name, dur), atc=atc)
    data = check(FakeReader(drug), [A], **profile)
    types = [w["warningType"] for w in data["results"][0]["warnings"]]
    assert types == ([expected] if expected else [])


def test_unchecked_items(check: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    pending = item(
        "900000004",
        ingredient("M1", "가", ITRACONAZOLE),
        ingredient("MPENDING", "보류", SIMVASTATIN),
    )
    monkeypatch.setattr(safety_data, "load_pending_codes", lambda: {"MPENDING"})
    reader = FakeReader(
        item(A),
        item(B, ingredient("M9", "비타민")),
        pending,
        item("900000005", ingredient("M2", "나", SIMVASTATIN)),
        TYLENOL_OK := item("900000006", ingredient("M3", "다", ACETAMINOPHEN)),
    )
    graph = ItemContraindicationResult(
        unchecked=(GraphUncheckedItem("900000005", "DRUG_NOT_FOUND"),)
    )
    candidates = [A, B, C, "900000004", TYLENOL_OK.item_seq]
    data = check(reader, candidates, ["900000005"], graph)
    assert {u["itemSeq"]: u["reason"] for u in data["uncheckedItems"]} == {
        A: "NO_INGREDIENT_DATA",
        C: "DRUG_NOT_FOUND",
        "900000004": "NO_INGREDIENT_DATA",
        "900000005": "NO_INGREDIENT_DATA",
    }
    checked = [r["checked"] for r in data["results"]]
    assert checked == [False, True, False, False, True]
    assert data["results"][2]["itemName"] is None


@pytest.mark.parametrize(
    "ingredients",
    [
        [ingredient("MPENDING", "보류")],
        # 연결된 성분이 함께 있어도 '일부만 확인'으로 허용하지 않는다
        [ingredient("MPENDING", "보류"), ingredient("M3", "가", ACETAMINOPHEN)],
        # 같은 M코드가 다른 D코드와는 이미 연결된 경우
        [ingredient("MPENDING", "보류", SIMVASTATIN)],
    ],
)
def test_pending_ingredient_blocks_before_partial_notice(
    check: Any, monkeypatch: pytest.MonkeyPatch, ingredients: list[ItemIngredient]
) -> None:
    monkeypatch.setattr(safety_data, "load_pending_codes", lambda: {"MPENDING"})
    data = check(FakeReader(item(A, *ingredients)), [A])
    assert data["uncheckedItems"] == [{"itemSeq": A, "reason": "NO_INGREDIENT_DATA"}]
    (result,) = data["results"]
    assert (result["checked"], result["notices"]) == (False, [])


def test_partially_linked_drug_is_allowed_with_notice(check: Any) -> None:
    data = check(FakeReader(COLD), [B])
    assert data["uncheckedItems"] == []
    assert data["hasWarning"] is False
    (result,) = data["results"]
    assert result["checked"] is True
    assert result["notices"] == [
        {
            "noticeType": "PARTIALLY_CHECKED",
            "message": (
                "일부 성분(비타민)은 함께 먹으면 안 되는 약이 있는지 "
                "확인하지 못했어요. 약사에게 확인하세요."
            ),
            "ingredientNames": ["비타민"],
        }
    ]


def test_unlinked_drug_is_allowed_with_its_own_message(check: Any) -> None:
    drug = item(A, ingredient("M8", "레바미피드"))
    data = check(FakeReader(drug, COLD), [A], [B])
    assert data["uncheckedItems"] == []
    (result,) = data["results"]
    assert result["checked"] is True
    assert result["notices"] == [
        {
            "noticeType": "PARTIALLY_CHECKED",
            "message": (
                "이 약은 함께 먹으면 안 되는 약이 있는지 확인하지 못했어요. "
                "약사에게 확인하세요."
            ),
            "ingredientNames": ["레바미피드"],
        }
    ]


CURRENT_NOTICE = {
    "noticeType": "CURRENT_DRUG_PARTIALLY_CHECKED",
    "message": (
        "지금 드시는 약(약2)과 함께 먹으면 안 되는지 모두 확인하지는 못했어요. "
        "약사에게 확인하세요."
    ),
    "ingredientNames": None,
}


@pytest.mark.parametrize(
    "current",
    [
        item(B, ingredient("M8", "레바미피드")),  # 하나도 연결되지 않음
        item(B, ingredient("M8", "레바미피드"), ingredient("M2", "나", SIMVASTATIN)),
    ],
)
def test_partially_checked_current_drug_is_noticed(
    check: Any, current: SafetyItem
) -> None:
    data = check(FakeReader(TYLENOL, current), [A], [B])
    assert data["uncheckedItems"] == []
    assert data["hasWarning"] is False
    assert data["results"][0]["notices"] == [CURRENT_NOTICE]


def test_current_drug_names_are_shortened(check: Any) -> None:
    seqs = [f"90000001{n}" for n in range(5)]
    current = [item(seq, ingredient("M8", "레바미피드")) for seq in seqs]
    data = check(FakeReader(TYLENOL, *current), [A], seqs)
    (notice,) = data["results"][0]["notices"]
    assert "지금 드시는 약(약0, 약1, 약2 외 2개)과" in notice["message"]


def test_current_drug_notice_is_not_repeated(
    check: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    unlinked = item(B, ingredient("M8", "레바미피드"))
    # 모두 연결된 약
    assert (
        check(FakeReader(ITRA_ITEM, SIMVA_ITEM), [A], [B])["results"][0]["notices"]
        == []
    )
    # 후보로도 온 약은 자기 안내로 알린다
    both = check(FakeReader(TYLENOL, unlinked), [A, B], [B])
    types = [[n["noticeType"] for n in r["notices"]] for r in both["results"]]
    assert types == [[], ["PARTIALLY_CHECKED"]]
    # 확인하지 못한 약은 uncheckedItems로 알린다
    monkeypatch.setattr(safety_data, "load_pending_codes", lambda: {"M8"})
    pending = check(FakeReader(TYLENOL, unlinked), [A], [B])
    assert [u["itemSeq"] for u in pending["uncheckedItems"]] == [B]
    assert pending["results"][0]["notices"] == []


def test_unlinked_ingredient_leaves_nsaid_allergy_unchecked(check: Any) -> None:
    drug = item(A, ingredient("M8", "레바미피드"))
    nsaid = check(FakeReader(drug), [A], **allergy("소염진통제", "D000452"))
    assert "ALLERGY" in nsaid["uncheckedChecks"]
    penicillin = check(FakeReader(drug), [A], **allergy("페니실린계", atc="J01C"))
    assert "ALLERGY" not in penicillin["uncheckedChecks"]


def test_long_notice_is_shortened_and_comes_before_permit_notice(check: Any) -> None:
    unlinked = [ingredient(f"MX{n}", name) for n, name in enumerate("가나다라마")]
    linked = ingredient("M3", "아세트아미노펜", ACETAMINOPHEN)
    data = check(FakeReader(item(A, linked, *unlinked, permit="취하")), [A])
    partial, ended = data["results"][0]["notices"]
    assert "일부 성분(가, 나, 다 외 2개)은" in partial["message"]
    assert partial["ingredientNames"] == list("가나다라마")
    assert ended == {
        "noticeType": "PERMIT_ENDED",
        "message": "지금은 허가가 끝난 약이에요. 약사에게 확인하세요.",
        "ingredientNames": None,
    }


def test_missing_atc_leaves_class_allergy_unchecked(check: Any) -> None:
    drug = item(A, ingredient("M3", "가", ACETAMINOPHEN), atc=None)
    penicillin = check(FakeReader(drug), [A], **allergy("페니실린계", atc="J01C"))
    assert "ALLERGY" in penicillin["uncheckedChecks"]
    nsaid = check(FakeReader(drug), [A], **allergy("소염진통제", "D000452"))
    assert "ALLERGY" not in nsaid["uncheckedChecks"]


def test_only_requested_checks_run(check: Any) -> None:
    data = check(FakeReader(TYLENOL, COLD), [B], [A], checks=["CONTRAINDICATION"])
    assert data["hasWarning"] is False
    assert data["uncheckedChecks"] == []


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        ({"birthDate": "1990-01-01"}, []),
        ({}, ["AGE", "ELDERLY"]),
        ({"birthDate": "1954-03-02", "isPregnant": True}, []),
        (
            {
                "birthDate": "1990-01-01",
                "isPregnant": True,
                "isLactating": True,
                "diseaseCodes": ["HYPERTENSION"],
                "drugAllergies": [{"inputName": "모름"}],
            },
            ["ALLERGY", "DISEASE", "LACTATION"],
        ),
    ],
)
def test_unchecked_checks_lists_only_what_applies(
    profile: dict[str, Any], expected: list[str]
) -> None:
    found = find_unchecked_checks(
        frozenset(SafetyCheckType),
        Profile.model_validate(profile),
        [],
        today=date(2026, 12, 28),
    )
    assert found == expected


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        ({"birthDate": "1990-01-01"}, ["AGE"]),
        ({"birthDate": "1961-12-28"}, ["AGE", "ELDERLY"]),
        ({"birthDate": "1961-12-29"}, ["AGE"]),
        ({"birthDate": "1990-01-01", "isPregnant": True}, ["AGE", "PREGNANCY"]),
    ],
)
def test_unlinked_ingredient_leaves_personal_checks_unchecked(
    profile: dict[str, Any], expected: list[str]
) -> None:
    found = find_unchecked_checks(
        frozenset(SafetyCheckType),
        Profile.model_validate(profile),
        [item(A, ingredient("M1", "가"))],
        today=date(2026, 12, 28),
    )
    assert found == expected


def test_log_has_no_drug_or_health_values(
    check: Any, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        check(FakeReader(TYLENOL, COLD), [B], [A], **allergy("소염", "D000452"))
    assert "안전 확인 완료" in caplog.text
    for value in (A, B, "약1", "아세트아미노펜", "D000452", "소염", "DUPLICATE"):
        assert value not in caplog.text


# --- DB 조회 ---
class FakePool:
    def __init__(self, rows: list[tuple] | None = None) -> None:
        self.rows = rows

    def connection(self) -> "FakePool":
        if self.rows is None:
            raise psycopg.OperationalError("secret")
        return self

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None: ...

    def execute(self, sql: str, params: tuple) -> "FakePool":
        return self

    def fetchall(self) -> list[tuple]:
        return self.rows or []


def test_load_items_groups_rows() -> None:
    drug = (A, "약1", "A01", "정상")
    rows = [
        (*drug, "M1", "성분1", Decimal("5.0000"), "mg", "D1", "가", None),
        (*drug, "M1", "성분1", Decimal("5.0000"), "mg", "D2", "나", "계열"),
        (*drug, "M2", "성분2", None, None, None, None, None),
        (B, "약2", None, None, *([None] * 7)),
    ]
    items = SafetyDataReader(FakePool(rows)).load_items([A, B])  # type: ignore[arg-type]
    assert list(items[A].dur_ingredients) == ["D1", "D2"]
    assert [i.amount_text for i in items[A].ingredients] == ["성분1 5mg", "성분2"]
    assert items[A].unlinked_names == ["성분2"]
    assert items[B].ingredients == ()


def test_db_failure_becomes_unavailable() -> None:
    with pytest.raises(DependencyUnavailableError):
        SafetyDataReader(FakePool()).load_items([A])  # type: ignore[arg-type]


def test_amount_is_not_written_as_exponent() -> None:
    assert ingredient("M", "가", amount="100.0000").amount_text == "가 100mg"


def test_rejected_link_is_not_pending(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "extra.csv"
    file.write_text(
        "mtral_code,review_status\nM1,REJECTED\nM2,REJECTED\nM2,PENDING\n"
        "M3,AUTO\nM4,APPROVED\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(safety_data, "EXTRA_MAP_FILE", file)
    load_pending_codes.cache_clear()
    try:
        assert load_pending_codes() == {"M2"}
    finally:
        load_pending_codes.cache_clear()


def test_pending_codes_come_from_mapping_table() -> None:
    codes = load_pending_codes()
    assert "M283736" in codes  # 메틸프레드니솔론아세포네이트(미분화), 보류
    assert "M283212" not in codes  # 승인


# --- 라우터 ---
@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    app.dependency_overrides[get_safety_check_service] = lambda: SafetyCheckService(
        FakeReader(TYLENOL),  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
    )
    with TestClient(app) as test_client:
        yield test_client


def test_router_response_shape(client: TestClient) -> None:
    body = {"profile": {"birthDate": "1990-01-01"}, "candidateItemSeqs": [A]}
    response = client.post(URL, json=body, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "확인을 마쳤어요.",
        "data": {
            "hasWarning": False,
            "results": [
                {
                    "itemSeq": A,
                    "itemName": "약1",
                    "checked": True,
                    "warnings": [],
                    "notices": [],
                }
            ],
            "uncheckedItems": [],
            "uncheckedChecks": [],
            "notice": "참고 정보예요. 최종 판단은 약사에게 확인하세요.",
        },
    }


@pytest.mark.parametrize(
    "body",
    [
        {"profile": {}, "candidateItemSeqs": []},
        {"profile": {}, "candidateItemSeqs": ["123"]},
        {"profile": {}, "candidateItemSeqs": [A], "currentItemSeqs": ["abc"]},
        {"profile": {}, "candidateItemSeqs": [A], "checks": ["UNKNOWN"]},
        {"candidateItemSeqs": [A]},
    ],
)
def test_router_rejects_invalid_input(client: TestClient, body: dict) -> None:
    response = client.post(URL, json=body, headers=HEADERS)
    assert (response.status_code, response.json()["errorCode"]) == (
        400,
        "INVALID_INPUT",
    )


def test_router_needs_internal_key(client: TestClient) -> None:
    body = {"profile": {}, "candidateItemSeqs": [A]}
    assert client.post(URL, json=body).status_code == 401


def test_router_is_503_without_db(client: TestClient) -> None:
    client.app.dependency_overrides.pop(get_safety_check_service)  # type: ignore[attr-defined]
    body = {"profile": {}, "candidateItemSeqs": [A]}
    response = client.post(URL, json=body, headers=HEADERS)
    assert (response.status_code, response.json()["errorCode"]) == (
        503,
        "AI_UNAVAILABLE",
    )
