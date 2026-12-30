"""상담의 DRG-01 어댑터(ServiceIngredientFinder) 테스트

실제 DrugInfoService를 거친다. DB 조회만 가짜다. 품목기준코드는 가상 값이고
성분명·성분 코드·함량은 로컬 DB 값이다 (12/30).
"""

from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest

from app.core.exceptions import AppException, DependencyUnavailableError, ErrorCode
from app.graph.adapters.base import (
    DosageLimit,
    DrugCandidate,
    DrugMention,
    IngredientAmount,
    SafetyCheckOutcome,
)
from app.graph.adapters.ingredient_lookup import ServiceIngredientFinder
from app.graph.adapters.stubs import SubstringVerifier
from app.graph.builder import build_chat_graph
from app.graph.state import Evidence
from app.retrieval.drug_data import DrugDataReader, DrugRow, IngredientRow
from app.routers.chat import get_chat_service
from app.schemas.chat import Intent, Topic
from app.services.drug_info_service import DrugInfoService
from tests.chat_fake import (
    OTC_SEQ,
    FakeClassifier,
    FakeDosageLimitFinder,
    FakeDrugFinder,
    FakeDrugNameExtractor,
    FakeSafetyChecker,
    FakeSearcher,
    make_deps,
    make_request,
    make_source,
)
from tests.test_chat_extra_dose import DUR_RULE, OTHER_OTC_MEDICATION, OTHER_OTC_SEQ

GRAPH = build_chat_graph()

A, B, C = "900000001", "900000002", "900000003"
NO_INGREDIENT_SEQ = "900000004"
UNKNOWN_SEQ = "900000009"


def row(
    mtral_code: str,
    name: str,
    dur: dict[str, str],
    amount: str = "500",
    per_unit: str | None = "정",
) -> IngredientRow:
    return IngredientRow(
        mtral_code,
        name,
        Decimal(amount),
        "밀리그램",
        list(dur),
        list(dur.values()),
        Decimal(1) if per_unit else None,
        per_unit,
    )


APAP_DUR = {"D000147": "아세트아미노펜"}
TYLENOL = row("M040353", "아세트아미노펜", APAP_DUR)
APAP_GRANULE = row("M279100", "아세트아미노펜과립", APAP_DUR, "177.778", "포")
IBUPROFEN = row("M051259", "이부프로펜", {"D000363": "이부프로펜"}, "200")


class FakeReader:
    def __init__(
        self,
        drugs: dict[str, list[IngredientRow]],
        names: dict[str, str] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.drugs = drugs
        self.names = names or {}
        self.error = error

    def load_drug(self, item_seq: str) -> DrugRow | None:
        if self.error:
            raise self.error
        if item_seq not in self.drugs:
            return None
        name = self.names.get(item_seq, "○○정")
        return DrugRow(item_seq, name, None, "OTC", None, None)

    def load_ingredients(self, item_seq: str) -> list[IngredientRow]:
        return self.drugs[item_seq]


def make_finder(
    drugs: dict[str, list[IngredientRow]], **options: Any
) -> ServiceIngredientFinder:
    service = DrugInfoService(FakeReader(drugs, **options))  # type: ignore[arg-type]
    return ServiceIngredientFinder(lambda: service)


# ---------- 결과 변환 ----------


@pytest.mark.asyncio
async def test_amounts_are_passed_without_item_name_amount() -> None:
    # 품목명 함량(20)과 원료 함량(21.7)이 다른 약. 품목명 함량은 넘기지 않는다
    salt = row(
        "M1", "아토르바스타틴칼슘삼수화물", {"D000200": "아토르바스타틴"}, "21.7"
    )
    finder = make_finder({A: [salt]}, names={A: "○○정20밀리그램"})

    assert await finder.find([A]) == {
        A: [
            IngredientAmount(
                ingredient_code="D000200",
                ingredient_name="아토르바스타틴칼슘삼수화물",
                active_amount=None,
                salt_amount=21.7,
                unit="mg",
                per_amount=1,
                per_unit="정",
            )
        ]
    }


@pytest.mark.asyncio
async def test_unknown_drug_and_drug_without_ingredients_are_left_out() -> None:
    finder = make_finder({A: [TYLENOL], NO_INGREDIENT_SEQ: []})

    found = await finder.find([UNKNOWN_SEQ, A, NO_INGREDIENT_SEQ])

    assert list(found) == [A]


@pytest.mark.asyncio
async def test_nothing_to_find_does_not_need_db() -> None:
    def fail() -> DrugInfoService:
        raise AssertionError("조회할 약이 없으면 서비스를 만들지 않는다")

    assert await ServiceIngredientFinder(fail).find([]) == {}


# ---------- 같은 성분 묶기 ----------


@pytest.mark.asyncio
async def test_different_mtral_codes_with_same_dur_code_are_grouped() -> None:
    found = await make_finder({A: [TYLENOL], B: [APAP_GRANULE], C: [IBUPROFEN]}).find(
        [A, B, C]
    )

    assert found[A][0].ingredient_code == found[B][0].ingredient_code == "D000147"
    assert found[C][0].ingredient_code == "D000363"


@pytest.mark.asyncio
@pytest.mark.parametrize("order", [[A, B, C], [C, B, A], [B, A, C]])
async def test_partly_shared_dur_codes_are_grouped(order: list[str]) -> None:
    medoxomil, olmesartan = {"D000358": "올메사르탄메독소밀"}, {"D000972": "올메사르탄"}
    drugs = {
        A: [row("M257074", "올메사르탄메독소밀", medoxomil | olmesartan)],
        B: [row("M2", "올메사르탄", olmesartan)],
        C: [row("M3", "올메사르탄메독소밀", medoxomil)],
    }

    found = await make_finder(drugs).find(order)

    assert {i.ingredient_code for rows in found.values() for i in rows} == {"D000358"}


@pytest.mark.asyncio
async def test_ingredient_without_dur_code_uses_mtral_code() -> None:
    found = await make_finder(
        {A: [row("M9", "감초", {})], B: [row("M8", "감초가루", {})]}
    ).find([A, B])

    assert found[A][0].ingredient_code == "M9"
    assert found[B][0].ingredient_code == "M8"


# ---------- DB 실패 ----------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [DependencyUnavailableError("database"), AppException(ErrorCode.INVALID_INPUT)],
)
async def test_only_missing_drug_is_treated_as_unknown(error: AppException) -> None:
    with pytest.raises(AppException) as raised:
        await make_finder({A: [TYLENOL]}, error=error).find([A])

    assert raised.value is error


class BrokenPool:
    def connection(self) -> Any:
        raise psycopg.OperationalError("down")


@pytest.mark.asyncio
@pytest.mark.parametrize("pool", [None, BrokenPool()])
async def test_chat_uses_real_finder_and_fails_without_db(pool: Any) -> None:
    state = SimpleNamespace(db_pool=pool, neo4j_driver=None)
    request: Any = SimpleNamespace(app=SimpleNamespace(state=state))
    # DB가 없어도 상담 서비스는 만들어진다 (119 안내)
    finder = get_chat_service(request).deps.ingredient_finder

    with pytest.raises(DependencyUnavailableError) as raised:
        await finder.find([A])

    assert raised.value.dependency == "database"


def test_reader_failure_is_dependency_error() -> None:
    with pytest.raises(DependencyUnavailableError):
        DrugDataReader(BrokenPool()).load_ingredients(A)  # type: ignore[arg-type]


# ---------- 상담 그래프 ----------


@pytest.mark.asyncio
async def test_symptom_answer_uses_found_ingredients() -> None:
    seqs = [A, B, C, NO_INGREDIENT_SEQ, UNKNOWN_SEQ]
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=FakeSearcher(
            [
                Evidence(f"SRC:{s}", "이 약은 두통에 사용합니다.", make_source(s))
                for s in seqs
            ]
        ),
        ingredient_finder=make_finder(
            {A: [TYLENOL], B: [APAP_GRANULE], C: [IBUPROFEN], NO_INGREDIENT_SEQ: []}
        ),
        safety_checker=FakeSafetyChecker(
            SafetyCheckOutcome(checked_item_seqs=tuple(seqs))
        ),
        verifier=SubstringVerifier(),
    )
    request = make_request(Topic.SYMPTOM, "머리가 아파요", medications=[])

    state = await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)

    # B는 A와 같은 성분이라 한 번만, 성분을 모르는 약은 안내하지 않는다
    assert [e.evidence_id for e in state["evidence"]] == [f"ING:{A}", f"ING:{C}"]


@pytest.mark.asyncio
async def test_extra_dose_adds_same_ingredient_from_other_product() -> None:
    # 다른 M코드로 적힌 같은 성분까지 더해야 하루 최대 용량을 넘는 것을 안다
    other = row("M082309", "아세트아미노펜", APAP_DUR, "650")
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.EXTRA_DOSE_CHECK),
        drug_name_extractor=FakeDrugNameExtractor([DrugMention("◎◎정", True)]),
        drug_finder=FakeDrugFinder(
            {"◎◎정": [DrugCandidate(OTC_SEQ, "◎◎정", 1.0, etc_otc="OTC")]}
        ),
        dosage_limit_finder=FakeDosageLimitFinder(
            {
                OTC_SEQ: DosageLimit(OTC_SEQ, "◎◎정", ingredient_daily_max=(DUR_RULE,)),
                OTHER_OTC_SEQ: DosageLimit(
                    OTHER_OTC_SEQ, "☆☆콜드정", ingredient_daily_max=(DUR_RULE,)
                ),
            }
        ),
        ingredient_finder=make_finder({OTC_SEQ: [TYLENOL], OTHER_OTC_SEQ: [other]}),
        verifier=SubstringVerifier(),
    )
    doses = [
        {
            "doseRecordId": 1,
            "medicationId": OTHER_OTC_MEDICATION["medicationId"],
            "doseStatus": "TAKEN",
            "takenAt": "2026-12-14T08:00:00+09:00",
            "doseAmount": 5,
            "doseUnit": "정",
        }
    ]
    request = make_request(
        Topic.EXTRA_DOSE,
        "◎◎정 2정 더 먹어도 돼?",
        medications=[OTHER_OTC_MEDICATION],
        todayDoses=doses,
    )

    state = await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)

    # 650 × 5 + 500 × 2 = 4,250mg > 4,000mg
    text = " ".join(e.text for e in state["evidence"])
    assert "4,250mg" in text
    assert "넘어요" in text
