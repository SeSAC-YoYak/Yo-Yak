"""DUR 성분정보 7종을 data/raw/dur_*/에 받음.

data/load 폴더에서 실행:
    python fetch_dur.py                     # 7종 전부
    python fetch_dur.py age capacity        # 연령·용량만
    python fetch_dur.py contraindication --probe  # 병용금기 1페이지 필드만 확인

원본은 받은 그대로 저장한다. 병용금기만 다른 필드 이름(INGR_KOR_NAME, ORI 등)은 적재(load_dur.py)에서 맞춘다.
"""
import argparse
import logging

from api_client import fetch_all, probe
from config import RAW_DIR

# 서비스는 03, 오퍼레이션은 02 (03으로 부르면 "폐기됨" 응답, docs/data-validation.md)
BASE_URL = "https://apis.data.go.kr/1471000/DURIrdntInfoService03"

# 이름: (오퍼레이션, 저장 폴더). 건수는 12/15 확인값
TARGETS = {
    "contraindication": ("getUsjntTabooInfoList02", "dur_contraindication"),  # 병용금기 1,841
    "age": ("getSpcifyAgrdeTabooInfoList02", "dur_age"),                     # 특정연령대금기 260
    "pregnancy": ("getPwnmTabooInfoList02", "dur_pregnancy"),                # 임부금기 1,459
    "capacity": ("getCpctyAtentInfoList02", "dur_capacity"),                 # 용량주의 726
    "period": ("getMdctnPdAtentInfoList02", "dur_period"),                   # 투여기간주의 98
    "elderly": ("getOdsnAtentInfoList02", "dur_elderly"),                    # 노인주의 148
    "efficacy_dup": ("getEfcyDplctInfoList02", "dur_efficacy_dup"),          # 효능군중복 430
}


def main() -> None:
    parser = argparse.ArgumentParser(description="DUR 성분정보 수집")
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
