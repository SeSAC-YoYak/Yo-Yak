"""질문 분해·경로 선택 테스트. LLM 출력이 정책 범위 밖이어도 그래프가 다시 맞추는지 본다."""

from typing import Any

import pytest

from app.clients.openai_client import ChatTurn
from app.graph.adapters import llm
from app.graph.adapters.llm import (
    ANSWER_TIMEOUT_SECONDS,
    PLAN_TIMEOUT_SECONDS,
    AnswerDraft,
    LlmAnswerWriter,
    LlmQueryPlanner,
    PlannedSubQuestion,
    RetrievalPlan,
)
from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.nodes.answer import MAX_SUB_QUESTIONS
from app.graph.state import Evidence, RetrievalRoute, SubQuestion
from app.schemas.chat import ChatRequest, HistoryItem, Intent, Topic
from tests.chat_fake import (
    BrokenQueryPlanner,
    FakeAlcoholFinder,
    FakeClassifier,
    FakeLlm,
    FakeQueryPlanner,
    FakeSearcher,
    make_deps,
    make_request,
    make_source,
)

GRAPH = build_chat_graph()
EVIDENCE = Evidence(
    "SRC:10231", "이 약은 두통, 치통, 발열 등에 사용합니다.", make_source()
)


async def run(request: ChatRequest, deps: ChatDeps) -> dict[str, Any]:
    return await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> FakeLlm:
    """OpenAI 대신 넘긴 인자만 남기는 가짜 parse_structured"""
    fake = FakeLlm()
    monkeypatch.setattr(llm, "parse_structured", fake.parse_structured)
    return fake


@pytest.mark.asyncio
async def test_multi_step_question_is_split_and_open_symptom_search_stays_otc() -> None:
    searcher = FakeSearcher([EVIDENCE])
    planner = FakeQueryPlanner(
        [
            SubQuestion(
                "두통",
                RetrievalRoute.DOCUMENT_SEARCH,
                search_type="SYMPTOM",
                sections=("효능",),
            ),
            SubQuestion(
                "감기약과 같이 먹을 때 주의",
                RetrievalRoute.DOCUMENT_SEARCH,
                search_type="NAME",
                sections=("상호작용",),
                item_seqs=("200000001",),
            ),
        ]
    )
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=searcher,
        query_planner=planner,
    )
    await run(make_request(Topic.SYMPTOM, "감기약 먹는 중인데 두통약 뭐 있어?"), deps)

    symptom, own = searcher.calls
    assert symptom.etc_otc == "OTC"
    assert own.item_seqs == ("200000001",)
    assert own.etc_otc is None


@pytest.mark.asyncio
async def test_planner_output_outside_policy_is_dropped() -> None:
    searcher = FakeSearcher([EVIDENCE])
    alcohol = FakeAlcoholFinder()
    planner = FakeQueryPlanner(
        [
            SubQuestion(
                "술", RetrievalRoute.ALCOHOL_CAUTION
            ),  # 증상 문의에서 허용 안 된 경로
            SubQuestion(
                "비타민 부작용",
                RetrievalRoute.DOCUMENT_SEARCH,
                sections=("부작용", "없는항목"),
                item_seqs=("200000099", "999"),  # 영양제, 먹지 않는 약
            ),
        ]
    )
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=searcher,
        alcohol_caution_finder=alcohol,
        query_planner=planner,
    )
    await run(make_request(Topic.SYMPTOM, "머리가 아픈데 뭐 먹어?"), deps)

    assert alcohol.calls == []
    # 먹는 약으로 좁혀지지 않은 검색은 버리고, 매핑표로 만든 효능 검색만 남는다
    (q,) = searcher.calls
    assert q.item_seqs == ()
    assert q.sections == ("효능",)
    assert q.etc_otc == "OTC"


@pytest.mark.asyncio
async def test_required_route_is_kept_when_planner_misses_it() -> None:
    planner = FakeQueryPlanner(
        [
            SubQuestion(
                "술과 같이 먹을 때 주의",
                RetrievalRoute.DOCUMENT_SEARCH,
                sections=("주의",),
            )
        ]
    )
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.ALCOHOL_CHECK),
        query_planner=planner,
    )
    state = await run(
        make_request(Topic.COMBINATION, "감기약 먹는데 술 마셔도 돼?"), deps
    )

    assert [q.route for q in state["sub_questions"]] == [
        RetrievalRoute.ALCOHOL_CAUTION,
        RetrievalRoute.DOCUMENT_SEARCH,
    ]
    # 먹는 약 안에서만 찾는 의도라 약을 못 골라도 먹는 약 전체로 찾는다
    assert state["sub_questions"][1].item_seqs == ("200000001",)


@pytest.mark.asyncio
async def test_sub_questions_are_capped_after_required_route_is_added() -> None:
    planner = FakeQueryPlanner(
        [
            SubQuestion(f"질문 {i}", RetrievalRoute.DOCUMENT_SEARCH, sections=("주의",))
            for i in range(MAX_SUB_QUESTIONS)
        ]
    )
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.ALCOHOL_CHECK),
        query_planner=planner,
    )
    state = await run(
        make_request(Topic.COMBINATION, "감기약 먹는데 술 마셔도 돼?"), deps
    )

    routes = [q.route for q in state["sub_questions"]]
    assert len(routes) == MAX_SUB_QUESTIONS
    assert routes[0] == RetrievalRoute.ALCOHOL_CAUTION


@pytest.mark.asyncio
async def test_planner_failure_falls_back_to_rule_plan() -> None:
    searcher = FakeSearcher([EVIDENCE])
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=searcher,
        query_planner=BrokenQueryPlanner(),
    )
    state = await run(make_request(Topic.SYMPTOM, "머리가 아파요"), deps)

    (q,) = state["sub_questions"]
    assert q.search_type == "SYMPTOM"
    assert q.etc_otc == "OTC"
    assert len(searcher.calls) == 1


@pytest.mark.asyncio
async def test_llm_planner_maps_medication_ids_and_skips_single_question(
    fake_llm: FakeLlm,
) -> None:
    request = make_request(Topic.SYMPTOM, "감기약 먹는 중인데 두통약 뭐 있어?")
    fake_llm.result = RetrievalPlan(
        is_multi_step=True,
        sub_questions=[
            PlannedSubQuestion(
                text="감기약 주의",
                route=RetrievalRoute.DOCUMENT_SEARCH,
                search_type="NAME",
                sections=["상호작용"],
                medication_ids=[31, 999],
            )
        ],
    )
    (q,) = await LlmQueryPlanner().plan(
        request.content, Intent.SYMPTOM_INQUIRY, request
    )
    assert q.item_seqs == ("200000001",)

    fake_llm.result = RetrievalPlan(is_multi_step=False, sub_questions=[])
    assert (
        await LlmQueryPlanner().plan(request.content, Intent.SYMPTOM_INQUIRY, request)
        == []
    )


@pytest.mark.asyncio
async def test_llm_planner_sends_question_history_and_medications_apart(
    fake_llm: FakeLlm,
) -> None:
    request = make_request(Topic.SYMPTOM, "두통약 뭐 있어?")
    med = request.context.medications[0].model_copy(
        update={"prescription_name": "가나다의원 감기약"}
    )
    request = request.model_copy(
        update={
            "history": [
                HistoryItem(role="ASSISTANT", content="어떤 약을 드시나요?"),
                HistoryItem(role="USER", content="감기약이요"),
            ],
            "context": request.context.model_copy(update={"medications": [med]}),
        }
    )
    fake_llm.result = RetrievalPlan(is_multi_step=False, sub_questions=[])

    await LlmQueryPlanner().plan(request.content, Intent.SYMPTOM_INQUIRY, request)

    (call,) = fake_llm.calls
    assert call["user_input"] == "두통약 뭐 있어?"
    assert call["history"] == [
        ChatTurn("assistant", "어떤 약을 드시나요?"),
        ChatTurn("user", "감기약이요"),
    ]
    assert "medicationId=31" in call["context"]
    # 사용자가 쓴 처방 이름은 마스킹해서 넣는다
    assert "처방 이름=[병원] 감기약" in call["context"]
    assert call["timeout"] == PLAN_TIMEOUT_SECONDS


@pytest.mark.asyncio
async def test_llm_answer_writer_puts_evidence_in_context(fake_llm: FakeLlm) -> None:
    evidence = [
        Evidence(
            "SRC:1", "서울대학교병원 임상시험 결과 두통에 사용합니다.", make_source()
        )
    ]
    fake_llm.result = AnswerDraft(has_answer=True, answer=" 두통에 사용해요. ")

    answer = await LlmAnswerWriter().write(
        "두통약 뭐 있어?", Intent.SYMPTOM_INQUIRY, evidence
    )

    assert answer == "두통에 사용해요."
    (call,) = fake_llm.calls
    # 근거 원문은 마스킹되는 user_input이 아니라 context로 넘긴다
    assert call["user_input"] == "두통약 뭐 있어?"
    assert "서울대학교병원 임상시험 결과" in call["context"]
    assert call["timeout"] == ANSWER_TIMEOUT_SECONDS


@pytest.mark.asyncio
async def test_llm_answer_writer_returns_empty_when_evidence_cannot_answer(
    fake_llm: FakeLlm,
) -> None:
    fake_llm.result = AnswerDraft(has_answer=False, answer="")

    answer = await LlmAnswerWriter().write(
        "두통약 뭐 있어?", Intent.SYMPTOM_INQUIRY, [EVIDENCE]
    )

    assert answer == ""
