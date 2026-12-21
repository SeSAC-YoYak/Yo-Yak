"""약봉투와 의약품 DB의 함량을 읽고 비교한다 (약봉투 매칭, drug_name_normalization.yaml match).

단위는 환산해 통일한 뒤 비교한다. 같은 종류(무게, 부피)끼리만 환산하고, 단위를 모르거나
서로 환산할 수 없으면(mg ↔ 아이유) 같다고 보지 않는다.

함량은 원래 글자에서 읽는다. 정규화한 이름은 '5/1000밀리그램'을 '51000mg'으로 붙여 버려 쓰지 않는다.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.services.drug_name_normalizer import normalize_drug_name


@dataclass(frozen=True)
class Strength:
    """함량 하나. unit은 같은 종류 안에서 통일한 단위 (무게 mg, 부피 ml), 그 밖에는 정리한 원래 단위."""

    value: Decimal
    unit: str


# 단위 표기 → (통일한 단위, 곱할 수)
_UNITS: dict[str, tuple[str, Decimal]] = {
    **dict.fromkeys(("mg", "㎎", "밀리그램", "밀리그람"), ("mg", Decimal(1))),
    **dict.fromkeys(("g", "그램", "그람"), ("mg", Decimal(1000))),
    **dict.fromkeys(("kg", "킬로그램"), ("mg", Decimal(1_000_000))),
    **dict.fromkeys(
        ("mcg", "μg", "µg", "㎍", "ug", "마이크로그램", "마이크로그람"),
        ("mg", Decimal("0.001")),
    ),
    **dict.fromkeys(("ml", "㎖", "밀리리터"), ("ml", Decimal(1))),
    **dict.fromkeys(("l", "리터"), ("ml", Decimal(1000))),
    **dict.fromkeys(("마이크로리터", "μl", "㎕"), ("ml", Decimal("0.001"))),
    **dict.fromkeys(("iu", "아이유", "아이.유", "국제단위"), ("iu", Decimal(1))),
    **dict.fromkeys(("유니트", "unit", "units"), ("unit", Decimal(1))),
    **dict.fromkeys(("%", "퍼센트"), ("%", Decimal(1))),
}
# 긴 표기부터 찾는다 ('밀리그램' 안의 '그램')
_UNIT_PATTERN = "|".join(
    re.escape(unit) for unit in sorted(_UNITS, key=len, reverse=True)
)
_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+"
# 숫자(여럿이면 /로 이음) + 단위. 단위 바로 뒤에 영문이 이어지면 단위가 아니다 ('1gram' 같은 다른 낱말)
STRENGTH_PATTERN = re.compile(
    rf"(?P<numbers>(?:{_NUMBER})(?:\s*/\s*(?:{_NUMBER}))*)\s*(?P<unit>{_UNIT_PATTERN})"
    rf"(?![a-zA-Z])",
    re.IGNORECASE,
)
# 이름 끝에 단위 없이 붙은 숫자 ('부루펜정400'). 함량으로 보이지만 단위를 알 수 없다
TRAILING_NUMBER = re.compile(rf"(?:{_NUMBER})\s*$")
BRACKETS = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
# material_name 성분정보의 '○○으로서 N mg' ('으로써'라고 적힌 원본도 있다)
AS_ACTIVE_PATTERN = re.compile(
    rf"(?:으로|로)\s*[서써]\s*(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})",
    re.IGNORECASE,
)


def to_strength(number: str, unit: str) -> Strength | None:
    """숫자와 단위 글자 → Strength. 단위를 모르면 None."""
    known = _UNITS.get(unit.strip().lower())
    if known is None:
        return None
    try:
        value = Decimal(number.replace(",", ""))
    except InvalidOperation:
        return None
    canonical, factor = known
    return Strength((value * factor).normalize(), canonical)


def read_strengths(text: str | None) -> list[Strength]:
    """글 속의 함량을 차례대로. '5/1000밀리그램'은 5mg, 1000mg 두 개다."""
    found: list[Strength] = []
    for match in STRENGTH_PATTERN.finditer(text or ""):
        for number in re.split(r"\s*/\s*", match["numbers"]):
            strength = to_strength(number, match["unit"])
            if strength is not None:
                found.append(strength)
    return found


def strip_brackets(text: str) -> str:
    """괄호 안을 뺀다. 겹친 괄호('(애엽95%에탄올연조엑스(20→1))')도 바깥까지 뺀다."""
    while True:
        stripped = BRACKETS.sub("", text)
        if stripped == text:
            return stripped
        text = stripped


def name_strengths(item_name: str) -> list[Strength]:
    """품목명에 표시된 함량. 괄호 안(성분명, 추출 비율, 수출용 등)은 보지 않는다."""
    return read_strengths(strip_brackets(item_name))


def base_name(name: str) -> str:
    """함량을 뗀 정규화 이름. 약봉투와 품목명의 이름만 비교할 때 쓴다.

    '명문니트로글리세린설하정0.6mg'과 '명문니트로글리세린0.6밀리그램설하정'은 둘 다 '명문니트로글리세린설하정'이다.
    끝에 단위 없이 붙은 숫자도 뗀다 ('부루펜정400' → '부루펜정').
    """
    without_unit_strength = STRENGTH_PATTERN.sub("", strip_brackets(name)).strip()
    return normalize_drug_name(TRAILING_NUMBER.sub("", without_unit_strength))


def has_number_without_unit(text: str | None) -> bool:
    """단위 없이 숫자만 남아 있는가. 약봉투 함량 칸이 '5'처럼 적혀 단위를 알 수 없을 때 True."""
    return bool(re.search(r"\d", STRENGTH_PATTERN.sub("", text or "")))


@dataclass(frozen=True)
class IngredientAmounts:
    """성분 하나의 함량 후보 (원본 분량, '○○으로서'). 하나만 맞아도 맞다."""

    values: frozenset[Strength]


def read_material_blocks(material_name: str | None) -> list[IngredientAmounts]:
    """material_name을 성분마다 읽는다. 같은 성분이 여러 블록이면(이층정 등) 한 성분으로 합친다."""
    by_name: dict[str, set[Strength]] = {}
    for block in (material_name or "").split(";"):
        fields = {
            key.strip(): value.strip()
            for key, _, value in (
                part.partition(":") for part in block.split("|") if ":" in part
            )
        }
        name = fields.get("성분명")
        if not name:
            continue
        values = by_name.setdefault(name, set())
        quantity = fields.get("분량", "")
        if re.fullmatch(_NUMBER, quantity):
            strength = to_strength(quantity, fields.get("단위", ""))
            if strength is not None:
                values.add(strength)
        for match in AS_ACTIVE_PATTERN.finditer(fields.get("성분정보", "")):
            strength = to_strength(match["number"], match["unit"])
            if strength is not None:
                values.add(strength)
    return [IngredientAmounts(frozenset(values)) for values in by_name.values()]
