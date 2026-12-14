""" 공공 데이터 포털 API를 페이지 단위로 받아 data/raw에 저장 """

import json
import logging
import math
import time
from pathlib import Path

import httpx

from config import SERVICE_KEY, mask_secret

log = logging.getLogger(__name__)
NUM_OF_ROWS = 100
MAX_RETRY = 3


def fetch_page(url: str, page_no: int, extra_params: dict | None = None) -> dict:
    params = {"serviceKey": SERVICE_KEY, "pageNo": page_no, "numOfRows": NUM_OF_ROWS, "type": "json"}
    params.update(extra_params or {})
    for attempt in range(1, MAX_RETRY + 1):
        try:
            res = httpx.get(url, params=params, timeout=30)
            res.raise_for_status()
            return res.json()   # 키 오류면 XML이 와서 여기서 실패함 → 재시도 후 예외
        except (httpx.HTTPError, ValueError) as e:
            log.warning("호출 실패 page=%d attempt=%d: %s", page_no, attempt, mask_secret(str(e)))
            time.sleep(2 * attempt)
    raise RuntimeError(f"{page_no}페이지를 받지 못했습니다")


def fetch_all(url: str, out_dir: Path, extra_params: dict | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    first = _load_or_fetch(url, out_dir, 1, extra_params)
    total = int(first["body"]["totalCount"])
    pages = math.ceil(total / NUM_OF_ROWS)
    log.info("%s: 전체 %d건, %d페이지", out_dir.name, total, pages)
    for page_no in range(2, pages + 1):
        _load_or_fetch(url, out_dir, page_no, extra_params)


def _load_or_fetch(url: str, out_dir: Path, page_no: int, extra_params: dict | None) -> dict:
    path = out_dir / f"page_{page_no:04d}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = fetch_page(url, page_no, extra_params)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.2)   # 서버 부담 줄이기
    return data