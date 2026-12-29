from decimal import Decimal

import pytest

import load_drug
from load_drug import build_ingredient_rows, to_decimal


@pytest.mark.parametrize(
    "value,expected",
    [
        ("500", Decimal("500")),
        ("0.5", Decimal("0.5")),
        (" 12.5 ", Decimal("12.5")),
        ("1,000", Decimal("1000")),
        ("1,234.5", Decimal("1234.5")),
        (25, Decimal("25")),
        # 숫자 하나 뒤에 괄호 설명 (#67)
        ("250(역가)", Decimal("250")),
        ("1.0 (역가)", Decimal("1.0")),
        ("6.83(티몰롤로서 5.00)", Decimal("6.83")),
        ("22.3(에스오메프라졸로서 20mg)", Decimal("22.3")),
    ],
)
def test_to_decimal_reads_single_number(value: object, expected: Decimal) -> None:
    assert to_decimal(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        ".",
        "적량",
        "성분비고참조",
        "20 이상",
        "20이상",
        "10 이하",
        "740~7400",
        "10-20",
        "250, 500, 1000",
        "250,500,1000,1500",
        "0.5%",
        "10×10^6",
        "표준품(역가)과 동등 이상",
        # 천 단위가 아닌 쉼표: 예전에는 쉼표를 다 지워 12, 1000으로 들어갔다 (#67)
        "1,2",
        "100,0",
        # 단위가 붙은 값은 단위 칸(INGD_UNIT_CD)과 어긋날 수 있어 살리지 않는다
        "10mg",
        "1e20",
    ],
)
def test_to_decimal_returns_none_when_not_single_number(value: object) -> None:
    assert to_decimal(value) is None


def _row(item_seq: str, code: str, qnt: object, unit: str = "mg") -> dict:
    return {"ITEM_SEQ": item_seq, "MTRAL_CODE": code, "MTRAL_NM": "성분", "QNT": qnt, "INGD_UNIT_CD": unit}


@pytest.fixture
def raw_rows(monkeypatch: pytest.MonkeyPatch):
    def use(rows: list[dict]) -> None:
        monkeypatch.setattr(load_drug, "iter_items", lambda folder: iter(rows))

    return use


def test_duplicate_ingredient_uses_later_row_when_first_has_no_amount(raw_rows) -> None:
    raw_rows([_row("1", "M1", ""), _row("1", "M1", "250(역가)", "밀리그램")])
    assert build_ingredient_rows({"1"}) == [("1", "M1", "성분", Decimal("250"), "밀리그램", None, None)]


def test_duplicate_ingredient_keeps_first_row_when_it_has_amount(raw_rows) -> None:
    raw_rows([_row("1", "M1", "100"), _row("1", "M1", "200"), _row("1", "M1", "")])
    assert build_ingredient_rows({"1"}) == [("1", "M1", "성분", Decimal("100"), "mg", None, None)]


def test_duplicate_ingredient_without_any_amount_keeps_first_row(raw_rows) -> None:
    raw_rows([_row("1", "M1", "", "mg"), _row("1", "M1", "적량", "g")])
    assert build_ingredient_rows({"1"}) == [("1", "M1", "성분", None, "mg", None, None)]


PER_TABLET = {"1": (Decimal("1"), "정")}


def test_per_amount_is_saved_for_each_ingredient(raw_rows) -> None:
    raw_rows([_row("1", "M1", "100"), _row("1", "M2", "5"), _row("2", "M1", "100")])
    rows = build_ingredient_rows({"1", "2"}, PER_TABLET)
    assert [row[5:] for row in rows] == [(Decimal("1"), "정"), (Decimal("1"), "정"), (None, None)]


def test_per_amount_is_null_for_repeated_ingredient(raw_rows) -> None:
    raw_rows([_row("1", "M1", "29.25"), _row("1", "M1", "9.75"), _row("1", "M2", "5")])
    rows = build_ingredient_rows({"1"}, PER_TABLET)
    assert [row[5] for row in rows] == [None, Decimal("1")]


def test_per_amount_is_null_when_total_groups_are_many(raw_rows) -> None:
    raw_rows([_row("1", "M1", "100") | {"TAMT_SEQ": "1"}, _row("1", "M2", "5") | {"TAMT_SEQ": "2"}])
    assert [row[5] for row in build_ingredient_rows({"1"}, PER_TABLET)] == [None, None]
