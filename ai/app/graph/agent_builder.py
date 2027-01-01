"""상담 agent 그래프 조립

START → mask_input → check_danger_symptom ─(EMERGENCY·REFUSE)───────────────┐
                         └(PASS) → choose_next_step ─(근거 없음)─────────────┤
                                     │      ↑                               │
                                     │      └─ run_tools ─(되묻기·거절·주제 안내)─┤
                                     ├(도구를 고름)→ run_tools                │
                                     └(답을 씀)→ verify_evidence ───────────┴→ build_response → END

ChatService가 이 그래프를 쓴다. 예전 상담 순서(builder.py)는 남은 도구를 연결할 때까지 지우지 않는다
"""

from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.graph.deps import ChatDeps
from app.graph.nodes.agent import (
    choose_next_step,
    route_after_choice,
    route_after_tools,
    run_tools,
)
from app.graph.nodes.answer import verify_evidence
from app.graph.nodes.guard import check_danger_symptom, mask_input
from app.graph.nodes.respond import build_response
from app.graph.state import ChatState, GuardVerdict
from app.graph.step_log import traced


def _route_after_guard(state: ChatState) -> str:
    if state["guard_verdict"] == GuardVerdict.PASS:
        return "choose_next_step"
    return "build_response"


def build_agent_graph() -> CompiledStateGraph:
    graph = StateGraph(ChatState, context_schema=ChatDeps)

    graph.add_node("mask_input", traced(mask_input))
    graph.add_node("check_danger_symptom", traced(check_danger_symptom))
    graph.add_node("choose_next_step", traced(choose_next_step))
    graph.add_node("run_tools", traced(run_tools))
    graph.add_node("verify_evidence", traced(verify_evidence))
    graph.add_node("build_response", traced(build_response))

    graph.add_edge(START, "mask_input")
    graph.add_edge("mask_input", "check_danger_symptom")
    graph.add_conditional_edges(
        "check_danger_symptom",
        _route_after_guard,
        ["choose_next_step", "build_response"],
    )
    graph.add_conditional_edges(
        "choose_next_step",
        route_after_choice,
        ["run_tools", "verify_evidence", "build_response"],
    )
    graph.add_conditional_edges(
        "run_tools", route_after_tools, ["choose_next_step", "build_response"]
    )
    graph.add_edge("verify_evidence", "build_response")
    graph.add_edge("build_response", END)

    return graph.compile()


@lru_cache
def get_agent_graph() -> CompiledStateGraph:
    return build_agent_graph()
