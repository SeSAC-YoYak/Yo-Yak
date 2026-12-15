""" 공공 데이터 포털 API를 페이지 단위로 받아 data/raw에 저장 """

import ast
import json
import logging
import math
import time
from pathlib import Path

import httpx

from config import SERVICE_KEY, mask_secret

log = logging.getLogger(__name__)
# httpx는 INFO 로그에 serviceKey가 든 전체 URL을 남기므로 경고 이상만 출력
logging.getLogger("httpx").setLevel(logging.WARNING)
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
    time.sleep(0.2)   
    return data


def extract_items(data: dict) -> list[dict]:
    """응답에서 품목 리스트를 꺼냄. API마다 items 모양이 달라 모두 처리"""
    items = data.get("body", {}).get("items") or []
    if isinstance(items, str):          
        items = ast.literal_eval(items)
    if isinstance(items, dict):         
        items = items.get("item", [])
    if isinstance(items, dict):
        items = [items]
    # DUR 성분정보는 [{"item": {...}}, ...]처럼 품목마다 한 겹 더 감싸서 줌
    return [x["item"] if isinstance(x, dict) and set(x) == {"item"} else x for x in items]


def probe(url: str, extra_params: dict | None = None) -> None:
    """1페이지만 받아 전체 건수와 첫 품목의 필드를 출력함 (저장하지 않음)."""
    data = fetch_page(url, 1, extra_params)
    items = extract_items(data)
    print(f"totalCount={data['body'].get('totalCount')}, 1페이지 {len(items)}건")
    if items:
        for key, value in items[0].items():
            print(f"  {key}: {str(value)[:60]!r}")   