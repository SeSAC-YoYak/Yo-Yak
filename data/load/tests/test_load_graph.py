import pytest

from load_graph import (
    CONTAINS_SQL,
    DRUG_QUERY,
    DRUG_SQL,
    GraphSource,
    find_count_mismatches,
    find_empty_sources,
    split_codes,
    to_rule_row,
)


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


# ---------------------------------------------------------------------------
# 원본 비었을 때 멈춤, 적재 후 수 비교 (#62 리뷰)
# ---------------------------------------------------------------------------
INGREDIENTS = [{"code": "D000762"}, {"code": "D000027"}]
SERIES = [{"code": "D000027", "seriesName": "HMG-CoA 환원효소 억제제"}]
RULES = [to_rule_row(make_record())]
# 가상 품목기준코드. 900000002는 DUR 성분 없이 M코드만 있는 약, 900000003은 성분 행이 없는 약
DRUGS = [
    {"itemSeq": "900000001", "mtralCodes": ["M000001", "M000002"]},
    {"itemSeq": "900000002", "mtralCodes": ["M000003"]},
    {"itemSeq": "900000003", "mtralCodes": []},
]
# 900000001은 성분 둘이 모두 DUR 성분과 이어진다
CONTAINS = [
    {"itemSeq": "900000001", "ingredientCode": "D000762"},
    {"itemSeq": "900000001", "ingredientCode": "D000027"},
]
MATCHING_COUNTS = {
    "Ingredient": 2,
    "Series": 1,
    "IN_SERIES": 1,
    "CONTRAINDICATED": 1,
    "SELF_LOOP": 0,
    "Drug": 3,
    "CONTAINS": 2,
    "DRUG_WITH_INGREDIENT": 1,
}


def make_source(**overrides: list[dict]) -> GraphSource:
    rows = {
        "ingredients": INGREDIENTS,
        "series": SERIES,
        "rules": RULES,
        "drugs": DRUGS,
        "contains": CONTAINS,
    }
    rows.update(overrides)
    return GraphSource(**rows)


def test_find_empty_sources_none_when_all_present() -> None:
    assert find_empty_sources(make_source()) == []


def test_find_empty_sources_names_each_empty_source() -> None:
    assert find_empty_sources(make_source(ingredients=[], rules=[])) == ["성분", "병용금기"]


def test_find_empty_sources_stops_when_drugs_not_loaded() -> None:
    # 허가정보 적재 전에 돌리면 약 노드를 모두 지우게 되므로 멈춘다
    assert find_empty_sources(make_source(drugs=[], contains=[])) == ["약", "약-성분 연결"]


def test_find_count_mismatches_none_when_counts_match() -> None:
    assert find_count_mismatches(MATCHING_COUNTS, make_source()) == []


def test_find_count_mismatches_reports_node_and_loop_differences() -> None:
    # 원본에서 빠진 성분이 그래프에 남은 경우와 자기 자신 금기
    counts = MATCHING_COUNTS | {"Ingredient": 3, "SELF_LOOP": 1}
    assert find_count_mismatches(counts, make_source()) == [
        "Ingredient: 그래프 3 != 원본 2",
        "SELF_LOOP: 그래프 1 != 원본 0",
    ]


def test_find_count_mismatches_counts_distinct_series_names() -> None:
    series = SERIES + [{"code": "D000762", "seriesName": "HMG-CoA 환원효소 억제제"}]
    counts = MATCHING_COUNTS | {"IN_SERIES": 2}
    assert find_count_mismatches(counts, make_source(series=series)) == []


def test_find_count_mismatches_counts_drugs_with_ingredient_once() -> None:
    # 약-성분 연결이 2개여도 약은 1개로 센다. 원본에서 빠진 약이 남으면 Drug 수가 어긋난다
    counts = MATCHING_COUNTS | {"Drug": 4, "DRUG_WITH_INGREDIENT": 2}
    assert find_count_mismatches(counts, make_source()) == [
        "Drug: 그래프 4 != 원본 3",
        "DRUG_WITH_INGREDIENT: 그래프 2 != 원본 1",
    ]


# ---------------------------------------------------------------------------
# 허가가 끝난 약도 넣고 permitStatus로 구분 (#102)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sql", [DRUG_SQL, CONTAINS_SQL])
def test_drug_sources_do_not_filter_by_permit_status(sql: str) -> None:
    # 한쪽만 거르면 약 노드는 있는데 성분 연결이 빠져 금기가 경고 없이 지나간다
    assert "WHERE d.permit_status" not in sql


def test_permit_status_is_read_and_updated() -> None:
    assert 'd.permit_status AS "permitStatus"' in DRUG_SQL
    # SET에 있어야 다시 적재할 때 바뀐 상태로 갱신된다
    assert "d.permitStatus = row.permitStatus" in DRUG_QUERY.split("SET")[1]
