"""상담의 SAF-01 어댑터(ServiceSafetyChecker) 테스트

실제 SafetyCheckService를 거친다. DB 조회와 그래프 조회만 가짜다. 품목기준코드는 가상 값이다.
"""

from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from neo4j.exceptions import ServiceUnavailable

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.graph.adapters.base import DrugMention, SafetyCheckOutcome
from app.graph.adapters.safety_check import ServiceSafetyChecker
from app.graph.adapters.stubs import SubstringVerifier
from app.graph.builder import build_chat_graph
from app.graph.messages import CLOSING_NOTICE, NO_EVIDENCE_REPLY
from app.graph.nodes.answer import COMBINATION_CHECKS
from app.graph.nodes.symptom import SYMPTOM_CHECKS
from app.graph.state import Evidence
from app.graph.tools import to_notices
from app.main import create_app
from app.retrieval.dur_graph import ItemContraindicationResult
from app.retrieval.safety_data import SafetyItem
from app.routers.chat import get_chat_service
from app.schemas.chat import CardType, Intent, Profile, ResponseType, Topic
from app.schemas.safety_check import UncheckedItem, UncheckedReason
from app.services import safety_check_service
from app.services.safety_check_service import SafetyCheckService
from tests.chat_fake import (
    FakeClassifier,
    FakeDrugNameExtractor,
    FakeIngredientFinder,
    FakeSearcher,
    FakeWriter,
    make_deps,
    make_ingredient,
    make_request,
    make_source,
)
from tests.conftest import TEST_INTERNAL_KEY, make_settings
from tests.test_safety_check import (
    ACETAMINOPHEN,
    IBUPROFEN,
    ITRACONAZOLE,
    SIMVASTATIN,
    A,
    B,
    C,
    FakeReader,
    ingredient,
    item,
    rule,
)

GRAPH = build_chat_graph()

ITRA_ITEM = item(A, ingredient("M1", "이트라코나졸", ITRACONAZOLE))
SIMVA_ITEM = item(B, ingredient("M2", "심바스타틴", SIMVASTATIN))
UNLINKED_ITEM = item(C, ingredient("M9", "감초"))
NO_INGREDIENT_ITEM = item("900000004")
UNKNOWN_SEQ = "900000009"

CONTRAINDICATED = ItemContraindicationResult((rule(),))
PAIR_WARNING = (
    "약1, 약2: 함께 먹으면 안 되는 성분 조합이 있어요. 약사에게 꼭 확인하세요."
)


@pytest.fixture
def make_checker(monkeypatch: pytest.MonkeyPatch) -> Any:
    def make(
        *items: SafetyItem, graph: ItemContraindicationResult | None = None
    ) -> ServiceSafetyChecker:
        async def fake_graph(driver: Any, seqs: list[str]) -> Any:
            return graph or ItemContraindicationResult()

        monkeypatch.setattr(
            safety_check_service, "find_contraindications_by_items", fake_graph
        )
        service = SafetyCheckService(FakeReader(*items), None)  # type: ignore[arg-type]
        return ServiceSafetyChecker(lambda: service)

    return make


def medication(item_seq: str, name: str) -> dict[str, Any]:
    return {
        "medicationId": int(item_seq[-1]),
        "itemSeq": item_seq,
        "displayName": name,
        "medicationType": "PRESCRIPTION",
        "doseAmount": 1,
        "doseUnit": "정",
        "durationType": "CONTINUOUS",
    }


# ---------- 결과 변환 ----------


@pytest.mark.asyncio
async def test_warning_becomes_evidence_and_card_warning(make_checker: Any) -> None:
    outcome = await make_checker(ITRA_ITEM, SIMVA_ITEM, graph=CONTRAINDICATED).check(
        Profile(), [B], [A], list(COMBINATION_CHECKS)
    )

    (evidence,) = outcome.evidence
    assert evidence.evidence_id == f"SAF:CONTRAINDICATION:{A}:{B}:0"
    # 어떤 약과 성분에 대한 경고인지, 사유가 무엇인지 근거 하나로 알 수 있어야 한다
    for expected in (
        "함께 먹으면 안 되는 성분 조합이 있어요.",
        "약1, 약2",
        "이트라코나졸, 심바스타틴",
        "횡문근융해증",
    ):
        assert expected in evidence.text
    assert evidence.source is not None
    assert evidence.source.item_seq == A
    assert evidence.source.source_name == "식약처 DUR 성분정보"

    # 카드에는 SAF-01 warnings에 어떤 약의 경고인지 더해 넣는다
    (warning,) = outcome.warnings
    assert (warning["itemSeq"], warning["itemName"]) == (A, "약1")
    assert warning["warningType"] == "CONTRAINDICATION"
    assert warning["relatedItemSeq"] == B
    assert warning["evidence"]["sourceType"] == "DUR_INGREDIENT"
    assert outcome.checked_item_seqs == (A,)
    assert outcome.unchecked_items == ()


@pytest.mark.asyncio
async def test_same_kind_of_warnings_have_different_evidence_ids(
    make_checker: Any,
) -> None:
    items = [
        item(seq, ingredient("M3", "아세트아미노펜", ACETAMINOPHEN))
        for seq in (A, B, C)
    ]

    outcome = await make_checker(*items).check(
        Profile(), [B, C], [A], list(COMBINATION_CHECKS)
    )

    assert [e.evidence_id for e in outcome.evidence] == [
        f"SAF:DUPLICATE_INGREDIENT:{A}:{B}:0",
        f"SAF:DUPLICATE_INGREDIENT:{A}:{C}:0",
    ]


@pytest.mark.asyncio
async def test_pairs_checked_separately_have_different_evidence_ids(
    make_checker: Any,
) -> None:
    items = [
        item(seq, ingredient("M3", "아세트아미노펜", ACETAMINOPHEN))
        for seq in (A, B, C)
    ]
    checker = make_checker(*items)

    # 상담 agent는 '약1+약2', '약1+약3'을 따로 확인할 수 있다
    outcomes = [
        await checker.check(Profile(), [], [A, related], list(COMBINATION_CHECKS))
        for related in (B, C)
    ]

    ids = [e.evidence_id for outcome in outcomes for e in outcome.evidence]
    assert len(ids) == len(set(ids)) == 4


@pytest.mark.asyncio
async def test_warning_without_related_drug_has_evidence_id(make_checker: Any) -> None:
    allergy = {"inputName": "이부프로펜", "ingredientCode": IBUPROFEN.code}
    checker = make_checker(item(A, ingredient("M4", "이부프로펜", IBUPROFEN)))

    outcome = await checker.check(
        Profile.model_validate({"drugAllergies": [allergy]}), [], [A], ["ALLERGY"]
    )

    (evidence,) = outcome.evidence
    assert evidence.evidence_id == f"SAF:ALLERGY_INGREDIENT:{A}:-:0"


@pytest.mark.asyncio
async def test_unchecked_results_are_all_passed_on(make_checker: Any) -> None:
    outcome: SafetyCheckOutcome = await make_checker(
        UNLINKED_ITEM, NO_INGREDIENT_ITEM
    ).check(
        Profile(is_lactating=True),
        [NO_INGREDIENT_ITEM.item_seq],
        [C, UNKNOWN_SEQ],
        list(SYMPTOM_CHECKS),
    )

    assert outcome.warnings == ()
    assert outcome.evidence == ()
    # DB에 없는 후보는 확인한 약에 넣지 않는다
    assert outcome.checked_item_seqs == (C,)
    # 지금 먹는 약을 확인하지 못한 것도 함께 온다
    assert outcome.unchecked_items == (
        UncheckedItem(item_seq=UNKNOWN_SEQ, reason=UncheckedReason.DRUG_NOT_FOUND),
        UncheckedItem(
            item_seq=NO_INGREDIENT_ITEM.item_seq,
            reason=UncheckedReason.NO_INGREDIENT_DATA,
        ),
    )
    (notice,) = outcome.notices
    assert (notice["itemSeq"], notice["noticeType"]) == (C, "PARTIALLY_CHECKED")
    assert "LACTATION" in outcome.unchecked_checks
    # 상담 agent 도구(tools.to_notices)가 그대로 읽을 수 있는 형식이다
    text = "\n".join(to_notices(outcome, {C: "약3"}))
    assert "약3: 이 약은 함께 먹으면 안 되는 약이 있는지 확인하지 못했어요." in text
    assert "안전 확인을 하지 못한 약이 있어요" in text
    assert "수유 중 주의" in text


# ---------- DB·Neo4j 실패 ----------


class BrokenPool:
    def connection(self) -> Any:
        raise psycopg.OperationalError("down")


class BrokenDriver:
    async def execute_query(self, *args: Any, **kwargs: Any) -> Any:
        raise ServiceUnavailable("down")


@pytest.mark.asyncio
async def test_neo4j_failure_is_not_an_empty_result() -> None:
    service = SafetyCheckService(
        FakeReader(ITRA_ITEM, SIMVA_ITEM),  # type: ignore[arg-type]
        BrokenDriver(),  # type: ignore[arg-type]
    )

    with pytest.raises(DependencyUnavailableError):
        await ServiceSafetyChecker(lambda: service).check(
            Profile(), [B], [A], list(COMBINATION_CHECKS)
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("pool", "driver", "dependency"),
    [
        (None, BrokenDriver(), "database"),
        (BrokenPool(), None, "neo4j"),
        (BrokenPool(), BrokenDriver(), "database"),
    ],
)
async def test_chat_uses_real_checker_and_fails_without_db(
    pool: Any, driver: Any, dependency: str
) -> None:
    state = SimpleNamespace(db_pool=pool, neo4j_driver=driver)
    request: Any = SimpleNamespace(app=SimpleNamespace(state=state))
    checker = get_chat_service(request).deps.safety_checker

    with pytest.raises(DependencyUnavailableError) as error:
        await checker.check(Profile(), [], [A], list(COMBINATION_CHECKS))

    assert error.value.dependency == dependency


def test_emergency_is_answered_without_db_and_neo4j() -> None:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    payload = make_request(Topic.SYMPTOM, "가슴이 아프고 숨을 못 쉬겠어요")

    with TestClient(app) as client:
        response = client.post(
            "/ai/v1/chat",
            data={"payload": payload.model_dump_json(by_alias=True)},
            headers={"X-Internal-Api-Key": TEST_INTERNAL_KEY},
        )

    assert response.status_code == 200
    assert response.json()["data"]["responseType"] == "EMERGENCY"


# ---------- 상담 그래프 ----------


@pytest.mark.asyncio
async def test_contraindicated_pair_is_warned_in_combination_answer(
    make_checker: Any,
) -> None:
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.COMBINATION_CHECK),
        drug_name_extractor=FakeDrugNameExtractor(
            [DrugMention("약1", True), DrugMention("약2", True)]
        ),
        safety_checker=make_checker(ITRA_ITEM, SIMVA_ITEM, graph=CONTRAINDICATED),
        verifier=SubstringVerifier(),
    )
    request = make_request(
        Topic.COMBINATION,
        "약1이랑 약2 같이 먹어도 돼?",
        medications=[medication(A, "약1"), medication(B, "약2")],
    )

    state = await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)

    assert state["response_type"] == ResponseType.ANSWER
    assert "함께 먹으면 안 되는 성분 조합이 있어요." in state["content"]
    assert {s.item_seq for s in state["sources"]} == {A, B}
    (card,) = state["cards"]
    assert card.card_type == CardType.CHECK_RESULT
    assert {w["itemName"] for w in card.warnings} == {"약1", "약2"}
    assert {w["relatedItemSeq"] for w in card.warnings} == {A, B}


@pytest.mark.asyncio
async def test_symptom_answer_shows_only_checked_ingredients(make_checker: Any) -> None:
    seqs = {A: "아세트아미노펜", B: "이부프로펜", C: "감초", UNKNOWN_SEQ: "모르는성분"}
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=FakeSearcher(
            [
                Evidence(f"SRC:{s}", "이 약은 두통에 사용합니다.", make_source(s))
                for s in seqs
            ]
        ),
        ingredient_finder=FakeIngredientFinder(
            {s: [make_ingredient(f"M{s}", name)] for s, name in seqs.items()}
        ),
        safety_checker=make_checker(
            item(A, ingredient("M3", "아세트아미노펜", ACETAMINOPHEN)),
            item(B, ingredient("M4", "이부프로펜", IBUPROFEN)),
            UNLINKED_ITEM,
        ),
        verifier=SubstringVerifier(),
    )
    allergy = {"inputName": "이부프로펜", "ingredientCode": IBUPROFEN.code}

    async def ask(profile: dict[str, Any]) -> dict[str, Any]:
        request = make_request(
            Topic.SYMPTOM, "머리가 아파요", profile=profile, medications=[]
        )
        return await GRAPH.ainvoke(
            {"request": request, "has_image": False}, context=deps
        )

    # 알레르기 성분, DUR과 이어지지 않은 성분, DB에 없는 약은 안내하지 않는다
    state = await ask({"birthDate": "1990-01-01", "drugAllergies": [allergy]})
    assert [e.evidence_id for e in state["evidence"]] == [f"ING:{A}"]

    # 어떤 성분도 남지 않으면 문제없다고 하지 않고 '확인된 정보가 없어요'로 끝난다
    any_allergy = {"inputName": "기타"}
    state = await ask({"birthDate": "1990-01-01", "drugAllergies": [any_allergy]})
    assert state["content"] == NO_EVIDENCE_REPLY


@pytest.mark.asyncio
async def test_warning_stays_when_no_sentence_passes_verification(
    make_checker: Any,
) -> None:
    """근거 검증에서 문장이 모두 빠져도 병용금기 경고와 출처는 남는다 (#154)"""
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.COMBINATION_CHECK),
        drug_name_extractor=FakeDrugNameExtractor(
            [DrugMention("약1", True), DrugMention("약2", True)]
        ),
        safety_checker=make_checker(ITRA_ITEM, SIMVA_ITEM, graph=CONTRAINDICATED),
        answer_writer=FakeWriter("함께 드셔도 괜찮아요."),
        verifier=SubstringVerifier(),
    )
    request = make_request(
        Topic.COMBINATION,
        "약1이랑 약2 같이 먹어도 돼?",
        medications=[medication(A, "약1"), medication(B, "약2")],
    )

    state = await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)

    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == (
        "약1, 약2: 함께 먹으면 안 되는 성분 조합이 있어요. 약사에게 꼭 확인하세요. "
        f"{CLOSING_NOTICE}"
    )
    assert {s.item_seq for s in state["sources"]} == {A, B}
    assert len(state["cards"][0].warnings) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("draft", "adds_same_ingredient"),
    [
        # 경고와 관계없는 문장만 남으면 경고를 모두 붙인다
        ("이 약은 식후에 복용합니다. 함께 드셔도 괜찮아요.", True),
        # 약1·약3 경고를 이미 말했으면 빠진 병용금기만 붙인다
        ("약: 약1, 약3", False),
    ],
)
async def test_warning_missing_from_answer_is_added_first(
    make_checker: Any, draft: str, adds_same_ingredient: bool
) -> None:
    """다른 문장이 남아도 답변 글과 출처에서 경고가 빠지지 않는다 (#177 리뷰)"""
    acetaminophen = ingredient("M3", "아세트아미노펜", ACETAMINOPHEN)
    drugs = {A: "약1", B: "약2", C: "약3"}
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.COMBINATION_CHECK),
        drug_name_extractor=FakeDrugNameExtractor(
            [DrugMention(name, True) for name in drugs.values()]
        ),
        safety_checker=make_checker(
            item(A, ingredient("M1", "이트라코나졸", ITRACONAZOLE), acetaminophen),
            SIMVA_ITEM,
            item(C, acetaminophen),
            graph=CONTRAINDICATED,
        ),
        document_searcher=FakeSearcher(
            [Evidence("SRC:1", "이 약은 식후에 복용합니다.", make_source(A, "용법"))]
        ),
        answer_writer=FakeWriter(draft),
        verifier=SubstringVerifier(),
    )
    request = make_request(
        Topic.COMBINATION,
        "약1이랑 약2, 약3 같이 먹어도 돼?",
        medications=[medication(seq, name) for seq, name in drugs.items()],
    )

    state = await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)

    assert state["content"].startswith(PAIR_WARNING)
    assert ("약1, 약3: " in state["content"]) is adds_same_ingredient
    assert {s.item_seq for s in state["sources"]} == {A, B, C}
