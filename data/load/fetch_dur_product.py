"""DUR 품목정보를 data/raw/dur_product_*/에 받음 (이슈 #102: M코드가 없는 D코드의 연결 보완용).

data/load 폴더에서 실행 (fetch_dur.py로 DUR 성분정보를 먼저 받아야 함. DB는 필요 없음):
    python fetch_dur_product.py                    # 6종 전체 + 병용금기는 M코드가 없는 성분만
    python fetch_dur_product.py age period         # 고른 것만
    python fetch_dur_product.py contraindication

병용금기는 전체가 약 79만 행이라 다 받지 않고, M코드가 없는 성분만 ingrCode로 골라 받는다.
상대 성분 필터(mixtureIngrCode)는 동작하지 않는다. 넣어도 전체 건수가 나온다 (12/24 확인).
이미 받은 페이지는 다시 받지 않는다. 새로 받으려면 폴더를 지우고 실행한다.
"""
import argparse
import json
import logging
import sys
from pathlib import Path

from api_client import extract_items, fetch_all
from config import RAW_DIR
from load_dur import build_rows

log = logging.getLogger(__name__)

BASE_URL = "https://apis.data.go.kr/1471000/DURPrdlstInfoService03"
CONTRAINDICATION = "contraindication"
CONTRAINDICATION_URL = f"{BASE_URL}/getUsjntTabooInfoList03"
CONTRAINDICATION_DIR = "dur_product_contraindication"   # 아래에 D코드마다 폴더 하나

# 이름: (오퍼레이션, 저장 폴더). 건수는 12/24 확인값
TARGETS = {
    "age": ("getSpcifyAgrdeTabooInfoList03", "dur_product_age"),                 # 특정연령대금기 2,784
    "pregnancy": ("getPwnmTabooInfoList03", "dur_product_pregnancy"),            # 임부금기 16,110
    "capacity": ("getCpctyAtentInfoList03", "dur_product_capacity"),             # 용량주의 6,397
    "period": ("getMdctnPdAtentInfoList03", "dur_product_period"),               # 투여기간주의 525
    "elderly": ("getOdsnAtentInfoList03", "dur_product_elderly"),                # 노인주의 2,298
    "efficacy_dup": ("getEfcyDplctInfoList03", "dur_product_efficacy_dup"),      # 효능군중복 7,094
}


def find_unlinked(
    ingredient_rows: list[tuple], map_rows: list[tuple], rule_rows: list[tuple]
) -> tuple[dict[str, str], list[str]]:
    """load_dur.build_rows 결과에서 M코드가 없는 성분 {D코드: 이름}과, 그중 병용금기에 나오는 D코드를 찾는다."""
    linked = {code for code, _ in map_rows}
    unlinked = {row[0]: row[1] for row in ingredient_rows if row[0] not in linked}
    contraindicated = {
        code
        for rule_type, own, partner, *_ in rule_rows
        if rule_type == "CONTRAINDICATION"
        for code in (own, partner)
        if code in unlinked
    }
    return unlinked, sorted(contraindicated)


def count_missing(folder: Path) -> int:
    """받은 행 수가 totalCount보다 몇 개 모자란지. 호출 한도 초과 같은 오류 응답이 페이지로 저장된 것을 찾는다."""
    total = 0
    received = 0
    for path in sorted(folder.glob("page_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        total = max(total, int(data.get("body", {}).get("totalCount") or 0))
        received += len(extract_items(data))
    return total - received


def main() -> None:
    names = [*TARGETS, CONTRAINDICATION]
    parser = argparse.ArgumentParser(description="DUR 품목정보 수집")
    parser.add_argument("targets", nargs="*", choices=names, help="받을 대상 (생략하면 전부)")
    args = parser.parse_args()

    folders = []
    for name in args.targets or names:
        if name == CONTRAINDICATION:
            unlinked, codes = find_unlinked(*build_rows())
            log.info("M코드 없는 성분 %d개, 그중 병용금기 %d개", len(unlinked), len(codes))
            for code in codes:
                folder = RAW_DIR / CONTRAINDICATION_DIR / code
                fetch_all(CONTRAINDICATION_URL, folder, {"ingrCode": code})
                folders.append(folder)
        else:
            operation, folder_name = TARGETS[name]
            fetch_all(f"{BASE_URL}/{operation}", RAW_DIR / folder_name)
            folders.append(RAW_DIR / folder_name)

    incomplete = {folder.name: missing for folder in folders if (missing := count_missing(folder))}
    if incomplete:
        log.error("받은 행 수가 전체 건수와 다릅니다. 폴더를 지우고 다시 받으세요: %s", incomplete)
        sys.exit(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
