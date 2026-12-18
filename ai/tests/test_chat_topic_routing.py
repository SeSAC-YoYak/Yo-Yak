"""상담 주제 6개 라우팅 테스트. 주제마다 담당 Agent와 첫 단계가 맞는지 본다."""

from typing import Any

import pytest

from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.messages import ACTION_TARGET_UNKNOWN_REPLY, CLARIFY_REPLIES
from app.graph.routing import (
    AGENT_ENTRY_NODES,
    ALWAYS_ALLOWED_INTENTS,
    INTENT_AGENT,
    TOPIC_INTENTS,
)
from app.graph.state import Agent, RetrievalRoute
from app.schemas.chat import ChatRequest, Intent, ResponseType, Topic
from tests.chat_fake import FakeClassifier, make_deps, make_request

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
async def test_off_topic_question_does_not_pick_agent() -> None:
    deps = make_deps(intent_classifier=FakeClassifier(Intent.RECORD_DOSE))

    state = await run(make_request(Topic.COMBINATION, "점심 약 먹었어"), deps)

    assert state["response_type"] == ResponseType.OFF_TOPIC
    assert "agent" not in state
