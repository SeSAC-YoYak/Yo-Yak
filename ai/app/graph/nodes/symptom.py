"""증상 문의 (증상 문의 Agent, REQ-030)

증상을 허가 효능 용어로 바꾸고, 검색으로 찾은 일반의약품에서 성분을 모은 뒤
SAF-01로 알레르기·병용금기 성분을 빼고 성분명만 안내한다 (정책정의서 4번)
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any

from langgraph.runtime import Runtime

from app.graph.adapters.base import IngredientAmount, SafetyCheckOutcome
from app.graph.deps import ChatDeps
from app.graph.nodes.answer import NO_EVIDENCE_UPDATE, current_item_seqs
from app.graph.state import ChatState, Evidence, Symptom
from app.graph.symptom_match import find_efficacy_terms, find_symptoms
from app.schemas.chat import Card, CardType, ChatRequest, MedicationType, Source
from app.services.drug_search_service import EXPORT_ONLY_PATTERN

logger = logging.getLogger(__name__)

EFFICACY_SECTION = "효능"

# SAF-01 checks: 증상 문의는 전부 확인한다
SYMPTOM_CHECKS = (
    "CONTRAINDICATION",
    "DUPLICATE_INGREDIENT",
    "ALLERGY",
    "DISEASE",
    "AGE",
    "ELDERLY",
    "PREGNANCY",
    "LACTATION",
)
# 안내하면서 주의만 붙이는 경고 (증상 문의 Agent: 질환 주의 표시, 이미 먹는 같은 성분 알림)
# 이 밖의 경고(병용금기, 알레르기 성분·계열)가 있으면 성분을 아예 안내하지 않는다.
# [임시] 연령 금기·임부 금기도 뺀다. 문서에 없는 경고 종류가 와도 빼는 쪽이 안전하다
CAUTION_ONLY_WARNINGS = frozenset(
    {"DUPLICATE_INGREDIENT", "DISEASE", "ELDERLY", "LACTATION"}
)
# 성분은 안내하고 문장만 붙이는 안내. 지금 먹는 약 때문이라 어느 후보에나 똑같이 온다
# 이 밖의 안내(PARTIALLY_CHECKED 등)가 있는 약은 앱이 먼저 보여주지 않는다 (#108 리뷰)
CAUTION_ONLY_NOTICES = frozenset({"CURRENT_DRUG_PARTIALLY_CHECKED"})
# 경고가 있으면 성분을 빼는 항목. 확인하지 못했으면 '경고 없음'으로 보지 않고 뺀다
# [임시] SAF-01 1차는 임부 금기를 확인하지 않아, 임신 중이면 안내할 성분이 없다
# 연령(AGE)은 1차에서 모든 사용자에게 확인하지 못한 항목으로 와서 넣지 않는다
REQUIRED_CHECKS = frozenset({"CONTRAINDICATION", "ALLERGY", "PREGNANCY"})
# [임시] 안내할 성분 조합 수(2~4문장으로 답하려는 값)와 SAF-01로 확인할 수(상담 10초 안에 끝내려는 값).
# 통과한 성분이 모자라면 다음 후보를 이어서 확인한다. 한 번에 부르는 수는 DB 연결 풀 최대값(5)에 맞춘다
MAX_SHOWN_CANDIDATES = 3
CHECK_BATCH_SIZE = 5
MAX_CHECKED_CANDIDATES = 15


@dataclass(frozen=True)
class SymptomCandidate:
    """성분 구성이 같은 일반의약품 묶음에서 대표 하나

    효능은 제품에 허가된 것이라 복합제의 성분을 하나씩 떼어 안내하지 않는다
    """

    item_seq: str
    ingredients: tuple[IngredientAmount, ...]
    efficacies: tuple[str, ...]  # 증상마다 효능 문장에서 찾은 용어 하나
    source: Source

    @property
    def label(self) -> str:
        return ", ".join(i.ingredient_name for i in self.ingredients)


async def match_symptoms(state: ChatState) -> dict[str, Any]:
    """매핑표에 없는 증상이면 '확인된 정보가 없어요' (증상 문의 Agent 예외 상황)"""
    symptoms = find_symptoms(state["masked_content"])
    logger.info(
        "증상 표현 찾기: sessionId=%s, symptomCount=%d",
        state["request"].session_id,
        len(symptoms),
    )
    if not symptoms:
        return {"symptoms": [], "evidence": [], **NO_EVIDENCE_UPDATE}
    return {"symptoms": symptoms}


def pick_candidates(
    evidence: list[Evidence],
    ingredients: dict[str, list[IngredientAmount]],
    symptoms: list[Symptom],
) -> list[SymptomCandidate]:
    """효능에 그 증상이 적힌 약만 성분 구성별로 하나씩, 검색 순위대로 남긴다

    성분을 모르는 약과 국내에서 팔지 않는 수출용은 뺀다
    """
    # 이름이 같은데 코드가 다른 성분이 있어 코드 구성과 이름 구성을 모두 본다
    seen: set[frozenset[str]] = set()
    ranked: dict[Symptom, list[SymptomCandidate]] = {s: [] for s in symptoms}
    for item in evidence:
        source = item.source
        if source is None or not ingredients.get(source.item_seq or ""):
            continue
        if re.search(EXPORT_ONLY_PATTERN, source.item_name or ""):
            continue
        written = find_efficacy_terms(item.text)
        matched = {
            symptom: next(term for term in symptom if term in written)
            for symptom in symptoms
            if written.intersection(symptom)
        }
        codes = frozenset(i.ingredient_code for i in ingredients[source.item_seq])
        names = frozenset(i.ingredient_name for i in ingredients[source.item_seq])
        if not matched or codes in seen or names in seen:
            continue
        seen |= {codes, names}
        candidate = SymptomCandidate(
            item_seq=source.item_seq,
            # 같은 성분이 여러 줄로 와도 이름은 한 번만 쓴다
            ingredients=tuple(
                {i.ingredient_name: i for i in ingredients[source.item_seq]}.values()
            ),
            efficacies=tuple(matched.values()),
            source=source,
        )
        for symptom in matched:
            ranked[symptom].append(candidate)
    # 증상이 여럿이면 한 증상이 자리를 다 차지하지 않게 번갈아 고른다
    mixed = [c for group in zip_longest(*ranked.values()) for c in group if c]
    return list({c.item_seq: c for c in mixed}.values())[:MAX_CHECKED_CANDIDATES]


async def _check(
    candidate: SymptomCandidate, request: ChatRequest, deps: ChatDeps
) -> SafetyCheckOutcome:
    """후보를 하나씩 보낸다. SAF-01은 함께 보낸 후보끼리도 대조해, 묶어 보내면

    같이 먹지 않을 후보 사이의 같은 성분·병용금기까지 경고로 온다.
    먹는 약과 같은 제품이어도 SAF-01이 같은 성분 중복으로 알려 준다 (12/24 결정, #86)
    """
    return await deps.safety_checker.check(
        request.context.profile,
        list(current_item_seqs(request)),
        [candidate.item_seq],
        list(SYMPTOM_CHECKS),
    )


def find_cautions(
    candidate: SymptomCandidate, outcome: SafetyCheckOutcome
) -> list[str] | None:
    """성분에 붙일 주의 문장. 안내하면 안 되는 성분이면 None"""
    if candidate.item_seq not in outcome.checked_item_seqs:
        # 확인하지 못한 것을 문제없다고 보지 않는다 (SAF-01 uncheckedItems)
        return None
    if REQUIRED_CHECKS.intersection(outcome.unchecked_checks):
        return None
    if any(w.get("warningType") not in CAUTION_ONLY_WARNINGS for w in outcome.warnings):
        return None
    if any(n.get("noticeType") not in CAUTION_ONLY_NOTICES for n in outcome.notices):
        return None
    messages = [m.get("message") for m in (*outcome.warnings, *outcome.notices)]
    return list(dict.fromkeys(m for m in messages if m))


def to_evidence(candidate: SymptomCandidate, cautions: list[str]) -> Evidence:
    efficacies = ", ".join(f"'{e}'" for e in candidate.efficacies)
    together = "이 함께 든" if len(candidate.ingredients) > 1 else "이 든"
    sentence = (
        f"{candidate.label} 성분{together} 일반의약품은 "
        f"허가된 효능에 {efficacies} 표시가 있어요."
    )
    return Evidence(
        evidence_id=f"ING:{candidate.item_seq}",
        text=" ".join([sentence, *cautions]),
        source=candidate.source,
    )


def to_card(shown: list[tuple[SymptomCandidate, list[str]]]) -> Card | None:
    """주의가 있는 성분은 답변 문장과 별도로 카드에도 표시한다. 없으면 카드를 만들지 않는다"""
    rows = [
        {"label": candidate.label, "value": caution, "level": "WARNING"}
        for candidate, cautions in shown
        for caution in cautions
    ]
    if not rows:
        return None
    return Card(card_type=CardType.CHECK_RESULT, title="주의할 성분", rows=rows)


async def filter_symptom_ingredients(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """찾은 일반의약품 → 성분 → SAF-01. 알레르기·병용금기 성분은 답변·카드·출처 어디에도 남기지 않는다"""
    request = state["request"]
    deps = runtime.context
    own = set(current_item_seqs(request))
    prescribed = {
        m.item_seq
        for m in request.context.medications
        if m.medication_type == MedicationType.PRESCRIPTION
    }
    products: list[Evidence] = []
    others: list[Evidence] = []  # 내 기록, 먹는 약 설명서의 상호작용·주의 문장
    for item in state["evidence"]:
        if item.source is None:
            others.append(item)
        elif (
            item.source.section == EFFICACY_SECTION
            and item.source.item_seq not in prescribed
        ):
            products.append(item)
        elif item.source.item_seq in own:
            others.append(item)

    item_seqs = list(
        dict.fromkeys(e.source.item_seq for e in products if e.source.item_seq)
    )
    ingredients = await deps.ingredient_finder.find(item_seqs) if item_seqs else {}
    candidates = pick_candidates(products, ingredients, state["symptoms"])
    passed: list[tuple[SymptomCandidate, list[str]]] = []
    checked_count = 0
    while checked_count < len(candidates) and len(passed) < MAX_SHOWN_CANDIDATES:
        batch = candidates[checked_count : checked_count + CHECK_BATCH_SIZE]
        outcomes = await asyncio.gather(*(_check(c, request, deps) for c in batch))
        passed += [
            (candidate, cautions)
            for candidate, outcome in zip(batch, outcomes, strict=True)
            if (cautions := find_cautions(candidate, outcome)) is not None
        ]
        checked_count += len(batch)
    logger.info(
        "증상 성분 거르기: sessionId=%s, productCount=%d, candidateCount=%d, "
        "excludedCount=%d",
        request.session_id,
        len(item_seqs),
        checked_count,
        checked_count - len(passed),
    )
    shown = passed[:MAX_SHOWN_CANDIDATES]
    if not shown:
        return {"evidence": [], **NO_EVIDENCE_UPDATE}
    card = to_card(shown)
    return {
        "evidence": [*(to_evidence(c, cautions) for c, cautions in shown), *others],
        "cards": [card] if card else [],
    }
