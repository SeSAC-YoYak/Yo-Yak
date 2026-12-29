"""DRG-01 성분 함량: 출처별 세 값(유효성분·염·품목명)을 한 단위로 맞춘다 (12/22 결정).

값마다 기준이 달라 하나로 합치지 않는다. 기준을 확실히 알 수 없는 값은 추정하지 않고 null로 둔다.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.retrieval.drug_data import IngredientRow
from app.schemas.drug_info import DrugIngredientAmount
from app.services.drug_strength import (
    AS_ACTIVE_PATTERN,
    Strength,
    name_strengths,
    to_strength,
)

# drug_strength의 통일한 단위 → 응답 표기. 표에 없는 단위는 원래 글자를 그대로 쓴다
UNIT_LABELS = {"ml": "mL", "iu": "아이유", "unit": "유니트"}
# '○○으로서' 앞의 이름. '아세트아미노펜(으)로서'처럼 적힌 원본도 있다
_AS_NAME = re.compile(r"(?P<name>[^\s,:|;]+?)\s*(?:\(으\)|으)?로\s*[서써]\s*$")
# 유효성분 이름 뒤에 붙어도 염이 아닌 말
_NOT_SALT = re.compile(r"무수물|염기|역가|[()\s]")

# 입자를 잘게 갈았다는 표시. 성분과 양은 그대로다. 과립·제피세립은 다른 원료 무게가 섞여 여기 넣지 않는다
# (어린이타이레놀산: 아세트아미노펜과립 177.778mg = 아세트아미노펜 160mg)
_MICRONIZED = "(미분화)"

# amount는 소수 넷째 자리로 반올림해 저장하고 원문도 자릿수를 줄여 적는다 (0.01125 → 0.0113)
ROUNDING_TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class MaterialBlock:
    """material_name에서 성분 하나를 적은 부분."""

    name: str
    quantity: Strength | None
    detail: str


def compact(text: str) -> str:
    return "".join(text.split())


def convert(number: str, unit: str | None) -> Strength | None:
    """환산할 수 있으면 통일한 단위로, 모르는 단위(메가베크렐 등)는 원래 단위 그대로."""
    unit = (unit or "").strip()
    if not unit:
        return None
    known = to_strength(number, unit)
    if known is not None:
        return Strength(known.value, UNIT_LABELS.get(known.unit, known.unit))
    try:
        return Strength(Decimal(number.replace(",", "")), unit)
    except InvalidOperation:
        return None


def read_blocks(material_name: str | None) -> list[MaterialBlock]:
    blocks = []
    for block in (material_name or "").split(";"):
        fields = {
            key.strip(): value.strip()
            for key, _, value in (part.partition(":") for part in block.split("|"))
        }
        if name := fields.get("성분명"):
            blocks.append(
                MaterialBlock(
                    name,
                    convert(fields.get("분량", ""), fields.get("단위")),
                    fields.get("성분정보", ""),
                )
            )
    return blocks


def _is_salt_name(name: str, dur_names: Collection[str]) -> bool:
    """'도네페질염산염으로서'처럼 유효성분이 아니라 염 이름으로 적은 것인지."""
    name = _NOT_SALT.sub("", name)
    bases = [compact(n) for n in dur_names]
    return name not in bases and any(name.startswith(base) for base in bases)


def _read_active(detail: str, dur_names: Collection[str]) -> Strength | None:
    """성분정보의 '○○으로서 N mg'. 여러 개면 어느 성분의 값인지 알 수 없어 None."""
    matches = list(AS_ACTIVE_PATTERN.finditer(detail))
    if len(matches) != 1:
        return None
    match = matches[0]
    # '500 IU/g'은 양이 아니라 비율이다
    if detail[match.end() :].lstrip().startswith("/"):
        return None
    as_name = _AS_NAME.search(detail[: match.start("number")])
    if as_name and _is_salt_name(as_name["name"], dur_names):
        return None
    return convert(match["number"], match["unit"])


def _read_salt(row: IngredientRow, own: list[MaterialBlock]) -> Strength | None:
    """주성분 API 함량(amount). 허가정보 원문의 분량과 어긋나면 어느 쪽이 맞는지 알 수 없어 None.

    식약처 원본부터 다른 약이 있다: 속콜플러스연질캡슐 아세트아미노펜은 API 4.2mg, 원문 300mg.
    작은 값을 쓰면 하루 최대 용량을 넘어도 넘지 않은 것으로 판정한다.
    """
    amount = convert(str(row.amount), row.unit) if row.amount is not None else None
    if len(own) > 1:
        # 이층정 등은 층마다 적혀 있어 모두 더한 값이 amount일 때만 전체 양이다
        total = _sum(own)
        if amount is None or total is None or amount.unit != total.unit:
            return None
        return amount if _is_same(amount, total) else None
    written = own[0].quantity if own else None
    if amount is None:
        return written
    if written is None or written.unit != amount.unit:
        return amount
    return amount if _is_same(amount, written) else None


def _sum(blocks: list[MaterialBlock]) -> Strength | None:
    quantities = [b.quantity for b in blocks if b.quantity is not None]
    if len(quantities) < len(blocks) or len({q.unit for q in quantities}) != 1:
        return None
    return Strength(sum((q.value for q in quantities), Decimal(0)), quantities[0].unit)


def _is_same(amount: Strength, written: Strength) -> bool:
    return abs(amount.value - written.value) <= written.value * ROUNDING_TOLERANCE


def build_amounts(
    item_name: str, material_name: str | None, rows: list[IngredientRow]
) -> list[DrugIngredientAmount]:
    blocks = read_blocks(material_name)
    in_name = name_strengths(item_name) if len(rows) == 1 else []
    name_amount = (
        Strength(in_name[0].value, UNIT_LABELS.get(in_name[0].unit, in_name[0].unit))
        if len(in_name) == 1
        else None
    )
    return [_build(row, blocks, name_amount) for row in rows]


def _build(
    row: IngredientRow, blocks: list[MaterialBlock], name_amount: Strength | None
) -> DrugIngredientAmount:
    own = [b for b in blocks if compact(b.name) == compact(row.ingredient_name)]
    block = own[0] if len(own) == 1 else None
    salt = _read_salt(row, own)
    if any(AS_ACTIVE_PATTERN.search(b.detail) for b in own):
        active = _read_active(block.detail, row.dur_names) if block else None
    elif compact(row.ingredient_name).removesuffix(_MICRONIZED) in {
        compact(n) for n in row.dur_names
    }:
        # 염이 아닌 성분에는 '○○으로서'가 없다 (DRG-01 12/22)
        active = salt
    else:
        active = None

    unit = next((s.unit for s in (salt, active, name_amount) if s is not None), None)

    def in_unit(strength: Strength | None) -> float | None:
        if strength is None or strength.unit != unit:
            return None
        return float(strength.value)

    return DrugIngredientAmount(
        mtral_code=row.mtral_code,
        dur_codes=list(row.dur_codes),
        ingredient_name=row.ingredient_name,
        active_amount=in_unit(active),
        salt_amount=in_unit(salt),
        item_name_amount=in_unit(name_amount),
        unit=unit,
        per_amount=float(row.per_amount) if row.per_amount is not None else None,
        per_unit=row.per_unit,
    )
