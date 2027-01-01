"""상담 그래프 조립

START → mask_input → check_danger_symptom ─(EMERGENCY·REFUSE)──────────────────────────┐
                         └(PASS) → classify_intent → check_topic_match ─(OFF_TOPIC)────┤
                                     └→ select_agent (담당 Agent)                       │
                                          ├→ reply_guide (GUIDE) ──────────────────────┤
                                          ├→ propose_action (DOSE_RECORD) ─────────────┤
                                          ├→ resolve_drug_names ─(되묻기·처방약 거절)───┤
                                          │    ├→ compare_daily_dose (EXTRA_DOSE) ─(최대 용량 없음)─┤
                                          │    │    └→ generate_answer                  │
                                          │    └→ plan_retrieval (COMBINATION)          │
                                          ├→ match_symptoms (SYMPTOM) ─(표에 없는 증상)─┤
                                          │    └→ plan_retrieval                        │
                                          └→ plan_retrieval (그 밖의 Agent)             │
                                               → retrieve_evidence ─(근거 없음)─────────┤
                                               ├→ filter_symptom_ingredients (SYMPTOM) ─(남은 성분 없음)─┤
                                               │    └→ generate_answer                  │
                                               └→ generate_answer → verify_evidence ───┴→ build_response → END

담당 Agent별 첫 노드는 routing.AGENT_ENTRY_NODES
"""

from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.graph.deps import ChatDeps
from app.graph.nodes.action import propose_action
from app.graph.nodes.answer import (
    generate_answer,
    plan_retrieval,
    retrieve_evidence,
    verify_evidence,
)
from app.graph.nodes.dose import compare_daily_dose
from app.graph.nodes.drug import resolve_drug_names
from app.graph.nodes.guard import check_danger_symptom, mask_input
from app.graph.nodes.respond import build_response
from app.graph.nodes.route import (
    check_topic_match,
    classify_intent,
    reply_guide,
    select_agent,
)
from app.graph.nodes.symptom import filter_symptom_ingredients, match_symptoms
from app.graph.routing import (
    AGENT_ENTRY_NODES,
    route_after_check,
    route_after_drug_names,
    route_after_guard,
    route_after_retrieval,
    route_after_symptoms,
    route_after_topic,
    route_to_agent,
)
from app.graph.state import ChatState
from app.graph.step_log import traced


def build_chat_graph() -> CompiledStateGraph:
    graph = StateGraph(ChatState, context_schema=ChatDeps)

    graph.add_node("mask_input", traced(mask_input))
    graph.add_node("check_danger_symptom", traced(check_danger_symptom))
    graph.add_node("classify_intent", traced(classify_intent))
    graph.add_node("check_topic_match", traced(check_topic_match))
    graph.add_node("select_agent", traced(select_agent))
    graph.add_node("reply_guide", traced(reply_guide))
    graph.add_node("propose_action", traced(propose_action))
    graph.add_node("resolve_drug_names", traced(resolve_drug_names))
    graph.add_node("compare_daily_dose", traced(compare_daily_dose))
    graph.add_node("match_symptoms", traced(match_symptoms))
    graph.add_node("plan_retrieval", traced(plan_retrieval))
    graph.add_node("retrieve_evidence", traced(retrieve_evidence))
    graph.add_node("filter_symptom_ingredients", traced(filter_symptom_ingredients))
    graph.add_node("generate_answer", traced(generate_answer))
    graph.add_node("verify_evidence", traced(verify_evidence))
    graph.add_node("build_response", traced(build_response))

    graph.add_edge(START, "mask_input")
    graph.add_edge("mask_input", "check_danger_symptom")
    graph.add_conditional_edges(
        "check_danger_symptom",
        route_after_guard,
        ["classify_intent", "build_response"],
    )
    graph.add_edge("classify_intent", "check_topic_match")
    graph.add_conditional_edges(
        "check_topic_match",
        route_after_topic,
        ["build_response", "select_agent"],
    )
    graph.add_conditional_edges(
        "select_agent",
        route_to_agent,
        sorted(set(AGENT_ENTRY_NODES.values())),
    )
    graph.add_edge("reply_guide", "build_response")
    graph.add_edge("propose_action", "build_response")
    graph.add_conditional_edges(
        "resolve_drug_names",
        route_after_drug_names,
        ["compare_daily_dose", "plan_retrieval", "build_response"],
    )
    graph.add_conditional_edges(
        "compare_daily_dose",
        route_after_check,
        ["generate_answer", "build_response"],
    )
    graph.add_conditional_edges(
        "match_symptoms",
        route_after_symptoms,
        ["plan_retrieval", "build_response"],
    )
    graph.add_edge("plan_retrieval", "retrieve_evidence")
    graph.add_conditional_edges(
        "retrieve_evidence",
        route_after_retrieval,
        ["filter_symptom_ingredients", "generate_answer", "build_response"],
    )
    graph.add_conditional_edges(
        "filter_symptom_ingredients",
        route_after_check,
        ["generate_answer", "build_response"],
    )
    graph.add_edge("generate_answer", "verify_evidence")
    graph.add_edge("verify_evidence", "build_response")
    graph.add_edge("build_response", END)

    return graph.compile()


@lru_cache
def get_chat_graph() -> CompiledStateGraph:
    """컴파일은 한 번만 한다. 어댑터는 실행할 때 context로 넘기므로 그래프는 공유해도 된다."""
    return build_chat_graph()
