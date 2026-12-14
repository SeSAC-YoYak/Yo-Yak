"""적재한 drug 전체로 약봉투 표기 테스트(drug_name_normalization_tests.csv)의 이름 대조를 다시 확인한다.

판정은 mapping/scripts/build_names.py와 같다 (drug_name_normalization.yaml의 match 항목):
  1) 정규화 품목명이 질의로 시작하는 품목 → 2) 함량을 뗀 질의와 품목명이 같은 품목 → 3) pg_trgm similarity 1위
  - OK: 1위 후보가 기대 품목(1·2의 품목) 안에 있음 / MISS: 없음 / NO_EXPECTED: 기대 품목 자체가 DB에 없음
  - 자동 확정: 기대 품목이 1개이고 similarity >= 0.6이며 2위와 0.1 이상 차이 (그 외는 '이름 고침' 확인)

data/load 폴더에서 실행 (적재 후): python check_name_match.py
"""
import csv
import re
from collections import Counter

import psycopg

from config import DATABASE_URL, MAPPING_DIR
from normalize import normalize_drug_name

TESTS_CSV = MAPPING_DIR / "drug_name_normalization_tests.csv"
AUTO_ACCEPT_SIM = 0.6
AUTO_ACCEPT_GAP = 0.1


def main() -> None:
    with open(TESTS_CSV, encoding="utf-8-sig") as f:
        cases = [row["envelope_text"] for row in csv.DictReader(f)]

    statuses: Counter = Counter()
    auto_accepted = 0
    with psycopg.connect(DATABASE_URL) as conn:
        for text in cases:
            query = normalize_drug_name(text)
            brand = re.sub(r"\d+(\.\d+)?(mg|mcg|g|ml)?$", "", query)   # 함량 뗀 이름

            expected = [r[0] for r in conn.execute(
                "SELECT item_seq FROM drug WHERE starts_with(item_name_norm, %s) ORDER BY item_seq", (query,))]
            if not expected:
                expected = [r[0] for r in conn.execute(
                    "SELECT item_seq FROM drug WHERE item_name_norm = %s ORDER BY item_seq", (brand,))]

            scored = conn.execute(
                "SELECT item_seq, item_name, similarity(item_name_norm, %s) AS sim FROM drug "
                "ORDER BY sim DESC, item_seq LIMIT 2", (query,)).fetchall()
            top_seq = expected[0] if len(expected) == 1 else scored[0][0]
            top_name = conn.execute("SELECT item_name FROM drug WHERE item_seq = %s", (top_seq,)).fetchone()[0]
            top_sim, second_sim = scored[0][2], scored[1][2]

            if not expected:
                status = "NO_EXPECTED"
            else:
                status = "OK" if top_seq in expected else "MISS"
            is_auto = (len(expected) == 1 and top_seq == scored[0][0]
                       and top_sim >= AUTO_ACCEPT_SIM and top_sim - second_sim >= AUTO_ACCEPT_GAP)
            statuses[status] += 1
            auto_accepted += is_auto
            if status != "OK" or len(expected) > 1:
                print(f"{status:12} 기대 {len(expected):3}개  {text} → {top_name} ({top_sim:.2f})")

    print(f"\n전체 {len(cases)}건: {dict(statuses)}, 자동 확정 {auto_accepted}건")


if __name__ == "__main__":
    main()
