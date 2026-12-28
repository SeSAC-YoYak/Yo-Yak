"""증상 문의: 찾은 일반의약품에서 알레르기·병용금기 성분을 빼고 성분명만 안내하는지 본다."""

from dataclasses import replace
from typing import Any

import pytest

from app.graph.adapters.base import SafetyCheckOutcome
from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.messages import CLOSING_NOTICE, NO_EVIDENCE_REPLY, VISIT_CLINIC_NOTICE
from app.graph.nodes.symptom import (
    CHECK_BATCH_SIZE,
    MAX_CHECKED_CANDIDATES,
    MAX_SHOWN_CANDIDATES,
    SYMPTOM_CHECKS,
)
from app.graph.state import Evidence, RetrievalRoute, SubQuestion
from app.schemas.chat import CardType, Intent, Profile, ResponseType, Topic
from tests.chat_fake import (
    OTC_MEDICATION,
    OTC_SEQ,
    FakeClassifier,
    FakeIngredientFinder,
    FakeQueryPlanner,
    FakeSearcher,
    make_deps,
    make_ingredient,
    make_request,
    make_source,
)

GRAPH = build_chat_graph()

# 시연용 가상 제품 코드
TYLENOL_LIKE = "200000004"
IBUPROFEN_LIKE = "200000005"
COMBINED = "200000006"

ACETAMINOPHEN = make_ingredient("M1", "아세트아미노펜")
IBUPROFEN = make_ingredient("M2", "이부프로펜")
CAFFEINE = make_ingredient("M3", "카페인무수물")

INGREDIENTS = {
    TYLENOL_LIKE: [ACETAMINOPHEN],
    IBUPROFEN_LIKE: [IBUPROFEN],
    COMBINED: [ACETAMINOPHEN, CAFFEINE],
    OTC_SEQ: [ACETAMINOPHEN],
}


def efficacy(item_seq: str, text: str = "이 약은 두통에 사용합니다.") -> Evidence:
    return Evidence(f"SRC:{item_seq}", text, make_source(item_seq))


def warning(warning_type: str, message: str = "확인이 필요해요.") -> dict[str, Any]:
    return {"warningType": warning_type, "title": "주의", "message": message}


def notice(notice_type: str, message: str = "확인하지 못했어요.") -> dict[str, Any]:
    return {"noticeType": notice_type, "message": message}


class CheckerByDrug:
    """후보 약마다 돌려줄 SAF-01 경고·안내를 정해 둔다. unchecked에 든 약은 확인하지 못한 약"""

    def __init__(
        self,
        warnings: dict[str, list[dict[str, Any]]] | None = None,
        unchecked: frozenset[str] = frozenset(),
        notices: dict[str, list[dict[str, Any]]] | None = None,
        unchecked_checks: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self.warnings = warnings or {}
        self.unchecked = unchecked
        self.notices = notices or {}
        self.unchecked_checks = unchecked_checks or {}
        self.calls: list[tuple[list[str], list[str], list[str]]] = []

    async def check(
        self,
        profile: Profile,
        current_item_seqs: list[str],
        candidate_item_seqs: list[str],
        checks: list[str],
    ) -> SafetyCheckOutcome:
        self.calls.append((current_item_seqs, candidate_item_seqs, checks))
        return SafetyCheckOutcome(
            warnings=tuple(
                w for s in candidate_item_seqs for w in self.warnings.get(s, [])
            ),
            checked_item_seqs=tuple(
                s for s in candidate_item_seqs if s not in self.unchecked
            ),
            notices=tuple(
                n for s in candidate_item_seqs for n in self.notices.get(s, [])
            ),
            unchecked_checks=tuple(
                c for s in candidate_item_seqs for c in self.unchecked_checks.get(s, ())
            ),
        )


def deps_with(
    evidence: list[Evidence], checker: CheckerByDrug, **overrides: Any
) -> ChatDeps:
    defaults: dict[str, Any] = {
        "intent_classifier": FakeClassifier(Intent.SYMPTOM_INQUIRY),
        "document_searcher": FakeSearcher(evidence),
        "ingredient_finder": FakeIngredientFinder(INGREDIENTS),
        "safety_checker": checker,
    }
    return make_deps(**{**defaults, **overrides})


async def ask(
    deps: ChatDeps, content: str = "머리가 아파요", **context: Any
) -> dict[str, Any]:
    request = make_request(Topic.SYMPTOM, content, **context)
    return await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)


@pytest.mark.asyncio
async def test_each_candidate_is_checked_alone_against_current_medicines() -> None:
    checker = CheckerByDrug()

    await ask(deps_with([efficacy(TYLENOL_LIKE), efficacy(IBUPROFEN_LIKE)], checker))

    # 후보끼리 대조되지 않게 하나씩. 영양제(200000099)는 먹는 약에서 빠진다
    assert checker.calls == [
        (["200000001"], [TYLENOL_LIKE], list(SYMPTOM_CHECKS)),
        (["200000001"], [IBUPROFEN_LIKE], list(SYMPTOM_CHECKS)),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "warning_type",
    [
        "CONTRAINDICATION",
        "ALLERGY_INGREDIENT",
        "ALLERGY_CLASS",
        "AGE",
        "PREGNANCY",
        "NEW_TYPE",  # 문서에 없는 종류도 빼는 쪽으로 둔다
    ],
)
async def test_blocked_ingredient_is_left_out_everywhere(warning_type: str) -> None:
    checker = CheckerByDrug({IBUPROFEN_LIKE: [warning(warning_type)]})

    state = await ask(
        deps_with([efficacy(IBUPROFEN_LIKE), efficacy(TYLENOL_LIKE)], checker)
    )

    assert state["response_type"] == ResponseType.ANSWER
    assert "아세트아미노펜" in state["content"]
    assert "이부프로펜" not in state["content"]
    assert [e.evidence_id for e in state["evidence"]] == [f"ING:{TYLENOL_LIKE}"]
    assert [s.item_seq for s in state["sources"]] == [TYLENOL_LIKE]
    assert state["cards"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "warning_type", ["DUPLICATE_INGREDIENT", "DISEASE", "ELDERLY", "LACTATION"]
)
async def test_caution_is_shown_with_the_ingredient(warning_type: str) -> None:
    message = "고혈압이 있으면 확인이 필요해요."
    checker = CheckerByDrug({IBUPROFEN_LIKE: [warning(warning_type, message)]})

    state = await ask(deps_with([efficacy(IBUPROFEN_LIKE)], checker))

    assert "이부프로펜" in state["content"]
    assert message in state["content"]
    (card,) = state["cards"]
    assert card.card_type == CardType.CHECK_RESULT
    assert card.rows == [{"label": "이부프로펜", "value": message, "level": "WARNING"}]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "notice_type",
    [
        "PARTIALLY_CHECKED",
        "PERMIT_ENDED",
        "NEW_TYPE",  # 문서에 없는 종류도 빼는 쪽으로 둔다
    ],
)
async def test_partially_checked_ingredient_is_not_shown(notice_type: str) -> None:
    checker = CheckerByDrug(notices={IBUPROFEN_LIKE: [notice(notice_type)]})

    state = await ask(
        deps_with([efficacy(IBUPROFEN_LIKE), efficacy(TYLENOL_LIKE)], checker)
    )

    assert "이부프로펜" not in state["content"]
    assert [e.evidence_id for e in state["evidence"]] == [f"ING:{TYLENOL_LIKE}"]
    assert state["cards"] == []


@pytest.mark.asyncio
async def test_unlinked_current_medicine_is_told_with_the_ingredient() -> None:
    # 먹는 약 때문에 오는 안내라, 빼면 이 사용자는 어떤 증상을 물어도 답을 받지 못한다
    message = "지금 드시는 약(○○정)과 함께 먹으면 안 되는지 모두 확인하지는 못했어요."
    checker = CheckerByDrug(
        notices={TYLENOL_LIKE: [notice("CURRENT_DRUG_PARTIALLY_CHECKED", message)]}
    )

    state = await ask(deps_with([efficacy(TYLENOL_LIKE)], checker))

    assert message in state["evidence"][0].text
    assert state["cards"][0].rows == [
        {"label": "아세트아미노펜", "value": message, "level": "WARNING"}
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("check", ["ALLERGY", "PREGNANCY"])
async def test_ingredient_is_left_out_when_required_check_was_not_done(
    check: str,
) -> None:
    checker = CheckerByDrug(
        unchecked_checks={IBUPROFEN_LIKE: (check,), TYLENOL_LIKE: ("AGE",)}
    )

    state = await ask(
        deps_with([efficacy(IBUPROFEN_LIKE), efficacy(TYLENOL_LIKE)], checker)
    )

    assert [e.evidence_id for e in state["evidence"]] == [f"ING:{TYLENOL_LIKE}"]


@pytest.mark.asyncio
async def test_all_blocked_or_unchecked_becomes_no_evidence() -> None:
    checker = CheckerByDrug(
        {IBUPROFEN_LIKE: [warning("ALLERGY_CLASS")]},
        unchecked=frozenset({TYLENOL_LIKE}),
    )

    state = await ask(
        deps_with([efficacy(IBUPROFEN_LIKE), efficacy(TYLENOL_LIKE)], checker)
    )

    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert state["content"] == NO_EVIDENCE_REPLY
    assert state["sources"] == []
    assert state["cards"] == []


@pytest.mark.asyncio
async def test_medicine_already_taken_is_compared_and_marked() -> None:
    message = "지금 드시는 ◎◎정과 같은 성분(아세트아미노펜)이 들어 있어요."
    checker = CheckerByDrug({OTC_SEQ: [warning("DUPLICATE_INGREDIENT", message)]})

    state = await ask(
        deps_with([efficacy(OTC_SEQ)], checker), medications=[OTC_MEDICATION]
    )

    # 같은 제품이어도 먹는 약에서 빼지 않아야 SAF-01이 같은 성분으로 알려 준다
    assert checker.calls[0][:2] == ([OTC_SEQ], [OTC_SEQ])
    assert message in state["content"]


@pytest.mark.asyncio
async def test_only_products_with_the_symptom_in_efficacy_are_used() -> None:
    checker = CheckerByDrug()
    evidence = [
        efficacy(IBUPROFEN_LIKE, "이 약은 치통에 사용합니다."),
        efficacy("200000077"),  # 성분을 모르는 약
        efficacy(TYLENOL_LIKE),
    ]

    await ask(deps_with(evidence, checker))

    assert [candidate for _, candidate, _ in checker.calls] == [[TYLENOL_LIKE]]


@pytest.mark.asyncio
async def test_same_composition_is_checked_once_in_search_order() -> None:
    checker = CheckerByDrug()

    state = await ask(
        deps_with(
            [efficacy(COMBINED), efficacy(TYLENOL_LIKE), efficacy(OTC_SEQ)], checker
        )
    )

    assert [candidate for _, candidate, _ in checker.calls] == [
        [COMBINED],
        [TYLENOL_LIKE],
    ]
    # 복합제는 성분을 떼어 놓지 않고 함께 든 약으로 안내한다
    assert (
        "아세트아미노펜, 카페인무수물 성분이 함께 든 일반의약품은" in state["content"]
    )


@pytest.mark.asyncio
async def test_same_ingredient_name_with_other_code_is_shown_once() -> None:
    finder = FakeIngredientFinder(
        {
            TYLENOL_LIKE: [make_ingredient("M1", "포비돈요오드")],
            IBUPROFEN_LIKE: [make_ingredient("M9", "포비돈요오드")],
        }
    )
    checker = CheckerByDrug()

    await ask(
        deps_with(
            [efficacy(TYLENOL_LIKE), efficacy(IBUPROFEN_LIKE)],
            checker,
            ingredient_finder=finder,
        )
    )

    assert [candidate for _, candidate, _ in checker.calls] == [[TYLENOL_LIKE]]


@pytest.mark.asyncio
async def test_export_only_product_is_not_used() -> None:
    export_only = replace(
        efficacy(IBUPROFEN_LIKE),
        source=make_source(IBUPROFEN_LIKE).model_copy(
            update={"item_name": "○○정(수출용)"}
        ),
    )
    checker = CheckerByDrug()

    await ask(deps_with([export_only, efficacy(TYLENOL_LIKE)], checker))

    assert [candidate for _, candidate, _ in checker.calls] == [[TYLENOL_LIKE]]


def many_products(count: int) -> tuple[list[str], FakeIngredientFinder]:
    """성분이 모두 다른 약 여러 개"""
    item_seqs = [f"2000001{i:02d}" for i in range(count)]
    return item_seqs, FakeIngredientFinder(
        {s: [make_ingredient(f"X{s}", f"성분{s}")] for s in item_seqs}
    )


@pytest.mark.asyncio
async def test_check_stops_when_enough_ingredients_passed() -> None:
    item_seqs, finder = many_products(MAX_CHECKED_CANDIDATES)
    checker = CheckerByDrug()

    state = await ask(
        deps_with([efficacy(s) for s in item_seqs], checker, ingredient_finder=finder)
    )

    assert len(checker.calls) == CHECK_BATCH_SIZE
    assert len(state["evidence"]) == MAX_SHOWN_CANDIDATES


@pytest.mark.asyncio
async def test_next_candidates_are_checked_when_first_ones_are_unchecked() -> None:
    item_seqs, finder = many_products(MAX_CHECKED_CANDIDATES)
    checker = CheckerByDrug(unchecked=frozenset(item_seqs[:CHECK_BATCH_SIZE]))

    state = await ask(
        deps_with([efficacy(s) for s in item_seqs], checker, ingredient_finder=finder)
    )

    assert len(checker.calls) == CHECK_BATCH_SIZE * 2
    assert [e.evidence_id for e in state["evidence"]] == [
        f"ING:{s}"
        for s in item_seqs[CHECK_BATCH_SIZE : CHECK_BATCH_SIZE + MAX_SHOWN_CANDIDATES]
    ]


@pytest.mark.asyncio
async def test_candidates_are_limited() -> None:
    item_seqs, finder = many_products(MAX_CHECKED_CANDIDATES + 4)
    checker = CheckerByDrug(unchecked=frozenset(item_seqs))

    state = await ask(
        deps_with([efficacy(s) for s in item_seqs], checker, ingredient_finder=finder)
    )

    assert len(checker.calls) == MAX_CHECKED_CANDIDATES
    assert state["response_type"] == ResponseType.NO_EVIDENCE


@pytest.mark.asyncio
async def test_two_symptoms_are_searched_apart_and_take_turns() -> None:
    searcher = FakeSearcher(
        [
            efficacy(TYLENOL_LIKE),
            efficacy(COMBINED),
            efficacy(IBUPROFEN_LIKE, "이 약은 콧물에 사용합니다."),
        ]
    )
    checker = CheckerByDrug()

    await ask(
        deps_with([], checker, document_searcher=searcher),
        "머리가 아프고 콧물이 나요",
    )

    assert [q.text.split()[0] for q in searcher.calls] == ["두통", "콧물"]
    assert searcher.calls[1].fallback_texts == ("콧물", "재채기")
    assert [candidate for _, candidate, _ in checker.calls] == [
        [TYLENOL_LIKE],
        [IBUPROFEN_LIKE],
        [COMBINED],
    ]


@pytest.mark.asyncio
async def test_unknown_symptom_is_not_searched() -> None:
    searcher = FakeSearcher([efficacy(TYLENOL_LIKE)])

    state = await ask(
        deps_with([], CheckerByDrug(), document_searcher=searcher), "손목이 뻐근한데"
    )

    assert searcher.calls == []
    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert state["content"] == NO_EVIDENCE_REPLY


@pytest.mark.asyncio
async def test_own_medicine_document_is_kept_but_other_products_are_dropped() -> None:
    own = Evidence(
        "SRC:1",
        "다른 해열진통제와 함께 먹지 않는다.",
        make_source("200000001", "상호작용"),
    )
    other = Evidence(
        "SRC:2", "다른 제품의 상호작용 문장.", make_source("200000008", "상호작용")
    )
    planner = FakeQueryPlanner(
        [
            SubQuestion(
                "감기약과 같이 먹을 때 주의",
                RetrievalRoute.DOCUMENT_SEARCH,
                sections=("상호작용",),
                item_seqs=("200000001",),
            )
        ]
    )

    state = await ask(
        deps_with(
            [efficacy(TYLENOL_LIKE), own, other], CheckerByDrug(), query_planner=planner
        ),
        "감기약 먹는 중인데 두통약 뭐 있어?",
    )

    assert [e.evidence_id for e in state["evidence"]] == [
        f"ING:{TYLENOL_LIKE}",
        "SRC:1",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content", ["며칠째 머리가 아파요", "머리가 3일 전부터 아파", "두통이 계속 안 나아"]
)
async def test_lasting_symptom_recommends_clinic(content: str) -> None:
    state = await ask(deps_with([efficacy(TYLENOL_LIKE)], CheckerByDrug()), content)

    assert state["content"].endswith(f"{CLOSING_NOTICE} {VISIT_CLINIC_NOTICE}")


@pytest.mark.asyncio
async def test_lasting_unknown_symptom_also_recommends_clinic() -> None:
    state = await ask(deps_with([], CheckerByDrug()), "손목이 며칠째 뻐근해")

    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert state["content"] == f"{NO_EVIDENCE_REPLY} {VISIT_CLINIC_NOTICE}"


@pytest.mark.asyncio
async def test_short_symptom_has_no_clinic_notice() -> None:
    state = await ask(deps_with([efficacy(TYLENOL_LIKE)], CheckerByDrug()))

    assert VISIT_CLINIC_NOTICE not in state["content"]
