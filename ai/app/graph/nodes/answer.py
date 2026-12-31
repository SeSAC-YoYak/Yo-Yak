"""CHT-06 ④~⑥ 질문 분해·경로 선택 → 근거 찾기 → 답변 생성 → 문장별 근거 검증."""

import asyncio
import logging
from dataclasses import replace
from typing import Any

from langgraph.runtime import Runtime

from app.core.exceptions import DependencyUnavailableError
from app.core.tracing import record_step
from app.graph.adapters.base import SafetyCheckOutcome
from app.graph.deps import ChatDeps
from app.graph.messages import CLOSING_NOTICE, NO_EVIDENCE_REPLY
from app.graph.state import (
    ChatState,
    Evidence,
    RetrievalRoute,
    SubQuestion,
    Symptom,
)
from app.schemas.chat import (
    Card,
    CardType,
    ChatRequest,
    DoseStatus,
    Intent,
    MedicationType,
    ResponseType,
    Source,
)

logger = logging.getLogger(__name__)

# SAF-01: 상담 병용 확인은 이 두 가지만 본다
COMBINATION_CHECKS = ("CONTRAINDICATION", "DUPLICATE_INGREDIENT")

NO_EVIDENCE_UPDATE: dict[str, Any] = {
    "response_type": ResponseType.NO_EVIDENCE,
    "content": NO_EVIDENCE_REPLY,
    "sources": [],
    "cards": [],
}

# [임시] 하위 질문 개수 상한. 상담 응답 10초 안에 검색을 끝내려는 값 (복합 질문 실험에서 조정)
MAX_SUB_QUESTIONS = 3

# SRC-01 filters.sections 값
SEARCH_SECTIONS = frozenset({"효능", "용법", "주의", "상호작용", "부작용"})

# 의도마다 LLM이 고를 수 있는 경로. 표 밖 경로는 버린다
# 증상 문의의 SAF-01(찾은 성분 ↔ 먹는 약)은 검색 결과가 먼저 있어야 해서 nodes/symptom.py에서 부른다
ALLOWED_ROUTES: dict[Intent, frozenset[RetrievalRoute]] = {
    Intent.COMBINATION_CHECK: frozenset(
        {
            RetrievalRoute.SAFETY_CHECK,
            RetrievalRoute.DOCUMENT_SEARCH,
            RetrievalRoute.MY_RECORD,
        }
    ),
    Intent.ALCOHOL_CHECK: frozenset(
        {RetrievalRoute.ALCOHOL_CAUTION, RetrievalRoute.DOCUMENT_SEARCH}
    ),
    Intent.SYMPTOM_INQUIRY: frozenset(
        {RetrievalRoute.DOCUMENT_SEARCH, RetrievalRoute.MY_RECORD}
    ),
    Intent.SIDE_EFFECT_REPORT: frozenset(
        {RetrievalRoute.DOCUMENT_SEARCH, RetrievalRoute.MY_RECORD}
    ),
}
DEFAULT_ALLOWED_ROUTES = frozenset(
    {RetrievalRoute.DOCUMENT_SEARCH, RetrievalRoute.MY_RECORD}
)

# 먹는 약 안에서만 찾아야 하는 의도. 약을 고르지 못하면 먹는 약 전체로 찾는다
# 추가 복용은 검색하지 않고 하루 최대 용량을 비교한다 (nodes/dose.py)
OWN_MEDICATION_INTENTS = frozenset({Intent.ALCOHOL_CHECK, Intent.SIDE_EFFECT_REPORT})


def current_item_seqs(request: ChatRequest) -> tuple[str, ...]:
    """먹는 약의 품목기준코드. SAF-01 currentItemSeqs와 같이 영양제는 뺀다."""
    return tuple(
        m.item_seq
        for m in request.context.medications
        if m.item_seq and m.medication_type != MedicationType.SUPPLEMENT
    )


def combination_item_seqs(
    candidates: tuple[str, ...], item_seqs: tuple[str, ...]
) -> tuple[str, ...]:
    """병용 확인 문서 검색 범위: 확정한 약 + 먹는 약 (중복 없이, 확정한 약 먼저)"""
    return tuple(dict.fromkeys((*candidates, *item_seqs)))


def plan_sub_questions(
    intent: Intent,
    text: str,
    request: ChatRequest,
    candidates: tuple[str, ...] = (),
    symptoms: list[Symptom] | None = None,
) -> list[SubQuestion]:
    """의도별 기본 경로 (규칙). 질문 분해 결과가 없을 때와 필수 경로를 채울 때 쓴다.

    candidates: 병용 확인에서 resolve_drug_names가 확정한 약 (SAF-01 candidateItemSeqs)
    symptoms: 증상 문의에서 match_symptoms가 찾은 증상
    """
    current = current_item_seqs(request)
    match intent:
        case Intent.COMBINATION_CHECK:
            return [
                SubQuestion(
                    text,
                    RetrievalRoute.SAFETY_CHECK,
                    candidate_item_seqs=candidates,
                    checks=COMBINATION_CHECKS,
                ),
                # DUR에 없는 일반의약품 조합은 설명서의 상호작용 문장으로 보완한다 (병용 확인 Agent)
                SubQuestion(
                    text,
                    RetrievalRoute.DOCUMENT_SEARCH,
                    search_type="NAME",
                    sections=("상호작용",),
                    item_seqs=combination_item_seqs(candidates, current),
                ),
            ]
        case Intent.ALCOHOL_CHECK:
            return [
                SubQuestion(text, RetrievalRoute.ALCOHOL_CAUTION, item_seqs=current)
            ]
        case Intent.SYMPTOM_INQUIRY:
            # 정책정의서 4번: 일반의약품 성분명만 안내 (전문의약품·제품명 안내 안 함)
            # 증상마다 따로, 사용자 표현 대신 허가 효능 용어로 찾는다 (증상 문의 Agent)
            return [
                SubQuestion(
                    " ".join(symptom),
                    RetrievalRoute.DOCUMENT_SEARCH,
                    search_type="SYMPTOM",
                    sections=("효능",),
                    etc_otc="OTC",
                    fallback_texts=symptom if len(symptom) > 1 else (),
                    efficacy_terms=symptom,
                    # 거르는 단계에서 빠질 약이 그 성분의 대표로 뽑히지 않게 한다
                    exclude_item_seqs=tuple(
                        m.item_seq
                        for m in request.context.medications
                        if m.item_seq
                        and m.medication_type == MedicationType.PRESCRIPTION
                    ),
                )
                for symptom in symptoms or []
            ]
        case Intent.SIDE_EFFECT_REPORT:
            return [
                SubQuestion(
                    text,
                    RetrievalRoute.DOCUMENT_SEARCH,
                    sections=("부작용",),
                    item_seqs=current,
                )
            ]
        case _:
            return [SubQuestion(text, RetrievalRoute.DOCUMENT_SEARCH)]


def apply_route_rules(
    planned: list[SubQuestion],
    intent: Intent,
    request: ChatRequest,
    candidates: tuple[str, ...] = (),
) -> list[SubQuestion]:
    """LLM이 나눈 하위 질문을 정책 범위 안으로 다시 맞춘다. LLM 출력은 그대로 믿지 않는다."""
    allowed = ALLOWED_ROUTES.get(intent, DEFAULT_ALLOWED_ROUTES)
    current = current_item_seqs(request)
    known = set(current) | set(candidates)
    checked: list[SubQuestion] = []
    for q in planned:
        if q.route not in allowed or not q.text.strip():
            continue
        # 먹는 약(영양제 제외)과 확정한 약에 없는 품목기준코드는 버린다
        item_seqs = tuple(s for s in q.item_seqs if s in known)
        if intent in OWN_MEDICATION_INTENTS and not item_seqs:
            item_seqs = current
        if (
            intent == Intent.COMBINATION_CHECK
            and q.route == RetrievalRoute.DOCUMENT_SEARCH
        ):
            # 병용 확인은 확정한 약과 먹는 약의 설명서 안에서만 찾는다
            item_seqs = combination_item_seqs(candidates, item_seqs or current)
        etc_otc = q.etc_otc
        if intent == Intent.SYMPTOM_INQUIRY and not item_seqs:
            # 정책정의서 4번: 증상 문의는 일반의약품만 안내. 먹는 약 안에서 찾는 것만 예외
            etc_otc = "OTC"
        is_safety_check = q.route == RetrievalRoute.SAFETY_CHECK
        fixed = replace(
            q,
            item_seqs=item_seqs,
            sections=tuple(s for s in q.sections if s in SEARCH_SECTIONS),
            etc_otc=etc_otc,
            # SAF-01 후보 약과 checks는 LLM이 아니라 코드가 정한다
            candidate_item_seqs=candidates if is_safety_check else (),
            checks=COMBINATION_CHECKS if is_safety_check else (),
        )
        if fixed not in checked:
            checked.append(fixed)
    return checked


def merge_with_default(
    planned: list[SubQuestion], default: list[SubQuestion]
) -> list[SubQuestion]:
    """LLM이 빠뜨린 필수 경로(SAF-01·SAF-03·내 기록)는 규칙 경로에서 가져온다."""
    planned_routes = {q.route for q in planned}
    required = [
        q
        for q in default
        if q.route != RetrievalRoute.DOCUMENT_SEARCH and q.route not in planned_routes
    ]
    return required + planned


async def plan_retrieval(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """④ 질문 분해·경로 선택. 복합 질문만 LLM이 나누고, 나머지는 의도별 기본 경로."""
    intent = state["intent"]
    text = state["masked_content"]
    request = state["request"]
    candidates = tuple(state.get("candidate_item_seqs", ()))
    default = plan_sub_questions(
        intent, text, request, candidates, state.get("symptoms")
    )
    try:
        planned = await runtime.context.query_planner.plan(text, intent, request)
    except DependencyUnavailableError:
        # 질문 분해가 없어도 기본 경로로 답할 수 있으니 상담 전체를 503으로 끝내지 않는다
        record_step(fallback=True)
        logger.warning(
            "질문 분해 실패, 기본 경로 사용: sessionId=%s, intent=%s",
            request.session_id,
            intent.value,
        )
        return {"sub_questions": default}
    checked = apply_route_rules(planned, intent, request, candidates)
    if intent == Intent.SYMPTOM_INQUIRY:
        # 일반의약품 효능은 매핑표로 만든 기본 검색만 쓴다. LLM이 나눈 것은 먹는 약·내 기록만 남긴다
        own = [q for q in checked if q.etc_otc != "OTC"]
        return {"sub_questions": (default + own)[:MAX_SUB_QUESTIONS]}
    if not checked:
        return {"sub_questions": default}
    # 필수 경로를 앞에 붙인 뒤에 자르므로 필수 경로는 잘리지 않는다
    merged = merge_with_default(checked, default)
    return {"sub_questions": merged[:MAX_SUB_QUESTIONS]}


def _format_amount(amount: float) -> str:
    return str(int(amount)) if amount.is_integer() else str(amount)


def find_my_record_evidence(request: ChatRequest) -> list[Evidence]:
    """오늘 먹은 기록. 일정·기록은 검색하지 않고 메인 서버가 보낸 context에서 바로 읽는다."""
    evidence = []
    for dose in request.context.today_doses:
        if dose.dose_status != DoseStatus.TAKEN:
            continue
        medication = request.context.medication(dose.medication_id)
        name = medication.display_name if medication else "약"
        evidence.append(
            Evidence(
                evidence_id=f"REC:{dose.dose_record_id}",
                text=f"오늘 {name} {_format_amount(dose.dose_amount)}{dose.dose_unit} 복용 기록이 있어요.",
            )
        )
    return evidence


async def _retrieve_one(
    sub_question: SubQuestion, request: ChatRequest, deps: ChatDeps
) -> SafetyCheckOutcome:
    match sub_question.route:
        case RetrievalRoute.SAFETY_CHECK:
            # SAF-01 candidateItemSeqs는 1개 이상
            if not sub_question.candidate_item_seqs:
                return SafetyCheckOutcome()
            candidates = list(sub_question.candidate_item_seqs)
            # 먹는 약을 물으면 후보와 먹는 약 양쪽에 들어가 자기 자신과 같은 성분으로 잡힌다
            current = [s for s in current_item_seqs(request) if s not in candidates]
            return await deps.safety_checker.check(
                request.context.profile,
                current,
                candidates,
                list(sub_question.checks),
            )
        case RetrievalRoute.ALCOHOL_CAUTION:
            # SAF-03 itemSeqs는 1개 이상
            if not sub_question.item_seqs:
                return SafetyCheckOutcome()
            found = await deps.alcohol_caution_finder.find(list(sub_question.item_seqs))
            return SafetyCheckOutcome(evidence=tuple(found))
        case RetrievalRoute.DOCUMENT_SEARCH:
            found = await deps.document_searcher.search(sub_question)
            return SafetyCheckOutcome(evidence=tuple(found))
        case RetrievalRoute.MY_RECORD:
            return SafetyCheckOutcome(evidence=tuple(find_my_record_evidence(request)))


async def retrieve_evidence(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    request = state["request"]
    outcomes = await asyncio.gather(
        *(_retrieve_one(q, request, runtime.context) for q in state["sub_questions"])
    )

    evidence: list[Evidence] = []
    seen_ids: set[str] = set()
    warnings: list[dict[str, Any]] = []
    for outcome in outcomes:
        warnings.extend(outcome.warnings)
        for item in outcome.evidence:
            if item.evidence_id not in seen_ids:
                seen_ids.add(item.evidence_id)
                evidence.append(item)

    if not evidence:
        return {"evidence": [], **NO_EVIDENCE_UPDATE}
    cards = (
        [Card(card_type=CardType.CHECK_RESULT, warnings=warnings)] if warnings else []
    )
    return {"evidence": evidence, "cards": cards}


async def generate_answer(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    draft = await runtime.context.answer_writer.write(
        state["masked_content"], state["intent"], state["evidence"]
    )
    return {"draft_answer": draft}


def _pick_sources(evidence: list[Evidence], used_ids: tuple[str, ...]) -> list[Source]:
    """남은 문장이 기댄 근거의 출처만 붙인다. 같은 출처는 한 번만."""
    sources: list[Source] = []
    seen: set[tuple[str | None, str, str | None]] = set()
    for item in evidence:
        if item.evidence_id not in used_ids or item.source is None:
            continue
        key = (item.source.item_seq, item.source.source_name, item.source.section)
        if key not in seen:
            seen.add(key)
            sources.append(item.source)
    return sources


def _hide_product_names(sources: list[Source]) -> list[Source]:
    """정책정의서 4번: 증상 문의는 성분명만 안내하고 제품명은 예로도 들지 않는다"""
    return [source.model_copy(update={"item_name": None}) for source in sources]


def _find_missing_warnings(
    cards: list[Card], used_ids: tuple[str, ...]
) -> list[dict[str, Any]]:
    """SAF-01 경고 중 답변에 남은 문장이 근거로 쓰지 않은 것"""
    # 근거 ID는 'SAF:경고 종류:약:상대 약:번호'. 두 약을 함께 물으면 약과 상대 약만 바뀐
    # 경고가 하나 더 오므로 순서는 보지 않는다
    used = {frozenset(i.split(":")[1:4]) for i in used_ids if i.startswith("SAF:")}
    return [
        w
        for card in cards
        for w in card.warnings or []
        if frozenset(
            (w.get("warningType"), w.get("itemSeq"), w.get("relatedItemSeq") or "-")
        )
        not in used
    ]


def _to_warning_text(warnings: list[dict[str, Any]]) -> str:
    """SAF-01 경고 문구를 약 이름과 함께 그대로 잇는다. 경고가 없으면 빈 문자열"""
    lines: dict[tuple[Any, ...], str] = {}
    for warning in warnings:
        message = warning["message"]
        names = [warning.get("itemName"), warning.get("relatedItemName")]
        drugs = list(dict.fromkeys(name for name in names if name))
        # 두 약을 함께 물으면 같은 경고가 약마다 하나씩 온다
        key = (warning.get("warningType"), frozenset(drugs) or message)
        lines.setdefault(key, f"{', '.join(drugs)}: {message}" if drugs else message)
    return " ".join(lines.values())


async def verify_evidence(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """⑥ GRD-02. 근거 없는 문장·금지 표현을 뺀다.

    남은 문장에 없는 SAF-01 경고는 답변 맨 앞에 붙인다 (#154, #177).
    남은 문장도 경고도 없으면 NO_EVIDENCE
    """
    evidence = state["evidence"]
    result = await runtime.context.verifier.verify(
        state["draft_answer"], evidence, None
    )
    content: str = ""
    used_ids: tuple[str, ...] = ()
    if result.has_evidence:
        content, used_ids = result.verified_answer.strip(), result.evidence_ids
    missing = _find_missing_warnings(state.get("cards", []), used_ids)
    if missing:
        content = f"{_to_warning_text(missing)} {content}".strip()
        safety_ids = (
            e.evidence_id for e in evidence if e.evidence_id.startswith("SAF:")
        )
        used_ids = (*used_ids, *safety_ids)
    if not content:
        return dict(NO_EVIDENCE_UPDATE)
    sources = _pick_sources(evidence, used_ids)
    if state["intent"] == Intent.SYMPTOM_INQUIRY:
        sources = _hide_product_names(sources)
    return {
        "response_type": ResponseType.ANSWER,
        "content": f"{content} {CLOSING_NOTICE}",
        "sources": sources,
    }
