import pytest

pytest.importorskip("app")  # ai 패키지가 없으면 건너뜀

from extract_dosage import UsageExtraction, UsageRow, group_unread, is_oral, to_csv_rows

TEXT = "만 15세 이상 1회 1정, 만 8세 이상 15세 미만 1회 1/2정을 1일 2회 복용한다. 3일을 넘기지 않는다."


def usage_row(**values) -> UsageRow:
    base = {
        "quotes": ["만 15세 이상 1회 1정", "1일 2회"], "age_from": 15, "age_to": None, "dose_min": "1", "dose_max": "1", "dose_unit": "정",
        "ingredient": None, "freq_min": 2, "freq_max": 2, "interval_hours": None, "daily_max": None, "daily_max_unit": None,
    }
    return UsageRow(**(base | values))


def convert(*rows: UsageRow, text: str = TEXT, skip: str = "NONE") -> list[dict[str, str]]:
    return to_csv_rows(UsageExtraction(reason="", skip_reason=skip, rows=list(rows)), text, "가나정", 3)


def test_rows_are_pending_until_reviewed() -> None:
    child = usage_row(quotes=["만 8세 이상 15세 미만 1회 1/2정을 1일 2회"], age_from=8, age_to=14, dose_min="1/2", dose_max="1/2")
    rows = convert(usage_row(), child)
    assert [(r["review_status"], r["age_from"], r["age_to"], r["dose_max"]) for r in rows] == [("PENDING", "15", "", "1"), ("PENDING", "8", "14", "1/2")]
    assert rows[0]["note"] == "쓰지 않은 숫자: 3"


@pytest.mark.parametrize("values", [
    {"quotes": ["1회 1정을 하루 두 번"]},  # 원문에 없는 구절
    {"quotes": []},
    {"dose_min": "2", "dose_max": "2"},  # 2는 하루 횟수
    {"dose_max": "2"},
    {"dose_unit": "mL"},
    {"age_from": 12},
    {"freq_min": None, "freq_max": None},
])
def test_values_not_in_source_are_skipped(values: dict) -> None:
    row, = convert(usage_row(**values))
    assert (row["review_status"], row["skip_reason"]) == ("SKIP", "CHECK_FAILED")


def test_missing_young_age_is_visible_to_reviewer() -> None:
    assert "1/2" in convert(usage_row())[0]["note"]


def test_months_are_checked() -> None:
    text = "30개월 이상 1회 1정, 1일 2회 복용한다."
    row, = convert(usage_row(quotes=[text], age_from=3), text=text)
    assert row["review_status"] == "PENDING"


def test_skip_reason_is_kept() -> None:
    row, = convert(skip="BY_SYMPTOM")
    assert (row["review_status"], row["skip_reason"], row["dose_min"]) == ("SKIP", "BY_SYMPTOM", "")


def test_group_unread() -> None:
    mass = "성인 1회 100mg, 1일 3회 복용한다."
    drugs = [
        ("1", "가정", mass, None, None), ("2", "나정", mass.replace(" ", ""), None, None), ("3", "다정", "성인 1회 1정, 1일 3회 복용한다.", None, None),
        ("4", "라정", mass.replace("100", "50"), None, None), ("5", "마크림", mass, None, None),
    ]
    assert [[drug[0] for drug in group] for group in group_unread(drugs)] == [["1", "2"], ["4"]]


@pytest.mark.parametrize("name,text,expected", [
    ("알마겔정", "1회 1정 복용한다.", True), ("가나연고", "1일 1회 복용", False), ("가나액", "환부에 바른다.", False), ("가나정", None, False),
])
def test_is_oral(name: str, text: str | None, expected: bool) -> None:
    assert is_oral(name, text) is expected
