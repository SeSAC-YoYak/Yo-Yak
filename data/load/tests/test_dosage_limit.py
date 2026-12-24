from decimal import Decimal

import pytest

from dosage_limit import parse_usage


def rows(text: str) -> list[tuple]:
    """(나이 시작, 나이 끝, 1회 최소, 1회 최대, 단위, 횟수 최소, 횟수 최대, 하루 최대, 출처)"""
    result = parse_usage(text)
    assert result.limits, result.reason
    return [
        (x.age_from, x.age_to, float(x.dose_min), float(x.dose_max), x.dose_unit,
         x.freq_min, x.freq_max, float(x.daily_max), x.limit_source)
        for x in result.limits
    ]


# --- 나이가 하나인 글 ---

@pytest.mark.parametrize("text,expected", [
    ("성인 1회 1정씩 1일 2회 복용한다.", (None, None, 1, 1, "정", 2, 2, 2, "CALCULATED")),
    ("1일 1회, 1회 1캡슐", (None, None, 1, 1, "캡슐", 1, 1, 1, "CALCULATED")),
    ("성인 1일 1회 1캅셀을 식후에 복용한다.", (None, None, 1, 1, "캡슐", 1, 1, 1, "CALCULATED")),
    ("보통 성인 1병을 1일 1회 식간(식사때와 식사때 사이)에 복용한다.",
     (None, None, 1, 1, "병", 1, 1, 1, "CALCULATED")),
    # 괄호 안은 같은 양을 다르게 적은 것이다
    ("보통 성인 1회 1포(1회용량, 75mL)를 1일 3회 식전 또는 식간에 복용한다.",
     (None, None, 1, 1, "포", 3, 3, 3, "CALCULATED")),
    # '매 식후'의 '매'는 단위가 아니다
    ("만 15세 이상 : 1일 3회, 1회 1정 매 식후에 복용한다.", (15, None, 1, 1, "정", 3, 3, 3, "CALCULATED")),
    ("성인 1회 1정~2정, 1일 3회", (None, None, 1, 2, "정", 3, 3, 6, "CALCULATED")),
    # 성분량 뒤에 개수가 따로 있으면 개수를 쓴다
    ("은행엽건조엑스로서 1회 240mg, 1일 1회 1정 복용한다. 식사와 관계없이 복용할 수 있다.",
     (None, None, 1, 1, "정", 1, 1, 1, "CALCULATED")),
    ("ᄋ 성인 및 12세 이상 소아 : 1회 10∼20 mL을 1일 4회(식후 및 취침전) 복용한다.",
     (12, None, 10, 20, "mL", 4, 4, 80, "CALCULATED")),
])
def test_single_age(text: str, expected: tuple) -> None:
    assert rows(text) == [expected]


@pytest.mark.parametrize("text,age_from", [
    ("만 19세 이상 성인 : 1일 1회 1정", 19),  # '19세'를 1~9세로 나누면 안 된다
    ("성인(만 15세 이상) 1회 1정, 1일 1회", 15),
    ("만 7세 초과 1회 1정, 1일 1회", 8),
    ("만 36개월 이상 1회 1정, 1일 1회", 3),
])
def test_age_from(text: str, age_from: int) -> None:
    assert rows(text)[0][:2] == (age_from, None)


# --- 하루 최대 ---

def test_daily_max_in_text_is_used() -> None:
    """1회 2정 × 4회로 계산한 값이 아니라 글에 적힌 하루 최대를 쓴다."""
    text = (
        "만 12세 이상 소아 및 성인:\n1회 1~2정씩 1일 3~4회 (4~6시간 마다) 필요시 복용한다.\n"
        "1일 최대 4그램 (6정)을 초과하여 복용하지 않는다.\n"
        "이 약은 가능한 최단기간동안 최소 유효용량으로 복용한다."
    )
    assert rows(text) == [(12, None, 1, 2, "정", 3, 4, 6, "UD_DOC")]


# --- e약은요 문장 ---

@pytest.mark.parametrize("text,expected", [
    # '단,' 뒤의 하루 최대는 2~4회로 계산한 값보다 먼저다
    ("성인은 1회 1캡슐(300 mg)씩, 1일 2~4회 복용합니다. 단, 1일 3캡슐(900 mg)을 초과하지 않습니다.",
     (None, None, 1, 1, "캡슐", 2, 4, 3, "UD_DOC")),
    # 연속 복용 기간은 1회량·하루 횟수와 관계없다
    ("성인은 1회 1캡슐(300 mg)을 1일 2~3회 복용합니다.\n\n급성 호흡기질환에 복용 시 연속으로 10일 이상 복용하지 않습니다.",
     (None, None, 1, 1, "캡슐", 2, 3, 3, "CALCULATED")),
    ("성인은 1회 1정, 1일 1회 복용합니다.\n\n이 약은 장용정이므로 충분한 물과 함께 식전에 복용할 수 있습니다.",
     (None, None, 1, 1, "정", 1, 1, 1, "CALCULATED")),
])
def test_easy_info(text: str, expected: tuple) -> None:
    assert rows(text) == [expected]


@pytest.mark.parametrize("text,freq", [
    ("성인 1회 1정, 1일 3회까지 공복시를 피하여 복용한다.", (1, 3)),
    ("성인 1회 1정, 1일 최대 3회 복용한다.", (1, 3)),
    ("성인 1회 1정, 1일 1~3회 복용한다.", (1, 3)),
    ("12세 이상의 소아 및 성인 : 매 8시간마다 2정씩 복용. 24시간 동안 6정을 초과하지 말 것.", (1, 3)),
    ("성인 : 4시간마다 10ml씩 복용한다. 24시간 동안 60ml을 초과하지 않는다.", (1, 6)),
])
def test_frequency(text: str, freq: tuple[int, int]) -> None:
    assert rows(text)[0][5:7] == freq


# --- 나이별 글 ---

def test_ages_with_own_frequency() -> None:
    text = "- 만 7세 초과-만 15세 미만: 1일 2회, 1회 1 캡슐 식후 30분에 복용\n- 만 15세 이상 및 성인: 1일 3회, 1회 2캡슐 식후30분에 복용"
    assert rows(text) == [
        (15, None, 2, 2, "캡슐", 3, 3, 6, "CALCULATED"),
        (8, 14, 1, 1, "캡슐", 2, 2, 2, "CALCULATED"),
    ]


def test_ages_share_frequency_at_front() -> None:
    text = (
        "다음의 1회 용량을 1일 3회 식후 30분에 복용한다. 원칙적으로 복용간격은 4시간으로 한다.\n"
        "만 15세 이상 1포(20 mL)\n만 11세 이상∼만 15세 미만 ⅔포\n만 7세 이상∼만 11세 미만 1/2포\n"
        "만 2세 미만에게 투여하지 않는다. 다만, 꼭 필요한 경우 의사의 진료를 받는다."
    )
    # ⅔포는 0.67로 저장되므로 하루 최대는 0.67 × 3 = 2.01이다. 2.00이면 정상 용량이 초과로 나온다
    assert rows(text) == [
        (15, None, 1, 1, "포", 3, 3, 3, "CALCULATED"),
        (11, 14, 0.67, 0.67, "포", 3, 3, 2.01, "CALCULATED"),
        (7, 10, 0.5, 0.5, "포", 3, 3, 1.5, "CALCULATED"),
    ]


def test_ages_share_frequency_at_end() -> None:
    text = (
        "보통 성인 1회 1포(1회 용량)\n1회 11~14세 2/3포(성인 용량의 2/3), 8~10세 1/2포(성인 용량의 1/2)를\n"
        "1일 3회 식전 또는 식간에 복용한다. 7세 이하는 복용하지 않는다."
    )
    assert [row[:4] for row in rows(text)] == [(None, None, 1, 1), (11, 14, 0.67, 0.67), (8, 10, 0.5, 0.5)]


def test_shared_boundary_age_goes_to_older_group() -> None:
    assert [row[:2] for row in rows("12세 이상 1회 2정, 1일 3회\n3~12세 1회 1정, 1일 3회")] == [(12, None), (3, 11)]


def test_age_below_one_year_step_is_dropped() -> None:
    """만 나이로 나타낼 수 없는 '3개월 이상 12개월 미만'은 저장하지 않는다."""
    text = "만 1세 이상 : 1일 2회, 1회 9 mL\n만 3개월 이상~만 12개월 미만 : 1일 2회, 1회 1.5 mL"
    assert [row[:2] for row in rows(text)] == [(1, None)]


def test_reversed_age_range() -> None:
    """'15~8세'처럼 큰 나이부터 적은 글(노즈코정 등 5개)은 8~15세로 읽는다."""
    assert rows("보통 성인 1회 1.5～3정, 1회 15～8세 1～1.5정을 1일 2회 아침, 저녁 공복에 복용한다.") == [
        (None, None, 1.5, 3, "정", 2, 2, 6, "CALCULATED"),
        (8, 15, 1, 1.5, "정", 2, 2, 3, "CALCULATED"),
    ]


def test_mixed_fraction() -> None:
    assert rows("성인 1회 1½포, 1일 2회")[0][3] == 1.5


def test_third_keeps_exact_daily_max() -> None:
    """1/3포 × 3회는 0.99가 아니라 1포다."""
    assert parse_usage("성인 1회 1/3포, 1일 3회").limits[0].daily_max == Decimal("1.00")


def test_source_text_is_original() -> None:
    assert parse_usage(" 성인 1회 1∼2정, 1일 3회 ").limits[0].source_text == "성인 1회 1∼2정, 1일 3회"


# --- 읽지 않아야 하는 글: 값을 추정하지 않고 이유를 남긴다 ---

@pytest.mark.parametrize("text", [
    None,
    "",
    "1일 수회 적당량을 환부에 바른다.",
    "성인 : 이 약으로서 1회 10mg 1일 3회 복용한다.",  # 성분량만 있음
    "성인 1회 1정 복용한다.",  # 횟수 없음
    "성인 1일 3회 6정 복용한다.",  # 1회량인지 하루 양인지 알 수 없음
    "성인 : 첫날 1회 2정, 1일 4회, 이후 유지량으로 1회 1정, 1일 4회 복용한다.",
    "성인 : 1회 2캡슐 1일 3회 복용(첫회에는 4캡슐 복용)",
    "만 12세 이상 및 성인 : 1일 2회, 1회 1정 복용 또는 1일 1회, 1회 2정 복용",
    "성인 : 1회 1정 1일 2회, 필요시 1회 2정 1일 2회 복용할 것.",
    "성인 1회 1포, 1일 3회 식후 30분 및 필요 시 취침 시에 복용한다.",  # 하루 3회인지 4회인지 알 수 없음
    "성인은 1회 1정, 1일 3회 복용합니다. 필요시 취침 전에 1회 더 복용할 수 있습니다.",
    "성인은 1회 1캡슐, 1일 2회 복용합니다. 치질의 악화 시에는 1일 4~6캡슐까지 복용할 수 있습니다.",
    "정맥질환 : 1회 1정 1일 2회\n치질증상 : 1회 1정 1일 3~4회",
    "소아 : 1회 0.5mL/kg을 1일 3회 복용한다.",
    "1회 1정 성인(15세이상), 1일 3회 복용한다.",  # 나이가 1회량 뒤에 있으면 놓치기 쉽다
    "성인 : 1회 1정, 1일 3회\n12세 이상 소아 : 1회 1정, 1일 2회",  # 성인과 나이가 겹침
    "성인 1회 2정, 만 15세 이상~만 8세 미만 1회 1정, 1일 3회",  # 거꾸로인데 '이상'·'미만'이 있어 어느 쪽이 틀렸는지 알 수 없음
    "만 11세 이상~만 15세 미만 11⁄3포, 1일 3회",  # 원문이 1⅓포인지 11/3포인지 알 수 없음
    "성인 1회 1정, 1일 3회 복용한다. 신장애 환자는 용량을 줄인다.",
])
def test_unreadable(text: str | None) -> None:
    result = parse_usage(text)
    assert result.limits == ()
    assert result.reason
