"""상담 주제 6개 라우팅 테스트. 주제마다 담당 Agent와 첫 단계가 맞는지 본다."""

from typing import Any

import pytest

from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.messages import (
    ACTION_TARGET_UNKNOWN_REPLY,
    CLARIFY_REPLIES,
    OUT_OF_SCOPE_REPLY,
    off_topic_reply,
)
from app.graph.routing import (
    AGENT_ENTRY_NODES,
    ALWAYS_ALLOWED_INTENTS,
    INTENT_AGENT,
    TOPIC_INTENTS,
    suggest_topic,
)
from app.graph.state import Agent, RetrievalRoute
from app.schemas.chat import CardType, ChatRequest, Intent, ResponseType, Topic
from tests.chat_fake import (
    FakeClassifier,
    FakeSearcher,
    FakeWriter,
    make_deps,
    make_request,
)

GRAPH = build_chat_graph()

# '상담 라우팅 Agent' 질문 주제와 담당 Agent 표
EXPECTED_TOPIC_AGENTS: dict[Topic, set[Agent]] = {
    # 대화형 약 등록 Agent는 Could(12/11)라 등록 요청은 GUIDE가 [약 추가하기]로 안내
    Topic.MANAGE_MED: {Agent.DOSE_RECORD, Agent.GUIDE},
    Topic.RECORD_DOSE: {Agent.DOSE_RECORD},
    Topic.COMBINATION: {Agent.COMBINATION},
    Topic.EXTRA_DOSE: {Agent.EXTRA_DOSE},
    Topic.SYMPTOM: {Agent.SYMPTOM, Agent.SIDE_EFFECT},
    Topic.OTHER: {Agent.INFO_SEARCH},
}

# 고른 주제가 답하지 않는 의도 = 주제 바꾸기 안내 대상
OFF_TOPIC_CASES = [
    (topic, intent)
    for topic in Topic
    for intent in Intent
    if intent not in TOPIC_INTENTS[topic] and intent not in ALWAYS_ALLOWED_INTENTS
]


async def run(request: ChatRequest, deps: ChatDeps) -> dict[str, Any]:
    return await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)


# ---------- 표 ----------


def test_every_intent_has_agent() -> None:
    assert set(INTENT_AGENT) == set(Intent)


def test_every_agent_has_entry_node() -> None:
    assert set(AGENT_ENTRY_NODES) == set(Agent)


@pytest.mark.parametrize("topic", list(Topic))
def test_topic_intents_go_to_agents_of_that_topic(topic: Topic) -> None:
    assert {INTENT_AGENT[i] for i in TOPIC_INTENTS[topic]} == (
        EXPECTED_TOPIC_AGENTS[topic]
    )


def test_always_allowed_intents_get_fixed_reply() -> None:
    assert {INTENT_AGENT[i] for i in ALWAYS_ALLOWED_INTENTS} == {Agent.GUIDE}


def test_every_topic_has_clarify_reply() -> None:
    assert set(CLARIFY_REPLIES) == set(Topic)


def test_each_intent_belongs_to_one_topic() -> None:
    # 주제 바꾸기 안내가 갈 주제가 하나로 정해져야 한다
    for intent in set(Intent) - ALWAYS_ALLOWED_INTENTS:
        topics = [t for t, intents in TOPIC_INTENTS.items() if intent in intents]
        assert len(topics) == 1, intent


def test_suggested_topic_answers_that_intent() -> None:
    for intent in set(Intent) - ALWAYS_ALLOWED_INTENTS:
        assert intent in TOPIC_INTENTS[suggest_topic(intent)], intent


# ---------- 그래프 ----------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("topic", "intent", "agent", "routes"),
    [
        (
            Topic.COMBINATION,
            Intent.COMBINATION_CHECK,
            Agent.COMBINATION,
            {RetrievalRoute.SAFETY_CHECK, RetrievalRoute.DOCUMENT_SEARCH},
        ),
        (
            Topic.COMBINATION,
            Intent.ALCOHOL_CHECK,
            Agent.COMBINATION,
            {RetrievalRoute.ALCOHOL_CAUTION},
        ),
        (
            Topic.EXTRA_DOSE,
            Intent.EXTRA_DOSE_CHECK,
            Agent.EXTRA_DOSE,
            {RetrievalRoute.MY_RECORD, RetrievalRoute.DOCUMENT_SEARCH},
        ),
        (
            Topic.SYMPTOM,
            Intent.SYMPTOM_INQUIRY,
            Agent.SYMPTOM,
            {RetrievalRoute.DOCUMENT_SEARCH},
        ),
        (
            Topic.SYMPTOM,
            Intent.SIDE_EFFECT_REPORT,
            Agent.SIDE_EFFECT,
            {RetrievalRoute.DOCUMENT_SEARCH},
        ),
        (
            Topic.OTHER,
            Intent.GENERAL,
            Agent.INFO_SEARCH,
            {RetrievalRoute.DOCUMENT_SEARCH},
        ),
        (
            Topic.OTHER,
            Intent.DRUG_INFO,
            Agent.INFO_SEARCH,
            {RetrievalRoute.DOCUMENT_SEARCH},
        ),
        (
            Topic.OTHER,
            Intent.DISEASE_INFO,
            Agent.INFO_SEARCH,
            {RetrievalRoute.DOCUMENT_SEARCH},
        ),
    ],
)
async def test_question_topics_go_to_retrieval_of_their_agent(
    topic: Topic, intent: Intent, agent: Agent, routes: set[RetrievalRoute]
) -> None:
    deps = make_deps(intent_classifier=FakeClassifier(intent))

    state = await run(make_request(topic, "질문"), deps)

    assert state["agent"] == agent
    assert {q.route for q in state["sub_questions"]} == routes


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("topic", "intent"),
    [
        (Topic.MANAGE_MED, Intent.UPDATE_MEDICATION),
        (Topic.MANAGE_MED, Intent.STOP_MEDICATION),
        (Topic.RECORD_DOSE, Intent.RECORD_DOSE),
        (Topic.RECORD_DOSE, Intent.CORRECT_DOSE),
    ],
)
async def test_record_topics_go_to_action_card_without_search(
    topic: Topic, intent: Intent
) -> None:
    # 기본 ActionPlanner는 카드를 만들지 않으므로 대상을 다시 묻는다
    deps = make_deps(intent_classifier=FakeClassifier(intent))

    state = await run(make_request(topic, "질문"), deps)

    assert state["agent"] == Agent.DOSE_RECORD
    assert state["content"] == ACTION_TARGET_UNKNOWN_REPLY
    assert "sub_questions" not in state


@pytest.mark.asyncio
@pytest.mark.parametrize("topic", list(Topic))
async def test_unclear_question_asks_again_for_that_topic(topic: Topic) -> None:
    deps = make_deps(intent_classifier=FakeClassifier(Intent.UNKNOWN))

    state = await run(make_request(topic, "음"), deps)

    assert state["agent"] == Agent.GUIDE
    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == CLARIFY_REPLIES[topic]


@pytest.mark.asyncio
@pytest.mark.parametrize(("topic", "intent"), OFF_TOPIC_CASES)
async def test_off_topic_question_guides_to_its_topic(
    topic: Topic, intent: Intent
) -> None:
    searcher = FakeSearcher()
    deps = make_deps(
        intent_classifier=FakeClassifier(intent), document_searcher=searcher
    )

    state = await run(make_request(topic, "질문"), deps)

    suggested = suggest_topic(intent)
    assert suggested != topic
    assert state["response_type"] == ResponseType.OFF_TOPIC
    assert state["content"] == off_topic_reply(suggested)
    assert [(c.card_type, c.topic) for c in state["cards"]] == [
        (CardType.TOPIC_SWITCH, suggested)
    ]
    assert "agent" not in state
    assert searcher.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("topic", list(Topic))
async def test_unrelated_question_gets_scope_notice_in_any_topic(
    topic: Topic,
) -> None:
    searcher = FakeSearcher()
    writer = FakeWriter("만든 답변")
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.OUT_OF_SCOPE),
        document_searcher=searcher,
        answer_writer=writer,
    )

    state = await run(make_request(topic, "오늘 날씨 어때?"), deps)

    assert state["agent"] == Agent.GUIDE
    assert state["response_type"] == ResponseType.REFUSAL
    assert state["content"] == OUT_OF_SCOPE_REPLY
    assert state["cards"] == []
    assert searcher.calls == []
    assert writer.call_count == 0
