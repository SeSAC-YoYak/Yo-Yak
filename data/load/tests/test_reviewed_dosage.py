from fractions import Fraction

import pytest

from load_dosage_limit import build_rows
from reviewed_dosage import (
    APPROVED,
    FIELDS,
    PENDING,
    InvalidRow,
    ReviewedUsages,
    count_from_daily_max,
    count_from_interval,
    read_rows,
    strength_per_unit,
    to_usage_limits,
    usage_id,
)

USAGE = "성인 및 12세 이상의 소아 : 가나다염산염으로서 1회 100~200mg, 1일 3회 증상을 보며 복용한다."


def csv_row(**values: str) -> dict[str, str]:
    row = dict.fromkeys(FIELDS, "") | {
        "usage_id": usage_id(USAGE), "review_status": APPROVED, "age_from": "12", "dose_min": "100", "dose_max": "200",
        "dose_unit": "mg", "ingredient": "가나다염산염", "freq_min": "3", "freq_max": "3", "usage_text": USAGE,
    }
    return row | values


def material(total: str = "1정(300mg) 중", name: str = "가나다염산염", amount: str = "100", unit: str = "밀리그램", active: str = "") -> str:
    return f"총량 : {total}|성분명 : {name}|분량 : {amount}|단위 : {unit}|규격 : KP|성분정보 : {active}"


def test_mass_is_converted_to_count_per_drug() -> None:
    reviewed = ReviewedUsages([csv_row()])
    limit, = reviewed.find(USAGE, material())
    assert (limit.age_from, limit.dose_min, limit.dose_max, limit.dose_unit, limit.daily_max) == (12, 1, 2, "정", 6)
    # 같은 글이라도 1정에 든 양이 다르면 정 수가 다르다
    limit, = reviewed.find(USAGE, material(amount="200"))
    assert (str(limit.dose_min), limit.dose_max) == ("0.50", 1)


@pytest.mark.parametrize("material_name", [
    material(amount="150"),  # 100mg은 2/3정
    material(total="1캡슐", amount="200"),  # 캡슐은 반으로 나눌 수 없음
    material(name="라마바"),  # 다른 성분
    material() + ";" + material(amount="50"),  # 어느 함량인지 알 수 없음
    material(total="이 약 300mg 중"),  # 몇 정인지 없음
    "", None,
])
def test_uncertain_strength_is_not_used(material_name: str | None) -> None:
    assert ReviewedUsages([csv_row()]).find(USAGE, material_name) == ()


def test_strength_uses_the_ingredient_named_in_usage() -> None:
    text = material(total="1바이알(20mL) 중", name="가나다수화물", amount="5290", active="가나다로서 5000밀리그램")
    assert strength_per_unit(text, "가나다") == (5000, "바이알")
    assert strength_per_unit(text, "가나다수화물") == (5290, "바이알")
    # '이 약으로서'만 적혀 있으면 염과 유효성분 중 어느 쪽인지 알 수 없다
    assert strength_per_unit(text, "") is None
    assert strength_per_unit(material(total="이 약 100mL 중", amount="2", unit="그램"), "") == (Fraction(20), "mL")


def test_parentheses_in_name_are_ignored_except_salts() -> None:
    assert strength_per_unit(material(name="글루타티온(환원형)", amount="50"), "글루타티온") == (50, "정")
    assert strength_per_unit(material(name="가나다(염산염)"), "가나다") is None


@pytest.mark.parametrize("status", [PENDING, "REJECTED", "SKIP"])
def test_every_row_of_a_usage_must_be_approved(status: str) -> None:
    rows = [csv_row(), csv_row(age_from="6", age_to="11", dose_max="100", review_status=status)]
    assert len(ReviewedUsages(rows)) == 0


def test_changed_usage_text_is_not_matched() -> None:
    reviewed = ReviewedUsages([csv_row()])
    assert reviewed.find(USAGE.replace("3회", "2회"), material()) == ()
    assert reviewed.find(USAGE.replace(" ", ""), material())
    with pytest.raises(ValueError, match="usage_text"):
        ReviewedUsages([csv_row(usage_text="다른 글")])


@pytest.mark.parametrize("values", [
    {"dose_min": "300"}, {"freq_max": "2"}, {"freq_max": "20"}, {"dose_unit": "숟갈"}, {"dose_max": "많이"},
    {"daily_max": "100", "daily_max_unit": "mg"}, {"daily_max": "6", "daily_max_unit": "정"}, {"age_to": "7"},
    {"dose_unit": "정"},  # 한 번에 200정
])
def test_wrong_values_are_rejected(values: dict[str, str]) -> None:
    with pytest.raises(InvalidRow):
        to_usage_limits([csv_row(**values)])


def test_daily_max_in_text_is_kept() -> None:
    limit, = to_usage_limits([csv_row(daily_max="0.5", daily_max_unit="g")])
    assert (limit.daily_max, limit.limit_source) == (500, "UD_DOC")


def test_count_from_interval_and_daily_max() -> None:
    assert count_from_interval(12, False) == (1, 2)
    assert count_from_interval(4, True) == (1, 6)
    assert count_from_daily_max("1", "정", "2", "정") == (1, 2)
    for call in (lambda: count_from_interval(4, False), lambda: count_from_daily_max("1", "정", None, None),
                 lambda: count_from_daily_max("2", "정", "3", "정")):
        with pytest.raises(InvalidRow):
            call()


def test_loader_uses_reviewed_only_when_rules_fail() -> None:
    readable = "성인 1회 1정, 1일 3회 복용한다."
    reviewed = ReviewedUsages([csv_row(), csv_row(usage_id=usage_id(readable), usage_text=readable, dose_max="100")])
    drugs = [
        ("1", "가나정", USAGE, None, material()),
        ("2", "가나캡슐", USAGE, None, material()),  # 제품명은 캡슐인데 1정으로 계산됨
        ("3", "다라정", readable, None, material(amount="50")),  # 규칙으로 읽은 1정을 그대로 씀
    ]
    rows, _ = build_rows(drugs, reviewed)
    assert [(row[0], row[4], row[10]) for row in rows] == [("1", 2, "CALCULATED"), ("3", 1, "CALCULATED")]
    assert [row[0] for row in build_rows(drugs)[0]] == ["3"]


def test_reviewed_csv_is_valid() -> None:
    rows = read_rows()
    assert rows
    ReviewedUsages(rows)
    ReviewedUsages([row | {"review_status": APPROVED} for row in rows if row["review_status"] == PENDING])


def test_unknown_status_is_an_error(tmp_path) -> None:
    path = tmp_path / "x.csv"
    path.write_text("usage_id,review_status\n1,approved\n", encoding="utf-8")
    with pytest.raises(ValueError, match="approved"):
        read_rows(path)


def test_mixed_fraction_without_space_is_rejected() -> None:
    # 이지고시럽: '1회 11/2포(15 ㎖)'는 1½포인데 5.5포로 읽힌다
    with pytest.raises(InvalidRow, match="분수"):
        to_usage_limits([csv_row(dose_min="11/2", dose_max="11/2", dose_unit="포", ingredient="")])
    limit, = to_usage_limits([csv_row(dose_min="3/2", dose_max="3/2", dose_unit="포", ingredient="")])
    assert (str(limit.dose_max), str(limit.daily_max)) == ("1.50", "4.50")
