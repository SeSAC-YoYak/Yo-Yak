"""LLM으로 뽑고 사람이 승인한 용법(dosage_usage_reviewed.csv)을 약마다의 용법 범위로 바꾼다 (이슈 #88).

CSV는 용법 글 하나에 나이별로 여러 줄이다. 한 글의 줄이 모두 APPROVED일 때만 쓴다. 일부만 쓰면 나이 구간이 빠진다.
성분량(mg)으로 적힌 1회량은 약마다 1정에 든 양이 달라, 허가정보의 성분·함량으로 정 수를 계산한다. 딱 나누어떨어지지 않으면 쓰지 않는다.
"""
import csv
import hashlib
import re
from collections import defaultdict
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from config import MAPPING_DIR
from dosage_limit import (
    CALCULATED,
    DEFAULT_MAX_DOSE,
    MAX_DOSE,
    MAX_FREQUENCY,
    UD_DOC,
    UNITS,
    DosageLimit,
    UnreadableUsage,
    normalize_usage,
    to_decimal,
    without_overlap,
)

CSV_PATH = MAPPING_DIR / "dosage_usage_reviewed.csv"
FIELDS = [
    "usage_id", "item_count", "example_item", "review_status", "skip_reason", "age_from", "age_to", "dose_min", "dose_max",
    "dose_unit", "ingredient", "freq_min", "freq_max", "daily_max", "daily_max_unit", "note", "quote", "usage_text",
]
PENDING, APPROVED, REJECTED, SKIP = "PENDING", "APPROVED", "REJECTED", "SKIP"
STATUSES = {PENDING, APPROVED, REJECTED, SKIP}

# mg로 맞춘다
MASS_UNITS = {
    "mg": Fraction(1), "밀리그램": Fraction(1), "밀리그람": Fraction(1), "g": Fraction(1000), "그램": Fraction(1000), "그람": Fraction(1000),
    "ug": Fraction(1, 1000), "μg": Fraction(1, 1000), "mcg": Fraction(1, 1000), "마이크로그램": Fraction(1, 1000), "마이크로그람": Fraction(1, 1000),
}
_COUNT_UNITS = "|".join(sorted(UNITS, key=len, reverse=True))
# '1정(530mg) 중', '이 약 1캡슐(399.0 밀리그램) 중', '이 약 100mL 중'
_TOTAL = re.compile(rf"(?<![\d.])(\d+(?:\.\d+)?)\s*(밀리리터|{_COUNT_UNITS})(?![a-z])", re.IGNORECASE)
_ACTIVE = re.compile(r"(.+?)으?로서\s*([\d.,]+)\s*([^\d\s()]+)")


class InvalidRow(ValueError):
    """값이 잘못되어 쓸 수 없는 줄."""


def to_number(text: str) -> Fraction:
    try:
        return Fraction(text.replace(",", "").strip())
    except (ValueError, ZeroDivisionError):
        raise InvalidRow(f"숫자가 아님: {text!r}") from None


def usage_id(usage_doc: str) -> str:
    """띄어쓰기와 기호 표기만 다른 글은 같은 글로 본다. 원문이 바뀌면 값도 바뀌어 옛 승인이 쓰이지 않는다."""
    return hashlib.sha256(re.sub(r"\s+", "", normalize_usage(usage_doc)).encode()).hexdigest()[:12]


def count_from_interval(hours: int, has_daily_max: bool) -> tuple[int, int]:
    """'8시간마다' → 하루 1~3회. dosage_limit.py와 같이 간격이 짧으면 하루 최대가 적혀 있을 때만 쓴다."""
    if hours <= 0 or 24 % hours or (hours < 8 and not has_daily_max):
        raise InvalidRow("간격으로 하루 횟수를 정할 수 없음")
    return 1, 24 // hours


def count_from_daily_max(dose: str, unit: str, daily_max: str | None, daily_unit: str | None) -> tuple[int, int]:
    """'1회 1정, 1일 2정까지' → 하루 1~2회."""
    if daily_max is None or daily_unit != unit:
        raise InvalidRow("하루 횟수가 없음")
    count = to_number(daily_max) / to_number(dose)
    if count.denominator != 1:
        raise InvalidRow("하루 최대가 1회량으로 나누어떨어지지 않음")
    return 1, int(count)


def read_rows(path: Path = CSV_PATH) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for line, row in enumerate(rows, start=1):
        if row["review_status"] not in STATUSES:
            # 오타(예: approved)를 넘기면 승인한 용법이 조용히 빠진다
            raise ValueError(f"{path.name} {line}번째 줄: 알 수 없는 review_status {row['review_status']!r}")
    return rows


def _unit(text: str) -> tuple[str, Fraction | None]:
    """(저장할 단위, 성분량이면 mg 배율)."""
    key = normalize_usage(text).lower()
    if key in MASS_UNITS:
        return "mg", MASS_UNITS[key]
    if key in UNITS:
        return UNITS[key], None
    raise InvalidRow(f"모르는 단위: {text!r}")


def to_usage_limits(rows: list[dict[str, str]]) -> tuple[DosageLimit, ...]:
    """한 용법 글의 줄들 → 용법 범위. 성분량으로 적힌 줄은 단위가 mg인 채로 둔다."""
    limits = []
    for row in rows:
        unit, scale = _unit(row["dose_unit"])
        # 원문이 '1½포'를 '11/2포'로 적은 경우가 있다. 분자가 두 자리면 어느 쪽인지 알 수 없다 (dosage_limit.py와 같음)
        if any(re.match(r"\s*\d{2,}\s*/", row[name]) for name in ("dose_min", "dose_max", "daily_max")):
            raise InvalidRow("분수를 읽지 못함")
        low, high = (to_number(row[name]) * (scale or 1) for name in ("dose_min", "dose_max"))
        freq_min, freq_max = int(row["freq_min"]), int(row["freq_max"])
        if not 0 < low <= high or not 1 <= freq_min <= freq_max <= MAX_FREQUENCY:
            raise InvalidRow("1회량이나 하루 횟수의 범위가 이상함")
        if scale is None and high > MAX_DOSE.get(unit, DEFAULT_MAX_DOSE):
            raise InvalidRow("한 번에 먹는 양이 너무 많음")
        if scale is not None and any((value * 100).denominator != 1 for value in (low, high)):
            raise InvalidRow("1회량이 너무 작아 저장할 수 없음")
        # 2/3포는 0.67로 저장된다. 0.67 × 3 = 2.01이 하루 최대 2.00을 넘지 않게 큰 쪽을 쓴다 (dosage_limit.py와 같음)
        daily, source = max(high, Fraction(to_decimal(high))) * freq_max, CALCULATED
        if row["daily_max"]:
            daily_unit, daily_scale = _unit(row["daily_max_unit"])
            if daily_unit != unit:
                raise InvalidRow("하루 최대의 단위가 1회량과 다름")
            daily, source = to_number(row["daily_max"]) * (daily_scale or 1), UD_DOC
            if daily < high:
                raise InvalidRow("하루 최대가 1회량보다 적음")
        ages = [int(row[name]) if row[name] else None for name in ("age_from", "age_to")]
        if None not in ages and ages[0] > ages[1]:
            raise InvalidRow("나이의 범위가 거꾸로임")
        limits.append(DosageLimit(
            *ages, to_decimal(low), to_decimal(high), unit, freq_min, freq_max, to_decimal(daily), unit, source, row["usage_text"],
        ))
    try:
        return without_overlap(limits)
    except UnreadableUsage as exc:
        raise InvalidRow(str(exc)) from None


def _name_key(name: str) -> str:
    """'글루타티온(환원형)'과 '글루타티온'은 같은 이름으로 본다. 염이나 수분에 따라 양이 달라지는 괄호는 남긴다."""
    name = re.sub(r"\((?![^()]*(?:염|수화물|무수))[^()]*\)", "", normalize_usage(name))
    return re.sub(r"[\s()\[\]·-]", "", name)


def _total(text: str) -> tuple[Fraction, str] | None:
    """총량의 개수와 단위. '1바이알(20mL) 중'은 1바이알로 본다. 하나로 정할 수 없으면 None."""
    totals = {(to_number(count), UNITS[unit.lower()]) for count, unit in _TOTAL.findall(normalize_usage(text))}
    if len(totals) > 1:
        totals = {total for total in totals if total[1] != "mL"}
    return totals.pop() if len(totals) == 1 else None


def strength_per_unit(material_name: str | None, ingredient: str) -> tuple[Fraction, str] | None:
    """약 1단위(1정, 1mL 등)에 든 성분량(mg)과 단위. 확실하지 않으면 None.

    염과 유효성분의 양이 다르므로 용법 글의 '○○로서'와 성분 이름이 같은 값만 쓴다.
    글에 성분 이름이 없으면('이 약으로서 10mg') 성분이 하나이고 유효성분 양이 따로 적히지 않은 약만 쓴다.
    """
    found: set[tuple[Fraction, str]] = set()
    names, has_active = set(), False
    wanted = _name_key(ingredient)
    for part in filter(str.strip, (material_name or "").split(";")):
        cells = {key.strip(): value.strip() for key, _, value in (cell.partition(" : ") for cell in part.split("|"))}
        total = _total(cells.get("총량", ""))
        name, amount, unit = cells.get("성분명", ""), cells.get("분량", ""), normalize_usage(cells.get("단위", "")).lower()
        active = _ACTIVE.match(normalize_usage(cells.get("성분정보", "")))
        names.add(_name_key(name))
        has_active = has_active or active is not None
        if wanted and active and _name_key(active[1]) == wanted:
            amount, unit = active[2], active[3].lower()
        elif wanted and _name_key(name) != wanted:
            continue
        if total is None or unit not in MASS_UNITS or not re.fullmatch(r"[\d.,]+", amount):
            return None
        count, count_unit = total
        if not count:
            return None
        found.add((to_number(amount) * MASS_UNITS[unit] / count, count_unit))
    if len(found) != 1 or (not wanted and (len(names) != 1 or has_active)):
        return None
    strength, unit = found.pop()
    return (strength, unit) if strength else None


def _to_count(mass: Decimal, strength: Fraction, unit: str) -> Decimal:
    count = Fraction(mass) / strength
    # 정은 반으로 나눌 수 있고, 캡슐·포는 나눌 수 없다
    step = {"정": Fraction(1, 2), "mL": Fraction(1, 10)}.get(unit, Fraction(1))
    if count <= 0 or (count / step).denominator != 1 or count > MAX_DOSE.get(unit, DEFAULT_MAX_DOSE):
        raise InvalidRow("성분량이 개수로 나누어떨어지지 않음")
    return to_decimal(count)


class ReviewedUsages:
    """승인한 용법 글. 약의 용법 글과 성분·함량을 받아 그 약의 용법 범위를 돌려준다."""

    def __init__(self, rows: list[dict[str, str]]) -> None:
        groups: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in rows:
            groups[row["usage_id"]].append(row)
        self._groups = {key: group for key, group in groups.items() if all(row["review_status"] == APPROVED for row in group)}
        for key, group in self._groups.items():
            if usage_id(group[0]["usage_text"]) != key:
                raise ValueError(f"{key}: usage_text가 usage_id와 맞지 않음. 원문은 고치지 않는다")
            to_usage_limits(group)  # 손으로 고친 값이 잘못됐으면 적재 전에 알린다

    def __len__(self) -> int:
        return len(self._groups)

    def find(self, usage_doc: str | None, material_name: str | None) -> tuple[DosageLimit, ...]:
        """승인하지 않은 글이거나 정 수로 바꿀 수 없는 약이면 빈 튜플."""
        group = self._groups.get(usage_id(usage_doc)) if usage_doc else None
        if not group:
            return ()
        # '○○로서 100mg … 이 약으로서 50mg'처럼 뒤에서 이름을 줄여 적은 글은 앞의 이름으로 본다
        ingredients = {_name_key(row["ingredient"]): row["ingredient"] for row in group if row["ingredient"]} or {"": ""}
        limits = tuple(replace(limit, source_text=usage_doc.strip()) for limit in to_usage_limits(group))
        if all(limit.dose_unit != "mg" for limit in limits):
            return limits
        if len(ingredients) != 1 or any(limit.dose_unit != "mg" for limit in limits):
            return ()
        if (found := strength_per_unit(material_name, next(iter(ingredients.values())))) is None:
            return ()
        strength, unit = found
        try:
            return tuple(replace(
                limit, dose_min=_to_count(limit.dose_min, strength, unit), dose_max=_to_count(limit.dose_max, strength, unit),
                dose_unit=unit, daily_max=_to_count_floor(limit.daily_max, strength, unit), daily_max_unit=unit,
            ) for limit in limits)
        except InvalidRow:
            return ()


def _to_count_floor(mass: Decimal, strength: Fraction, unit: str) -> Decimal:
    """하루 최대는 1회 상한을 넘는 개수가 될 수 있다. 나누어떨어지지 않으면 넘지 않는 쪽으로 내린다."""
    step = {"정": Fraction(1, 2), "mL": Fraction(1, 10)}.get(unit, Fraction(1))
    return to_decimal((Fraction(mass) / strength) // step * step)
