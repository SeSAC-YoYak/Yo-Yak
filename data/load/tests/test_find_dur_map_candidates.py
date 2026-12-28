from find_dur_map_candidates import Mtral, add_new_rows, find_candidates, select_targets

NAMES = {
    "D001365": "네투피탄트",
    "D001747": "포스네투피탄트",
    "D001751": "아픽사반",
    "D001456": "펜타미딘",
    "D000513": "펜타미딘",
}


def test_finds_every_mtral_code_with_the_name() -> None:
    mtrals = [
        Mtral("M253531", "아픽사반", 86, "약1"),
        Mtral("M283320", "아픽사반(미분화)", 8, "약2"),
        Mtral("M000001", "리바록사반", 5, "약3"),
    ]
    rows = find_candidates({"D001751": "아픽사반"}, mtrals, NAMES, [])
    assert [(r["mtral_code"], r["item_count"], r["review_status"], r["note"]) for r in rows] == [
        ("M253531", "86", "PENDING", "성분명이 같음"),
        ("M283320", "8", "PENDING", "성분명이 같음"),
    ]


def test_note_warns_when_another_ingredient_name_is_closer() -> None:
    mtrals = [Mtral("M283221", "포스네투피탄트염화물염산염", 1, "약1")]
    targets = {code: NAMES[code] for code in ("D001365", "D001747")}
    rows = find_candidates(targets, mtrals, NAMES, [])
    assert [(r["ingredient_code"], r["note"]) for r in rows] == [
        ("D001365", "성분명이 이름 앞부분이 아님; 이름이 더 가까운 성분: D001747 포스네투피탄트"),
        ("D001747", ""),
    ]


def test_note_warns_when_mtral_code_is_already_linked() -> None:
    mtrals = [Mtral("M261497", "펜타미딘이세티온산염", 1, "약1")]
    (row,) = find_candidates({"D001456": "펜타미딘"}, mtrals, NAMES, [("D000513", "M261497")])
    assert row["note"] == "이미 D000513에 연결된 M코드"


def test_linked_ingredient_skips_mtral_codes_of_other_ingredients() -> None:
    names = {"D000469": "오메프라졸", "D000153": "에스오메프라졸"}
    mtrals = [
        Mtral("M1", "오메프라졸", 9, "약1"),                 # 이미 이 성분에 연결됨
        Mtral("M2", "오메프라졸 장용성과립", 5, "약2"),
        Mtral("M3", "에스오메프라졸나트륨", 3, "약3"),         # 다른 성분에 연결됨
        Mtral("M4", "오메프라졸마그네슘", 2, "약4"),          # 다른 성분에 연결됐지만 이름 앞부분이 같음
    ]
    map_rows = [("D000469", "M1"), ("D000153", "M3"), ("D000999", "M4")]
    rows = find_candidates({"D000469": "오메프라졸"}, mtrals, names, map_rows)
    assert [(r["mtral_code"], r["note"]) for r in rows] == [
        ("M2", "성분명이 같음"),
        ("M4", "이미 D000999에 연결된 M코드"),
    ]


def test_note_warns_when_name_is_not_a_prefix() -> None:
    (row,) = find_candidates({"D000155": "에페드린"}, [Mtral("M1", "dl-메틸에페드린염산염", 220, "약1")], NAMES, [])
    assert row["note"] == "성분명이 이름 앞부분이 아님"


def test_add_new_rows_fills_only_empty_note_of_pending_row() -> None:
    (new,) = find_candidates({"D001751": "아픽사반"}, [Mtral("M253531", "아픽사반", 86, "약1")], NAMES, [])
    assert add_new_rows([new | {"note": ""}], [new]) == [new]
    written = new | {"note": "확인 중"}
    assert add_new_rows([written], [new]) == [written]


def test_add_new_rows_keeps_existing_rows() -> None:
    (candidate,) = find_candidates({"D001751": "아픽사반"}, [Mtral("M253531", "아픽사반", 86, "약1")], NAMES, [])
    reviewed = candidate | {"review_status": "APPROVED", "note": "확인"}
    other = candidate | {"ingredient_code": "D000001"}
    assert add_new_rows([reviewed], [candidate, other]) == [other, reviewed]


def test_select_targets_keeps_contraindicated_ingredients_found_by_api() -> None:
    names = {"D1": "병용금기", "D2": "병용금기, API로 찾음", "D3": "그 밖", "D4": "그 밖, API로 찾음"}
    args = (names, {"D1", "D2"}, {"D1", "D2", "D3", "D4"}, {"D2", "D4"})
    assert list(select_targets(*args)) == ["D1", "D2"]
    assert list(select_targets(*args, include_all=True)) == ["D1", "D2", "D3"]
    assert list(select_targets(*args, extra_codes=["D4"])) == ["D1", "D2", "D4"]
