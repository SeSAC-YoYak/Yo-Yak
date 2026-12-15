"""CHT-06 ④~⑥ 질문 분해·경로 선택 → 근거 찾기 → 답변 생성 → 문장별 근거 검증."""

import asyncio
from typing import Any

from langgraph.runtime import Runtime

from app.graph.adapters.base import SafetyCheckOutcome
from app.graph.deps import ChatDeps
from app.graph.messages import CLOSING_NOTICE, NO_EVIDENCE_REPLY
from app.graph.state import ChatState, Evidence, RetrievalRoute, SubQuestion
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

# SAF-01: 상담 병용 확인은 이 두 가지만 본다
COMBINATION_CHECKS = ("CONTRAINDICATION", "DUPLICATE_INGREDIENT")

NO_EVIDENCE_UPDATE: dict[str, Any] = {
    "response_type": ResponseType.NO_EVIDENCE,
    "content": NO_EVIDENCE_REPLY,
    "sources": [],
    "cards": [],
}


def current_item_seqs(request: ChatRequest) -> tuple[str, ...]:
    """먹는 약의 품목기준코드. SAF-01 currentItemSeqs와 같이 영양제는 뺀다."""
    return tuple(
        m.item_seq
        for m in request.context.medications
        if m.item_seq and m.medication_type != MedicationType.SUPPLEMENT
    )


def plan_sub_questions(
    intent: Intent, text: str, request: ChatRequest
) -> list[SubQuestion]:
    """의도별 기본 경로. 12/15 '에이전트형 RAG'에서 LLM 질문 분해로 바꾼다.

    예: "혈압약 먹는 중인데 두통약 뭐 있어?" → 증상 검색 + 먹는 약과 병용 확인 (상담 라우팅 Agent)
    """
    current = current_item_seqs(request)
    match intent:
        case Intent.COMBINATION_CHECK:
            return [
                # TODO(김규리, 4주차 병용 확인): 질문 속 약 이름 → itemSeq를 찾아 candidate에 넣는다
                SubQuestion(
                    text,
                    RetrievalRoute.SAFETY_CHECK,
                    checks=COMBINATION_CHECKS,
                ),
                SubQuestion(
                    text,
                    RetrievalRoute.DOCUMENT_SEARCH,
                    search_type="NAME",
                    sections=("상호작용",),
                    item_seqs=current,
                ),
            ]
        case Intent.ALCOHOL_CHECK:
            return [
                SubQuestion(text, RetrievalRoute.ALCOHOL_CAUTION, item_seqs=current)
            ]
        case Intent.EXTRA_DOSE_CHECK:
            # TODO(김규리, 4주차 추가 복용): DRG-02 하루 최대 용량과 오늘 복용량 합계를 코드로 비교
            return [
                SubQuestion(text, RetrievalRoute.MY_RECORD),
                SubQuestion(
                    text,
                    RetrievalRoute.DOCUMENT_SEARCH,
                    sections=("용법",),
                    item_seqs=current,
                ),
            ]
        case Intent.SYMPTOM_INQUIRY:
            # 정책정의서 4번: 일반의약품 성분명만 안내 (전문의약품·제품명 안내 안 함)
            return [
                SubQuestion(
                    text,
                    RetrievalRoute.DOCUMENT_SEARCH,
                    search_type="SYMPTOM",
                    sections=("효능",),
                    etc_otc="OTC",
                )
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


def plan_retrieval(state: ChatState) -> dict[str, Any]:
    return {
        "sub_questions": plan_sub_questions(
            state["intent"], state["masked_content"], state["request"]
        )
    }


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
            return await deps.safety_checker.check(
                request.context.profile,
                list(current_item_seqs(request)),
                list(sub_question.candidate_item_seqs),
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


async def verify_evidence(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """⑥ GRD-02. 근거 없는 문장·금지 표현을 빼고, 남은 문장이 없으면 NO_EVIDENCE."""
    evidence = state["evidence"]
    result = await runtime.context.verifier.verify(
        state["draft_answer"], evidence, None
    )
    if not result.has_evidence or not result.verified_answer.strip():
        return dict(NO_EVIDENCE_UPDATE)
    sources = _pick_sources(evidence, result.evidence_ids)
    if state["intent"] == Intent.SYMPTOM_INQUIRY:
        sources = _hide_product_names(sources)
    return {
        "response_type": ResponseType.ANSWER,
        "content": f"{result.verified_answer} {CLOSING_NOTICE}",
        "sources": sources,
    }
