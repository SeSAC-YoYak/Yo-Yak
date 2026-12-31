"""병용 확인·추가 복용 Agent: 질문 속 약 이름을 DB 약(itemSeq)으로 확정한다.

병용 확인 Agent 처리 내용: 약 이름을 DB 약으로 확정하고 안전 확인 API(SAF-01)로 확인한다.
예외 상황: 약 이름을 찾지 못하면 비슷한 이름을 제안하거나 다시 입력하게 한다.
추가 복용 Agent 예외 상황: 처방약 용량을 바꾸는 요청이면 답하지 않고 의사·약사 상담을 안내한다.
"""

import logging
from typing import Any

from langgraph.runtime import Runtime

from app.core.exceptions import DependencyUnavailableError
from app.core.tracing import record_step
from app.graph.adapters.base import DrugCandidate, DrugMention
from app.graph.deps import ChatDeps
from app.graph.messages import (
    CLARIFY_REPLIES,
    REFUSAL_REPLY,
    drug_not_found_reply,
    drug_suggestion_reply,
    product_name_needed_reply,
)
from app.graph.state import ChatState
from app.schemas.chat import (
    ChatRequest,
    Intent,
    MedicationCtx,
    MedicationType,
    ResponseType,
)
from app.services.drug_name_normalizer import normalize_drug_name

logger = logging.getLogger(__name__)

# [임시] 한 질문에서 확정하는 약 이름 수 (상담 응답 10초 안에 이름 검색을 끝내려는 값)
MAX_DRUG_MENTIONS = 3
# [임시] 후보가 여럿일 때 보여 주는 이름 수
MAX_SUGGESTIONS = 3
# REG-10 similarity: 정규화한 품목명 전체를 그대로 말했을 때만 1.0이다.
# 그래서 실제로는 대부분 '결과가 하나일 때만 확정'으로 동작한다
EXACT_SIMILARITY = 1.0
# 질문 속 약 이름을 확정하는 의도. 음주 질문은 먹는 약 전체로 찾는다 (SAF-03)
DRUG_NAME_INTENTS = frozenset({Intent.COMBINATION_CHECK, Intent.EXTRA_DOSE_CHECK})
# REG-10 etcOtc 일반의약품 값
OTC = "OTC"


def _compact(text: str) -> str:
    return "".join(text.split())


def keep_mentions_in_text(mentions: list[DrugMention], text: str) -> list[DrugMention]:
    """사용자 문장에 실제로 있는 이름만 남긴다. LLM이 지어내거나 고친 이름은 버린다."""
    compact_text = _compact(text)
    kept: list[DrugMention] = []
    for mention in mentions:
        name = _compact(mention.name)
        if name and name in compact_text and mention not in kept:
            kept.append(mention)
    return kept[:MAX_DRUG_MENTIONS]


def match_current_medications(
    mention: DrugMention, request: ChatRequest
) -> list[MedicationCtx]:
    """먹는 약 중 약 이름이나 처방 이름이 맞는 약. '○○'는 '○○정500mg'과도 맞는다."""
    key = normalize_drug_name(mention.name)
    if not key:
        return []
    matched: list[MedicationCtx] = []
    for medication in request.context.medications:
        names = (medication.display_name, medication.prescription_name)
        if any(name and normalize_drug_name(name).startswith(key) for name in names):
            matched.append(medication)
    return matched


def pick_confirmed(found: list[DrugCandidate]) -> DrugCandidate | None:
    """정확히 맞는 약이 하나이거나 찾은 약이 하나뿐일 때만 확정한다.

    REG-10: 유사 제품이 여러 개면 임의로 확정하지 않고 사용자가 고르게 한다.
    오타를 보정해 찾은 약은 하나여도 확정하지 않는다 ('센트룸' → 다른 약 '펫트룸정').
    """
    if any(c.is_corrected for c in found):
        return None
    exact = [c for c in found if c.similarity >= EXACT_SIMILARITY]
    if len(exact) == 1:
        return exact[0]
    if len(found) == 1:
        return found[0]
    return None


def _ask(content: str) -> dict[str, Any]:
    return {"response_type": ResponseType.ANSWER, "content": content}


def _refuse_prescription(request: ChatRequest, matched_by: str) -> dict[str, Any]:
    """정책정의서 4번 '답하지 않는 질문': 처방약 용량은 판단하지 않는다.

    '더 먹어도 돼요?'에서는 GRD-01이 RX_DOSE_CHANGE를 넘기고 여기서 거절한다 (12/21 김성은님과 합의)
    """
    # 약 이름은 상담 원문에서 온 값이라 남기지 않는다 (코드 컨벤션 8번)
    logger.info(
        "추가 복용 처방약 거절: sessionId=%s, matchedBy=%s",
        request.session_id,
        matched_by,
    )
    return {"response_type": ResponseType.REFUSAL, "content": REFUSAL_REPLY}


async def resolve_drug_names(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """질문 속 약을 DB 약(candidate_item_seqs)으로 확정한다. 확정하지 못하면 되묻고 끝낸다.

    병용 확인: 확정한 약이 SAF-01 후보가 된다.
    추가 복용: 처방약(전문의약품)이면 거절하고, 일반약이면 하루 최대 용량과 비교한다.
    """
    intent = state["intent"]
    if intent not in DRUG_NAME_INTENTS:
        return {}
    is_extra_dose = intent == Intent.EXTRA_DOSE_CHECK
    request = state["request"]
    text = state["masked_content"]
    deps = runtime.context
    try:
        mentions = await deps.drug_name_extractor.extract(text)
    except DependencyUnavailableError:
        # 약을 확정하지 못하면 확인할 수 없다. 상담 전체를 503으로 끝내지 않고 이름을 되묻는다
        record_step(fallback=True)
        logger.warning("약 이름 찾기 실패, 되묻기: sessionId=%s", request.session_id)
        mentions = []
    mentions = keep_mentions_in_text(mentions, text)
    if not mentions:
        # 주제 확인을 지났으므로 고른 주제와 의도가 맞다
        return _ask(CLARIFY_REPLIES[request.topic])

    candidates: list[str] = []
    for mention in mentions:
        matched = match_current_medications(mention, request)
        if matched:
            if is_extra_dose and any(
                m.medication_type == MedicationType.PRESCRIPTION for m in matched
            ):
                return _refuse_prescription(request, "CURRENT_MEDICATION")
            # 먹는 약은 DB에서 다시 찾지 않는다. 영양제는 SAF-01·하루 최대 용량 대상이 아니다
            candidates.extend(
                m.item_seq
                for m in matched
                if m.item_seq and m.medication_type != MedicationType.SUPPLEMENT
            )
            continue
        if not mention.is_product_name:
            return _ask(product_name_needed_reply(mention.name))
        found = await deps.drug_finder.find(mention.name)
        confirmed = pick_confirmed(found)
        if confirmed is None:
            if not found:
                return _ask(drug_not_found_reply(mention.name))
            return _ask(
                drug_suggestion_reply([c.item_name for c in found[:MAX_SUGGESTIONS]])
            )
        # 일반약인지 모르면 처방약처럼 거절한다 (안전한 쪽)
        if is_extra_dose and confirmed.etc_otc != OTC:
            return _refuse_prescription(request, "DRUG_SEARCH")
        candidates.append(confirmed.item_seq)

    # 약 이름은 상담 원문에서 온 값이라 남기지 않는다 (코드 컨벤션 8번)
    logger.info(
        "약 확정: sessionId=%s, intent=%s, mentionCount=%d, candidateCount=%d",
        request.session_id,
        intent.value,
        len(mentions),
        len(candidates),
    )
    return {"candidate_item_seqs": list(dict.fromkeys(candidates))}
