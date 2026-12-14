import csv
import re

import pytest
from config import MAPPING_DIR
from normalize import normalize_drug_name

with open(MAPPING_DIR / "drug_name_normalization_tests.csv", encoding="utf-8-sig") as f:
    CASES = [(r["envelope_text"], r["normalized"]) for r in csv.DictReader(f)]

@pytest.mark.parametrize("text,expected", CASES)
def test_normalize(text: str, expected: str) -> None:
    assert normalize_drug_name(text) == expected

# 시드 약 5개: seed_test_prereq.sql의 (item_seq, item_name, item_name_norm)을 그대로 읽어 비교한다.
# 적재한 item_name_norm이 시드와 달라지면 시연 데이터 대조가 어긋나므로 같은 값이어야 한다.
SEED_SQL = MAPPING_DIR.parents[1] / "seed" / "seed_test_prereq.sql"
SEED_DRUGS = re.findall(
    r"\('(\d{9})','([^']+)','([^']+)','(?:ETC|OTC)'",
    SEED_SQL.read_text(encoding="utf-8"),
)


def test_seed_drugs_loaded() -> None:
    assert len(SEED_DRUGS) == 5


@pytest.mark.parametrize(
    "item_name,expected",
    [(name, norm) for _, name, norm in SEED_DRUGS],
    ids=[item_seq for item_seq, _, _ in SEED_DRUGS],   # 실패 시 어떤 품목인지 item_seq로 표시
)
def test_seed_drug(item_name: str, expected: str) -> None:
    assert normalize_drug_name(item_name) == expected