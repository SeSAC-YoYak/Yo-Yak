import re

import pytest

from config import ROOT_DIR
from load_dosage_limit import build_rows, choose_limits, log_summary, unit_matches_name

MASS_ONLY = "성인 : 클로르페니라민말레산염으로서 1회 2~6 mg 1일 2~4회 경구투여한다."
EASY = "성인은 1회 1~3정(2~6 mg)씩, 1일 2~4회 복용합니다."


def test_permit_is_used_first() -> None:
    result = choose_limits("가나정", "성인 1회 1정, 1일 3회 복용한다.", "성인은 1회 2정, 1일 3회 복용합니다.")
    assert (result.limits[0].dose_max, result.limits[0].limit_source) == (1, "CALCULATED")


def test_easy_info_fills_mass_only_permit() -> None:
    limit = choose_limits("페니라민정", MASS_ONLY, EASY).limits[0]
    assert (limit.dose_min, limit.dose_max, limit.dose_unit, limit.daily_max) == (1, 3, "정", 12)
    assert (limit.limit_source, limit.source_text) == ("EASY_CALCULATED", EASY)


def test_easy_info_with_written_daily_max() -> None:
    easy = EASY + " 1일 12정(24 mg)을 초과하지 마십시오."
    limit = choose_limits("페니라민정", MASS_ONLY, easy).limits[0]
    assert (limit.daily_max, limit.limit_source) == (12, "EASY_DOC")


def test_summary_counts_both_easy_sources(caplog: pytest.LogCaptureFixture) -> None:
    drugs = [
        ("1", "가정", "성인 1회 2정, 1일 3회", None, None),
        ("2", "나정", MASS_ONLY, EASY, None),
        ("3", "다정", MASS_ONLY, EASY + " 1일 12정(24 mg)을 초과하지 마십시오.", None),
    ]
    with caplog.at_level("INFO"):
        log_summary(drugs, *build_rows(drugs))
    assert "3개 읽음 (허가 용법 1, e약은요 2)" in caplog.text


@pytest.mark.parametrize("permit,easy", [
    (MASS_ONLY, "성인은 1회 1~3정(2~6 mg)씩, 1일 2~3회 복용합니다."),  # 횟수가 다름
    (MASS_ONLY, "만 12세 이상은 1회 1~3정(2~6 mg)씩, 1일 2~4회 복용합니다."),  # 나이가 다름
    ("이 약으로서 10 mg을 복용한다.", EASY),  # 허가 용법에 횟수가 없어 비교할 수 없음
    (MASS_ONLY + " 신부전 환자는 1회 2 mg 복용한다.", EASY),  # e약은요에 빠진 조건
])
def test_easy_info_must_match_permit(permit: str, easy: str) -> None:
    result = choose_limits("페니라민정", permit, easy)
    assert result.limits == ()
    assert result.reason == "e약은요가 허가 용법과 맞지 않음"


@pytest.mark.parametrize("name,unit,expected", [
    ("엘코프캡슐(에르도스테인)", "정", False),
    ("마이에신정(은교산엑스)", "캡슐", False),
    ("타치온정50밀리그램(글루타티온)", "정", True),
    ("데코라펜연질캡슐(덱시부프로펜)", "캡슐", True),
    ("판콜에이내복액", "mL", True),
    ("판콜에이내복액", "정", False),
    ("비오플250산(사카로마이세스보울라르디균)", "포", True),
    ("장편환", "환", True),
])
def test_unit_matches_name(name: str, unit: str, expected: bool) -> None:
    assert unit_matches_name(name, unit) is expected


def test_build_rows() -> None:
    rows, skipped = build_rows([
        ("1", "가정", "성인 1회 2정, 1일 3회\n8~14세 1회 1정, 1일 3회", None, None),
        ("2", "나연고", "1일 수회 적당량을 환부에 바른다.", None, None),
        ("3", "다캡슐", "성인 1회 1정, 1일 3회", None, None),
    ])
    assert [row[:3] for row in rows] == [("1", None, None), ("1", 8, 14)]
    assert skipped == {"모르는 말": 1, "제품명의 제형과 단위가 다름": 1}


def test_schema_allows_every_source() -> None:
    schema = (ROOT_DIR / "data" / "schema" / "schema.sql").read_text(encoding="utf-8")
    allowed = set(re.findall(r"'(\w+)'", re.search(r"CHECK \(limit_source IN \(([^)]*)\)\)", schema)[1]))
    assert {"UD_DOC", "CALCULATED", "EASY_DOC", "EASY_CALCULATED"} <= allowed
