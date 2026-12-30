"""음주 주의 문장을 규칙으로 뽑아 사람이 검수할 표를 만든다 (이슈 #164, 약 서랍 경고 SAF-02·음주 질문 SAF-03).

data/load 폴더에서 실행 (load_drug.py를 먼저 실행해 drug·drug_easy_info가 채워져 있어야 함):
    python extract_alcohol_caution.py                       # → data/mapping/tables/alcohol_caution_reviewed.csv
    python extract_alcohol_caution.py --excluded 파일.csv    # 뽑지 않은 문장과 이유도 저장 (규칙 점검용, 커밋하지 않음)

DB는 읽기만 한다. drug_caution에는 넣지 않는다.
같은 문장을 쓰는 약을 한 줄로 묶는다. 다시 실행해도 review_status와 review_note는 sentence_id로 찾아 그대로 둔다.
"""
import argparse
import csv
import logging
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path

import psycopg

from alcohol_caution import SEARCH_WORDS, Found, find_sentences, has_content, sentence_id
from config import DATABASE_URL, MAPPING_DIR, ROOT_DIR

log = logging.getLogger(__name__)

CSV_PATH = MAPPING_DIR / "alcohol_caution_reviewed.csv"
SEED_SQL = ROOT_DIR / "data" / "seed" / "seed_test_prereq.sql"
FIELDS = [
    "sentence_id", "review_status", "review_note", "kind", "drug_count", "otc_count", "demo_items", "example_items",
    "source_fields", "heading", "sentence",
]
PENDING, APPROVED, REJECTED = "PENDING", "APPROVED", "REJECTED"
STATUSES = {PENDING, APPROVED, REJECTED}
EASY_FIELDS = ("atpn_warn", "atpn", "intrc")
WORKERS = 4

# 술 관련 낱말이 없는 긴 글은 앞부분만 받는다 (내용이 있는 글인지 확인용)
SELECT_SQL = """
SELECT d.item_seq, d.item_name, d.etc_otc, e.atpn_warn, e.atpn, e.intrc,
       CASE WHEN d.caution_doc LIKE ANY(%s) THEN d.caution_doc ELSE left(d.caution_doc, 300) END
FROM drug d LEFT JOIN drug_easy_info e USING (item_seq)
WHERE d.permit_status = '정상' AND abs(hashtext(d.item_seq)::bigint) %% %s = %s
"""


@dataclass
class DrugResult:
    item_seq: str
    item_name: str
    is_otc: bool
    is_checked: bool   # 주의사항 글이 하나라도 있으면 True
    found: list[tuple[str, Found]]   # (출처 칸, 문장)


@dataclass
class Group:
    first: Found
    drugs: dict[str, DrugResult] = field(default_factory=dict)
    sources: Counter = field(default_factory=Counter)


def read_drugs(part: int) -> list[DrugResult]:
    patterns = [f"%{word}%" for word in SEARCH_WORDS]
    results = []
    with psycopg.connect(DATABASE_URL) as conn:
        conn.read_only = True
        with conn.cursor(name="alcohol") as cur:
            cur.execute(SELECT_SQL, (patterns, WORKERS, part))
            for item_seq, name, etc_otc, *easy, caution_doc in cur:
                texts = [*zip(EASY_FIELDS, easy, strict=True), ("NB_DOC", caution_doc)]
                results.append(DrugResult(
                    item_seq, " ".join(name.split()), etc_otc == "OTC", any(has_content(text) for _, text in texts),
                    [(source, found) for source, text in texts for found in find_sentences(text)],
                ))
    return results


def group_sentences(drugs: list[DrugResult], extracted: bool = True) -> dict[str, Group]:
    groups: dict[str, Group] = {}
    for drug in sorted(drugs, key=lambda d: d.item_seq):
        for source, found in drug.found:
            if (found.kind is not None) != extracted:
                continue
            group = groups.setdefault(sentence_id(found.sentence, found.heading), Group(found))
            if group.first.is_joined and not found.is_joined:
                group.first = found   # 낱말 중간에서 줄이 바뀐 문장보다 온전한 원문을 보여 준다
            group.drugs[drug.item_seq] = drug
            group.sources[source] += 1
    return groups


def read_reviews(path: Path) -> dict[str, tuple[str, str]]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for line, row in enumerate(rows, start=2):
        if row["review_status"] not in STATUSES:
            raise ValueError(f"{path.name} {line}번째 줄: 알 수 없는 review_status {row['review_status']!r}")
    return {row["sentence_id"]: (row["review_status"], row["review_note"]) for row in rows}


def make_rows(groups: dict[str, Group], reviews: dict[str, tuple[str, str]], demo: set[str]) -> list[dict[str, object]]:
    """시연 약의 문장을 맨 앞에, 나머지는 약이 많은 순서로 둔다 (정책정의서 5번: 시연 약과 많이 쓰는 약부터 검수)."""
    rows = []
    for key, group in groups.items():
        status, note = reviews.get(key, (PENDING, ""))
        names = [f"{d.item_name}({d.item_seq})" for d in group.drugs.values()]
        rows.append({
            "sentence_id": key, "review_status": status, "review_note": note, "kind": group.first.kind or group.first.reason,
            "drug_count": len(group.drugs), "otc_count": sum(d.is_otc for d in group.drugs.values()),
            "demo_items": " / ".join(f"{d.item_name}({s})" for s, d in group.drugs.items() if s in demo),
            "example_items": " / ".join(names[:3]),
            "source_fields": " / ".join(f"{source} {count}" for source, count in group.sources.most_common()),
            "heading": group.first.heading, "sentence": group.first.sentence,
        })
    return sorted(rows, key=lambda r: (not r["demo_items"], -r["drug_count"], r["sentence_id"]))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def demo_item_seqs() -> set[str]:
    return set(re.findall(r"^\('(\d{9})'", SEED_SQL.read_text(encoding="utf-8"), flags=re.MULTILINE))


def log_summary(drugs: list[DrugResult], demo: set[str]) -> None:
    counts: dict[str, Counter] = defaultdict(Counter)
    for drug in drugs:
        has_sentence = any(found.kind for _, found in drug.found)
        state = "문장 있음" if has_sentence else "글은 있으나 문장 없음" if drug.is_checked else "글이 없어 확인 못 함"
        for scope in ("전체", "일반" if drug.is_otc else "전문"):
            counts[scope][state] += 1
        if drug.item_seq in demo:
            log.info("시연 약 %s: %s %s", drug.item_name, state, dict(Counter(f.kind or f.reason for _, f in drug.found)))
    for scope, counter in sorted(counts.items()):
        log.info("%s %d개: %s", scope, counter.total(), dict(counter))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--excluded", type=Path, help="뽑지 않은 문장을 저장할 CSV 경로")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    reviews = read_reviews(CSV_PATH)
    with ProcessPoolExecutor(WORKERS) as pool:
        drugs = list(chain.from_iterable(pool.map(read_drugs, range(WORKERS))))
    demo = demo_item_seqs()
    log_summary(drugs, demo)

    rows = make_rows(group_sentences(drugs), reviews, demo)
    if lost := {key for key, (status, _) in reviews.items() if status != PENDING} - {r["sentence_id"] for r in rows}:
        # 규칙이나 원문이 바뀌어 사라진 문장. 검수 결과를 말없이 지우지 않는다
        raise SystemExit(f"검수한 문장 {len(lost)}개가 이번 결과에 없어 저장하지 않았습니다: {', '.join(sorted(lost)[:5])}")
    write_csv(CSV_PATH, rows)
    log.info("검수표 %d줄 → %s", len(rows), CSV_PATH)
    if args.excluded:
        excluded = make_rows(group_sentences(drugs, extracted=False), {}, demo)
        write_csv(args.excluded, excluded)
        log.info("뽑지 않은 문장 %d줄 → %s", len(excluded), args.excluded)


if __name__ == "__main__":
    main()
