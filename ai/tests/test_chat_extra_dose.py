"""추가 복용 (더 먹어도 돼요?) 테스트

질문 속 약 확정 → 처방약이면 거절 → 일반약이면 같은 성분 양을 하루 최대 용량과 비교
판정 기준: DRG-02 '추가 복용 판정' (12/22)
"""

from dataclasses import replace
from typing import Any

import pytest

from app.graph.adapters.base import (
    DosageLimit,
    DrugCandidate,
    DrugMention,
    IngredientAmount,
    IngredientDailyMax,
    MaxBasis,
    MaxPeriod,
)
from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.messages import (
    CLARIFY_REPLIES,
    CLOSING_NOTICE,
    EXTRA_AMOUNT_CLARIFY_REPLY,
    NO_EVIDENCE_REPLY,
    REFUSAL_REPLY,
)
from app.graph.nodes.dose import (
    DoseAmounts,
    ExtraAmount,
    Verdict,
    judge,
    parse_extra_amount,
)
from app.graph.state import Agent
from app.schemas.chat import CardType, ChatRequest, Intent, ResponseType, Source, Topic
from app.services.ingredient_daily_max import build_daily_max
from tests.chat_fake import (
    OTC_MEDICATION,
    OTC_SEQ,
    FakeClassifier,
    FakeDosageLimitFinder,
    FakeDrugFinder,
    FakeDrugNameExtractor,
    FakeIngredientFinder,
    FakeWriter,
    make_deps,
    make_request,
)
from tests.test_ingredient_daily_max import EASYLONG, EASYLONG_RULES

GRAPH = build_chat_graph()

NEW_RX_SEQ = "200000030"
OTHER_OTC_SEQ = "200000020"  # 같은 성분이 든 다른 일반약
ACETAMINOPHEN = "아세트아미노펜"
ACETAMINOPHEN_CODE = "M000001"
DUR_SOURCE = "식약처 DUR 성분정보(용량주의)"

OTHER_OTC_MEDICATION: dict[str, Any] = {
    "medicationId": 51,
    "itemSeq": OTHER_OTC_SEQ,
    "displayName": "☆☆콜드정",
    "medicationType": "OTC",
    "doseAmount": 2,
    "doseUnit": "정",
    "dailyFrequency": 3,
    "durationType": "THREE_DAYS",
}
# DRG-01에서 성분을 찾지 못하는 처방약
UNKNOWN_RX_MEDICATION: dict[str, Any] = {
    "medicationId": 52,
    "itemSeq": "200000040",
    "displayName": "□□정",
    "medicationType": "PRESCRIPTION",
    "prescriptionName": "혈압약",
    "doseAmount": 1,
    "doseUnit": "정",
    "durationType": "CONTINUOUS",
}


def acetaminophen(amount: float, **changes: Any) -> IngredientAmount:
    # 염이 아닌 성분이라 유효성분 함량에도 염 함량을 넣는다 (DRG-01 12/22). 1정 기준
    ingredient = IngredientAmount(
        ACETAMINOPHEN_CODE, ACETAMINOPHEN, amount, amount, "mg", 1, "정"
    )
    return replace(ingredient, **changes)


INGREDIENTS = {
    OTC_SEQ: [acetaminophen(500)],
    OTHER_OTC_SEQ: [
        acetaminophen(300),
        IngredientAmount("M000002", "클로르페니라민말레산염", None, 2, "mg", 1, "정"),
    ],
}
DUR_RULE = IngredientDailyMax(
    ingredient_name=ACETAMINOPHEN,
    max_daily_qty="아세트아미노펜 4,000밀리그램",
    max_amount=4000,
    max_unit="mg",
    basis=MaxBasis.ACTIVE,
    period=MaxPeriod.DAY,
    condition=None,
    source_name=DUR_SOURCE,
)


def otc_limit(*rules: IngredientDailyMax) -> DosageLimit:
    # 허가 용법: 1회 최대 2정, 하루 최대 8정
    return DosageLimit(
        item_seq=OTC_SEQ,
        item_name="◎◎정",
        dose_unit="정",
        dose_max=2,
        daily_max=8,
        daily_max_unit="정",
        limit_source="UD_DOC",
        ingredient_daily_max=rules,
    )


async def run(request: ChatRequest, deps: ChatDeps) -> dict[str, Any]:
    return await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)


def extra_dose_deps(mentions: list[DrugMention], **overrides: Any) -> ChatDeps:
    return make_deps(
        intent_classifier=FakeClassifier(Intent.EXTRA_DOSE_CHECK),
        drug_name_extractor=FakeDrugNameExtractor(mentions),
        **overrides,
    )


def dose(record_id: int, medication_id: int, status: str, amount: float) -> dict:
    return {
        "doseRecordId": record_id,
        "medicationId": medication_id,
        "doseStatus": status,
        "doseAmount": amount,
        "doseUnit": "정",
    }


def otc_request(content: str, today: list[dict], *others: dict) -> ChatRequest:
    return make_request(
        Topic.EXTRA_DOSE,
        content,
        medications=[OTC_MEDICATION, OTHER_OTC_MEDICATION, *others],
        todayDoses=today,
    )


def comparison_deps(
    limit: DosageLimit | None = None,
    ingredients: dict[str, list[IngredientAmount]] | None = None,
    other_limit: DosageLimit | None = None,
    **overrides: Any,
) -> ChatDeps:
    limits = {OTC_SEQ: limit or otc_limit(DUR_RULE)}
    if other_limit is not None:
        limits[OTHER_OTC_SEQ] = other_limit
    return extra_dose_deps(
        [DrugMention("◎◎정", True)],
        dosage_limit_finder=FakeDosageLimitFinder(limits),
        ingredient_finder=FakeIngredientFinder(ingredients or INGREDIENTS),
        **overrides,
    )


def rows(state: dict[str, Any]) -> list[str]:
    return [row["value"] for row in state["cards"][0].rows]


def dose_text(state: dict[str, Any]) -> str:
    return next(e.text for e in state["evidence"] if e.evidence_id.startswith("DOSE:"))


def verdict_row(state: dict[str, Any]) -> dict[str, str]:
    return state["cards"][0].rows[-1]


# ---------- 처방약 거절 (12/21 김성은님과 합의: GRD-01은 이 주제에서 RX_DOSE_CHANGE를 넘긴다)


@pytest.mark.asyncio
async def test_current_prescription_drug_is_refused_without_comparing() -> None:
    # make_request의 ○○정은 처방약 (처방 이름 '감기약')
    limits = FakeDosageLimitFinder()
    deps = extra_dose_deps([DrugMention("감기약", False)], dosage_limit_finder=limits)

    state = await run(make_request(Topic.EXTRA_DOSE, "감기약 두 알 먹어도 돼?"), deps)

    assert state["agent"] == Agent.EXTRA_DOSE
    assert state["response_type"] == ResponseType.REFUSAL
    assert state["content"] == REFUSAL_REPLY
    assert limits.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("etc_otc", ["ETC", None])
async def test_drug_found_by_name_is_refused_unless_otc(etc_otc: str | None) -> None:
    # 일반약인지 모르면 처방약처럼 거절한다
    finder = FakeDrugFinder(
        {"◆◆정": [DrugCandidate(NEW_RX_SEQ, "◆◆정", 1.0, etc_otc=etc_otc)]}
    )
    deps = extra_dose_deps([DrugMention("◆◆정", True)], drug_finder=finder)

    state = await run(make_request(Topic.EXTRA_DOSE, "◆◆정 두 알 먹어도 돼?"), deps)

    assert state["response_type"] == ResponseType.REFUSAL
    assert state["content"] == REFUSAL_REPLY


@pytest.mark.asyncio
async def test_question_without_drug_name_asks_again() -> None:
    state = await run(
        make_request(Topic.EXTRA_DOSE, "두 알 먹어도 돼?"), extra_dose_deps([])
    )

    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == CLARIFY_REPLIES[Topic.EXTRA_DOSE]


# ---------- 하루 최대 용량 비교


@pytest.mark.asyncio
async def test_otc_dose_is_compared_with_dur_daily_max() -> None:
    limits = FakeDosageLimitFinder({OTC_SEQ: otc_limit(DUR_RULE)})
    ingredients = FakeIngredientFinder(INGREDIENTS)
    deps = extra_dose_deps(
        [DrugMention("◎◎정", True)],
        dosage_limit_finder=limits,
        ingredient_finder=ingredients,
    )
    today = [dose(9020, 50, "TAKEN", 2)]

    state = await run(otc_request("◎◎정 두 알 더 먹어도 돼?", today), deps)

    # 생년월일 1954-03-02, 오늘 2026-12-21 → 만 72세
    assert limits.calls == [(OTC_SEQ, 72)]
    assert ingredients.calls == [[OTC_SEQ]]
    key = f"{OTC_SEQ}:{ACETAMINOPHEN_CODE}"
    lim, dose_evidence = state["evidence"]
    assert [lim.evidence_id, dose_evidence.evidence_id] == [f"LIM:{key}", f"DOSE:{key}"]
    assert lim.text == "아세트아미노펜 하루 최대 용량은 4,000mg이에요."
    assert dose_evidence.text == (
        "앱에 기록된 오늘 아세트아미노펜 복용량은 1,000mg이에요. "
        "여기에 ◎◎정 2정 더 드시면 모두 2,000mg이에요. "
        "하루 최대 용량 4,000mg을 넘지 않아요."
    )
    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"].endswith(CLOSING_NOTICE)
    assert state["sources"] == [
        Source(
            item_seq=OTC_SEQ,
            item_name="◎◎정",
            source_name=DUR_SOURCE,
            section="용법",
        )
    ]
    (card,) = state["cards"]
    assert card.card_type == CardType.CHECK_RESULT
    assert [row["value"] for row in card.rows] == [
        "1,000mg",
        "2,000mg",
        "4,000mg",
        "넘지 않아요",
    ]


@pytest.mark.asyncio
async def test_same_ingredient_of_other_drugs_and_remaining_schedule_are_added() -> (
    None
):
    today = [
        dose(9021, 51, "TAKEN", 2),  # ☆☆콜드정 2정 = 600mg
        dose(9022, 51, "SCHEDULED", 2),  # 저녁 남은 일정 600mg
        dose(9023, 51, "MISSED", 2),  # 못 먹은 회차는 더하지 않는다
    ]

    # '하나 더'는 단위를 말하지 않아 등록한 복용 단위(정)로 본다
    state = await run(otc_request("◎◎정 하나 더 먹어도 돼?", today), comparison_deps())

    text = dose_text(state)
    assert "오늘 아세트아미노펜 복용량은 600mg이에요." in text
    assert "오늘 남은 복용 일정까지 더하면 1,200mg이에요." in text
    assert "◎◎정 1정 더 드시면 모두 1,700mg이에요." in text


@pytest.mark.asyncio
async def test_exceeding_daily_max_is_warned() -> None:
    today = [dose(9024, 50, "TAKEN", 7)]  # 3,500mg

    state = await run(otc_request("◎◎정 두 알 더 먹어도 돼?", today), comparison_deps())

    assert "하루 최대 용량 4,000mg을 넘어요." in dose_text(state)
    assert verdict_row(state) == {
        "label": "하루 최대 용량을 넘는지",
        "value": "넘어요",
        "level": "WARNING",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ingredient",
    [
        # 단위가 달라 더할 수 없다
        acetaminophen(500, unit="IU"),
        # 함량의 기준 분량을 모른다
        acetaminophen(500, per_amount=None),
        # 함량이 100mL 기준인데 복용량은 정
        acetaminophen(500, per_amount=100, per_unit="mL"),
    ],
)
async def test_amounts_that_cannot_be_added_need_check(
    ingredient: IngredientAmount,
) -> None:
    state = await run(
        otc_request("◎◎정 두 알 더 먹어도 돼?", []),
        comparison_deps(ingredients={OTC_SEQ: [ingredient]}),
    )

    assert dose_text(state) == (
        "하루 최대 용량을 넘는지는 확실하지 않아요. 약사에게 확인해 주세요."
    )
    assert rows(state) == ["확인 필요", "확인 필요", "4,000mg", "확인 필요"]
    assert verdict_row(state)["level"] == "WARNING"


@pytest.mark.asyncio
async def test_salt_amount_is_used_when_active_amount_is_missing() -> None:
    # 유효성분 기준 규칙인데 activeAmount가 없으면 UNKNOWN 규칙: 염 합계가 넘지 않으면 '넘지 않아요'
    ingredients = {OTC_SEQ: [acetaminophen(500, active_amount=None)]}

    state = await run(
        otc_request("◎◎정 두 알 더 먹어도 돼?", []),
        comparison_deps(ingredients=ingredients),
    )

    assert rows(state) == ["0mg", "1,000mg", "4,000mg", "넘지 않아요"]


@pytest.mark.asyncio
async def test_salt_below_active_needs_check() -> None:
    # 염 함량 < 유효성분 함량이면 UNKNOWN 규칙의 전제가 깨진다 (DRG-02 12/22)
    ingredients = {OTC_SEQ: [acetaminophen(500, active_amount=520)]}

    state = await run(
        otc_request("◎◎정 두 알 더 먹어도 돼?", []),
        comparison_deps(ingredients=ingredients),
    )

    assert verdict_row(state)["value"] == "확인 필요"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "changes", [{"period": MaxPeriod.WEEK}, {"condition": "고령자"}]
)
async def test_rule_that_cannot_be_judged_needs_check(changes: dict[str, Any]) -> None:
    limit = otc_limit(replace(DUR_RULE, **changes))

    state = await run(
        otc_request("◎◎정 두 알 더 먹어도 돼?", []), comparison_deps(limit)
    )

    lim = state["evidence"][0]
    assert (
        lim.text
        == "아세트아미노펜 최대 용량 기준은 '아세트아미노펜 4,000밀리그램'이에요."
    )
    assert rows(state)[2:] == ["확인 필요", "확인 필요"]


@pytest.mark.asyncio
async def test_conflicting_rules_do_not_show_source_text_as_limit() -> None:
    # DRG-02가 실제로 만든 값을 쓴다. 이지롱내복액은 시럽 규칙이 150mg과 120mg 두 개다
    found = build_daily_max("이지롱내복액", EASYLONG, EASYLONG_RULES)[0]
    rule = IngredientDailyMax(
        ingredient_name=found.ingredient_name,
        max_daily_qty=found.max_daily_qty,
        max_amount=found.max_amount,
        max_unit=found.max_unit,
        basis=MaxBasis(found.basis.value),
        period=MaxPeriod(found.period.value),
        condition=found.condition,
        source_name=found.source_name,
    )
    limit = replace(otc_limit(rule), daily_max=None, daily_max_unit=None)
    name = found.ingredient_name
    amount = IngredientAmount("M000003", name, 50, 50, "mg", 1, "정")
    deps = comparison_deps(limit, {OTC_SEQ: [amount]})

    state = await run(otc_request("◎◎정 두 알 더 먹어도 돼?", []), deps)

    texts = [e.text for e in state["evidence"]]
    assert texts[0] == f"{name} 하루 최대 용량은 숫자로 확인할 수 없어요."
    assert not any("150" in text or "120" in text for text in texts)
    assert verdict_row(state)["value"] == "확인 필요"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("taken", "expected_value"),
    [
        (2, "넘지 않아요"),  # 1,000 + 600 + 1,000mg ≤ 가장 작은 3,000mg
        (4, "확인 필요"),  # 2,000 + 600 + 1,000mg: 3,000mg과 4,000mg 사이
        (7, "넘어요"),  # 3,500 + 600 + 1,000mg > 가장 큰 4,000mg
    ],
)
async def test_different_max_per_drug_uses_lowest_and_highest(
    taken: float, expected_value: str
) -> None:
    # ☆☆콜드정은 같은 성분 최대량이 3,000mg (제형에 따라 다를 수 있다, DRG-02 12/22)
    other_rule = replace(DUR_RULE, max_amount=3000)
    other = replace(otc_limit(other_rule), item_seq=OTHER_OTC_SEQ, item_name="☆☆콜드정")
    today = [dose(9027, 50, "TAKEN", taken), dose(9028, 51, "TAKEN", 2)]

    state = await run(
        otc_request("◎◎정 두 알 더 먹어도 돼?", today),
        comparison_deps(other_limit=other),
    )

    lim = state["evidence"][0]
    assert (
        lim.text == "아세트아미노펜 하루 최대 용량은 약에 따라 3,000mg~4,000mg이에요."
    )
    assert verdict_row(state)["value"] == expected_value


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("taken", "expected_value"),
    [
        (
            2,
            "확인 필요",
        ),  # 1,000 + 1,000mg: 모르는 약이 있어 '넘지 않아요'라고 말하지 않는다
        (7, "넘어요"),  # 3,500 + 1,000mg: 모르는 약을 빼도 이미 넘는다
    ],
)
async def test_unknown_medication_today_blocks_only_not_exceeded(
    taken: float, expected_value: str
) -> None:
    today = [dose(9025, 50, "TAKEN", taken), dose(9026, 52, "TAKEN", 1)]
    request = otc_request("◎◎정 두 알 더 먹어도 돼?", today, UNKNOWN_RX_MEDICATION)

    state = await run(request, comparison_deps())

    assert verdict_row(state)["value"] == expected_value
    has_reason = "성분을 확인할 수 없는 약이 있어요." in dose_text(state)
    assert has_reason is (expected_value == "확인 필요")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "limit",
    [otc_limit(), otc_limit(replace(DUR_RULE, max_amount=None))],
    ids=["no-dur-rule", "dur-max-null"],
)
async def test_product_daily_max_is_used_when_dur_max_is_missing(
    limit: DosageLimit,
) -> None:
    # DUR 최대량이 없고 이 제품에서만 먹었으면 허가 용법의 하루 최대 8정과 비교 (DRG-02 12/22)
    today = [dose(9029, 50, "TAKEN", 3)]

    state = await run(
        otc_request("◎◎정 한 알 더 먹어도 돼?", today), comparison_deps(limit)
    )

    lim = state["evidence"][0]
    assert lim.text == "◎◎정 하루 최대 용량은 8정이에요."
    assert lim.source is not None
    assert lim.source.source_name == "식약처 의약품 허가정보(용법)"
    assert dose_text(state) == (
        "앱에 기록된 오늘 ◎◎정 복용량은 3정이에요. "
        "여기에 ◎◎정 1정 더 드시면 모두 4정이에요. "
        "하루 최대 용량 8정을 넘지 않아요."
    )
    assert rows(state) == ["3정", "4정", "8정", "넘지 않아요"]


@pytest.mark.asyncio
@pytest.mark.parametrize("limit_source", ["EASY_DOC", "EASY_CALCULATED"])
async def test_easy_daily_max_shows_easy_drug_source(limit_source: str) -> None:
    # 허가 용법을 읽지 못해 e약은요에서 읽거나 계산한 최대 용량은 출처도 e약은요로 보여 준다
    limit = replace(otc_limit(), limit_source=limit_source)
    today = [dose(9029, 50, "TAKEN", 3)]

    state = await run(
        otc_request("◎◎정 한 알 더 먹어도 돼?", today), comparison_deps(limit)
    )

    lim = state["evidence"][0]
    assert lim.source is not None
    assert lim.source.source_name == "식약처 의약품개요정보(e약은요)"


@pytest.mark.asyncio
async def test_product_daily_max_needs_check_when_other_products_have_ingredient() -> (
    None
):
    # 같은 성분을 다른 약(☆☆콜드정)으로도 먹었으면 제품 단위로 더할 수 없다
    today = [dose(9030, 51, "TAKEN", 2)]

    state = await run(
        otc_request("◎◎정 한 알 더 먹어도 돼?", today), comparison_deps(otc_limit())
    )

    assert rows(state) == ["확인 필요", "확인 필요", "8정", "확인 필요"]


@pytest.mark.asyncio
async def test_combination_product_daily_max_makes_one_card() -> None:
    # ☆☆콜드정은 성분이 두 개지만 제품 하루 최대 용량 비교는 한 번만 보여 준다
    limit = replace(otc_limit(), item_seq=OTHER_OTC_SEQ, item_name="☆☆콜드정")
    deps = extra_dose_deps(
        [DrugMention("☆☆콜드정", True)],
        dosage_limit_finder=FakeDosageLimitFinder({OTHER_OTC_SEQ: limit}),
        ingredient_finder=FakeIngredientFinder(INGREDIENTS),
    )

    state = await run(otc_request("☆☆콜드정 두 알 더 먹어도 돼?", []), deps)

    (card,) = state["cards"]
    assert [row["value"] for row in card.rows] == ["0정", "2정", "8정", "넘지 않아요"]


@pytest.mark.asyncio
async def test_missing_daily_max_answers_no_evidence_without_writing() -> None:
    # 기본 어댑터(EmptyDosageLimitFinder)는 하루 최대 용량을 모른다 (정책정의서 4번, 12/9)
    writer = FakeWriter("지어낸 답변")
    deps = extra_dose_deps([DrugMention("◎◎정", True)], answer_writer=writer)

    state = await run(otc_request("◎◎정 두 알 더 먹어도 돼?", []), deps)

    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert state["content"] == NO_EVIDENCE_REPLY
    assert writer.call_count == 0


@pytest.mark.asyncio
async def test_supplement_only_answers_no_evidence() -> None:
    # make_request의 △△ 비타민은 영양제라 비교할 약이 없다
    deps = extra_dose_deps([DrugMention("△△ 비타민", True)])

    state = await run(make_request(Topic.EXTRA_DOSE, "△△ 비타민 하나 더?"), deps)

    assert state["response_type"] == ResponseType.NO_EVIDENCE


# ---------- 더 먹을 양 (#85 리뷰: 짐작해서 계산하지 않는다)


@pytest.mark.asyncio
async def test_amount_already_taken_is_not_read_as_extra() -> None:
    # 기록 7정(3,500mg) + 이번 2정(1,000mg) = 4,500mg. 이미 먹은 '1알'을 더 먹을 양으로 읽으면 4,000mg이 된다
    today = [dose(9031, 50, "TAKEN", 7)]
    content = "◎◎정 아침에 1알 먹었는데 2알 더 먹어도 돼?"

    state = await run(otc_request(content, today), comparison_deps())

    assert "◎◎정 2정 더 드시면 모두 4,500mg이에요." in dose_text(state)
    assert verdict_row(state)["value"] == "넘어요"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content",
    [
        "◎◎정 더 먹어도 돼?",  # 양을 말하지 않음
        "◎◎정 1알 먹었는데 더 먹어도 돼?",  # 이미 먹은 양만 말함
        "◎◎정 1알 더 아니면 2알 더 먹어도 돼?",  # 양이 둘
        "◎◎정 하루 세 번 먹는 약인데 더 먹어도 돼?",  # 하루 복용 횟수
        "◎◎정 2알 먹고 더 먹어도 돼?",  # 이미 먹은 양
    ],
)
async def test_unclear_extra_amount_asks_again_without_comparing(content: str) -> None:
    limits = FakeDosageLimitFinder({OTC_SEQ: otc_limit(DUR_RULE)})
    deps = extra_dose_deps([DrugMention("◎◎정", True)], dosage_limit_finder=limits)
    today = [dose(9032, 50, "TAKEN", 2)]  # 리뷰 조건: 등록 1회 1정, 오늘 기록 2정

    state = await run(otc_request(content, today), deps)

    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == EXTRA_AMOUNT_CLARIFY_REPLY
    assert limits.calls == []


@pytest.mark.asyncio
async def test_one_more_dose_uses_registered_dose_amount() -> None:
    # '한 번 더' = 등록한 1회 복용량 (◎◎정 1정)
    state = await run(otc_request("◎◎정 한 번 더 먹어도 돼?", []), comparison_deps())

    assert "◎◎정 1정 더 드시면 모두 500mg이에요." in dose_text(state)


@pytest.mark.asyncio
async def test_one_more_dose_of_unregistered_drug_asks_again() -> None:
    # 등록하지 않은 약은 1회 복용량을 모른다
    finder = FakeDrugFinder(
        {"◆◆정": [DrugCandidate(NEW_RX_SEQ, "◆◆정", 1.0, etc_otc="OTC")]}
    )
    deps = extra_dose_deps([DrugMention("◆◆정", True)], drug_finder=finder)

    state = await run(make_request(Topic.EXTRA_DOSE, "◆◆정 한 번 더 먹어도 돼?"), deps)

    assert state["content"] == EXTRA_AMOUNT_CLARIFY_REPLY


@pytest.mark.asyncio
async def test_permission_sentence_never_reaches_user() -> None:
    # '넘지 않아요'가 복용 허가로 이어지면 안 된다 (#85 리뷰). 기본 검증기(GRD-02)로 교체돼도 이 테스트로 확인
    writer = FakeWriter("하루 최대 용량 4,000mg을 넘지 않아요. 더 드셔도 돼요.")

    state = await run(
        otc_request("◎◎정 두 알 더 먹어도 돼?", []),
        comparison_deps(answer_writer=writer),
    )

    assert state["response_type"] == ResponseType.ANSWER
    assert "드셔도" not in state["content"]
    assert "넘지 않아요" in state["content"]


# ---------- 판정 기준과 숫자 읽기


def amounts(expected: float) -> DoseAmounts:
    return DoseAmounts(ACETAMINOPHEN, taken=expected, remaining=0, extra=0, unit="mg")


@pytest.mark.parametrize(
    ("basis", "salt", "active", "expected"),
    [
        (MaxBasis.SALT, 4100, 3900, Verdict.EXCEEDED),
        (MaxBasis.ACTIVE, 4100, 3900, Verdict.NOT_EXCEEDED),
        # SALT·ACTIVE 합계를 쓸 수 없으면 UNKNOWN 규칙으로 본다 (DRG-02 12/22)
        (MaxBasis.SALT, None, 3900, Verdict.NEEDS_CHECK),
        (MaxBasis.SALT, None, 4100, Verdict.EXCEEDED),
        (MaxBasis.ACTIVE, 3900, None, Verdict.NOT_EXCEEDED),
        (MaxBasis.ACTIVE, None, None, Verdict.NEEDS_CHECK),
        # UNKNOWN: 염 합계가 넘지 않으면 '넘지 않음', 유효성분 합계가 넘으면 '넘음', 그 밖은 '확인 필요'
        (MaxBasis.UNKNOWN, 3900, None, Verdict.NOT_EXCEEDED),
        (MaxBasis.UNKNOWN, None, 4100, Verdict.EXCEEDED),
        (MaxBasis.UNKNOWN, 4200, 3900, Verdict.NEEDS_CHECK),
        (MaxBasis.UNKNOWN, 4200, None, Verdict.NEEDS_CHECK),
    ],
)
def test_judge_follows_drg02_rules(
    basis: MaxBasis, salt: float | None, active: float | None, expected: Verdict
) -> None:
    verdict, _ = judge(
        4000,
        basis,
        amounts(salt) if salt is not None else None,
        amounts(active) if active is not None else None,
    )
    assert verdict == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("두 알 더 먹어도 돼?", ExtraAmount(2, None)),
        ("2정 더 먹어도 돼?", ExtraAmount(2, "정")),
        ("1정 반 더 먹어도 돼?", ExtraAmount(1.5, "정")),
        ("한 알 반 더 먹어도 돼?", ExtraAmount(1.5, None)),
        ("반 알만 더 먹어도 돼?", ExtraAmount(0.5, None)),
        ("하나 더 먹어도 돼?", ExtraAmount(1, None)),
        ("한 포 더 먹어도 돼?", ExtraAmount(1, "포")),
        ("한 번 더 먹어도 돼?", ExtraAmount(1, None, per_dose=True)),
        ("더 두 알 먹어도 돼?", ExtraAmount(2, None)),
        ("아침에 1알 먹었는데 2알 더 먹어도 돼?", ExtraAmount(2, None)),
        (
            "하루 세 번 먹는 약인데 한 번 더 먹어도 돼?",
            ExtraAmount(1, None, per_dose=True),
        ),
        # '더'가 붙지 않은 양은 쓰지 않는다 → 되묻는다
        ("2정 먹어도 돼?", None),
        ("아침에 1알 먹었는데 2알 먹어도 돼?", None),
        ("하루 세 번 먹는 약인데 더 먹어도 돼?", None),  # 하루 복용 횟수
        ("2알 먹고 더 먹어도 돼?", None),  # 이미 먹은 양
        ("1알 더 먹었는데 또 먹어도 돼?", None),  # '더'가 붙어도 이미 먹은 양
        ("더 2시간 기다려야 해?", None),  # 앞에 '더'가 와도 단위가 없으면 양이 아니다
        # 그 밖에 확실하지 않으면 NoneExtraAmount(2, None)),
        # 확실하지 않으면 None → 되묻는다
        ("더 먹어도 돼?", None),
        ("1알 먹었는데 더 먹어도 돼?", None),
        ("1알 더 아니면 2알 더 먹어도 돼?", None),
        ("◎◎정500mg 먹어도 돼?", None),  # mg는 복용량이 아니다
        ("8시간 지났는데 먹어도 돼?", None),
        ("판피린세정 더 먹어도 돼?", None),  # 제품 이름 속 '세정'은 개수가 아니다
    ],
)
def test_parse_extra_amount(text: str, expected: ExtraAmount | None) -> None:
    assert parse_extra_amount(text) == expected
