"""상담 agent 도구 실행: 약 확정, 근거 모으기, 확인하지 못한 약 안내. DB와 OpenAI는 부르지 않는다."""

import json
from typing import Any

import pytest
from langgraph.runtime import Runtime

from app.clients.tool_calling import ToolTurn
from app.graph.adapters.base import DrugCandidate, GuardrailResult, SafetyCheckOutcome
from app.graph.adapters.stubs import SubstringVerifier
from app.graph.agent_builder import build_agent_graph
from app.graph.deps import ChatDeps
from app.graph.messages import (
    CLARIFY_REPLIES,
    drug_not_found_reply,
    unchecked_drugs_notice,
)
from app.graph.state import Evidence, GuardVerdict
from app.graph.tool_runners import run_tool
from app.graph.tools import ToolResult, ToolStatus, parse_tool_input
from app.schemas.chat import ChatRequest, HistoryItem, ResponseType, Topic
from tests.chat_fake import (
    FakeDrugFinder,
    FakeGuardrail,
    FakeSafetyChecker,
    FakeSearcher,
    make_deps,
    make_request,
    make_source,
    make_symptom_deps,
)
from tests.test_chat_agent import FakeAgentModel, choose

# make_request의 먹는 약: ○○정(처방 이름 '감기약'), △△ 비타민(영양제)
CURRENT_SEQ = "200000001"
NEW_SEQ = "200000004"
NEW_NAME = "◇◇콜드시럽"
FINDER = FakeDrugFinder({NEW_NAME: [DrugCandidate(NEW_SEQ, NEW_NAME, 1.0)]})

WARNING_MESSAGE = "함께 먹으면 안 되는 성분 조합이 있어요."
WARNING = {
    "warningType": "CONTRAINDICATION",
    "itemSeq": NEW_SEQ,
    "itemName": NEW_NAME,
    "relatedItemSeq": CURRENT_SEQ,
    "relatedItemName": "○○정",
    "message": WARNING_MESSAGE,
}
WARNED = SafetyCheckOutcome(
    evidence=(
        Evidence(f"SAF:CONTRAINDICATION:{NEW_SEQ}:{CURRENT_SEQ}:0", WARNING_MESSAGE),
    ),
    warnings=(WARNING,),
)
DOCUMENT = Evidence("SRC:1", "졸음이 올 수 있습니다.", make_source(section="주의"))


def drugs_json(*names: str, **values: Any) -> str:
    drugs = [{"name": name, "is_product_name": True} for name in names]
    return json.dumps({"drugs": drugs, **values}, ensure_ascii=False)


async def run(
    name: str, arguments: str, request: ChatRequest, deps: ChatDeps
) -> ToolResult:
    return await run_tool(
        parse_tool_input(name, arguments),
        {"request": request, "masked_content": request.content},
        Runtime(context=deps),
    )


# ---------------------------------------------------------------- check_combination


@pytest.mark.asyncio
async def test_combination_collects_warning_and_document() -> None:
    checker, searcher = FakeSafetyChecker(WARNED), FakeSearcher([DOCUMENT])
    deps = make_deps(
        drug_finder=FINDER, safety_checker=checker, document_searcher=searcher
    )
    request = make_request(Topic.COMBINATION, f"{NEW_NAME} 같이 먹어도 돼?")

    result = await run("check_combination", drugs_json(NEW_NAME), request, deps)

    assert result.status == ToolStatus.FOUND
    # 설명서 문장에는 어느 약의 내용인지 이름이 붙는다
    assert [e.text for e in result.evidence] == [
        WARNING_MESSAGE,
        "약: ○○정\n졸음이 올 수 있습니다.",
    ]
    assert result.cards[0].warnings == [WARNING]
    assert result.notices == ()
    assert checker.calls[0]["current"] == [CURRENT_SEQ]
    assert checker.calls[0]["candidate"] == [NEW_SEQ]
    assert searcher.calls[0].item_seqs == (NEW_SEQ, CURRENT_SEQ)
    assert searcher.calls[0].sections == ("상호작용", "주의")


@pytest.mark.asyncio
async def test_drug_said_earlier_is_checked_and_searched_by_name() -> None:
    searcher = FakeSearcher()
    deps = make_deps(drug_finder=FINDER, document_searcher=searcher)
    request = make_request(Topic.COMBINATION, "그럼 같이 먹어도 돼?").model_copy(
        update={"history": [HistoryItem(role="USER", content=f"{NEW_NAME} 샀어")]}
    )

    result = await run("check_combination", drugs_json(NEW_NAME), request, deps)

    assert result.status == ToolStatus.NO_EVIDENCE
    assert searcher.calls[0].text == f"{NEW_NAME} 그럼 같이 먹어도 돼?"


@pytest.mark.asyncio
async def test_strength_is_left_out_of_search_text() -> None:
    """검색기는 '가나다정500밀리그램'을 약 이름으로 알아보지 못한다"""
    name = "가나다정500밀리그램(아세트아미노펜)"
    searcher = FakeSearcher()
    finder = FakeDrugFinder({"가나다정": [DrugCandidate(NEW_SEQ, name, 1.0)]})
    deps = make_deps(drug_finder=finder, document_searcher=searcher)
    request = make_request(Topic.COMBINATION, "가나다정 같이 먹어도 돼?")

    await run("check_combination", drugs_json("가나다정"), request, deps)

    assert searcher.calls[0].text == "가나다 가나다정 같이 먹어도 돼?"


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["check_combination", "search_drug_info"])
async def test_only_supplement_never_searches_every_drug(tool: str) -> None:
    searcher = FakeSearcher([DOCUMENT])
    request = make_request(Topic.COMBINATION, "△△ 비타민 같이 먹어도 돼?")
    values = {"query": "효과", "section": "효능"} if tool == "search_drug_info" else {}

    result = await run(
        tool,
        drugs_json("△△ 비타민", **values),
        request,
        make_deps(document_searcher=searcher),
    )

    assert result.status == ToolStatus.NO_EVIDENCE
    assert searcher.calls == []


@pytest.mark.asyncio
async def test_unchecked_drugs_are_told() -> None:
    """영양제, 품목기준코드 없이 등록한 약, 한 번에 확인하는 수(3개)를 넘은 약"""
    current = make_request(Topic.COMBINATION, "질문").context.medications[0]
    no_code = current.model_copy(update={"item_seq": None, "display_name": "직접쓴약"})
    names = [NEW_NAME, "△△ 비타민", "○○정", "네번째약"]
    request = make_request(Topic.COMBINATION, f"{', '.join(names)} 같이 먹어도 돼?")
    request.context.medications.append(no_code)

    result = await run(
        "check_combination",
        drugs_json(*names),
        request,
        make_deps(drug_finder=FINDER),
    )

    assert result.notices == (unchecked_drugs_notice("네번째약, △△ 비타민, 직접쓴약"),)


# ---------------------------------------------------------------- 되묻기


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("names", "reply"),
    [
        ([], CLARIFY_REPLIES[Topic.COMBINATION]),
        (["지어낸약"], CLARIFY_REPLIES[Topic.COMBINATION]),  # 사용자가 말하지 않은 약
        (["없는약"], drug_not_found_reply("없는약")),
    ],
)
async def test_unconfirmed_drug_is_asked_again(names: list[str], reply: str) -> None:
    checker, searcher = FakeSafetyChecker(WARNED), FakeSearcher([DOCUMENT])
    deps = make_deps(safety_checker=checker, document_searcher=searcher)
    request = make_request(Topic.COMBINATION, "없는약 같이 먹어도 돼?")
    info = {"query": "효과", "section": "효능"}

    for tool, values in (("check_combination", {}), ("search_drug_info", info)):
        result = await run(tool, drugs_json(*names, **values), request, deps)
        assert (result.status, result.reply) == (ToolStatus.ASK_USER, reply)

    assert checker.calls == []
    assert searcher.calls == []


# ---------------------------------------------------------------- search_drug_info


@pytest.mark.asyncio
async def test_drug_info_searches_chosen_section_of_that_drug() -> None:
    searcher = FakeSearcher([DOCUMENT])
    request = make_request(Topic.OTHER, f"{NEW_NAME} 먹으면 졸려?")

    result = await run(
        "search_drug_info",
        drugs_json(NEW_NAME, query="졸" * 600, section="부작용"),
        request,
        make_deps(drug_finder=FINDER, document_searcher=searcher),
    )

    (question,) = searcher.calls
    assert question.text.startswith(f"{NEW_NAME} 졸")
    assert len(question.text) == 500  # SRC-01 query 최대 길이
    assert question.sections == ("부작용", "주의")
    assert question.item_seqs == (NEW_SEQ,)
    assert result.evidence[0].text == "약: ○○정\n졸음이 올 수 있습니다."


# ---------------------------------------------------------------- find_symptom_ingredients


@pytest.mark.asyncio
async def test_symptom_tool_returns_ingredient_without_product_name() -> None:
    result = await run(
        "find_symptom_ingredients",
        "{}",
        make_request(Topic.SYMPTOM, "머리가 아파"),
        make_symptom_deps(),
    )

    (evidence,) = result.evidence
    assert "아세트아미노펜" in evidence.text
    assert "○○정" not in evidence.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "outcome"),
    [
        ("새끼발가락이 근질근질", None),  # 매핑표에 없는 증상
        ("머리가 아파", SafetyCheckOutcome()),  # 확인하지 못한 약은 안내하지 않는다
    ],
)
async def test_symptom_tool_has_no_evidence(
    question: str, outcome: SafetyCheckOutcome | None
) -> None:
    checker = {} if outcome is None else {"safety_checker": FakeSafetyChecker(outcome)}

    result = await run(
        "find_symptom_ingredients",
        "{}",
        make_request(Topic.SYMPTOM, question),
        make_symptom_deps(**checker),
    )

    assert result.status == ToolStatus.NO_EVIDENCE


# ---------------------------------------------------------------- 도구 호출 → 근거 검증


@pytest.mark.asyncio
async def test_contraindication_stays_even_if_model_leaves_it_out() -> None:
    deps = make_deps(
        agent_model=FakeAgentModel(
            choose("check_combination", drugs_json(NEW_NAME)),
            ToolTurn(text="졸음이 올 수 있습니다."),
        ),
        guardrail=FakeGuardrail(GuardrailResult(GuardVerdict.PASS)),
        drug_finder=FINDER,
        safety_checker=FakeSafetyChecker(WARNED),
        document_searcher=FakeSearcher([DOCUMENT]),
        verifier=SubstringVerifier(),
    )
    request = make_request(Topic.COMBINATION, f"{NEW_NAME} 같이 먹어도 돼?")

    state = await build_agent_graph().ainvoke({"request": request}, context=deps)

    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"].startswith(f"{NEW_NAME}, ○○정: {WARNING_MESSAGE}")
    assert "졸음이 올 수 있습니다." in state["content"]
    assert state["cards"][0].warnings == [WARNING]
