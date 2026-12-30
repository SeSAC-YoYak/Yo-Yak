"""SAF-01 연령·노인·임부 주의: 사용자의 나이·임신 여부에 맞는 DUR 규칙만 골라 경고로 만든다 (#149)."""

import re
from collections.abc import Iterable, Sequence
from datetime import date

from app.retrieval.safety_data import CautionRule, SafetyItem
from app.schemas.chat import Profile
from app.schemas.safety_check import (
    EvidenceSourceType,
    SafetyCheckType,
    SafetyWarning,
    WarningEvidence,
    WarningType,
)
from app.services.dosage_form import may_cover

ELDERLY_AGE = 65  # SAF-01 ELDERLY: 만 65세 이상
DUR_SOURCE = "식약처 DUR 성분정보"

_CONDITION_TEXT = {"LT": "미만", "LTE": "이하", "GT": "초과", "GTE": "이상"}
_UNIT_TEXT = {"YEAR": "만 {}세", "MONTH": "생후 {}개월", "WEEK": "생후 {}주"}
_UNIT_DAYS = {"YEAR": 365, "MONTH": 30, "WEEK": 7}


def is_elderly(age: int | None) -> bool:
    return age is not None and age >= ELDERLY_AGE


def find_needed_checks(
    checks: frozenset[SafetyCheckType], profile: Profile, today: date
) -> list[SafetyCheckType]:
    """DUR 규칙을 읽어 확인할 항목. 생년월일이 없으면 나이로 보는 항목은 확인할 수 없다."""
    needed = {
        SafetyCheckType.AGE: profile.birth_date is not None,
        SafetyCheckType.ELDERLY: is_elderly(profile.age_on(today)),
        SafetyCheckType.PREGNANCY: bool(profile.is_pregnant),
    }
    return [c for c, is_needed in needed.items() if is_needed and c in checks]


def find_cautions(
    item: SafetyItem,
    rules: Iterable[CautionRule],
    checks: Sequence[SafetyCheckType],
    birth_date: date | None,
    today: date,
) -> list[SafetyWarning]:
    """항목마다 경고는 하나. 성분이 여러 개면 이름과 근거를 모은다."""
    applied = [r for r in rules if _covers_item(r, item)]
    warnings = []
    for check in checks:
        found = [r for r in applied if r.rule_type == check]
        if check is SafetyCheckType.AGE:
            found = [
                r for r in found if birth_date and matches_age(r, birth_date, today)
            ]
        if found:
            warnings.append(_to_warning(check, item, found))
    return warnings


# 복합제 조건에만 나오는 코드 → 약과 이어지는 같은 성분의 코드.
# 카페인무수물(D001266)은 dur_ingredient에 없고, 약의 카페인무수물은 카페인(D000852)으로 이어진다
_SAME_INGREDIENT = {"D001266": "D000852"}


def _covers_item(rule: CautionRule, item: SafetyItem) -> bool:
    codes = item.dur_ingredients.keys()
    mix_codes = {_SAME_INGREDIENT.get(code, code) for code in rule.mix_codes}
    if rule.ingredient_code not in codes or not mix_codes <= codes:
        return False
    # 노인 주의는 제형을 보지 않는다. 성분 규칙에 '정제/주사제'만 적힌 소염진통제도
    # DUR 품목정보에는 겔·플라스타까지 올라 있다 (12/30 비교)
    return rule.rule_type == SafetyCheckType.ELDERLY or may_cover(
        rule.form_name, item.item_name
    )


def _condition(rule: CautionRule) -> str | None:
    """기준과 사유가 반대로 적힌 규칙은 사유를 따른다.

    날트렉손·부프로피온은 기준이 '18세 이상'인데 사유는 '18세 이하 ~ 안전성 미확립'이다.
    그대로 쓰면 모든 성인에게 경고가 나온다.
    """
    if rule.age_condition == "GTE" and rule.age_unit == "YEAR":
        reason = re.search(
            rf"(?<!\d){rule.age_value}세\s*(이하|미만)", rule.prohibit_content or ""
        )
        if reason:
            return "LTE" if reason[1] == "이하" else "LT"
    return rule.age_condition


def matches_age(rule: CautionRule, birth_date: date, today: date) -> bool:
    """기준 단위(년·개월·주)로 다 채운 수를 비교한다. 만 18세 11개월은 '18세 이하'다."""
    months = (today.year - birth_date.year) * 12 + today.month - birth_date.month
    months -= today.day < birth_date.day
    completed = {
        "YEAR": months // 12,
        "MONTH": months,
        "WEEK": (today - birth_date).days // 7,
        "DAY": (today - birth_date).days,
    }.get(rule.age_unit or "")
    if completed is None or rule.age_value is None:
        return False
    return {
        "LT": completed < rule.age_value,
        "LTE": completed <= rule.age_value,
        "GT": completed > rule.age_value,
        "GTE": completed >= rule.age_value,
    }.get(_condition(rule) or "", False)


def _age_text(rule: CautionRule) -> str:
    unit = _UNIT_TEXT.get(rule.age_unit or "", "생후 {}일")
    condition = _CONDITION_TEXT.get(_condition(rule) or "", "")
    return f"{unit.format(rule.age_value)} {condition}"


def _widest(rules: Sequence[CautionRule]) -> CautionRule:
    """해당하는 기준이 여럿이면 가장 넓은 것: '12세 미만'과 '2세 미만'이면 12세 미만."""

    def width(rule: CautionRule) -> int:
        days = (rule.age_value or 0) * _UNIT_DAYS.get(rule.age_unit or "", 1)
        return days if _condition(rule) in ("LT", "LTE") else -days

    return max(rules, key=width)


def _to_warning(
    check: SafetyCheckType, item: SafetyItem, rules: Sequence[CautionRule]
) -> SafetyWarning:
    durs = item.dur_ingredients
    names = list(dict.fromkeys(durs[r.ingredient_code].name for r in rules))
    if check is SafetyCheckType.AGE:
        warning_type = WarningType.AGE
        title = "나이에 따라 주의할 성분이 있어요"
        message = (
            f"{_age_text(_widest(rules))} 주의 성분이 있어요. 약사에게 확인하세요."
        )
    elif check is SafetyCheckType.ELDERLY:
        warning_type = WarningType.ELDERLY
        title = "어르신이 주의할 성분이 있어요"
        message = (
            f"어르신은 주의가 필요한 성분({', '.join(names)})이 있어요. "
            "약사에게 확인하세요."
        )
    else:
        warning_type = WarningType.PREGNANCY
        title = "임신 중 주의할 성분이 있어요"
        message = "임신 중 주의가 필요한 성분이 있어요. 약사에게 꼭 확인하세요."
    evidence = [_evidence_text(durs[r.ingredient_code].name, r) for r in rules]
    return SafetyWarning(
        warning_type=warning_type,
        title=title,
        message=message,
        ingredient_names=names,
        evidence=WarningEvidence(
            source_type=EvidenceSourceType.DUR_INGREDIENT,
            source_name=DUR_SOURCE,
            text="\n".join(dict.fromkeys(filter(None, evidence))) or None,
        ),
    )


def _evidence_text(name: str, rule: CautionRule) -> str | None:
    """'성분: 기준 / 사유 / 비고'. 원문이 '-', '_'뿐이면 비어 있는 것이다. 비고는 판정에 쓰지 않는다."""
    parts = [
        (text or "").strip()
        for text in (rule.age_base_text, rule.prohibit_content, rule.remark)
    ]
    shown = [p for p in parts if p.strip("-_ ")]
    return f"{name}: {' / '.join(shown)}" if shown else None
