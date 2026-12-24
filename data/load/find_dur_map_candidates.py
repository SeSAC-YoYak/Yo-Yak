"""DUR 품목정보로 찾지 못한 D코드 ↔ M코드 연결의 후보를 성분명으로 찾아 보완 연결 CSV에 더한다 (이슈 #102).

data/load 폴더에서 실행 (PostgreSQL에 load_drug.py 적재가 끝나 있고, build_dur_map.py를 먼저 실행해야 함):
    python find_dur_map_candidates.py                 # 병용금기 성분만 (M코드가 없거나 일부만 있는 성분. API로 찾은 성분도 포함)
    python find_dur_map_candidates.py --all           # 병용금기가 아니면서 M코드가 없는 성분도
    python find_dur_map_candidates.py --code D001420  # 이 성분도 (병용금기의 복합제 조건에만 나오는 성분 등)
    python find_dur_map_candidates.py --dry-run       # 쓰지 않고 건수만 확인

drug_ingredient의 성분명에 DUR 성분명이 들어 있으면 후보로 본다. 이름만 맞춘 것이라 모두 PENDING으로 넣고
사람이 검수한다. note에 검수할 때 볼 점을 적는다.
    성분명이 같음             (미분화)·과립 같은 표기만 다르다. 먼저 보면 빠르다
    성분명이 이름 앞부분이 아님  dl-메틸에페드린 ↔ 에페드린처럼 다른 성분일 수 있다. 황산수소클로피도그렐처럼 염이 앞에 온 것도 있다
    이름이 더 가까운 성분       포스네투피탄트 ↔ 네투피탄트처럼 그 D코드의 M코드일 수 있다
    이미 …에 연결된 M코드
M코드가 이미 있는 D코드에서는, 다른 D코드에 연결된 M코드이면서 성분명이 이름 앞부분도 아닌 후보를 뺀다
(에스오메프라졸 ↔ 오메프라졸). 그 M코드의 자리는 이미 정해져 있기 때문이다.
이미 CSV에 있는 행은 검수 여부와 관계없이 바꾸지 않는다. 여러 번 실행해도 결과가 같다.
"""
import argparse
import logging
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

import psycopg

from build_dur_map import API_SOURCES, normalize_name, read_csv, write_csv
from config import DATABASE_URL
from fetch_dur_product import find_unlinked
from load_dur import EXTRA_MAP_PATH, build_rows

log = logging.getLogger(__name__)

SOURCE = "DRUG_NAME"
# 성분은 같고 가공 형태만 적은 표기. 염·수화물은 여기 넣지 않는다
FORM_LABEL = re.compile(r"\((?:미분화|미세화|무정형|수출용)\)|(?:제피|장용성?)?(?:과립|펠렛)$")

# item_count는 허가 상태와 관계없이 센다. 그래프에 허가가 끝난 약도 있기 때문이다
MTRAL_SQL = """
SELECT i.mtral_code, min(i.ingredient_name), count(DISTINCT i.item_seq), min(d.item_name)
FROM drug_ingredient i
JOIN drug d USING (item_seq)
WHERE i.mtral_code IS NOT NULL AND i.ingredient_name IS NOT NULL
GROUP BY i.mtral_code
ORDER BY i.mtral_code
"""


@dataclass(frozen=True)
class Mtral:
    """drug_ingredient에 나오는 M코드 하나."""

    code: str
    name: str
    item_count: int
    example_item: str


def find_candidates(
    targets: dict[str, str],
    mtrals: Iterable[Mtral],
    ingredient_names: dict[str, str],
    map_rows: Iterable[tuple[str, str]],
) -> list[dict[str, str]]:
    """성분명이 들어 있는 M코드를 후보 행으로 만든다.

    targets는 찾을 성분 {D코드: 이름}, ingredient_names는 DUR 성분 전체 {D코드: 이름}, map_rows는 원본 연결이다.
    """
    linked_codes = defaultdict(list)
    for code, mtral_code in map_rows:
        linked_codes[mtral_code].append(code)
    linked = {code for codes in linked_codes.values() for code in codes}
    names = {code: normalize_name(name) for code, name in ingredient_names.items()}
    mtrals = list(mtrals)

    rows = []
    for code, name in sorted(targets.items()):
        wanted = normalize_name(name)
        for mtral in mtrals:
            mtral_name = normalize_name(mtral.name)
            others = linked_codes.get(mtral.code, [])
            if wanted not in mtral_name or code in others:
                continue
            is_prefix = mtral_name.startswith(wanted)
            if code in linked and others and not is_prefix:
                continue
            notes = []
            if normalize_name(FORM_LABEL.sub("", mtral.name.strip())) == wanted:
                notes.append("성분명이 같음")
            elif not is_prefix:
                notes.append("성분명이 이름 앞부분이 아님")
            # 포스네투피탄트 M코드는 네투피탄트가 아니라 포스네투피탄트 D코드의 것일 수 있다
            closer = [
                other for other, other_name in sorted(names.items())
                if other != code and other_name != wanted and wanted in other_name and other_name in mtral_name
            ]
            if closer:
                notes.append("이름이 더 가까운 성분: " + ", ".join(f"{c} {ingredient_names[c]}" for c in closer))
            if others:
                notes.append(f"이미 {'·'.join(others)}에 연결된 M코드")
            rows.append({
                "ingredient_code": code,
                "ingredient_name": name,
                "mtral_code": mtral.code,
                "mtral_name": mtral.name,
                "source": SOURCE,
                "item_count": str(mtral.item_count),
                "example_item": mtral.example_item,
                "review_status": "PENDING",
                "note": "; ".join(notes),
            })
    return rows


def select_targets(
    names: dict[str, str],
    contraindicated: Iterable[str],
    unlinked: Iterable[str],
    found_by_api: Iterable[str],
    extra_codes: Iterable[str] = (),
    include_all: bool = False,
) -> dict[str, str]:
    """후보를 찾을 성분 {D코드: 이름}을 고른다.

    병용금기 성분과 직접 지정한 성분은 API로 M코드를 찾았어도 넣는다. API에서 찾은 것이 일부일 수 있기 때문이다
    (코비시스타트: 이산화규소흡착코비시스타트만 찾고 코비시스타트이산화규소는 빠짐).
    나머지 성분(include_all)은 API로 찾은 것을 뺀다. 표기가 다른 M코드는 따로 본다 (이슈 #102의 2번).
    """
    codes = set(contraindicated) | set(extra_codes)
    if include_all:
        codes |= set(unlinked) - set(found_by_api)
    return {code: names[code] for code in sorted(codes)}


def add_new_rows(existing: list[dict[str, str]], candidates: list[dict[str, str]]) -> list[dict[str, str]]:
    """기존 행은 그대로 두고 없는 (D코드, M코드)만 더한다. 이름으로 찾은 검수 전 행의 빈 note만 채운다."""
    merged = {(row["ingredient_code"], row["mtral_code"]): row for row in candidates}
    for old in existing:
        key = (old["ingredient_code"], old["mtral_code"])
        if key in merged and old["source"] == SOURCE and old["review_status"] == "PENDING" and not old["note"]:
            old = old | {"note": merged[key]["note"]}
        merged[key] = old
    return [merged[key] for key in sorted(merged)]


def main() -> None:
    parser = argparse.ArgumentParser(description="성분명으로 M코드 후보를 찾아 보완 연결 CSV에 더하기")
    parser.add_argument("--all", action="store_true", help="병용금기가 아니면서 M코드가 없는 성분도 찾기")
    parser.add_argument("--code", action="append", default=[], metavar="D코드", help="더 찾을 성분 (여러 번 쓸 수 있음)")
    parser.add_argument("--dry-run", action="store_true", help="CSV를 쓰지 않고 건수만 확인")
    args = parser.parse_args()

    ingredient_rows, map_rows, rule_rows = build_rows()
    names = {row[0]: row[1] for row in ingredient_rows}
    if unknown := [code for code in args.code if code not in names]:
        parser.error(f"dur_ingredient에 없는 코드: {', '.join(unknown)}")
    unlinked, _ = find_unlinked(ingredient_rows, map_rows, rule_rows)
    existing = read_csv(EXTRA_MAP_PATH)
    found_by_api = {row["ingredient_code"] for row in existing if row["source"] in API_SOURCES}
    contraindicated = {
        code for rule_type, own, partner, *_ in rule_rows if rule_type == "CONTRAINDICATION" for code in (own, partner)
    }
    targets = select_targets(names, contraindicated, unlinked, found_by_api, args.code, args.all)

    with psycopg.connect(DATABASE_URL) as conn:
        mtrals = [Mtral(*row) for row in conn.execute(MTRAL_SQL)]
    if not mtrals:
        raise SystemExit("drug_ingredient가 비어 있습니다. load_drug.py를 먼저 실행하세요")

    candidates = find_candidates(targets, mtrals, names, map_rows)
    rows = add_new_rows(existing, candidates)
    found = {row["ingredient_code"] for row in candidates}
    log.info("대상 성분 %d개 중 %d개에서 후보 %d행, CSV에 새로 더한 행 %d",
             len(targets), len(found), len(candidates), len(rows) - len(existing))
    if missing := sorted((targets.keys() & unlinked.keys()) - found - found_by_api):
        log.warning("M코드도 후보도 없는 성분 %d개: %s", len(missing),
                    ", ".join(f"{code} {targets[code]}" for code in missing))
    if not args.dry_run:
        write_csv(EXTRA_MAP_PATH, rows)
        log.info("%s 저장", EXTRA_MAP_PATH.name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
