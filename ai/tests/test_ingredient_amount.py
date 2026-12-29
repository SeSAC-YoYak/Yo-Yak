"""DRG-01 성분 함량 세 값. material_name은 실제 허가정보 원문이다."""

from dataclasses import replace
from decimal import Decimal

from app.retrieval.drug_data import IngredientRow
from app.schemas.drug_info import DrugIngredientAmount
from app.services.ingredient_amount import build_amounts


def material(name: str, quantity: str, unit: str = "밀리그램", detail: str = "") -> str:
    return f"총량 : 1정|성분명 : {name}|분량 : {quantity}|단위 : {unit}|규격 : USP|성분정보 : {detail}"


def row(
    name: str, amount: str | None, unit: str = "밀리그램", dur: tuple[str, ...] = ()
) -> IngredientRow:
    return IngredientRow(
        "M000001", name, Decimal(amount) if amount else None, unit, ("D000001",), dur
    )


def amounts(item: DrugIngredientAmount) -> tuple:
    return item.active_amount, item.salt_amount, item.item_name_amount, item.unit


def one(item_name: str, material_name: str | None, ingredient: IngredientRow) -> tuple:
    return amounts(build_amounts(item_name, material_name, [ingredient])[0])


def test_lipitor_reads_active_from_detail() -> None:
    name = "아토르바스타틴칼슘삼수화물"
    text = material(name, "21.70", detail="아토르바스타틴으로서 20 mg")
    found = one(
        "리피토정20밀리그램(아토르바스타틴칼슘삼수화물)",
        text,
        row(name, "21.7000", dur=("아토르바스타틴",)),
    )
    assert found == (20, 21.7, 20, "mg")


def test_item_name_amount_can_be_salt_based() -> None:
    text = material("로사르탄칼륨", "50.0", detail="로사르탄으로서 45.8mg")
    found = one(
        "로자딘정50mg(로사르탄칼륨)", text, row("로사르탄칼륨", "50", dur=("로사르탄",))
    )
    assert found == (45.8, 50, 50, "mg")


def test_non_salt_ingredient_uses_salt_amount_as_active() -> None:
    name = "아세트아미노펜"
    found = one(
        "타이레놀정500밀리그람(아세트아미노펜)",
        material(name, "500"),
        row(name, "500", dur=(name,)),
    )
    assert found == (500, 500, 500, "mg")


def test_micronized_name_is_same_ingredient() -> None:
    """어린이타이레놀현탁액: '(미분화)'만 다르면 염이 아닌 성분으로 본다."""
    name = "아세트아미노펜(미분화)"
    found = one(
        "어린이타이레놀현탁액(아세트아미노펜)",
        material(name, "3.2", "그램"),
        row(name, "3.2", "그램", dur=("아세트아미노펜",)),
    )
    assert found == (3200, 3200, None, "mg")


def test_granule_or_micronized_salt_without_active_text_is_null() -> None:
    # 과립은 다른 원료 무게가 섞이고, 염은 미분화여도 유효성분 양과 다르다
    granule = row("아세트아미노펜과립", "177.778", dur=("아세트아미노펜",))
    assert one("산제", None, granule)[0] is None
    salt = row("페북소스타트나트륨(미분화)", "40", dur=("페북소스타트",))
    assert one("염정", None, salt)[0] is None


def test_salt_without_active_text_has_no_active_amount() -> None:
    found = one(
        "슈다페드정", None, row("슈도에페드린염산염", "60", dur=("슈도에페드린",))
    )
    assert found == (None, 60, None, "mg")


def test_salt_name_in_detail_is_not_active() -> None:
    name = "도네페질염산염수화물"
    text = material(name, "10.43", detail="도네페질염산염으로서 10mg")
    assert one("도네정", text, row(name, "10.43", dur=("도네페질",)))[0] is None


def test_anhydrous_name_in_detail_is_active() -> None:
    name = "엔테카비르"
    text = material(name, "0.53", detail="엔테카비르무수물(으)로서 0.5 밀리그램")
    assert one("바라정", text, row(name, "0.53", dur=(name,)))[0] == 0.5


def test_ambiguous_active_text_is_null() -> None:
    name = "피페라실린나트륨ㆍ타조박탐나트륨"
    detail = "피페라실린역가(으)로서 4.0 그램,타조박탐역가(으)로서 0.5 그램"
    text = material(name, "4.7066", "그램", detail)
    assert one("타조주", text, row(name, "4.7066", "그램"))[:2] == (None, 4706.6)


def test_quantity_fills_missing_amount() -> None:
    text = material("로라타딘", "10")
    assert one("로라정", text, row("로라타딘", None))[1] == 10


def test_unit_is_converted_or_kept() -> None:
    assert one("가정", None, row("가", "100", "마이크로그램"))[1::2] == (0.1, "mg")
    assert one("나주", None, row("나", "5", "메가베크렐"))[1::2] == (5, "메가베크렐")


def test_value_in_other_unit_is_null() -> None:
    text = material("콜레칼시페롤과립", "4", detail="비타민D(으)로서 400 아이.유")
    assert one("디정", text, row("콜레칼시페롤과립", "4")) == (None, 4, None, "mg")


def test_item_name_amount_is_null_for_combination() -> None:
    rows = [row("암로디핀", "5"), row("발사르탄", "80")]
    found = build_amounts("복합정5/80밀리그램", None, rows)
    assert [f.item_name_amount for f in found] == [None, None]


def test_repeated_ingredient_text_is_not_used() -> None:
    # 이층정은 층마다 같은 성분이 적혀 한쪽 값이 전체 양이 아니다
    text = material("가염산염", "325", detail="가로서 300mg")
    found = one("가정", f"{text};{text}", row("가염산염", None, dur=("가",)))
    assert found == (None, None, None, None)


def test_per_amount() -> None:
    ingredient = replace(row("가", "2"), per_amount=Decimal(100), per_unit="mL")
    found = build_amounts("가시럽", None, [ingredient, row("나", "1")])
    assert [(f.per_amount, f.per_unit) for f in found] == [(100, "mL"), (None, None)]


def test_amount_different_from_permit_text_is_null() -> None:
    # 속콜플러스연질캡슐: 주성분 API 4.20mg, 허가정보 원문 300mg
    text = material("아세트아미노펜", "300.00")
    ingredient = row("아세트아미노펜", "4.20", dur=("아세트아미노펜",))
    assert one("속콜플러스연질캡슐", text, ingredient) == (None, None, None, None)


def test_swapped_amounts_are_null() -> None:
    # 울파워셋세미정: 주성분 API에 두 성분의 함량이 바뀌어 있다
    text = ";".join(
        [material("아세트아미노펜", "162.5"), material("트라마돌염산염", "18.75")]
    )
    rows = [row("아세트아미노펜", "18.75"), row("트라마돌염산염", "162.5")]
    found = build_amounts("울파워셋세미정", text, rows)
    assert [f.salt_amount for f in found] == [None, None]


def test_active_text_is_kept_when_amounts_differ() -> None:
    text = material("가염산염", "21.7", detail="가로서 20mg")
    found = one("가정", text, row("가염산염", "2.17", dur=("가",)))
    assert found == (20, None, None, "mg")


def test_rounded_amount_is_same() -> None:
    found = one("가정", material("가", "0.01125"), row("가", "0.0113", dur=("가",)))
    assert found == (0.0113, 0.0113, None, "mg")


def test_amount_is_same_after_unit_conversion() -> None:
    text = material("가", "0.5", unit="그램")
    assert one("가정", text, row("가", "500", dur=("가",)))[:2] == (500, 500)


def test_repeated_ingredient_is_used_only_when_amount_is_total() -> None:
    name = "아세트아미노펜"
    text = ";".join([material(name, "325.00")] * 2)
    # 타이레놀8시간이알서방정: amount가 두 층의 합계
    total = one("타이레놀8시간이알서방정", text, row(name, "650", dur=(name,)))
    # 엔시드8시간이알서방정650mg: amount가 한 층의 양
    layer = one("엔시드8시간이알서방정650mg", text, row(name, "325", dur=(name,)))
    assert total == (650, 650, None, "mg")
    assert layer == (None, None, 650, "mg")


def test_granule_name_uses_active_text() -> None:
    """타이레놀산500: 성분명이 달라도 '으로서' 문구로 유효성분 함량을 채운다."""
    name = "아세트아미노펜 과립"
    text = material(name, "555.556", detail="아세트아미노펜(으)로서 500 밀리그램")
    found = one(
        "타이레놀산500밀리그램(아세트아미노펜)",
        text,
        row(name, "555.556", dur=("아세트아미노펜",)),
    )
    assert found == (500, 555.556, 500, "mg")


def test_dur_codes_are_kept_or_empty() -> None:
    linked = replace(row("센나엑스", "10"), dur_codes=("D000001", "D000002"))
    unlinked = replace(row("파마브롬", "25"), dur_codes=())
    found = build_amounts("복합정", None, [linked, unlinked])
    assert [i.dur_codes for i in found] == [["D000001", "D000002"], []]
