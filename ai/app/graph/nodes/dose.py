"""추가 복용 Agent: 하루 최대 용량 비교.

오늘 먹은 같은 성분 양 + 오늘 남은 일정의 양 + 이번에 더 먹을 양을 하루 최대 용량과 비교한다.
숫자는 코드가 계산하고 LLM은 계산 결과(근거)로 문장만 쓴다 (추가 복용 Agent '왜 이렇게 설계했나').
판정은 DRG-02 '추가 복용 판정'(12/22)을 따른다: 확실히 말할 수 있는 만큼만 하고 추정하지 않는다.
"""

import asyncio
import logging
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from enum import Enum
from typing import Any

from langgraph.runtime import Runtime

from app.graph.adapters.base import (
    DosageLimit,
    IngredientAmount,
    IngredientDailyMax,
    MaxBasis,
    MaxPeriod,
)
from app.graph.deps import ChatDeps
from app.graph.messages import EXTRA_AMOUNT_CLARIFY_REPLY
from app.graph.nodes.answer import NO_EVIDENCE_UPDATE
from app.graph.state import ChatState, Evidence
from app.schemas.chat import (
    Card,
    CardType,
    ChatRequest,
    DoseCtx,
    DoseStatus,
    MedicationCtx,
    MedicationType,
    ResponseType,
    Source,
)

logger = logging.getLogger(__name__)

# [임시] 질문 속 복용량: '2알', '두 알', '1정 반', '반 알', '하나 더', '한 번 더'.
# 한글 개수는 단어 처음에서만 읽는다 (제품 이름 속 '세정' 같은 글자를 개수로 읽지 않게)
DOSE_AMOUNT = re.compile(
    r"(?P<before>더\s*)?"
    r"(?:(?P<count>(?<![\d.])\d+(?:\.\d+)?|(?<![가-힣])(?:하나|한|두|둘|세|셋|네|넷))"
    r"\s*(?P<unit>알|정|캡슐|포|봉|개|번)?(?:\s*(?P<half>반))?"
    r"|(?<![가-힣])반\s*(?P<half_unit>알|정|캡슐|포|봉|개))"
    r"(?P<after>\s*(?:만|씩)?\s*더)?"
)
# 이미 먹은 양을 말하는 표현 ('아침에 1알 먹었는데')
TAKEN_AFTER = re.compile(r"\s*(?:을|를)?\s*(?:먹었|먹은|먹음|드셨|복용했)")
# 단위를 말하지 않은 것: 등록한 복용 단위로 본다
GENERIC_UNITS = frozenset({"알", "개"})
UNIT_ALIASES = {"봉": "포"}
PER_DOSE_UNIT = "번"
KOREAN_COUNTS = {
    "반": 0.5,
    "한": 1.0,
    "하나": 1.0,
    "두": 2.0,
    "둘": 2.0,
    "세": 3.0,
    "셋": 3.0,
    "네": 4.0,
    "넷": 4.0,
}

# DRG-02 limitSource → 출처 이름. [임시] 출처표와 맞출 것
LIMIT_SOURCE_NAMES = {
    "DUR_CAPACITY": "식약처 DUR 성분정보(용량주의)",
    "UD_DOC": "식약처 의약품 허가정보(용법)",
    "CALCULATED": "식약처 의약품 허가정보(용법)",
}
DEFAULT_LIMIT_SOURCE_NAME = "식약처 의약품 허가정보(용법)"
UNKNOWN_VALUE = "확인 필요"


class Verdict(str, Enum):
    NOT_EXCEEDED = "NOT_EXCEEDED"
    EXCEEDED = "EXCEEDED"
    NEEDS_CHECK = "NEEDS_CHECK"  # 넘는지 확실히 말할 수 없다 → 약사 확인


class IntakeKind(str, Enum):
    TAKEN = "TAKEN"  # 앱에 기록된 오늘 먹은 양
    REMAINING = "REMAINING"  # 오늘 남은 일정의 양
    EXTRA = "EXTRA"  # 이번에 더 먹을 양


INTAKE_STATUSES = {
    IntakeKind.TAKEN: frozenset({DoseStatus.TAKEN}),
    # 아직 먹지 않은 회차 (MISSED·NOT_TAKEN은 더하지 않는다)
    IntakeKind.REMAINING: frozenset({DoseStatus.SCHEDULED, DoseStatus.REMINDING}),
}
COUNTED_STATUSES = (
    INTAKE_STATUSES[IntakeKind.TAKEN] | INTAKE_STATUSES[IntakeKind.REMAINING]
)


@dataclass(frozen=True)
class ExtraAmount:
    """질문 속 이번에 더 먹을 양"""

    count: float
    unit: str | None  # None: '알'·'개'처럼 단위를 말하지 않음 → 등록한 복용 단위
    per_dose: bool = False  # '한 번 더': 등록한 1회 복용량 × count


@dataclass(frozen=True)
class Intake:
    """같은 성분이 든 복용 한 건"""

    item_seq: str
    ingredient: IngredientAmount
    count: float  # 복용량 (2정, 10mL)
    unit: str  # 복용량 단위
    kind: IntakeKind


@dataclass(frozen=True)
class DoseAmounts:
    """오늘 먹은 양·남은 일정의 양·이번에 더 먹을 양을 한 기준으로 더한 것"""

    subject: str  # 성분 이름. 제품 하루 최대 용량과 비교할 때는 제품 이름
    taken: float
    remaining: float
    extra: float
    unit: str

    @property
    def expected(self) -> float:
        return self.taken + self.remaining + self.extra


@dataclass(frozen=True)
class Judgment:
    """성분 하나를 하루 최대 용량과 비교한 결과"""

    verdict: Verdict
    limit_text: str  # 최대 용량 근거 문장
    source_name: str
    max_text: str | None = None  # 판정 문장에 쓸 최대 용량 ('4,000mg')
    amounts: DoseAmounts | None = None  # 판정에 쓴 양. 더할 수 없으면 None


@dataclass(frozen=True)
class DoseComparison:
    """물어본 약의 성분 하나 판정 결과"""

    item_seq: str
    item_name: str
    ingredient_code: str
    ingredient_name: str
    extra_count: float
    dose_unit: str
    judgment: Judgment
    # 오늘 더한 회차 중 성분을 모르는 약이 있으면 '넘지 않아요'라고 말할 수 없다
    has_unknown_medication: bool

    @property
    def verdict(self) -> Verdict:
        if (
            self.judgment.verdict == Verdict.NOT_EXCEEDED
            and self.has_unknown_medication
        ):
            return Verdict.NEEDS_CHECK
        return self.judgment.verdict


def _to_amount(match: re.Match[str]) -> ExtraAmount:
    if match["half_unit"]:
        unit = match["half_unit"]
        count = 0.5
    else:
        unit = match["unit"]
        word = match["count"]
        count = KOREAN_COUNTS.get(word) or float(word)
        if match["half"]:
            count += 0.5
    if unit == PER_DOSE_UNIT:
        return ExtraAmount(count, None, per_dose=True)
    if unit is None or unit in GENERIC_UNITS:
        return ExtraAmount(count, None)
    return ExtraAmount(count, UNIT_ALIASES.get(unit, unit))


def parse_extra_amount(text: str) -> ExtraAmount | None:
    """질문 속 이번에 더 먹을 양. 확실하지 않으면 None → 계산하지 않고 되묻는다 (#85 리뷰).

    '더'가 붙은 양을 먼저 보고, 없으면 이미 먹었다고 말한 양을 뺀 나머지가 하나일 때만 쓴다
    """
    with_more: list[ExtraAmount] = []
    others: list[ExtraAmount] = []
    for match in DOSE_AMOUNT.finditer(text):
        has_unit = match["unit"] or match["half_unit"]
        is_more = bool(match["before"] or match["after"])
        # 단위도 '더'도 없는 숫자는 복용량이 아니다 ('8시간', '500mg'의 500)
        if not (has_unit or is_more):
            continue
        amount = _to_amount(match)
        if is_more:
            with_more.append(amount)
        elif not TAKEN_AFTER.match(text, match.end()):
            others.append(amount)
    found = set(with_more) or set(others)
    return found.pop() if len(found) == 1 else None


def _compact(text: str) -> str:
    return "".join(text.split())


def _same_unit(a: str | None, b: str | None) -> bool:
    return a is not None and b is not None and a.strip().lower() == b.strip().lower()


def _content_of(ingredient: IngredientAmount, basis: MaxBasis) -> float | None:
    if basis == MaxBasis.SALT:
        return ingredient.salt_amount
    if basis == MaxBasis.ACTIVE:
        return ingredient.active_amount
    return None


def _today_doses(
    request: ChatRequest, statuses: frozenset[DoseStatus]
) -> Iterator[tuple[DoseCtx, MedicationCtx | None]]:
    """오늘 기록 중 statuses인 회차와 그 약. 영양제는 하루 최대 용량 대상이 아니라 뺀다"""
    for dose in request.context.today_doses:
        if dose.dose_status not in statuses:
            continue
        medication = request.context.medication(dose.medication_id)
        if medication and medication.medication_type == MedicationType.SUPPLEMENT:
            continue
        yield dose, medication


def _has_unknown_medication(
    request: ChatRequest, ingredients: dict[str, list[IngredientAmount]]
) -> bool:
    return any(
        medication is None or medication.item_seq not in ingredients
        for _, medication in _today_doses(request, COUNTED_STATUSES)
    )


def today_intakes(
    request: ChatRequest, ingredients: dict[str, list[IngredientAmount]], code: str
) -> Iterator[Intake]:
    """오늘 기록·남은 일정 중 같은 성분이 든 복용. 같은 성분은 코드로 묶는다 (DRG-01 12/22)"""
    for kind, statuses in INTAKE_STATUSES.items():
        for dose, medication in _today_doses(request, statuses):
            if medication is None or medication.item_seq is None:
                continue
            for ingredient in ingredients.get(medication.item_seq, []):
                if ingredient.ingredient_code == code:
                    yield Intake(
                        medication.item_seq,
                        ingredient,
                        dose.dose_amount,
                        dose.dose_unit,
                        kind,
                    )


def ingredient_amount(intake: Intake, basis: MaxBasis, unit: str) -> float | None:
    """복용한 성분 양 = 함량 × (복용량 ÷ perAmount) (DRG-01 12/22).

    복용량 단위가 perUnit과 다르거나, 값이 없거나, 함량 단위가 최대량 단위와 다르면 None
    """
    ingredient = intake.ingredient
    content = _content_of(ingredient, basis)
    if (
        content is None
        or not ingredient.per_amount
        or not _same_unit(ingredient.per_unit, intake.unit)
        or not _same_unit(ingredient.unit, unit)
    ):
        return None
    return content * intake.count / ingredient.per_amount


def _add(
    intakes: Iterable[Intake],
    subject: str,
    unit: str,
    amount_of: Callable[[Intake], float | None],
) -> DoseAmounts | None:
    """DRG-02 12/22: 더하는 약 중 하나라도 값을 모르면 그 합계는 쓰지 않는다 (None)"""
    totals = dict.fromkeys(IntakeKind, 0.0)
    for intake in intakes:
        amount = amount_of(intake)
        if amount is None:
            return None
        totals[intake.kind] += amount
    return DoseAmounts(
        subject,
        totals[IntakeKind.TAKEN],
        totals[IntakeKind.REMAINING],
        totals[IntakeKind.EXTRA],
        unit,
    )


def sum_ingredient(
    intakes: list[Intake], basis: MaxBasis, unit: str, subject: str
) -> DoseAmounts | None:
    return _add(intakes, subject, unit, lambda i: ingredient_amount(i, basis, unit))


def sum_count(intakes: list[Intake], unit: str, subject: str) -> DoseAmounts | None:
    return _add(
        intakes, subject, unit, lambda i: i.count if _same_unit(i.unit, unit) else None
    )


def _compare(amounts: DoseAmounts, max_amount: float) -> Verdict:
    return Verdict.EXCEEDED if amounts.expected > max_amount else Verdict.NOT_EXCEEDED


def judge(
    max_amount: float,
    basis: MaxBasis,
    salt: DoseAmounts | None,
    active: DoseAmounts | None,
) -> tuple[Verdict, DoseAmounts | None]:
    """DRG-02 '추가 복용 판정' (12/22). SALT·ACTIVE 합계를 쓸 수 없으면 UNKNOWN 규칙으로 본다.

    UNKNOWN 규칙은 염 함량 ≥ 유효성분 함량이 전제다 (깨지는 약은 judge_by_rules에서 '확인 필요')
    """
    if basis == MaxBasis.SALT and salt is not None:
        return _compare(salt, max_amount), salt
    if basis == MaxBasis.ACTIVE and active is not None:
        return _compare(active, max_amount), active
    if salt is not None and salt.expected <= max_amount:
        return Verdict.NOT_EXCEEDED, salt
    if active is not None and active.expected > max_amount:
        return Verdict.EXCEEDED, active
    return Verdict.NEEDS_CHECK, salt or active


def combine(verdicts: Iterable[Verdict]) -> Verdict:
    """약마다 최대량이 다르면: 가장 작은 값 이하 → 초과 아님, 가장 큰 값 초과 → 초과, 그 사이 → 확인 필요.

    최대량마다 판정해 모두 같을 때만 그 판정을 쓰는 것과 같다 (DRG-02 12/22)
    """
    found = set(verdicts)
    return found.pop() if len(found) == 1 else Verdict.NEEDS_CHECK


def _is_salt_below_active(ingredient: IngredientAmount) -> bool:
    salt, active = ingredient.salt_amount, ingredient.active_amount
    return salt is not None and active is not None and salt < active


def _rule_of(
    limit: DosageLimit | None, ingredient: IngredientAmount
) -> IngredientDailyMax | None:
    if limit is None:
        return None
    name = _compact(ingredient.ingredient_name)
    return next(
        (r for r in limit.ingredient_daily_max if _compact(r.ingredient_name) == name),
        None,
    )


def _rule_text(rule: IngredientDailyMax) -> str:
    if rule.max_daily_qty:
        return f"{rule.ingredient_name} 최대 용량 기준은 '{rule.max_daily_qty}'이에요."
    return f"{rule.ingredient_name} 하루 최대 용량은 숫자로 확인할 수 없어요."


def judge_by_rules(
    ingredient: IngredientAmount,
    intakes: list[Intake],
    rules: list[IngredientDailyMax],
) -> Judgment | None:
    """정책정의서 5번 첫 순서: DUR 용량주의 성분 하루 최대 용량. 쓸 수 있는 최대량이 없으면 None"""
    # DRG-02 12/22: 주 단위이거나 조건이 붙은 규칙은 판정하지 않는다
    blocked = next((r for r in rules if r.period != MaxPeriod.DAY or r.condition), None)
    if blocked is not None:
        return Judgment(Verdict.NEEDS_CHECK, _rule_text(blocked), blocked.source_name)
    limits = sorted(
        (
            (r.max_amount, r.max_unit, r)
            for r in rules
            if r.max_amount is not None and r.max_unit is not None
        ),
        key=lambda found: found[0],
    )
    if not limits:
        return None
    name = ingredient.ingredient_name
    results = [
        judge(
            max_amount,
            rule.basis,
            sum_ingredient(intakes, MaxBasis.SALT, unit, name),
            sum_ingredient(intakes, MaxBasis.ACTIVE, unit, name),
        )
        for max_amount, unit, rule in limits
    ]
    verdict = combine(v for v, _ in results)
    # DRG-02 12/22: 염 함량 < 유효성분 함량인 약이 섞이면 그 성분은 '확인 필요'
    if any(_is_salt_below_active(i.ingredient) for i in intakes):
        verdict = Verdict.NEEDS_CHECK
    (low, low_unit, low_rule), (high, high_unit, _) = limits[0], limits[-1]
    max_text = _format_amount(low, low_unit)
    limit_text = f"{name} 하루 최대 용량은 {max_text}이에요."
    if high != low:
        max_text = f"{max_text}~{_format_amount(high, high_unit)}"
        limit_text = f"{name} 하루 최대 용량은 약에 따라 {max_text}이에요."
    # 가장 작은 최대량으로 판정한 양을 보여 준다
    return Judgment(verdict, limit_text, low_rule.source_name, max_text, results[0][1])


def judge_by_product(
    limit: DosageLimit, intakes: list[Intake], rules: list[IngredientDailyMax]
) -> Judgment | None:
    """DUR 최대량이 없을 때: 그 성분이 이 제품에서만 오면 제품 하루 최대 용량과 오늘 그 제품 복용량을 비교.

    DRG-02 12/22 (정책정의서 5번 다음 순서). 여러 제품에서 오면 '확인 필요', 최대 용량을 하나도 모르면 None
    """
    daily_max, unit = limit.daily_max, limit.daily_max_unit
    if daily_max is None or unit is None:
        if not rules:
            return None
        return Judgment(Verdict.NEEDS_CHECK, _rule_text(rules[0]), rules[0].source_name)
    source_name = LIMIT_SOURCE_NAMES.get(
        limit.limit_source or "", DEFAULT_LIMIT_SOURCE_NAME
    )
    max_text = _format_amount(daily_max, unit)
    limit_text = f"{limit.item_name} 하루 최대 용량은 {max_text}이에요."
    counts = (
        sum_count(intakes, unit, limit.item_name)
        if all(i.item_seq == limit.item_seq for i in intakes)
        else None
    )
    if counts is None:
        return Judgment(Verdict.NEEDS_CHECK, limit_text, source_name, max_text)
    return Judgment(
        _compare(counts, daily_max), limit_text, source_name, max_text, counts
    )


def judge_ingredient(
    target: DosageLimit,
    ingredient: IngredientAmount,
    intakes: list[Intake],
    limits: dict[str, DosageLimit],
) -> Judgment | None:
    # 같은 성분이 든 약마다 DUR 규칙을 본다. 제형에 따라 최대량이 다를 수 있다 (DRG-02 12/22)
    ingredient_by_seq = {target.item_seq: ingredient}
    for intake in intakes:
        ingredient_by_seq.setdefault(intake.item_seq, intake.ingredient)
    rules = [
        rule
        for item_seq, found in ingredient_by_seq.items()
        if (rule := _rule_of(limits.get(item_seq), found)) is not None
    ]
    return judge_by_rules(ingredient, intakes, rules) or judge_by_product(
        target, intakes, rules
    )


def _medication_of(request: ChatRequest, item_seq: str) -> MedicationCtx | None:
    return next(
        (
            m
            for m in request.context.medications
            if m.item_seq == item_seq and m.medication_type != MedicationType.SUPPLEMENT
        ),
        None,
    )


def _extra_dose(
    extra: ExtraAmount, medication: MedicationCtx | None, limit: DosageLimit
) -> tuple[float, str]:
    """이번에 더 먹을 양과 단위. 단위를 모르면 빈 문자열이라 더하지 못하고 '확인 필요'가 된다"""
    if extra.per_dose and medication is not None:
        return extra.count * medication.dose_amount, medication.dose_unit
    if extra.unit is not None:
        return extra.count, extra.unit
    if medication is not None:
        return extra.count, medication.dose_unit
    return extra.count, limit.dose_unit or ""


def compare_daily_doses(
    request: ChatRequest,
    targets: list[str],
    limits: dict[str, DosageLimit],
    ingredients: dict[str, list[IngredientAmount]],
    extra: ExtraAmount,
) -> list[DoseComparison]:
    """물어본 약의 성분마다 하루 최대 용량과 비교한다. 최대 용량을 모르는 성분은 뺀다"""
    has_unknown = _has_unknown_medication(request, ingredients)
    comparisons: list[DoseComparison] = []
    for item_seq in targets:
        limit = limits.get(item_seq)
        if limit is None:
            continue
        medication = _medication_of(request, item_seq)
        count, dose_unit = _extra_dose(extra, medication, limit)
        for ingredient in ingredients.get(item_seq, []):
            intakes = [
                *today_intakes(request, ingredients, ingredient.ingredient_code),
                Intake(item_seq, ingredient, count, dose_unit, IntakeKind.EXTRA),
            ]
            judgment = judge_ingredient(limit, ingredient, intakes, limits)
            # 복합제를 제품 하루 최대 용량으로 비교하면 성분마다 같은 결과가 나온다
            if judgment is None or any(
                c.item_seq == item_seq and c.judgment == judgment for c in comparisons
            ):
                continue
            comparisons.append(
                DoseComparison(
                    item_seq=item_seq,
                    item_name=limit.item_name,
                    ingredient_code=ingredient.ingredient_code,
                    ingredient_name=ingredient.ingredient_name,
                    extra_count=count,
                    dose_unit=dose_unit,
                    judgment=judgment,
                    has_unknown_medication=has_unknown,
                )
            )
    return comparisons


def _format_number(value: float) -> str:
    rounded = round(value, 1)
    return f"{int(rounded):,}" if rounded.is_integer() else f"{rounded:,.1f}"


def _format_amount(value: float, unit: str) -> str:
    return f"{_format_number(value)}{unit}"


def _verdict_sentence(comparison: DoseComparison) -> str:
    max_text = comparison.judgment.max_text
    if comparison.verdict == Verdict.NOT_EXCEEDED:
        return f"하루 최대 용량 {max_text}을 넘지 않아요."
    if comparison.verdict == Verdict.EXCEEDED:
        return f"하루 최대 용량 {max_text}을 넘어요."
    return "하루 최대 용량을 넘는지는 확실하지 않아요. 약사에게 확인해 주세요."


def to_evidence(comparison: DoseComparison) -> list[Evidence]:
    """LLM이 숫자를 바꾸지 않게 계산 결과를 근거 문장으로 넘긴다.

    LIM은 출처가 있는 허가·DUR 값, DOSE는 앱 기록으로 계산한 값이라 출처 태그가 없다 (REC와 같음)
    """
    c, judgment = comparison, comparison.judgment
    key = f"{c.item_seq}:{c.ingredient_code}"
    sentences: list[str] = []
    if (a := judgment.amounts) is not None:
        sentences.append(
            f"앱에 기록된 오늘 {a.subject} 복용량은 "
            f"{_format_amount(a.taken, a.unit)}이에요."
        )
        if a.remaining > 0:
            sentences.append(
                "오늘 남은 복용 일정까지 더하면 "
                f"{_format_amount(a.taken + a.remaining, a.unit)}이에요."
            )
        sentences.append(
            f"여기에 {c.item_name} {_format_number(c.extra_count)}{c.dose_unit} "
            f"더 드시면 모두 {_format_amount(a.expected, a.unit)}이에요."
        )
    if c.verdict == Verdict.NEEDS_CHECK and c.has_unknown_medication:
        sentences.append("오늘 기록된 약 중 성분을 확인할 수 없는 약이 있어요.")
    sentences.append(_verdict_sentence(c))
    return [
        Evidence(
            evidence_id=f"LIM:{key}",
            text=judgment.limit_text,
            source=Source(
                item_seq=c.item_seq,
                item_name=c.item_name,
                source_name=judgment.source_name,
                section="용법",
            ),
        ),
        Evidence(evidence_id=f"DOSE:{key}", text=" ".join(sentences)),
    ]


VERDICT_ROWS = {
    Verdict.NOT_EXCEEDED: ("넘지 않아요", "INFO"),
    Verdict.EXCEEDED: ("넘어요", "WARNING"),
    Verdict.NEEDS_CHECK: (UNKNOWN_VALUE, "WARNING"),
}


def to_card(comparison: DoseComparison) -> Card:
    """숫자 비교 카드 (추가 복용 Agent 결과 노출 화면). [임시] rows 모양은 CHT-02와 맞출 것"""
    c, a = comparison, comparison.judgment.amounts
    value, level = VERDICT_ROWS[c.verdict]
    return Card(
        card_type=CardType.CHECK_RESULT,
        title=f"{a.subject if a else c.ingredient_name} 하루 복용량",
        rows=[
            {
                "label": "오늘 먹은 양",
                "value": _format_amount(a.taken, a.unit) if a else UNKNOWN_VALUE,
            },
            {
                "label": "오늘 예상 복용량",
                "value": _format_amount(a.expected, a.unit) if a else UNKNOWN_VALUE,
            },
            {
                "label": "하루 최대 용량",
                "value": c.judgment.max_text or UNKNOWN_VALUE,
            },
            {"label": "하루 최대 용량을 넘는지", "value": value, "level": level},
        ],
    )


async def compare_daily_dose(
    state: ChatState, runtime: Runtime[ChatDeps]
) -> dict[str, Any]:
    """하루 최대 용량을 찾지 못하면 '확인된 정보가 없어요' (정책정의서 4번 추가 복용, 12/9)."""
    request = state["request"]
    targets = list(dict.fromkeys(state.get("candidate_item_seqs", [])))
    if not targets:
        # 영양제만 물었으면 비교할 약이 없다
        return {"evidence": [], **NO_EVIDENCE_UPDATE}
    extra = parse_extra_amount(state["masked_content"])
    # 더 먹을 양을 모르면 짐작해서 계산하지 않는다. '한 번 더'도 등록하지 않은 약이면 1회 양을 모른다
    if extra is None or (
        extra.per_dose and any(_medication_of(request, s) is None for s in targets)
    ):
        logger.info("추가 복용 양 되묻기: sessionId=%s", request.session_id)
        return {
            "response_type": ResponseType.ANSWER,
            "content": EXTRA_AMOUNT_CLARIFY_REPLY,
        }
    deps = runtime.context
    age = request.context.profile.age_on(request.context.now.date())
    # 오늘 먹은 약의 최대량도 본다. 같은 성분이라도 제형에 따라 다를 수 있다 (DRG-02 12/22)
    item_seqs = list(
        dict.fromkeys(
            [
                *targets,
                *(
                    medication.item_seq
                    for _, medication in _today_doses(request, COUNTED_STATUSES)
                    if medication and medication.item_seq
                ),
            ]
        )
    )
    found_limits, ingredients = await asyncio.gather(
        asyncio.gather(*(deps.dosage_limit_finder.find(s, age) for s in item_seqs)),
        deps.ingredient_finder.find(item_seqs),
    )
    limits = {
        item_seq: limit
        for item_seq, limit in zip(item_seqs, found_limits, strict=True)
        if limit is not None
    }
    comparisons = compare_daily_doses(
        request,
        targets,
        limits,
        ingredients,
        extra,
    )
    logger.info(
        "추가 복용 비교: sessionId=%s, targetCount=%d, comparisonCount=%d, "
        "exceededCount=%d, needsCheckCount=%d",
        request.session_id,
        len(targets),
        len(comparisons),
        sum(c.verdict == Verdict.EXCEEDED for c in comparisons),
        sum(c.verdict == Verdict.NEEDS_CHECK for c in comparisons),
    )
    if not comparisons:
        return {"evidence": [], **NO_EVIDENCE_UPDATE}
    return {
        "evidence": [e for c in comparisons for e in to_evidence(c)],
        "cards": [to_card(c) for c in comparisons],
    }
