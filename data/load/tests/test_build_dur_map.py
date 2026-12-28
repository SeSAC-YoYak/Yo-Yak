import pytest

from build_dur_map import (
    collect_links,
    merge_reviewed,
    parse_main_ingredients,
    pick_mtral,
    select_new_links,
    to_csv_rows,
)

UNLINKED = {"D000091": "디피리다몰", "D001743": "피네레논"}
DIPYRIDAMOLE_MIX = "[M050305]디피리다몰/[M040355]아스피린"


def make_item(code: str, main: str, item_seq: str = "900000001", **extra: str) -> dict:
    return {"INGR_CODE": code, "MAIN_INGR": main, "ITEM_SEQ": item_seq, "ITEM_NAME": f"약{item_seq[-1]}"} | extra


def test_parse_main_ingredients() -> None:
    assert parse_main_ingredients(DIPYRIDAMOLE_MIX) == {"M050305": "디피리다몰", "M040355": "아스피린"}
    assert parse_main_ingredients(None) == {}


@pytest.mark.parametrize(
    "name,mains,expected",
    [
        ("벤즈트로핀", {"M1": "이름이 다른 성분"}, ("M1", True)),            # 단일 성분은 이름을 보지 않는다
        ("디피리다몰", {"M1": "디피리다몰", "M2": "아스피린"}, ("M1", False)),
        ("디피리다몰", {"M1": "아스피린", "M2": "카페인"}, None),             # 맞는 이름 없음
        ("테노포비르", {"M1": "테노포비르A", "M2": "테노포비르B"}, None),     # 둘 이상이면 고르지 않는다
    ],
)
def test_pick_mtral(name: str, mains: dict, expected: tuple | None) -> None:
    assert pick_mtral(name, mains) == expected


def test_single_item_is_auto_and_mix_item_is_pending() -> None:
    links, unpicked = collect_links([
        make_item("D001743", "[M1]피네레논"),
        make_item("D000091", DIPYRIDAMOLE_MIX),
        make_item("D000999", "[M9]이미 연결된 성분"),
    ], UNLINKED)
    rows = to_csv_rows(links, UNLINKED)
    assert [(r["ingredient_code"], r["mtral_code"], r["source"], r["review_status"]) for r in rows] == [
        ("D000091", "M050305", "DUR_PRODUCT_MIX", "PENDING"),
        ("D001743", "M1", "DUR_PRODUCT_SINGLE", "AUTO"),
    ]
    assert unpicked == set()


def test_mtral_code_linked_elsewhere_needs_review() -> None:
    links, _ = collect_links([make_item("D001743", "[M1]피네레논")], UNLINKED)
    (row,) = to_csv_rows(links, UNLINKED, [("D000203", "M1")])
    assert (row["review_status"], row["note"]) == ("PENDING", "이미 D000203에 연결된 M코드")


def test_partially_linked_ingredient_uses_only_new_single_links() -> None:
    names = {"D000309": "피록시캄"}
    links, _ = collect_links([
        make_item("D000309", "[M1]피록시캄칼륨"),              # 원본에 이미 있는 연결
        make_item("D000309", "[M2]피록시캄"),                  # 빠져 있던 연결
        make_item("D000309", "[M3]피록시캄베타덱스/[M9]카페인"),  # 복합제는 이름으로 고른 것이라 쓰지 않는다
        make_item("D000309", "[M4]피록시캄ㆍ부형제"),
    ], names)
    map_rows = [("D000309", "M1")]
    rows = to_csv_rows(select_new_links(links, map_rows), names, map_rows)
    assert [(r["mtral_code"], r["review_status"], r["note"]) for r in rows] == [
        ("M2", "AUTO", ""),
        ("M4", "PENDING", "여러 성분이 묶인 이름"),
    ]


def test_same_item_is_counted_once_and_partner_side_is_read() -> None:
    partner = {"MIXTURE_INGR_CODE": "D001743", "MIXTURE_MAIN_INGR": "[M1]피네레논",
               "MIXTURE_ITEM_SEQ": "900000002", "MIXTURE_ITEM_NAME": "약2"}
    item = make_item("D000999", "[M9]다른 성분", **partner)
    (row,) = to_csv_rows(collect_links([item, item], UNLINKED)[0], UNLINKED)
    assert (row["mtral_code"], row["item_count"], row["example_item"]) == ("M1", "1", "약2")


def test_unpicked_ingredient_is_reported() -> None:
    links, unpicked = collect_links([make_item("D000091", "[M1]아스피린/[M2]카페인")], UNLINKED)
    assert links == {} and unpicked == {"D000091"}


def test_merge_keeps_review_result_and_manual_rows() -> None:
    links, _ = collect_links([make_item("D000091", DIPYRIDAMOLE_MIX)], UNLINKED)
    rows = to_csv_rows(links, UNLINKED)
    reviewed = rows[0] | {"review_status": "APPROVED", "note": "확인", "item_count": "0"}
    manual = rows[0] | {"mtral_code": "M7", "source": "NAME_SEARCH"}
    stale = rows[0] | {"mtral_code": "M8"}   # 검수하지 않았고 원본에서 사라진 행
    merged = merge_reviewed(rows, [reviewed, manual, stale])
    assert [(r["mtral_code"], r["review_status"], r["note"], r["item_count"]) for r in merged] == [
        ("M050305", "APPROVED", "확인", "1"),
        ("M7", "PENDING", "", "1"),
    ]


def test_newline_in_item_name_is_removed() -> None:
    item = make_item("D001743", "[M1]피네레논") | {"ITEM_NAME": "약1\r\n(수출용)"}
    (row,) = to_csv_rows(collect_links([item], UNLINKED)[0], UNLINKED)
    assert row["example_item"] == "약1 (수출용)"
