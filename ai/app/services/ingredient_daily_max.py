"""DRG-02 ingredientDailyMax: DUR 용량주의 원문(MAX_QTY)을 나누고 이 약에 맞는 규칙만 고른다.

확실히 읽은 값만 maxAmount에 넣는다. 읽지 못했으면 원문만 주고 null이다.
규칙끼리 값이 달라 정할 수 없으면 원문(maxDailyQty)도 null이다.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.retrieval.drug_data import CapacityRule, IngredientRow
from app.schemas.drug_info import IngredientDailyMaxItem, MaxBasis, MaxPeriod
from app.services.dosage_form import (
    DosageForm,
    covers_all_forms,
    includes_form,
    names_form,
    read_form,
)
from app.services.drug_strength import Strength
from app.services.dur_mix import to_linked_codes
from app.services.ingredient_amount import compact, convert

DUR_CAPACITY_SOURCE = "식약처 DUR 성분정보(용량주의)"
# 단일제 규칙이지만 복합제에도 적용한다고 비고에 적힌 규칙 (아세트아미노펜 4,000밀리그램)
_INCLUDES_MIX = "복합제 포함"

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_UNIT = r"[가-힣a-zA-Z㎎㎍µμ.%]+"
_QUANTITY = re.compile(
    rf"(?P<name>.*?)\s*(?<![\d.,])(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT})"
)
# 같은 단위를 두 번 적은 원본: '8mg밀리그램', '25㎍마이크로그램'
_REPEATED_UNIT = re.compile(r"(mg|㎎|㎍)(밀리그램|마이크로그램)")
_WEEKLY = re.compile(r"주\s*1\s*회|1\s*주(?!일)")
# 앞 괄호는 적용 조건이다: '(고령자)멕사졸람'. '(18F)'·'(미분화)'는 성분 이름 뒤에 온다
_CONDITION = re.compile(r"^\((?P<condition>[^()]*)\)\s*")


@dataclass(frozen=True)
class MaxQuantity:
    """원문에서 성분 하나의 몫. name이 비었으면 숫자만 적힌 것이다."""

    name: str
    amount: Strength | None
    period: MaxPeriod = MaxPeriod.DAY
    condition: str | None = None


def _convert_unit(number: str, unit: str) -> Strength | None:
    repeated = _REPEATED_UNIT.fullmatch(unit)
    if repeated is None:
        return convert(number, unit)
    first, second = (convert(number, u) for u in repeated.groups())
    return first if first == second else None


def _parse_part(text: str) -> MaxQuantity:
    period = MaxPeriod.WEEK if _WEEKLY.search(text) else MaxPeriod.DAY
    condition = None
    if (found := _CONDITION.match(text)) and "비고" not in found["condition"]:
        condition = found["condition"].strip()
        text = text[found.end() :]
    match = _QUANTITY.fullmatch(_WEEKLY.sub("", text).strip())
    if match is None:
        return MaxQuantity("", None, period, condition)
    name = re.sub(r"\(미분화\)|으로$", "", match["name"].strip())
    amount = _convert_unit(match["number"], match["unit"])
    return MaxQuantity(compact(name), amount, period, condition)


def parse_max_qty(text: str | None) -> list[MaxQuantity]:
    """원문 → 성분별 최대량. 나눌 수 없으면 amount가 None인 항목 하나."""
    if not text:
        return [MaxQuantity("", None)]
    parts = [_parse_part(p.strip()) for p in re.split(r"/|\s또는\s", text)]
    # 'N/N/N'처럼 성분 이름이 없는 조각이 섞이면 어느 성분의 값인지 알 수 없다
    if len(parts) > 1 and any(not p.name or p.amount is None for p in parts):
        return [MaxQuantity("", None, parts[0].period)]
    return parts


@dataclass(frozen=True)
class _Candidate:
    rule: CapacityRule
    quantity: MaxQuantity
    basis: MaxBasis
    # 규칙끼리 값이 달라 정하지 못했다. 한쪽 규칙의 원문이 기준처럼 보이지 않게 원문도 주지 않는다
    is_conflicting: bool = False

    @property
    def is_plain(self) -> bool:
        """판정에 쓰는 규칙인지 (하루 기준, 조건 없음)."""
        return self.quantity.period == MaxPeriod.DAY and not self.quantity.condition

    def without_amount(self) -> "_Candidate":
        return replace(self, quantity=replace(self.quantity, amount=None))


def _covers(codes: set[str], ingredients: Sequence[IngredientRow]) -> bool:
    """약의 성분 구성이 codes와 정확히 같은지. DUR 성분과 이어지지 않은 성분이 있으면 False."""
    return all(codes & set(i.dur_codes) for i in ingredients) and all(
        any(code in i.dur_codes for i in ingredients) for code in codes
    )


def _applies(rule: CapacityRule, ingredients: Sequence[IngredientRow]) -> bool:
    if rule.is_mix:
        codes = {rule.ingredient_code} | to_linked_codes(rule.mix_codes)
        # 원문의 성분이 코드보다 많으면 다른 복합제의 규칙이다 (레보도파·카르비도파 코드에 엔타카폰까지 3성분)
        if len(parse_max_qty(rule.max_daily_qty)) > len(codes):
            return False
        return _covers(codes, ingredients)
    return _covers({rule.ingredient_code}, ingredients) or _INCLUDES_MIX in (
        rule.remark or ""
    )


def _matches_name(name: str, ingredient: IngredientRow) -> bool:
    own = [compact(n) for n in (*ingredient.dur_names, ingredient.ingredient_name)]
    return any(name.startswith(n) or n.startswith(name) for n in own)


def _with_basis(
    rule: CapacityRule, quantity: MaxQuantity, ingredient: IngredientRow
) -> _Candidate:
    name, own = quantity.name, compact(ingredient.ingredient_name)
    dur_names = {compact(n) for n in ingredient.dur_names}
    if not name:
        basis = MaxBasis.UNKNOWN
    elif name in dur_names:
        basis = MaxBasis.ACTIVE
    elif name == own:
        basis = MaxBasis.SALT
    elif any(name.startswith(n) for n in dur_names):
        # 염 이름으로 적혔는데 이 약의 염과 다르다. 이 약이 그 염의 수화물이면 더 무거워 UNKNOWN 판정이 안전하고,
        # 다른 염이면 비교할 수 없다
        basis = MaxBasis.UNKNOWN
        if not own.startswith(name):
            quantity = replace(quantity, amount=None)
    else:
        basis = MaxBasis.UNKNOWN
    return _Candidate(rule, quantity, basis)


def _quantities_for(
    rule: CapacityRule, ingredient: IngredientRow, ingredients: Sequence[IngredientRow]
) -> list[MaxQuantity]:
    """규칙 원문 중 이 성분의 몫."""
    parts = parse_max_qty(rule.max_daily_qty)
    is_main = rule.ingredient_code in ingredient.dur_codes
    if not rule.is_mix:
        return parts if is_main else []
    if not parts[0].name:
        # 복합제에 숫자만 있으면 어느 성분의 값인지 알 수 없다 (트리프롤리딘 복합제 '10밀리그램')
        return [replace(p, amount=None) for p in parts] if is_main else []
    named = [p for p in parts if _matches_name(p.name, ingredient)]
    if named:
        return named
    # 원문 표기가 달라(올메사탄 ↔ 올메사르탄) 하나씩만 남으면 서로 짝이다
    left_parts = [
        p for p in parts if not any(_matches_name(p.name, i) for i in ingredients)
    ]
    left_ingredients = [
        i for i in ingredients if not any(_matches_name(p.name, i) for p in parts)
    ]
    if len(parts) == len(ingredients) and len(left_parts) == len(left_ingredients) == 1:
        return left_parts
    return []


def _fit_form(rules: Sequence[CapacityRule], form: DosageForm) -> list[CapacityRule]:
    fitted = [
        r
        for r in rules
        if covers_all_forms(r.form_name) or names_form(r.form_name, form)
    ]
    # 서방 제형 규칙이 따로 없는 성분은 '정제'·'캡슐' 규칙을 쓴다 (성분별로 본다)
    has_own = {r.ingredient_code for r in fitted if not covers_all_forms(r.form_name)}
    return fitted + [
        r
        for r in rules
        if r.ingredient_code not in has_own and includes_form(r.form_name, form)
    ]


def _choose(candidates: list[_Candidate], own_name: str) -> list[_Candidate]:
    """같은 성분의 규칙이 여럿일 때 이 약에 맞는 것. 값이 갈리면 정하지 않고 null로 둔다."""
    with_amount = [c for c in candidates if c.quantity.amount is not None]
    # 복합제 전용 규칙이 단일제·복합제 공통 규칙보다 먼저다 (아세트아미노펜·트라마돌 2,600 / 공통 4,000)
    candidates = [c for c in with_amount if c.rule.is_mix] or with_amount or candidates
    # 염마다 값이 다르면 이 약의 이름과 같은 것 (나프록센 1,250 / 나프록센나트륨 1,350)
    candidates = [c for c in candidates if c.quantity.name == own_name] or candidates
    plain = {c.quantity.amount for c in candidates if c.is_plain}
    if len(plain) > 1:
        candidates = [
            replace(c.without_amount(), is_conflicting=True) if c.is_plain else c
            for c in candidates
        ]
    seen = [(c.quantity, c.basis) for c in candidates]
    return [c for i, c in enumerate(candidates) if seen[i] not in seen[:i]]


def build_daily_max(
    item_name: str,
    ingredients: Sequence[IngredientRow],
    rules: Sequence[CapacityRule],
) -> list[IngredientDailyMaxItem]:
    applicable = [r for r in rules if _applies(r, ingredients)]
    form = read_form(item_name)
    fitted = applicable if form is None else _fit_form(applicable, form)
    items = []
    for ingredient in ingredients:
        candidates = [
            _with_basis(rule, quantity, ingredient)
            for rule in fitted
            for quantity in _quantities_for(rule, ingredient, ingredients)
        ]
        if form is None:
            # 제형을 모르면 제형이 정해진 규칙의 값은 쓰지 않는다
            candidates = [
                c if covers_all_forms(c.rule.form_name) else c.without_amount()
                for c in candidates
            ]
        for candidate in _choose(candidates, compact(ingredient.ingredient_name)):
            items.append(_to_item(ingredient, candidate))
    return items


def _to_item(
    ingredient: IngredientRow, candidate: _Candidate
) -> IngredientDailyMaxItem:
    amount = candidate.quantity.amount
    return IngredientDailyMaxItem(
        ingredient_name=ingredient.ingredient_name,
        max_daily_qty=(
            None if candidate.is_conflicting else candidate.rule.max_daily_qty
        ),
        max_amount=float(amount.value) if amount else None,
        max_unit=amount.unit if amount else None,
        basis=candidate.basis,
        period=candidate.quantity.period,
        condition=candidate.quantity.condition,
        form_name=candidate.rule.form_name,
        source_name=DUR_CAPACITY_SOURCE,
    )
