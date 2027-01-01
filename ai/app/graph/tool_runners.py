"""도구 이름과 입력을 받아 실제로 실행하는 함수.

도구를 연결할 때는 실행 함수를 만들어 TOOL_RUNNERS에 더한다. agent 노드와 프롬프트는 바꾸지 않는다.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any

from langgraph.runtime import Runtime

from app.clients.masking import mask_text
from app.graph.adapters.base import DrugMention
from app.graph.deps import ChatDeps
from app.graph.messages import unchecked_drugs_notice
from app.graph.nodes.answer import (
    COMBINATION_CHECKS,
    MAX_SUB_QUESTIONS,
    combination_item_seqs,
    current_item_seqs,
    find_my_record_evidence,
    plan_sub_questions,
    retrieve_one,
)
from app.graph.nodes.drug import DrugResolution, confirm_drugs, find_user_texts
from app.graph.nodes.route import reply_guide
from app.graph.nodes.symptom import filter_symptom_ingredients
from app.graph.state import ChatState, Evidence, RetrievalRoute, SubQuestion
from app.graph.symptom_match import find_symptoms
from app.graph.tools import (
    CheckCombination,
    DocumentSection,
    FindSymptomIngredients,
    GetTodayRecords,
    GuideKind,
    ReplyGuide,
    SaidDrug,
    SearchDrugInfo,
    ToolInput,
    ToolResult,
    ToolStatus,
    find_intent,
    to_notices,
    to_search_sections,
)
from app.retrieval.query_expansion import brand_token
from app.schemas.chat import Card, CardType, Intent, MedicationType
from app.services.safety_check_service import shorten_names

logger = logging.getLogger(__name__)

RunTool = Callable[[Any, ChatState, Runtime[ChatDeps]], Awaitable[ToolResult]]

# SRC-01 query 최대 길이. 넘으면 요청 형식 오류가 난다
MAX_SEARCH_TEXT_LENGTH = 500

GUIDE_STATUSES: dict[GuideKind, ToolStatus] = {
    GuideKind.REGISTER_MEDICATION: ToolStatus.GUIDED,
    GuideKind.RECOMMENDATION: ToolStatus.REFUSED,
    GuideKind.OUT_OF_SCOPE: ToolStatus.REFUSED,
    GuideKind.UNKNOWN: ToolStatus.ASK_USER,
}


async def run_get_today_records(
    tool_input: GetTodayRecords, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    # 공통 모듈은 도구 결과의 이름·병원명을 가리지 않아, 기록으로 만든 글은 여기서 가린다
    return ToolResult.from_evidence(
        replace(e, text=mask_text(e.text))
        for e in find_my_record_evidence(state["request"])
    )


async def run_reply_guide(
    tool_input: ReplyGuide, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    # 문구는 지금 상담 순서가 쓰는 것과 같다 (nodes/route.py)
    guide = reply_guide({**state, "intent": find_intent(tool_input)})
    return ToolResult(
        GUIDE_STATUSES[tool_input.kind],
        reply=guide["content"],
        cards=tuple(guide.get("cards", ())),
    )


# ---------------------------------------------------------------- 약 이름을 받는 도구


async def _confirm(
    drugs: list[SaidDrug], state: ChatState, runtime: Runtime[ChatDeps]
) -> DrugResolution:
    """모델이 고른 이름은 그대로 믿지 않는다. 사용자가 말한 이름인지 보고 DB 약으로 확정한다."""
    return await confirm_drugs(
        [DrugMention(drug.name.strip(), drug.is_product_name) for drug in drugs],
        find_user_texts(state),
        state["request"],
        runtime.context.drug_finder,
    )


def _to_search_text(item_names: dict[str, str], question: str) -> str:
    """확정한 약의 브랜드 이름을 질문 앞에 붙인다.

    '그럼 같이 먹어도 돼?'처럼 이름이 앞 대화에만 있으면 검색이 근거를 찾지 못한다.
    '타이레놀정500밀리그람'처럼 함량이 붙은 이름은 검색기가 약 이름으로 알아보지 못해 '타이레놀'로 줄인다.
    """
    names = dict.fromkeys(brand_token(name) or name for name in item_names.values())
    return " ".join([*names, question])[:MAX_SEARCH_TEXT_LENGTH]


def _add_drug_name(evidence: Evidence) -> Evidence:
    """설명서 문장에는 약 이름이 없다. 모델이 다른 약의 내용으로 쓰지 않게 이름을 붙인다."""
    if evidence.source is None or not evidence.source.item_name:
        return evidence
    return replace(evidence, text=f"약: {evidence.source.item_name}\n{evidence.text}")


async def run_check_combination(
    tool_input: CheckCombination, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    """확정한 약을 SAF-01(병용금기·같은 성분)과 설명서의 상호작용 문장으로 확인한다."""
    drugs = await _confirm(tool_input.drugs, state, runtime)
    if drugs.reply is not None:
        return ToolResult(ToolStatus.ASK_USER, reply=drugs.reply)

    request = state["request"]
    medications = [
        m
        for m in request.context.medications
        if m.medication_type != MedicationType.SUPPLEMENT
    ]
    # 품목기준코드가 없는 약은 SAF-01에 보낼 수 없어 응답에도 나오지 않는다. 여기서 알린다
    unchecked_names = dict.fromkeys(
        [
            *drugs.unchecked_names,
            *(m.display_name for m in medications if not m.item_seq),
        ]
    )
    notices = (
        [unchecked_drugs_notice(shorten_names(list(unchecked_names)))]
        if unchecked_names
        else []
    )
    candidates = tuple(drugs.item_names)
    if not candidates:
        # 약을 정하지 않고 검색하면 모든 약에서 찾아 엉뚱한 약의 내용이 나온다
        return ToolResult.from_evidence([], notices)

    text = _to_search_text(drugs.item_names, state["masked_content"])
    safety_question = SubQuestion(
        text,
        RetrievalRoute.SAFETY_CHECK,
        candidate_item_seqs=candidates,
        checks=COMBINATION_CHECKS,
    )
    document_question = SubQuestion(
        text,
        RetrievalRoute.DOCUMENT_SEARCH,
        search_type="NAME",
        sections=to_search_sections(DocumentSection.INTERACTION),
        item_seqs=combination_item_seqs(candidates, current_item_seqs(request)),
    )
    safety, documents = await asyncio.gather(
        retrieve_one(safety_question, request, runtime.context),
        retrieve_one(document_question, request, runtime.context),
    )

    current_names = {m.item_seq: m.display_name for m in medications if m.item_seq}
    warnings = list(safety.warnings)
    return ToolResult.from_evidence(
        [*safety.evidence, *map(_add_drug_name, documents.evidence)],
        notices=[*notices, *to_notices(safety, {**current_names, **drugs.item_names})],
        cards=(
            [Card(card_type=CardType.CHECK_RESULT, warnings=warnings)]
            if warnings
            else []
        ),
    )


async def run_search_drug_info(
    tool_input: SearchDrugInfo, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    """확정한 약의 설명서에서 모델이 고른 항목만 찾는다."""
    drugs = await _confirm(tool_input.drugs, state, runtime)
    if drugs.reply is not None:
        return ToolResult(ToolStatus.ASK_USER, reply=drugs.reply)
    if not drugs.item_names:
        # 약을 정하지 않고 검색하면 모든 약에서 찾아 엉뚱한 약의 내용이 나온다
        return ToolResult.from_evidence([])

    found = await runtime.context.document_searcher.search(
        SubQuestion(
            _to_search_text(drugs.item_names, tool_input.query),
            RetrievalRoute.DOCUMENT_SEARCH,
            sections=to_search_sections(tool_input.section),
            item_seqs=tuple(drugs.item_names),
        )
    )
    return ToolResult.from_evidence(map(_add_drug_name, found))


# ---------------------------------------------------------------- 증상 문의


async def run_find_symptom_ingredients(
    tool_input: FindSymptomIngredients, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    """증상 → 허가 효능 검색 → 성분 → SAF-01. 거르는 규칙은 지금 상담 순서와 같다 (nodes/symptom.py)."""
    # 이번 질문에서만 찾는다. 표에 없는 증상을 물었을 때 앞에서 말한 다른 증상으로 답하지 않게 한다
    symptoms = find_symptoms(state["masked_content"])
    if not symptoms:
        return ToolResult.from_evidence([])
    questions = plan_sub_questions(
        Intent.SYMPTOM_INQUIRY,
        state["masked_content"],
        state["request"],
        symptoms=symptoms,
    )
    searcher = runtime.context.document_searcher
    found = await asyncio.gather(
        *(searcher.search(question) for question in questions[:MAX_SUB_QUESTIONS])
    )
    result = await filter_symptom_ingredients(
        {**state, "symptoms": symptoms, "evidence": [e for es in found for e in es]},
        runtime,
    )
    return ToolResult.from_evidence(result["evidence"], cards=result["cards"])


TOOL_RUNNERS: dict[type[ToolInput], RunTool] = {
    CheckCombination: run_check_combination,
    FindSymptomIngredients: run_find_symptom_ingredients,
    SearchDrugInfo: run_search_drug_info,
    GetTodayRecords: run_get_today_records,
    ReplyGuide: run_reply_guide,
}


async def run_tool(
    tool_input: ToolInput | None, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    """입력 형식이 틀렸거나 아직 연결하지 않은 도구는 '근거 없음'으로 돌려준다."""
    runner = TOOL_RUNNERS.get(type(tool_input))
    if runner is None:
        logger.warning("실행할 수 없는 도구: type=%s", type(tool_input).__name__)
        return ToolResult.from_evidence([])
    result = await runner(tool_input, state, runtime)
    # 약 이름·증상이 든 입력은 남기지 않는다 (코드 컨벤션 8번)
    logger.info(
        "도구 실행: sessionId=%s, tool=%s, status=%s, evidenceCount=%d, noticeCount=%d",
        state["request"].session_id,
        type(tool_input).__name__,
        result.status.value,
        len(result.evidence),
        len(result.notices),
    )
    return result
