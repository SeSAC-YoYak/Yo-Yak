"""DUR 품목정보에서 D코드 ↔ M코드 쌍을 뽑아 보완 연결 CSV를 만든다 (이슈 #102).

data/load 폴더에서 실행 (fetch_dur.py·fetch_dur_product.py를 먼저 실행. DB는 필요 없음):
    python build_dur_map.py            # data/mapping/tables/dur_ingredient_map_extra.csv 쓰기
    python build_dur_map.py --dry-run  # 쓰지 않고 건수만 확인

DUR 성분정보에 없는 연결만 뽑는다. 약 한 행의 주성분(MAIN_INGR)을 보고 연결을 고른다.
    SINGLE  주성분이 하나인 약. 그 M코드가 곧 이 D코드의 성분이다         → review_status AUTO
    MIX     주성분이 여럿인 약. 성분명이 들어맞는 M코드를 이름으로 고른다   → review_status PENDING (사람이 검수)
M코드가 이미 있는 D코드도 염·수화물 표기가 다른 M코드가 빠져 있을 수 있어 함께 본다. 이때는 SINGLE만 쓴다.
단일 성분 약에서 찾았어도 다음은 PENDING으로 두고 note에 이유를 적는다.
    - M코드가 이미 다른 D코드에 연결되어 있음
    - M코드가 이미 있는 D코드인데, 찾은 M코드의 이름에 여러 성분이 묶여 있음 (스트렙토키나제ㆍ스트렙토도르나제)
복합제에서 이름이 맞는 M코드가 없거나 여럿이면 고르지 않고 로그로 알린다.

사람이 검수해 APPROVED·REJECTED로 바꾼 행은 다시 실행해도 review_status와 note를 그대로 둔다.
원본에서 더 이상 나오지 않는 행도 검수했거나 손으로 넣은 행이면 지우지 않는다.
"""
import argparse
import csv
import logging
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from config import RAW_DIR
from fetch_dur_product import CONTRAINDICATION_DIR, TARGETS, find_unlinked
from load_drug import iter_items
from load_dur import EXTRA_MAP_PATH, build_rows

log = logging.getLogger(__name__)

FIELDS = [
    "ingredient_code", "ingredient_name", "mtral_code", "mtral_name",
    "source", "item_count", "example_item", "review_status", "note",
]
API_SOURCES = {"DUR_PRODUCT_SINGLE", "DUR_PRODUCT_MIX"}
REVIEWED = {"APPROVED", "REJECTED"}

MAIN_INGREDIENT = re.compile(r"\[(M\d+)\]([^\[]*)")   # [M050305]디피리다몰/[M040355]아스피린
BUNDLED_NAME = re.compile(r"[·ㆍ]")
NAME_NOISE = re.compile(r"[\s\-()·ㆍ,]")


@dataclass
class Link:
    """D코드 하나와 M코드 하나의 연결 근거. 약은 품목기준코드로 세어 같은 약이 여러 번 나와도 하나로 본다."""

    mtral_name: str
    single_items: dict[str, str] = field(default_factory=dict)   # 품목기준코드 → 품목명
    mix_items: dict[str, str] = field(default_factory=dict)


def parse_main_ingredients(text: str | None) -> dict[str, str]:
    """'[M050305]디피리다몰/[M040355]아스피린' → {'M050305': '디피리다몰', 'M040355': '아스피린'}."""
    return {code: name.strip(" /|,") for code, name in MAIN_INGREDIENT.findall(text or "")}


def normalize_name(name: str) -> str:
    return NAME_NOISE.sub("", name)


def pick_mtral(ingredient_name: str, mains: dict[str, str]) -> tuple[str, bool] | None:
    """약의 주성분 중 이 성분의 M코드를 고른다. (M코드, 단일 성분 약인지). 고를 수 없으면 None.

    복합제는 성분명이 든 M코드가 딱 하나일 때만 고른다 (디피리다몰 → 디피리다몰, 테노포비르 → 테노포비르디소프록실푸마르산염).
    """
    if len(mains) == 1:
        return next(iter(mains)), True
    wanted = normalize_name(ingredient_name)
    matched = [code for code, name in mains.items() if wanted in normalize_name(name)]
    return (matched[0], False) if len(matched) == 1 else None


def iter_evidence(items: Iterable[dict]) -> Iterator[tuple[str, str, str, dict[str, str]]]:
    """품목정보 행에서 (D코드, 품목기준코드, 품목명, 주성분)을 꺼낸다. 병용금기는 상대 약(MIXTURE_*)도 꺼낸다."""
    for item in items:
        for prefix in ("", "MIXTURE_"):
            code = item.get(f"{prefix}INGR_CODE")
            mains = parse_main_ingredients(item.get(f"{prefix}MAIN_INGR"))
            if code and mains:
                yield code, item[f"{prefix}ITEM_SEQ"], item[f"{prefix}ITEM_NAME"], mains


def collect_links(
    items: Iterable[dict], targets: dict[str, str]
) -> tuple[dict[tuple[str, str], Link], set[str]]:
    """대상 성분 {D코드: 이름}의 연결 {(D코드, M코드): 근거}와, 약은 있지만 M코드를 고르지 못한 D코드를 돌려준다."""
    links: dict[tuple[str, str], Link] = {}
    seen: set[str] = set()
    for code, item_seq, item_name, mains in iter_evidence(items):
        if code not in targets:
            continue
        seen.add(code)
        picked = pick_mtral(targets[code], mains)
        if picked is None:
            continue
        mtral_code, is_single = picked
        link = links.setdefault((code, mtral_code), Link(mains[mtral_code]))
        # 품목명에 줄바꿈이 든 약이 있어 CSV가 한 행에 한 줄이 되게 공백을 정리한다
        (link.single_items if is_single else link.mix_items)[item_seq] = " ".join(item_name.split())
    return links, seen - {code for code, _ in links}


def select_new_links(
    links: dict[tuple[str, str], Link], map_rows: Iterable[tuple[str, str]]
) -> dict[tuple[str, str], Link]:
    """원본에 없는 연결만 남긴다. M코드가 이미 있는 D코드는 단일 성분 약으로 확인된 것만 쓴다."""
    known = set(map_rows)
    linked = {code for code, _ in known}
    return {
        key: link for key, link in links.items()
        if key not in known and (key[0] not in linked or link.single_items)
    }


def to_csv_rows(
    links: dict[tuple[str, str], Link], names: dict[str, str], map_rows: Iterable[tuple[str, str]] = ()
) -> list[dict[str, str]]:
    """연결 근거를 CSV 행으로 바꾼다. 단일 성분 약이 하나라도 있으면 그 약을 근거로 삼는다.

    map_rows는 DUR 성분정보에서 나온 기존 연결 (D코드, M코드)이다.
    """
    linked_codes = defaultdict(list)
    for code, mtral_code in map_rows:
        linked_codes[mtral_code].append(code)
    linked = {code for codes in linked_codes.values() for code in codes}
    rows = []
    for (code, mtral_code), link in sorted(links.items()):
        items = link.single_items or link.mix_items
        notes = []
        if others := linked_codes.get(mtral_code):
            notes.append(f"이미 {'·'.join(others)}에 연결된 M코드")
        if code in linked and BUNDLED_NAME.search(link.mtral_name):
            notes.append("여러 성분이 묶인 이름")
        rows.append({
            "ingredient_code": code,
            "ingredient_name": names[code],
            "mtral_code": mtral_code,
            "mtral_name": link.mtral_name,
            "source": "DUR_PRODUCT_SINGLE" if link.single_items else "DUR_PRODUCT_MIX",
            "item_count": str(len(items)),
            "example_item": items[min(items)],
            "review_status": "AUTO" if link.single_items and not notes else "PENDING",
            "note": "; ".join(notes),
        })
    return rows


def merge_reviewed(rows: list[dict[str, str]], existing: list[dict[str, str]]) -> list[dict[str, str]]:
    """기존 CSV의 검수 결과와 손으로 넣은 행을 새 행에 합친다."""
    merged = {(row["ingredient_code"], row["mtral_code"]): row for row in rows}
    for old in existing:
        key = (old["ingredient_code"], old["mtral_code"])
        if old["source"] not in API_SOURCES:
            merged[key] = old
        elif old["review_status"] in REVIEWED:
            kept = {"review_status": old["review_status"], "note": old["note"]}
            merged[key] = merged.get(key, old) | kept
    return [merged[key] for key in sorted(merged)]


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def iter_product_items() -> Iterator[dict]:
    """받아 둔 품목정보를 모두 읽는다. 안 받은 대상이 있으면 FileNotFoundError."""
    for _, folder in TARGETS.values():
        yield from iter_items(folder)
    folders = sorted(path for path in (RAW_DIR / CONTRAINDICATION_DIR).glob("D*") if path.is_dir())
    if not folders:
        raise FileNotFoundError(f"{CONTRAINDICATION_DIR}에 받은 파일이 없습니다. fetch를 먼저 실행하세요")
    for folder in folders:
        yield from iter_items(f"{CONTRAINDICATION_DIR}/{folder.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="DUR 성분 보완 연결 CSV 만들기")
    parser.add_argument("--dry-run", action="store_true", help="CSV를 쓰지 않고 건수만 확인")
    args = parser.parse_args()

    ingredient_rows, map_rows, rule_rows = build_rows()
    unlinked, contraindicated = find_unlinked(ingredient_rows, map_rows, rule_rows)
    names = {row[0]: row[1] for row in ingredient_rows}
    links, unpicked = collect_links(iter_product_items(), names)
    unpicked &= unlinked.keys()
    links = select_new_links(links, map_rows)
    rows = merge_reviewed(to_csv_rows(links, names, map_rows), read_csv(EXTRA_MAP_PATH))

    codes_by_status = defaultdict(set)
    for row in rows:
        codes_by_status[row["review_status"]].add(row["ingredient_code"])
    found = {row["ingredient_code"] for row in rows} & unlinked.keys()
    partial = [row for row in rows if row["ingredient_code"] not in unlinked]
    log.info("CSV 전체 %d행. M코드 없는 성분 %d개 중 %d개에서 연결을 찾음 (병용금기 %d개 중 %d개)",
             len(rows), len(unlinked), len(found),
             len(contraindicated), len(found & set(contraindicated)))
    log.info("M코드가 일부만 있던 성분 %d개에서 빠진 연결 %d행을 찾음",
             len({row["ingredient_code"] for row in partial}), len(partial))
    log.info("검수 상태별 성분 수: %s", {status: len(codes) for status, codes in sorted(codes_by_status.items())})
    if unpicked:
        log.warning("약은 있지만 M코드를 고르지 못한 성분 %d개: %s", len(unpicked),
                    ", ".join(f"{code} {unlinked[code]}" for code in sorted(unpicked)))
    if not args.dry_run:
        write_csv(EXTRA_MAP_PATH, rows)
        log.info("%s 저장", EXTRA_MAP_PATH.name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
