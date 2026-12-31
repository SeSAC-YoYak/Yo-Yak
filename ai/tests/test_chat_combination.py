"""병용 확인 (같이 먹어도 돼요?) 테스트: 질문 속 약 이름 확정 → SAF-01·상호작용 문장 검색"""

from typing import Any

import pytest

from app.graph.adapters import llm
from app.graph.adapters.base import DrugCandidate, DrugMention, SafetyCheckOutcome
from app.graph.adapters.llm import (
    EXTRACT_TIMEOUT_SECONDS,
    DrugNameExtraction,
    ExtractedDrugName,
    LlmDrugNameExtractor,
    load_prompt,
)
from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.messages import (
    CLARIFY_REPLIES,
    drug_not_found_reply,
    drug_suggestion_reply,
    product_name_needed_reply,
)
from app.graph.nodes.answer import COMBINATION_CHECKS
from app.graph.nodes.drug import confirm_drugs, find_user_texts, pick_confirmed
from app.graph.state import Agent, Evidence, RetrievalRoute, SubQuestion
from app.schemas.chat import (
    CardType,
    ChatRequest,
    HistoryItem,
    Intent,
    ResponseType,
    Topic,
)
from tests.chat_fake import (
    BrokenDrugNameExtractor,
    FakeAlcoholFinder,
    FakeClassifier,
    FakeDrugFinder,
    FakeDrugNameExtractor,
    FakeLlm,
    FakeQueryPlanner,
    FakeSafetyChecker,
    FakeSearcher,
    FakeWriter,
    make_deps,
    make_request,
)

GRAPH = build_chat_graph()

# make_request의 먹는 약: ○○정(처방 이름 '감기약', 200000001), △△ 비타민(영양제)
CURRENT_SEQ = "200000001"
NEW_SEQ = "200000004"
NEW_DRUG = DrugCandidate(NEW_SEQ, "◇◇콜드시럽", 1.0)

WARNING_MESSAGE = (
    "지금 드시는 ○○정과 같은 성분(아세트아미노펜)이 들어 있어요. 약사에게 확인하세요."
)
WARNING = {
    "warningType": "DUPLICATE_INGREDIENT",
    "title": "같은 성분이 있어요",
    "message": WARNING_MESSAGE,
}
SAF_EVIDENCE = Evidence(
    f"SAF:DUPLICATE_INGREDIENT:{NEW_SEQ}:{CURRENT_SEQ}:0", WARNING_MESSAGE
)


async def run(request: ChatRequest, deps: ChatDeps) -> dict[str, Any]:
    return await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)


def combination_deps(mentions: list[DrugMention], **overrides: Any) -> ChatDeps:
    return make_deps(
        intent_classifier=FakeClassifier(Intent.COMBINATION_CHECK),
        drug_name_extractor=FakeDrugNameExtractor(mentions),
        **overrides,
    )


# ---------- 약 확정 → SAF-01·문서 검색 ----------


@pytest.mark.asyncio
async def test_new_drug_is_checked_against_current_drugs() -> None:
    checker = FakeSafetyChecker(
        SafetyCheckOutcome(evidence=(SAF_EVIDENCE,), warnings=(WARNING,))
    )
    searcher = FakeSearcher()
    deps = combination_deps(
        [DrugMention("◇◇콜드시럽", True)],
        drug_finder=FakeDrugFinder({"◇◇콜드시럽": [NEW_DRUG]}),
        safety_checker=checker,
        document_searcher=searcher,
        answer_writer=FakeWriter(WARNING_MESSAGE),
    )

    state = await run(
        make_request(Topic.COMBINATION, "◇◇콜드시럽 같이 먹어도 돼?"), deps
    )

    # 영양제는 SAF-01 currentItemSeqs에서 빠진다
    assert checker.calls == [
        {
            "current": [CURRENT_SEQ],
            "candidate": [NEW_SEQ],
            "checks": list(COMBINATION_CHECKS),
        }
    ]
    # 상호작용 문장은 새 약과 먹는 약의 설명서 안에서 찾는다
    assert searcher.calls[0].item_seqs == (NEW_SEQ, CURRENT_SEQ)
    assert searcher.calls[0].sections == ("상호작용",)
    assert state["response_type"] == ResponseType.ANSWER
    assert state["cards"][0].card_type == CardType.CHECK_RESULT


@pytest.mark.asyncio
async def test_current_drug_named_in_question_is_not_checked_against_itself() -> None:
    finder = FakeDrugFinder({"◇◇콜드시럽": [NEW_DRUG]})
    checker = FakeSafetyChecker()
    deps = combination_deps(
        [DrugMention("감기약", False), DrugMention("◇◇콜드시럽", True)],
        drug_finder=finder,
        safety_checker=checker,
    )

    await run(
        make_request(Topic.COMBINATION, "감기약이랑 ◇◇콜드시럽 같이 먹어도 돼?"), deps
    )

    # '감기약'은 먹는 약의 처방 이름이라 DB에서 다시 찾지 않는다
    assert finder.names == ["◇◇콜드시럽"]
    assert checker.calls[0]["candidate"] == [CURRENT_SEQ, NEW_SEQ]
    assert checker.calls[0]["current"] == []


@pytest.mark.asyncio
async def test_confirmed_combination_goes_to_safety_check_and_document_search() -> None:
    deps = combination_deps([DrugMention("감기약", False)])

    state = await run(make_request(Topic.COMBINATION, "감기약 같이 먹어도 돼?"), deps)

    assert state["agent"] == Agent.COMBINATION
    assert state["candidate_item_seqs"] == [CURRENT_SEQ]
    assert {q.route for q in state["sub_questions"]} == {
        RetrievalRoute.SAFETY_CHECK,
        RetrievalRoute.DOCUMENT_SEARCH,
    }


@pytest.mark.asyncio
async def test_planned_safety_check_gets_confirmed_candidates() -> None:
    # LLM이 나눈 SAFETY_CHECK에는 후보 약이 없다. 코드가 확정한 약으로 채운다
    checker = FakeSafetyChecker()
    searcher = FakeSearcher()
    planner = FakeQueryPlanner(
        [
            SubQuestion("◇◇콜드시럽 병용", RetrievalRoute.SAFETY_CHECK),
            SubQuestion(
                "◇◇콜드시럽 상호작용",
                RetrievalRoute.DOCUMENT_SEARCH,
                sections=("상호작용",),
            ),
        ]
    )
    deps = combination_deps(
        [DrugMention("◇◇콜드시럽", True)],
        drug_finder=FakeDrugFinder({"◇◇콜드시럽": [NEW_DRUG]}),
        safety_checker=checker,
        document_searcher=searcher,
        query_planner=planner,
    )

    await run(
        make_request(Topic.COMBINATION, "◇◇콜드시럽 같이 먹어도 되는지 상호작용도"),
        deps,
    )

    assert checker.calls[0]["candidate"] == [NEW_SEQ]
    assert searcher.calls[0].item_seqs == (NEW_SEQ, CURRENT_SEQ)


# ---------- 약을 확정하지 못하면 되묻기 ----------


@pytest.mark.asyncio
async def test_question_without_drug_name_asks_for_it() -> None:
    checker = FakeSafetyChecker()
    deps = combination_deps([], safety_checker=checker)

    state = await run(make_request(Topic.COMBINATION, "이 약 같이 먹어도 돼?"), deps)

    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == CLARIFY_REPLIES[Topic.COMBINATION]
    assert "sub_questions" not in state
    assert checker.calls == []


@pytest.mark.asyncio
async def test_name_not_in_question_is_dropped() -> None:
    # LLM이 질문에 없는 이름을 지어내면 버린다
    finder = FakeDrugFinder({"◇◇콜드시럽": [NEW_DRUG]})
    deps = combination_deps([DrugMention("◇◇콜드시럽", True)], drug_finder=finder)

    state = await run(make_request(Topic.COMBINATION, "두통약 같이 먹어도 돼?"), deps)

    assert finder.names == []
    assert state["content"] == CLARIFY_REPLIES[Topic.COMBINATION]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "question"),
    [
        ("영양제", "새로 산 영양제 같이 먹어도 돼?"),
        # 성분 이름은 품목명 검색으로 제품을 정할 수 없다 (#64 리뷰)
        ("아세트아미노펜", "아세트아미노펜 같이 먹어도 돼?"),
    ],
)
async def test_kind_or_ingredient_name_asks_product_name(
    name: str, question: str
) -> None:
    finder = FakeDrugFinder()
    deps = combination_deps([DrugMention(name, False)], drug_finder=finder)

    state = await run(make_request(Topic.COMBINATION, question), deps)

    assert finder.names == []
    assert state["content"] == product_name_needed_reply(name)


@pytest.mark.asyncio
async def test_several_similar_drugs_are_suggested_not_picked() -> None:
    found = [
        DrugCandidate("200000005", "□□정500밀리그램", 0.8),
        DrugCandidate("200000006", "□□8시간서방정", 0.7),
        DrugCandidate("200000007", "□□콜드정", 0.6),
        DrugCandidate("200000008", "어린이□□현탁액", 0.5),
    ]
    checker = FakeSafetyChecker()
    deps = combination_deps(
        [DrugMention("□□", True)],
        drug_finder=FakeDrugFinder({"□□": found}),
        safety_checker=checker,
    )

    state = await run(make_request(Topic.COMBINATION, "□□ 같이 먹어도 돼?"), deps)

    assert state["content"] == drug_suggestion_reply(
        ["□□정500밀리그램", "□□8시간서방정", "□□콜드정"]
    )
    assert checker.calls == []


@pytest.mark.asyncio
async def test_corrected_single_result_is_suggested_not_picked() -> None:
    # 오타를 보정해 찾은 약은 하나여도 다른 약일 수 있다 (#64 리뷰: '센트룸' → '펫트룸정')
    corrected = DrugCandidate("200000009", "☆☆정", 0.4, is_corrected=True)
    checker = FakeSafetyChecker()
    deps = combination_deps(
        [DrugMention("★★", True)],
        drug_finder=FakeDrugFinder({"★★": [corrected]}),
        safety_checker=checker,
    )

    state = await run(make_request(Topic.COMBINATION, "★★ 같이 먹어도 돼?"), deps)

    assert state["content"] == drug_suggestion_reply(["☆☆정"])
    assert checker.calls == []


@pytest.mark.asyncio
async def test_unknown_drug_asks_name_again() -> None:
    deps = combination_deps([DrugMention("◎◎", True)])

    state = await run(make_request(Topic.COMBINATION, "◎◎ 같이 먹어도 돼?"), deps)

    assert state["content"] == drug_not_found_reply("◎◎")


@pytest.mark.asyncio
async def test_extractor_failure_asks_drug_name_instead_of_503() -> None:
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.COMBINATION_CHECK),
        drug_name_extractor=BrokenDrugNameExtractor(),
    )

    state = await run(
        make_request(Topic.COMBINATION, "◇◇콜드시럽 같이 먹어도 돼?"), deps
    )

    assert state["content"] == CLARIFY_REPLIES[Topic.COMBINATION]


@pytest.mark.parametrize(
    ("found", "expected"),
    [
        ([], None),
        ([DrugCandidate("200000005", "가", 0.6)], "200000005"),
        (
            [
                DrugCandidate("200000005", "가", 1.0),
                DrugCandidate("200000006", "나", 0.7),
            ],
            "200000005",
        ),
        (
            [
                DrugCandidate("200000005", "가", 0.9),
                DrugCandidate("200000006", "나", 0.7),
            ],
            None,
        ),
        # 오타를 보정해 찾은 약은 하나여도 확정하지 않는다
        ([DrugCandidate("200000005", "가", 0.6, is_corrected=True)], None),
    ],
)
def test_pick_confirmed(found: list[DrugCandidate], expected: str | None) -> None:
    confirmed = pick_confirmed(found)
    assert (confirmed.item_seq if confirmed else None) == expected


# ---------- 약 이름 확정 (상담 agent와 함께 쓴다) ----------


@pytest.mark.asyncio
async def test_confirmed_drugs_keep_registered_names() -> None:
    text = "감기약이랑 ◇◇콜드시럽 같이 먹어도 돼?"

    result = await confirm_drugs(
        [DrugMention("감기약", False), DrugMention("◇◇콜드시럽", True)],
        [text],
        make_request(Topic.COMBINATION, text),
        FakeDrugFinder({"◇◇콜드시럽": [NEW_DRUG]}),
    )

    assert result.reply is None
    # 사용자가 말한 '감기약'이 아니라 먹는 약에 등록한 이름을 쓴다
    assert result.item_names == {CURRENT_SEQ: "○○정", NEW_SEQ: "◇◇콜드시럽"}


@pytest.mark.asyncio
@pytest.mark.parametrize(("role", "expected"), [("USER", [NEW_SEQ]), ("ASSISTANT", [])])
async def test_earlier_drug_counts_only_when_user_said_it(
    role: str, expected: list[str]
) -> None:
    earlier = HistoryItem(role=role, content="◇◇콜드시럽")
    request = make_request(Topic.COMBINATION, "같이 먹어도 돼?").model_copy(
        update={"history": [earlier]}
    )

    result = await confirm_drugs(
        [DrugMention("◇◇콜드시럽", True)],
        find_user_texts({"request": request, "masked_content": request.content}),
        request,
        FakeDrugFinder({"◇◇콜드시럽": [NEW_DRUG]}),
    )

    assert list(result.item_names) == expected
    assert (result.reply is None) == bool(expected)


# ---------- 음주 질문 ----------


@pytest.mark.asyncio
async def test_alcohol_question_does_not_look_up_drug_names() -> None:
    extractor = FakeDrugNameExtractor([DrugMention("감기약", False)])
    finder = FakeAlcoholFinder()
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.ALCOHOL_CHECK),
        drug_name_extractor=extractor,
        alcohol_caution_finder=finder,
    )

    await run(make_request(Topic.COMBINATION, "감기약 먹는데 술 한잔해도 돼?"), deps)

    assert extractor.texts == []
    assert finder.calls == [[CURRENT_SEQ]]


# ---------- LLM 어댑터 ----------


@pytest.mark.asyncio
async def test_llm_extractor_uses_prompt_file_and_drops_blank_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeLlm(
        DrugNameExtraction(
            names=[
                ExtractedDrugName(name=" ◇◇콜드시럽 ", is_product_name=True),
                ExtractedDrugName(name=" ", is_product_name=True),
            ]
        )
    )
    monkeypatch.setattr(llm, "parse_structured", fake.parse_structured)

    mentions = await LlmDrugNameExtractor().extract("◇◇콜드시럽 같이 먹어도 돼?")

    assert mentions == [DrugMention("◇◇콜드시럽", True)]
    call = fake.calls[0]
    assert call["instructions"] == load_prompt("extract_drug_names")
    assert call["schema"] is DrugNameExtraction
    assert call["user_input"] == "◇◇콜드시럽 같이 먹어도 돼?"
    assert call["timeout"] == EXTRACT_TIMEOUT_SECONDS
