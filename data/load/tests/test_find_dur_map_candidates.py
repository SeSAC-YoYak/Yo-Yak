from find_dur_map_candidates import Mtral, add_new_rows, find_candidates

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
        ("M253531", "86", "PENDING", ""),
        ("M283320", "8", "PENDING", ""),
    ]


def test_note_warns_when_another_ingredient_name_is_closer() -> None:
    mtrals = [Mtral("M283221", "포스네투피탄트염화물염산염", 1, "약1")]
    targets = {code: NAMES[code] for code in ("D001365", "D001747")}
    rows = find_candidates(targets, mtrals, NAMES, [])
    assert [(r["ingredient_code"], r["note"]) for r in rows] == [
        ("D001365", "이름이 더 가까운 성분: D001747 포스네투피탄트"),
        ("D001747", ""),
    ]


def test_note_warns_when_mtral_code_is_already_linked() -> None:
    mtrals = [Mtral("M261497", "펜타미딘이세티온산염", 1, "약1")]
    (row,) = find_candidates({"D001456": "펜타미딘"}, mtrals, NAMES, [("D000513", "M261497")])
    assert row["note"] == "이미 D000513에 연결된 M코드"


def test_add_new_rows_keeps_existing_rows() -> None:
    (candidate,) = find_candidates({"D001751": "아픽사반"}, [Mtral("M253531", "아픽사반", 86, "약1")], NAMES, [])
    reviewed = candidate | {"review_status": "APPROVED", "note": "확인"}
    other = candidate | {"ingredient_code": "D000001"}
    assert add_new_rows([reviewed], [candidate, other]) == [other, reviewed]
