"""의도 분류 테스트. OpenAI는 부르지 않고 넘기는 값과 실패했을 때의 대체 동작만 본다."""

from typing import Any

import pytest

from app.clients.openai_client import ChatTurn
from app.graph.adapters import llm
from app.graph.adapters.base import DrugMention
from app.graph.adapters.llm import (
    INTENT_HISTORY_SIZE,
    INTENT_TIMEOUT_SECONDS,
    IntentResult,
    LlmIntentClassifier,
    load_prompt,
)
from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.messages import CLARIFY_REPLIES
from app.graph.routing import TOPIC_DEFAULT_INTENT, is_intent_allowed
from app.schemas.chat import ChatRequest, HistoryItem, Intent, ResponseType, Topic
from tests.chat_fake import (
    BrokenClassifier,
    FakeDrugNameExtractor,
    FakeLlm,
    make_deps,
    make_request,
)

GRAPH = build_chat_graph()


async def run(request: ChatRequest, deps: ChatDeps) -> dict[str, Any]:
    return await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> FakeLlm:
    """OpenAI 대신 넘긴 인자만 남기는 가짜 parse_structured"""
    fake = FakeLlm()
    monkeypatch.setattr(llm, "parse_structured", fake.parse_structured)
    return fake


# ---------- 표·프롬프트 ----------


def test_topic_default_intent_is_allowed_in_its_topic() -> None:
    # 분류가 실패해 기본 의도로 대신해도 주제 바꾸기 안내로 빠지지 않아야 한다
    for topic in Topic:
        assert is_intent_allowed(topic, TOPIC_DEFAULT_INTENT[topic]), topic


def test_prompt_describes_every_intent() -> None:
    # 의도를 추가하면 프롬프트에도 설명을 넣어야 LLM이 고를 수 있다
    prompt = load_prompt("classify_intent")
    for intent in Intent:
        assert f"- {intent.value}:" in prompt, intent


# ---------- 어댑터 ----------


@pytest.mark.asyncio
async def test_llm_classifier_sends_topic_and_its_intents(fake_llm: FakeLlm) -> None:
    fake_llm.result = IntentResult(intent=Intent.ALCOHOL_CHECK)

    intent = await LlmIntentClassifier().classify(
        "감기약 먹는데 술 마셔도 돼?", Topic.COMBINATION, []
    )

    assert intent == Intent.ALCOHOL_CHECK
    (call,) = fake_llm.calls
    assert call["instructions"] == load_prompt("classify_intent")
    assert call["schema"] is IntentResult
    assert call["user_input"] == "감기약 먹는데 술 마셔도 돼?"
    assert call["context"] == (
        "[고른 주제] COMBINATION (같이 먹어도 돼요?)\n"
        "[이 주제의 의도] COMBINATION_CHECK, ALCOHOL_CHECK"
    )
    assert call["timeout"] == INTENT_TIMEOUT_SECONDS


@pytest.mark.asyncio
async def test_llm_classifier_sends_only_recent_history(fake_llm: FakeLlm) -> None:
    fake_llm.result = IntentResult(intent=Intent.UNKNOWN)
    history = [
        HistoryItem(role="USER", content="처음 질문"),
        HistoryItem(role="ASSISTANT", content="처음 답"),
        HistoryItem(role="USER", content="두 번째 질문"),
        HistoryItem(role="ASSISTANT", content="두 번째 답"),
        HistoryItem(role="USER", content="세 번째 질문"),
        HistoryItem(role="ASSISTANT", content="어떤 약이 궁금하신지 말씀해 주세요."),
    ]

    await LlmIntentClassifier().classify("감기약이요", Topic.OTHER, history)

    (call,) = fake_llm.calls
    assert len(call["history"]) == INTENT_HISTORY_SIZE
    assert call["history"][-1] == ChatTurn(
        "assistant", "어떤 약이 궁금하신지 말씀해 주세요."
    )


# ---------- 그래프 ----------


@pytest.mark.asyncio
async def test_classifier_failure_falls_back_to_topic_default_intent() -> None:
    deps = make_deps(
        intent_classifier=BrokenClassifier(),
        # '감기약'은 먹는 약의 처방 이름이라 약 확정까지 지나간다
        drug_name_extractor=FakeDrugNameExtractor([DrugMention("감기약", False)]),
    )

    state = await run(
        make_request(Topic.COMBINATION, "감기약이랑 같이 먹어도 돼?"), deps
    )

    # 503으로 끝내지 않고 고른 주제의 기본 의도로 다음 단계까지 간다
    assert state["intent"] == Intent.COMBINATION_CHECK
    assert state["response_type"] == ResponseType.NO_EVIDENCE


@pytest.mark.asyncio
async def test_classifier_failure_in_manage_med_asks_again() -> None:
    deps = make_deps(intent_classifier=BrokenClassifier())

    state = await run(make_request(Topic.MANAGE_MED, "감기약 저녁에만 먹으래"), deps)

    assert state["intent"] == Intent.UNKNOWN
    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == CLARIFY_REPLIES[Topic.MANAGE_MED]
