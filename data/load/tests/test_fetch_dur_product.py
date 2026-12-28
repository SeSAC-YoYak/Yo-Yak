import json
from pathlib import Path

from fetch_dur_product import count_missing, find_unlinked


def test_find_unlinked_includes_contraindication_partner() -> None:
    ingredients = [("D1", "가", None, None), ("D2", "나", None, None), ("D3", "다", None, None)]
    rules = [("CONTRAINDICATION", "D1", "D2", "SINGLE"), ("AGE", "D3", None, "SINGLE")]
    assert find_unlinked(ingredients, [("D1", "M1")], rules) == ({"D2": "나", "D3": "다"}, ["D2"])


def test_count_missing_finds_error_page(tmp_path: Path) -> None:
    good = {"body": {"totalCount": 2, "items": [{"A": 1}]}}
    (tmp_path / "page_0001.json").write_text(json.dumps(good))
    (tmp_path / "page_0002.json").write_text(json.dumps({"header": {"resultCode": "22"}}))
    assert count_missing(tmp_path) == 1
    (tmp_path / "page_0002.json").write_text(json.dumps(good))
    assert count_missing(tmp_path) == 0
