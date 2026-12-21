import pytest

from load_graph import split_codes, to_rule_row


def make_record(**overrides: object) -> dict:
    """dur_rule 병용금기 한 행. 기본값은 규칙 4704(이트라코나졸 → 심바스타틴, 조건 없음)."""
    record = {
        "id": 4704,
        "ingredient_code": "D000762",
        "partner_ingredient_code": "D000027",
        "mix_ingredients": None,
        "partner_mix_ingredients": None,
        "prohibit_content": "횡문근융해증",
    }
    record.update(overrides)
    return record


@pytest.mark.parametrize(
    "text,expected",
    [
        ("D001266", ["D001266"]),
        ("D000281,D000225", ["D000281", "D000225"]),
        (None, []),
        ("", []),  # "".split(",")은 ['']이라 따로 막는다
    ],
)
def test_split_codes(text: str | None, expected: list[str]) -> None:
    assert split_codes(text) == expected


def test_to_rule_row_single_has_empty_mix() -> None:
    assert to_rule_row(make_record()) == {
        "ruleId": 4704,
        "ingredientCode": "D000762",
        "partnerCode": "D000027",
        "selfMix": [],
        "partnerMix": [],
        "prohibitContent": "횡문근융해증",
    }


def test_to_rule_row_self_mix() -> None:
    # 규칙 4710: 에르고타민이 D001266과 함께 든 복합제일 때만 수마트립탄과 금기
    row = to_rule_row(make_record(
        id=4710, ingredient_code="D000747", partner_ingredient_code="D000650",
        mix_ingredients="D001266",
    ))
    assert row["selfMix"] == ["D001266"]
    assert row["partnerMix"] == []


def test_to_rule_row_partner_mix() -> None:
    # 규칙 5190처럼 상대 쪽 조건만 있는 행
    row = to_rule_row(make_record(partner_mix_ingredients="D000561,D000665,D000281"))
    assert row["selfMix"] == []
    assert row["partnerMix"] == ["D000561", "D000665", "D000281"]


def test_to_rule_row_keeps_null_prohibit_content() -> None:
    # 사유가 없는 33행은 빈 문자열로 바꾸지 않고 None 그대로 둔다
    assert to_rule_row(make_record(prohibit_content=None))["prohibitContent"] is None


def test_to_rule_row_keeps_direction() -> None:
    # 출발·도착을 뒤집으면 selfMix·partnerMix의 의미도 바뀌므로 원본 방향 그대로여야 한다
    row = to_rule_row(make_record())
    assert (row["ingredientCode"], row["partnerCode"]) == ("D000762", "D000027")
