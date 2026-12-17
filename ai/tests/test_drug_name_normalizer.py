"""AI 서버의 약 이름 정규화가 drug.item_name_norm을 만든 규칙과 같은지 확인한다 (DB 없이)."""

import csv
import os
import re
import subprocess
import sys

import pytest

from app.services.drug_name_normalizer import DATA_DIR, MAPPING_DIR, normalize_drug_name

AI_DIR = DATA_DIR.parent / "ai"

with open(MAPPING_DIR / "drug_name_normalization_tests.csv", encoding="utf-8-sig") as f:
    ENVELOPE_CASES = [
        (row["envelope_text"], row["normalized"]) for row in csv.DictReader(f)
    ]

# 시드 약의 (item_name, item_name_norm). DB에 들어가는 값과 같아야 한다
SEED_DRUGS = re.findall(
    r"\('\d{9}','([^']+)','([^']+)','(?:ETC|OTC)'",
    (DATA_DIR / "seed" / "seed_test_prereq.sql").read_text(encoding="utf-8"),
)


def run_python(code: str) -> str:
    """다른 테스트의 import 영향을 받지 않게 새 파이썬에서 실행한다."""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=AI_DIR,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def test_cases_are_loaded() -> None:
    assert len(ENVELOPE_CASES) >= 48
    assert len(SEED_DRUGS) == 5


@pytest.mark.parametrize(("text", "expected"), ENVELOPE_CASES)
def test_envelope_text(text: str, expected: str) -> None:
    assert normalize_drug_name(text) == expected


@pytest.mark.parametrize(("item_name", "expected"), SEED_DRUGS)
def test_seed_drug_matches_db_value(item_name: str, expected: str) -> None:
    assert normalize_drug_name(item_name) == expected


def test_import_does_not_change_environment() -> None:
    """루트 .env가 환경변수로 올라오면 ai/.env 설정(OpenAI 키 등)을 덮을 수 있다."""
    code = (
        "import os; before = dict(os.environ); "
        "import app.services.drug_name_normalizer; print(dict(os.environ) == before)"
    )
    assert run_python(code) == "True"


def test_import_does_not_leave_config_module() -> None:
    code = (
        "import sys, app.services.drug_name_normalizer; print('config' in sys.modules)"
    )
    assert run_python(code) == "False"


def test_import_restores_existing_config_module() -> None:
    """data/load 스크립트가 ai 코드를 불러 쓸 때 그쪽 config가 바뀌면 안 된다."""
    code = (
        "import sys, types; mine = types.ModuleType('config'); sys.modules['config'] = mine; "
        "import app.services.drug_name_normalizer; print(sys.modules['config'] is mine)"
    )
    assert run_python(code) == "True"
