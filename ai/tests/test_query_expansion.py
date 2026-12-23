from pathlib import Path

import pytest

from app.retrieval.query_expansion import (
    QueryExpander,
    build_brand_map,
    extract_brand,
    load_symptom_map,
)

SYMPTOM_CSV = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "mapping"
    / "tables"
    / "symptom_efficacy.csv"
)


@pytest.mark.parametrize(
    ("item_name", "brand"),
    [
        ("타이레놀정500밀리그람(아세트아미노펜)", "타이레놀"),
        ("아이포에이연질캡슐", "아이포에이"),  # '연질캡슐'을 '캡슐'보다 먼저 뗀다
        ("콘티맥스1200경구용겔(콘드로이틴설페이트나트륨)", "콘티맥스"),
        ("무조날파워스프레이액", "무조날파워"),  # 제형이 두 겹
        ("한신온청음엑스과립", "한신온청음"),
        ("정", None),  # 제형만 남으면 브랜드 없음
    ],
)
def test_extract_brand(item_name: str, brand: str | None) -> None:
    assert extract_brand(item_name) == brand


def test_brand_map_merges_products() -> None:
    rows = [
        ("타이레놀정500밀리그람(아세트아미노펜)", "아세트아미노펜"),
        ("타이레놀8시간이알서방정(아세트아미노펜)", "아세트아미노펜"),
        ("타이레놀정160밀리그램", "아세트아미노펜 과립"),  # 원료 형태는 떼고 합친다
        ("종합감기정", "가"),
        ("종합감기정", "나"),
        ("종합감기정", "다"),
        ("종합감기정", "라"),
        ("아스피린장용정", "아스피린"),  # 브랜드가 성분명 자체면 덧붙일 게 없다
    ]
    assert build_brand_map(rows) == {
        "타이레놀": ("아세트아미노펜",),
        "종합감기": ("가", "나", "다", "라"),
        "아스피린": ("아스피린",),
    }


@pytest.fixture(scope="module")
def expander() -> QueryExpander:
    brand_map = {
        "타이레놀": ("아세트아미노펜",),
        "노바스크": ("암로디핀베실산염",),
        "베아제": ("판크레아틴", "시메티콘", "우르소데옥시콜산", "셀룰라제AP3"),
    }
    return QueryExpander(brand_map, load_symptom_map(SYMPTOM_CSV))


def test_expands_brand_with_particle(expander: QueryExpander) -> None:
    assert expander.expand("타이레놀이랑 노바스크 같이 먹어도 돼요") == [
        "아세트아미노펜",
        "암로디핀베실산염",
    ]


def test_ignores_brand_inside_word(expander: QueryExpander) -> None:
    assert expander.expand("슈퍼타이레놀") == []


def test_expands_symptom_expression(expander: QueryExpander) -> None:
    assert "두통" in expander.expand("머리가 아파요")


def test_skips_terms_already_in_query(expander: QueryExpander) -> None:
    assert "두통" not in expander.expand("두통약 추천")


def test_no_expansion(expander: QueryExpander) -> None:
    assert expander.expand("보관 방법") == []


def test_finds_brand_with_particle(expander: QueryExpander) -> None:
    assert expander.find_brands("베아제를 타이레놀이랑") == ["베아제", "타이레놀"]


def test_skips_ingredients_of_combo_brand(expander: QueryExpander) -> None:
    # 성분이 3개를 넘으면 성분명은 덧붙이지 않는다 (브랜드 토큰만 쓴다)
    assert expander.expand("베아제 부작용") == []


def test_same_brand_ingredient_not_added(expander: QueryExpander) -> None:
    assert expander.expand("아스피린 부작용") == []


def test_brand_must_be_followed_by_particle_or_form() -> None:
    expander = QueryExpander({"아스피": ("가",), "타이레놀": ("아세트아미노펜",)}, {})
    assert expander.find_brands("아스피린 타이레놀정") == ["타이레놀"]


def test_brand_map_drops_common_words() -> None:
    rows = [("진정정", "가"), ("베아제정", "나")]
    assert build_brand_map(rows) == {"베아제": ("나",)}
