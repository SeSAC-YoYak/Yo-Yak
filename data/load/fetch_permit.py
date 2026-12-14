"""의약품 제품 허가정보(목록·상세·주성분)를 data/raw/permit_*/에 받음.

data/load 폴더에서 실행:
    python fetch_permit.py                    # 목록 → 상세 → 주성분 순서로 전부
    python fetch_permit.py detail             # 상세만
    python fetch_permit.py ingredient --probe # 주성분 1페이지 필드만 확인
"""
import argparse
import logging

from api_client import fetch_all, probe
from config import RAW_DIR

BASE_URL = "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08"

# 이름: (오퍼레이션, 저장 폴더)
TARGETS = {
    "list": ("getDrugPrdtPrmsnInq08", "permit_list"),             # 목록: EDI_CODE
    "detail": ("getDrugPrdtPrmsnDtlInq08", "permit_detail"),      # 상세: ETC_OTC_CODE·ATC_CODE·MATERIAL_NAME
    "ingredient": ("getDrugPrdtMcpnDtlInq08", "permit_ingredient"),  # 주성분: MTRAL_CODE·함량
}


def main() -> None:
    parser = argparse.ArgumentParser(description="허가정보 수집")
    # default에 리스트를 주면 argparse가 리스트 통째로 choices 검사를 해서 오류가 남 → 생략 시 빈 리스트로 받고 아래에서 채움
    parser.add_argument("targets", nargs="*", choices=list(TARGETS),
                        help="받을 대상 (생략하면 전부)")
    parser.add_argument("--probe", action="store_true", help="1페이지만 받아 필드 확인")
    args = parser.parse_args()
    targets = args.targets or list(TARGETS)

    for name in targets:
        operation, folder = TARGETS[name]
        url = f"{BASE_URL}/{operation}"
        if args.probe:
            print(f"== {name} ==")
            probe(url)
        else:
            fetch_all(url, RAW_DIR / folder)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()