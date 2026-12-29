"""허가정보 성분정보의 '총량'에서 함량의 기준 분량을 읽는다 (DRG-01 perAmount·perUnit, 이슈 #87).

    read_per_amount("총량 : 1정(200mg) 중|성분명 : ...")  → (Decimal("1"), "정")
    read_per_amount("총량 : 100밀리리터 중|성분명 : ...") → (Decimal("100"), "mL")

틀린 기준으로 성분량을 계산하면 하루 최대 용량을 잘못 판정하므로, 아는 말로만 적힌 총량을 읽고 나머지는 None이다.
"""
import re
from decimal import Decimal

# 원문 표기 → (기준 단위, 곱할 수). 기준 단위는 복용량 단위(medication.dose_unit)와 같은 말
_BASE_UNITS: dict[str, tuple[str, Decimal]] = {
    "정": ("정", Decimal(1)),
    **dict.fromkeys(("캡슐", "캅셀", "캅슐"), ("캡슐", Decimal(1))),
    "포": ("포", Decimal(1)),
    **dict.fromkeys(("밀리리터", "ml", "㎖"), ("mL", Decimal(1))),
    **dict.fromkeys(("리터", "l"), ("mL", Decimal(1000))),
    **dict.fromkeys(("그램", "그람", "g"), ("g", Decimal(1))),
    **dict.fromkeys(("회용량", "회분", "회"), ("회", Decimal(1))),
}
_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_BASE = "|".join(sorted(_BASE_UNITS, key=len, reverse=True))
_QUANTITY = r"밀리그램|밀리그람|그램|그람|밀리리터|mg|㎎|ml|㎖|g"
_COUNT = "정|캡슐|캅셀|캅슐|포"
# 기준 뒤에 와도 되는 것: '(약 200mg) 중', '615밀리그램', '당'. 다른 말('하층', '분무량', '2정')이 있으면 읽지 않는다
_REST = rf"(?:[\s(),.:-]|이약|총중량|내용물로서|약|중|당|(?:{_NUMBER})\s*(?:{_QUANTITY}))*"
_TOTAL = re.compile(
    rf"(?:이\s*약\s*)?(?P<number>{_NUMBER})\s*(?P<unit>{_BASE})(?![a-z]){_REST}", re.IGNORECASE
)
# '500밀리그램1정'처럼 무게를 먼저 적은 것
_REVERSED = re.compile(
    rf"(?:이\s*약\s*)?(?:{_NUMBER})\s*(?:{_QUANTITY})\s*(?P<number>{_NUMBER})\s*(?P<unit>{_COUNT})\s*중?", re.IGNORECASE
)


def read_totals(material_name: str | None) -> set[str]:
    """성분정보에 나온 서로 다른 총량. 성분마다 반복해 적으므로 보통 하나다. 빈 총량은 뺀다."""
    totals = set()
    for block in (material_name or "").split(";"):
        for part in block.split("|"):
            key, _, value = part.partition(":")
            if key.strip() == "총량" and value.strip():
                totals.add("".join(value.split()))
    return totals


def parse_total(total: str) -> tuple[Decimal, str] | None:
    match = _REVERSED.fullmatch(total) or _TOTAL.fullmatch(total)
    if match is None:
        return None
    unit, factor = _BASE_UNITS[match["unit"].lower()]
    amount = Decimal(match["number"].replace(",", "")) * factor
    return (amount, unit) if amount > 0 else None


def read_per_amount(material_name: str | None) -> tuple[Decimal, str] | None:
    """총량이 여러 개(내수용·수출용 등)면 함량이 어느 총량 기준인지 알 수 없어 None."""
    totals = read_totals(material_name)
    return parse_total(totals.pop()) if len(totals) == 1 else None
