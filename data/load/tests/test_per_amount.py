"""총량 원문은 실제 허가정보 값이다."""
from decimal import Decimal

import pytest

from per_amount import parse_total, read_per_amount


@pytest.mark.parametrize(
    "total,amount,unit",
    [
        ("1정615.04밀리그램", "1", "정"),
        ("1정 (206.00 mg) 중", "1", "정"),
        ("이 약 1정 (약 787.95 밀리그램) 중", "1", "정"),
        ("1정 중 305.4 밀리그램", "1", "정"),
        ("이 약 1캡슐(내용물로서 240mg) 중", "1", "캡슐"),
        ("1캅셀 (494 mg) 중", "1", "캡슐"),
        ("240밀리그램1캡슐", "1", "캡슐"),
        ("1포10밀리리터", "1", "포"),
        ("이 약 1,000밀리리터 중,", "1000", "mL"),
        ("1리터", "1000", "mL"),
        ("1그램(1밀리리터) 중", "1", "g"),
        ("1회 4그램", "1", "회"),
        ("1회용량 (5.0그램) 중", "1", "회"),
    ],
)
def test_parse_total(total: str, amount: str, unit: str) -> None:
    assert parse_total("".join(total.split())) == (Decimal(amount), unit)


@pytest.mark.parametrize(
    "total",
    [
        "1바이알 중",
        "1매 (10×14㎠, 10g) 중",
        "1환(200mg) 중",
        "내수용: 1정(290mg) 중 / 수출용: 1정(327mg) 중",
        "1회용량 (2정, 960mg) 중",
        "1회 분무량(50mg) 중",
        "1정(640.5mg) 중 하층",
        "이 약 중",
        "0정",
    ],
)
def test_parse_total_returns_none(total: str) -> None:
    assert parse_total("".join(total.split())) is None


def test_read_per_amount_uses_the_only_total() -> None:
    one = "총량 : 1정(200mg) 중|성분명 : 가|분량 : 10"
    assert read_per_amount(f"{one};{one}") == (Decimal("1"), "정")
    assert read_per_amount(f"{one};총량 : |성분명 : 나|분량 : 5") == (Decimal("1"), "정")
    assert read_per_amount(f"{one};총량 : 1정(210mg) 중|성분명 : 나|분량 : 5") is None
    assert read_per_amount("총량 : |성분명 : 가|분량 : 10") is None
    assert read_per_amount(None) is None
