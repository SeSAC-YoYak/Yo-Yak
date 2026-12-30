"""일반의약품 용법 글을 읽어 drug_dosage_limit에 적재 (이슈 #88).

허가 용법(drug.usage_doc)을 먼저 읽고, 읽지 못한 약만 e약은요(drug_easy_info.use_method)로 채운다.
e약은요 값은 허가 용법과 하루 횟수·나이가 같을 때만 쓴다. limit_source는 하루 최대가 글에 있으면 EASY_DOC,
없어서 1회 최대량 × 하루 최대 횟수로 계산했으면 EASY_CALCULATED로 남긴다.
둘 다 읽지 못하면 LLM으로 뽑아 사람이 승인한 용법(dosage_usage_reviewed.csv)을 쓴다.
확실히 읽지 못한 약과 바르는 약은 저장하지 않는다 → DRG-02에 용법 범위가 없어 등록할 수 없다.

data/load 폴더에서 실행 (load_drug.py를 먼저 실행해야 함):
    python load_dosage_limit.py --dry-run  # DB를 읽기만 하고 건수와 저장하지 않은 이유 확인
    python load_dosage_limit.py            # 한 트랜잭션에서 지우고 다시 넣음 → 여러 번 실행해도 같은 결과
"""
import argparse
import logging
import re
import sys
from collections import Counter
from dataclasses import astuple, replace

import psycopg

from config import DATABASE_URL
from dosage_limit import CALCULATED, UD_DOC, DosageLimit, ParseResult, normalize_usage, parse_usage
from reviewed_dosage import ReviewedUsages, read_rows

log = logging.getLogger(__name__)

EASY_DOC = "EASY_DOC"
EASY_CALCULATED = "EASY_CALCULATED"
# parse_usage가 붙인 근거 → e약은요에서 읽었을 때의 근거
EASY_SOURCES = {UD_DOC: EASY_DOC, CALCULATED: EASY_CALCULATED}

# 허가 상태가 '정상'인 일반의약품만 (이슈 #88)
SOURCE_SQL = """
SELECT d.item_seq, d.item_name, d.usage_doc, e.use_method, d.material_name
FROM drug d LEFT JOIN drug_easy_info e USING (item_seq)
WHERE d.etc_otc = 'OTC' AND d.permit_status = '정상'
ORDER BY d.item_seq
"""
INSERT_SQL = """
INSERT INTO drug_dosage_limit (item_seq, age_from, age_to, dose_min, dose_max, dose_unit, freq_min, freq_max,
                               daily_max, daily_max_unit, limit_source, source_text)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

_FREQUENCY = re.compile(r"(?:1\s*일|하루|매일)(?:\s*에)?\s*(?:최대\s*)?(\d+)\s*(?:회|번)?(?:~(\d+))?\s*(?:회|번)")
_AGE = re.compile(r"(\d+)\s*(세|개월)")
_KIDNEY = re.compile(r"신장|신부전|신기능")
_CAPSULE = re.compile(r"캡슐|캅셀|캎셀|캅슐")
_TABLET = re.compile(r"정(?=\d|$|[a-z%.]|\s)", re.IGNORECASE)
_NOT_COUNTED = re.compile(r"시럽|액(?=\d|$|\s)|현탁|과립|산(?=\d|$|\s)")


def _frequencies(text: str) -> set[tuple[int, int]]:
    return {(int(low), int(high or low)) for low, high in _FREQUENCY.findall(text)}


def easy_matches_permit(permit: str | None, easy: str | None) -> bool:
    """두 글에 나온 하루 횟수와 나이 숫자가 모두 같은지. 허가 용법에 횟수가 없으면 비교할 수 없어 False.

    신장이 나쁜 환자의 용량이 허가 용법에만 있어도 False (알레스타정120밀리그램: 신부전 환자는 절반).
    """
    permit, easy = normalize_usage(permit or ""), normalize_usage(easy or "")
    if _KIDNEY.search(permit) and not _KIDNEY.search(easy):
        return False
    frequencies = _frequencies(permit)
    return bool(frequencies) and frequencies == _frequencies(easy) and set(_AGE.findall(permit)) == set(_AGE.findall(easy))


def unit_matches_name(item_name: str, unit: str) -> bool:
    """제품명의 제형과 단위가 어긋나지 않는지. '엘코프캡슐'의 e약은요에 '1회 1정'으로 적힌 경우를 거른다."""
    name = re.sub(r"\(.*", "", item_name).strip()
    if _CAPSULE.search(name):
        return unit not in ("정", "mL")
    if _NOT_COUNTED.search(name):
        return unit not in ("정", "캡슐")
    if _TABLET.search(name):
        return unit not in ("캡슐", "mL")
    return True


def choose_limits(item_name: str, usage_doc: str | None, use_method: str | None) -> ParseResult:
    """약 하나의 용법 범위. 저장하지 않을 약은 limits가 비어 있고 reason에 이유가 있다."""
    result = parse_usage(usage_doc)
    if not result.limits:
        easy = parse_usage(use_method)
        if not easy.limits:
            return result
        if not easy_matches_permit(usage_doc, use_method):
            return ParseResult(reason="e약은요가 허가 용법과 맞지 않음")
        result = ParseResult(limits=tuple(replace(limit, limit_source=EASY_SOURCES[limit.limit_source]) for limit in easy.limits))
    if not all(unit_matches_name(item_name, limit.dose_unit) for limit in result.limits):
        return ParseResult(reason="제품명의 제형과 단위가 다름")
    return result


def choose_reviewed(item_name: str, usage_doc: str | None, material_name: str | None, reviewed: ReviewedUsages) -> tuple[DosageLimit, ...]:
    """사람이 승인한 용법. 제품명의 제형과 단위가 다르면 쓰지 않는다."""
    limits = reviewed.find(usage_doc, material_name)
    return limits if all(unit_matches_name(item_name, limit.dose_unit) for limit in limits) else ()


def build_rows(drugs: list[tuple], reviewed: ReviewedUsages | None = None) -> tuple[list[tuple], Counter]:
    """(item_seq, item_name, usage_doc, use_method, material_name) 목록 → 저장할 행, 저장하지 않은 이유별 약 수."""
    reviewed = reviewed or ReviewedUsages([])
    rows: list[tuple] = []
    skipped: Counter = Counter()
    for item_seq, item_name, usage_doc, use_method, material_name in drugs:
        result = choose_limits(item_name, usage_doc, use_method)
        if not result.limits and (limits := choose_reviewed(item_name, usage_doc, material_name, reviewed)):
            result = ParseResult(limits=limits)
        if not result.limits:
            # '모르는 말' 뒤의 글은 약마다 달라 이유로 묶이지 않는다
            skipped[(result.reason or "").split(":")[0]] += 1
        rows.extend(to_row(item_seq, limit) for limit in result.limits)
    return rows, skipped


def to_row(item_seq: str, limit: DosageLimit) -> tuple:
    return (item_seq, *astuple(limit))


def log_summary(drugs: list[tuple], rows: list[tuple], skipped: Counter) -> None:
    saved = {row[0]: row[10] for row in rows}
    easy = sum(source in EASY_SOURCES.values() for source in saved.values())
    log.info("정상 일반의약품 %d개 중 %d개 읽음 (허가 용법 %d, e약은요 %d)", len(drugs), len(saved), len(saved) - easy, easy)
    log.info("저장할 행 %d개, 근거별 %s", len(rows), dict(Counter(row[10] for row in rows)))
    for reason, count in skipped.most_common():
        log.info("저장하지 않음 %d개: %s", count, reason)


def run(dry_run: bool) -> int:
    reviewed = ReviewedUsages(read_rows())
    log.info("사람이 승인한 용법 글 %d개", len(reviewed))
    with psycopg.connect(DATABASE_URL) as conn:
        if dry_run:
            conn.read_only = True
        drugs = conn.execute(SOURCE_SQL).fetchall()
        rows, skipped = build_rows(drugs, reviewed)
        log_summary(drugs, rows, skipped)
        if not rows:
            log.error("저장할 행이 없어 DB를 바꾸지 않음. load_drug.py를 먼저 실행했는지, DATABASE_URL이 맞는지 확인")
            return 1
        if dry_run:
            return 0
        # 여기서 실패하면 with 블록이 되돌리므로 이전 행이 남는다
        conn.execute("DELETE FROM drug_dosage_limit")
        with conn.cursor() as cur:
            cur.executemany(INSERT_SQL, rows)
        log.info("drug_dosage_limit %d건 적재", len(rows))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="일반의약품 용법 범위 적재")
    parser.add_argument("--dry-run", action="store_true", help="DB에 쓰지 않고 건수만 확인")
    sys.exit(run(parser.parse_args().dry_run))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
