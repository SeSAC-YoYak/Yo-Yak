"""agent 반복: 모델이 도구를 고르고 → 코드가 실행하고 → 모델이 결과를 보고 다시 고르거나 답한다."""

import asyncio
from typing import Any

from langgraph.runtime import Runtime

from app.clients.tool_calling import ToolStep
from app.graph.deps import ChatDeps
from app.graph.nodes.answer import NO_EVIDENCE_UPDATE
from app.graph.nodes.route import check_topic_match
from app.graph.routing import is_intent_allowed
from app.graph.state import ChatState
from app.graph.tool_runners import run_tool
from app.graph.tools import find_intent, parse_tool_input, to_model_output
from app.schemas.chat import Intent

# [임시] 도구를 고를 수 있는 횟수. 상담 10초(NFR-007) 안에 끝내려는 값
MAX_TOOL_ROUNDS = 2


async def choose_next_step(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """모델을 한 번 부른다. 근거 없이 쓴 답은 버린다."""
    steps = state.get("agent_steps", [])
    has_evidence = bool(state.get("evidence"))
    is_last = len(steps) >= MAX_TOOL_ROUNDS
    if is_last and not has_evidence:
        return dict(NO_EVIDENCE_UPDATE)

    if not steps:
        tool_choice = "required"  # 확인하지 않고 바로 답하지 못하게 한다
    elif is_last:
        tool_choice = "none"
    else:
        tool_choice = "auto"
    turn = await runtime.context.agent_model.decide(
        state["masked_content"], state["request"], steps, tool_choice
    )
    if turn.calls and not is_last:
        return {"agent_turn": turn}
    if not has_evidence:
        return dict(NO_EVIDENCE_UPDATE)
    return {"agent_turn": turn, "draft_answer": turn.text}


async def run_tools(state: ChatState, runtime: Runtime[ChatDeps]) -> dict[str, Any]:
    """고른 도구를 동시에 실행한다. 되묻기·거절은 모델에 돌려주지 않고 정해진 문구로 끝낸다."""
    turn = state["agent_turn"]
    inputs = [parse_tool_input(call.name, call.arguments) for call in turn.calls]
    intents = [find_intent(i) for i in inputs if i is not None]
    intent = state.get("intent", Intent.UNKNOWN)
    if intent == Intent.UNKNOWN and intents:
        # 고른 주제에 맞는 도구가 하나라도 있으면 그 주제의 질문으로 본다
        topic = state["request"].topic
        intent = next((i for i in intents if is_intent_allowed(topic, i)), intents[0])
        off_topic = check_topic_match({**state, "intent": intent})
        if off_topic:
            return {"intent": intent, **off_topic}
    if Intent.SYMPTOM_INQUIRY in intents:
        # 제품명 숨기기(verify_evidence)와 진료 권유(build_response)가 이 의도에 걸려 있다
        intent = Intent.SYMPTOM_INQUIRY

    results = await asyncio.gather(*(run_tool(i, state, runtime) for i in inputs))
    for result in results:
        if result.response_type is not None:
            return {
                "intent": intent,
                "response_type": result.response_type,
                "content": result.reply,
                "cards": list(result.cards),
                "action_card": result.action_card,
                "evidence": [],
                "notices": [],
            }

    evidence = {e.evidence_id: e for e in state.get("evidence", [])}
    cards = list(state.get("cards", []))
    notices = list(state.get("notices", []))
    for result in results:
        evidence.update({e.evidence_id: e for e in result.evidence})
        cards.extend(card for card in result.cards if card not in cards)
        notices.extend(n for n in result.notices if n not in notices)
    step = ToolStep(turn, tuple(to_model_output(result) for result in results))
    return {
        "intent": intent,
        "agent_steps": [*state.get("agent_steps", []), step],
        "evidence": list(evidence.values()),
        "cards": cards,
        "notices": notices,
    }


def route_after_choice(state: ChatState) -> str:
    if state.get("response_type") is not None:
        return "build_response"
    # 답을 썼으면 근거를 검증하고, 도구를 골랐으면 실행한다
    return "verify_evidence" if "draft_answer" in state else "run_tools"


def route_after_tools(state: ChatState) -> str:
    if state.get("response_type") is not None:
        return "build_response"
    return "choose_next_step"
