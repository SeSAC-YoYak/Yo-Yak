""" e약은요 (의약품 개요 정보) 전체를 data/raw/easy_drug/에 받기 
    data/load 폴더에서 실행 :
        python fetch_easy_drug.py   # 전체 수집
        python fetch_easy_drug.py --probe   # 1페이지만 먼저 확인
"""

import argparse
import logging

from api_client import fetch_all, probe
from config import RAW_DIR

URL = "https://apis.data.go.kr/1471000/DrbEasyDrugInfoService/getDrbEasyDrugList"
OUT_DIR = RAW_DIR / "easy_drug"


def main() -> None:
    parser = argparse.ArgumentParser(description="e약은요 수집")
    parser.add_argument("--probe", action="store_true", help="1페이지만 받아 필드 확인")
    args = parser.parse_args()

    if args.probe:
        probe(URL)
        return
    fetch_all(URL, OUT_DIR)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()