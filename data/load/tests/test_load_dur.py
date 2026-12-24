from pathlib import Path

import pytest

from load_dur import merge_extra_map, read_extra_map

HEADER = "ingredient_code,mtral_code,review_status\n"


def write_map(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "extra.csv"
    path.write_text(HEADER + "".join(f"{line}\n" for line in lines), encoding="utf-8")
    return path


def test_read_extra_map_loads_only_auto_and_approved(tmp_path: Path) -> None:
    path = write_map(tmp_path, "D1,M1,AUTO", "D2,M2,APPROVED", "D3,M3,PENDING", "D4,M4,REJECTED")
    assert read_extra_map(path) == [("D1", "M1"), ("D2", "M2")]


@pytest.mark.parametrize("line", ["D1,M1,approved", "D1,M1,", "D1,X1,AUTO", ",M1,PENDING"])
def test_read_extra_map_rejects_bad_row(tmp_path: Path, line: str) -> None:
    with pytest.raises(ValueError, match="3행"):
        read_extra_map(write_map(tmp_path, "D1,M9,AUTO", line))


def test_repository_extra_map_is_valid() -> None:
    # 검수하면서 CSV를 손으로 고치므로 저장된 파일도 확인한다
    rows = read_extra_map()
    assert rows and len(rows) == len(set(rows))


def test_merge_extra_map_removes_duplicates_and_unknown_codes(caplog: pytest.LogCaptureFixture) -> None:
    merged = merge_extra_map([("D2", "M2")], [("D1", "M1"), ("D2", "M2"), ("D9", "M9")], {"D1", "D2"})
    assert merged == [("D1", "M1"), ("D2", "M2")]
    assert "D9" in caplog.text
