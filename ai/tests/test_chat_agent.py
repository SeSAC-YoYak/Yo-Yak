"""상담 agent: 모델이 도구를 고르고, 코드가 실행하고, 근거가 있을 때만 답하는지 본다. OpenAI는 부르지 않는다."""

import asyncio
from typing import Any

import pytest

from app.clients.tool_calling import ToolCall, ToolStep, ToolTurn
from app.graph.adapters import llm
from app.graph.adapters.base import GuardrailResult
from app.graph.adapters.llm import LlmAgentModel, load_prompt
from app.graph.agent_builder import build_agent_graph
from app.graph.messages import (
    CLARIFY_REPLIES,
    CLOSING_NOTICE,
    NO_EVIDENCE_REPLY,
    OUT_OF_SCOPE_REPLY,
    RECOMMENDATION_REFUSAL_REPLY,
    REGISTER_GUIDE_REPLY,
)
from app.graph.state import Evidence, GuardVerdict
from app.graph.tool_runners import TOOL_RUNNERS
from app.graph.tools import (
    TOOL_SPECS,
    CheckCombination,
    FindSymptomIngredients,
    ToolInput,
    ToolName,
    ToolResult,
)
from app.schemas.chat import CardType, ChatRequest, Intent, ResponseType, Topic
from tests.chat_fake import (
    OTC_MEDICATION,
    FakeGuardrail,
    make_deps,
    make_request,
    make_source,
)

GRAPH = build_agent_graph()

TAKEN_DOSE = {
    "doseRecordId": 9020,
    "medicationId": 31,
    "doseStatus": "TAKEN",
    "doseAmount": 1,
    "doseUnit": "정",
}
RECORD_SENTENCE = "오늘 ○○정 1정 복용 기록이 있어요."
CAUTION = Evidence("SRC:1", "함께 복용하면 졸음이 심해질 수 있습니다.", make_source())


def choose(name: str, arguments: str = "{}") -> ToolTurn:
    return ToolTurn(calls=(ToolCall("call_1", name, arguments),))


CHOOSE_COMBINATION = choose("check_combination", '{"drugs": []}')


class FakeAgentModel:
    """정해 둔 응답을 차례로 돌려준다. 마지막 응답은 되풀이한다."""

    def __init__(self, *turns: ToolTurn) -> None:
        self.turns = turns
        self.choices: list[str] = []
        self.steps: list[ToolStep] = []

    async def decide(
        self, text: str, request: ChatRequest, steps: list[ToolStep], tool_choice: str
    ) -> ToolTurn:
        turn = self.turns[min(len(self.choices), len(self.turns) - 1)]
        self.choices.append(tool_choice)
        self.steps = steps
        return turn


async def ask(
    model: FakeAgentModel, topic: Topic, content: str = "질문", **context: Any
) -> dict[str, Any]:
    deps = make_deps(
        agent_model=model, guardrail=FakeGuardrail(GuardrailResult(GuardVerdict.PASS))
    )
    return await GRAPH.ainvoke(
        {"request": make_request(topic, content, **context)}, context=deps
    )


def connect(
    monkeypatch: pytest.MonkeyPatch, tool: type[ToolInput], result: ToolResult
) -> None:
    async def run(*_: Any) -> ToolResult:
        return result

    monkeypatch.setitem(TOOL_RUNNERS, tool, run)


# ---------------------------------------------------------------- 도구 → 근거 → 답


@pytest.mark.asyncio
async def test_tool_result_becomes_answer() -> None:
    model = FakeAgentModel(choose("get_today_records"), ToolTurn(text=RECORD_SENTENCE))

    state = await ask(model, Topic.OTHER, todayDoses=[TAKEN_DOSE])

    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == f"{RECORD_SENTENCE} {CLOSING_NOTICE}"
    assert state["intent"] == Intent.GENERAL
    # 첫 차례에는 도구를 꼭 고르고, 다음 차례에 도구 결과를 본다
    assert model.choices == ["required", "auto"]
    assert model.steps[0].outputs == (
        f"[상태] FOUND\n[따로 붙는 안내] 없음\n<근거>{RECORD_SENTENCE}</근거>",
    )


@pytest.mark.asyncio
async def test_record_is_masked_before_model_sees_it() -> None:
    medication = OTC_MEDICATION | {"displayName": "가나다의원 감기약"}
    dose = TAKEN_DOSE | {"medicationId": medication["medicationId"]}
    model = FakeAgentModel(choose("get_today_records"), ToolTurn(text="답"))

    await ask(model, Topic.OTHER, medications=[medication], todayDoses=[dose])

    assert "[병원] 감기약" in model.steps[0].outputs[0]
    assert "가나다의원" not in model.steps[0].outputs[0]


@pytest.mark.asyncio
async def test_results_stay_with_their_own_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """먼저 고른 도구가 늦게 끝나도 결과가 서로 바뀌지 않는다 (#139 리뷰)"""

    async def run_slowly(*_: Any) -> ToolResult:
        await asyncio.sleep(0.01)
        return ToolResult.from_evidence([CAUTION])

    monkeypatch.setitem(TOOL_RUNNERS, CheckCombination, run_slowly)
    slow = ToolCall("call_slow", "check_combination", '{"drugs": []}')
    fast = ToolCall("call_fast", "get_today_records", "{}")
    model = FakeAgentModel(ToolTurn(calls=(slow, fast)), ToolTurn(text="답"))

    await ask(model, Topic.COMBINATION, todayDoses=[TAKEN_DOSE])

    [step] = model.steps
    assert step.turn.calls == (slow, fast)
    assert CAUTION.text in step.outputs[0]
    assert RECORD_SENTENCE in step.outputs[1]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "turn",
    [
        choose("get_today_records"),  # 찾은 기록 없음
        choose("search_drug_info", '{"drugs": []}'),  # 입력 형식이 틀림
        choose("delete_medication"),  # 없는 도구
    ],
)
async def test_answer_without_evidence_is_dropped(turn: ToolTurn) -> None:
    state = await ask(
        FakeAgentModel(turn, ToolTurn(text="드셔도 괜찮아요.")), Topic.OTHER
    )

    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert state["content"] == NO_EVIDENCE_REPLY


@pytest.mark.asyncio
async def test_tool_rounds_are_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    connect(monkeypatch, CheckCombination, ToolResult.from_evidence([CAUTION]))
    model = FakeAgentModel(
        CHOOSE_COMBINATION, CHOOSE_COMBINATION, ToolTurn(text=CAUTION.text)
    )

    state = await ask(model, Topic.COMBINATION)

    assert state["response_type"] == ResponseType.ANSWER
    assert model.choices == ["required", "auto", "none"]
    assert len(state["evidence"]) == 1  # 같은 근거는 한 번만


@pytest.mark.asyncio
async def test_no_last_call_when_nothing_found(monkeypatch: pytest.MonkeyPatch) -> None:
    connect(monkeypatch, CheckCombination, ToolResult.from_evidence([]))
    model = FakeAgentModel(CHOOSE_COMBINATION)

    state = await ask(model, Topic.COMBINATION)

    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert model.choices == ["required", "auto"]


# ---------------------------------------------------------------- 모델을 거치지 않는 문구


@pytest.mark.asyncio
@pytest.mark.parametrize("evidence", [[CAUTION], []])
async def test_notices_are_added_as_written(
    monkeypatch: pytest.MonkeyPatch, evidence: list[Evidence]
) -> None:
    notice = "안전 확인을 하지 못한 약이 있어요: ○○정. 약사에게 확인하세요."
    connect(
        monkeypatch,
        CheckCombination,
        ToolResult.from_evidence(evidence, notices=[notice]),
    )
    model = FakeAgentModel(CHOOSE_COMBINATION, ToolTurn(text=CAUTION.text))

    state = await ask(model, Topic.COMBINATION)

    assert state["content"].endswith(notice)
    assert notice not in model.steps[0].outputs[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "response_type", "content"),
    [
        ("REGISTER_MEDICATION", ResponseType.ANSWER, REGISTER_GUIDE_REPLY),
        ("RECOMMENDATION", ResponseType.REFUSAL, RECOMMENDATION_REFUSAL_REPLY),
        ("OUT_OF_SCOPE", ResponseType.REFUSAL, OUT_OF_SCOPE_REPLY),
        ("UNKNOWN", ResponseType.ANSWER, CLARIFY_REPLIES[Topic.MANAGE_MED]),
    ],
)
async def test_guide_ends_with_fixed_reply(
    kind: str, response_type: ResponseType, content: str
) -> None:
    model = FakeAgentModel(choose("reply_guide", f'{{"kind": "{kind}"}}'))

    state = await ask(model, Topic.MANAGE_MED)

    assert (state["response_type"], state["content"]) == (response_type, content)
    assert len(model.choices) == 1


@pytest.mark.asyncio
async def test_other_topic_is_guided_not_answered() -> None:
    """정책정의서 4번 (12/28 유지 확인)"""
    arguments = '{"action_type": "RECORD_DOSE", "drugs": []}'
    model = FakeAgentModel(choose("propose_action", arguments))

    state = await ask(model, Topic.COMBINATION, "점심 약 먹었어")

    assert state["response_type"] == ResponseType.OFF_TOPIC
    assert state["cards"][0].card_type == CardType.TOPIC_SWITCH
    assert state["cards"][0].topic == Topic.RECORD_DOSE
    assert len(model.choices) == 1


@pytest.mark.asyncio
async def test_danger_symptom_never_reaches_model() -> None:
    model = FakeAgentModel(CHOOSE_COMBINATION)
    deps = make_deps(
        agent_model=model,
        guardrail=FakeGuardrail(GuardrailResult(GuardVerdict.EMERGENCY)),
    )

    state = await GRAPH.ainvoke(
        {"request": make_request(Topic.COMBINATION, "가슴이 아파")}, context=deps
    )

    assert state["response_type"] == ResponseType.EMERGENCY
    assert model.choices == []


@pytest.mark.asyncio
async def test_symptom_answer_hides_product_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect(monkeypatch, FindSymptomIngredients, ToolResult.from_evidence([CAUTION]))
    model = FakeAgentModel(
        choose("find_symptom_ingredients"), ToolTurn(text=CAUTION.text)
    )

    state = await ask(model, Topic.SYMPTOM)

    assert state["intent"] == Intent.SYMPTOM_INQUIRY
    assert [source.item_name for source in state["sources"]] == [None]


# ---------------------------------------------------------------- 프롬프트


def test_prompt_explains_every_tool() -> None:
    prompt = load_prompt("chat_agent")

    assert [name for name in ToolName if name.value not in prompt] == []


@pytest.mark.asyncio
async def test_same_prompt_and_tools_every_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[dict[str, Any]] = []

    async def fake_call(**kwargs: Any) -> ToolTurn:
        sent.append(kwargs)
        return ToolTurn(text="답")

    monkeypatch.setattr(llm, "call_with_tools", fake_call)
    request = make_request(Topic.COMBINATION, "원문")
    step = ToolStep(CHOOSE_COMBINATION, ("[상태] FOUND",))

    await LlmAgentModel().decide("가린 질문", request, [], "required")
    await LlmAgentModel().decide("가린 질문", request, [step], "auto")

    first, second = sent
    assert first["instructions"] == load_prompt("chat_agent")
    assert first["tools"] == TOOL_SPECS
    assert first["user_input"] == "가린 질문"
    assert first["context"] == "[고른 주제] 같이 먹어도 돼요?"
    changed = {key for key in first if first[key] != second[key]}
    assert changed == {"steps", "tool_choice"}
