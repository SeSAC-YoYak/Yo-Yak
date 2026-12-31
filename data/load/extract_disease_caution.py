"""질환·수유 주의 문장을 규칙으로 뽑아 사람이 검수할 표를 만든다 (이슈 #184, 등록 전 안전 확인 SAF-01).

data/load 폴더에서 실행 (load_drug.py를 먼저 실행해 drug·drug_easy_info가 채워져 있어야 함):
    python extract_disease_caution.py                       # → data/mapping/tables/disease_caution_reviewed.csv
    python extract_disease_caution.py --excluded 파일.csv    # 뽑지 않은 문장과 이유도 저장 (규칙 점검용, 커밋하지 않음)

대상은 시연 약과 평가용 약봉투의 약이다. DB는 읽기만 한다. drug_caution에는 넣지 않는다.
한 문장에 질환이 여러 개면 질환마다 한 줄이다. 다시 실행해도 검수 결과는 sentence_id와 질환으로 찾아 그대로 둔다.
"""
import argparse
import csv
import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

from alcohol_caution import has_content, sentence_id
from config import DATABASE_URL, MAPPING_DIR
from disease_caution import LACTATION, TERMS, Found, find_cautions
from extract_alcohol_caution import EASY_FIELDS, PENDING, STATUSES, demo_item_seqs

log = logging.getLogger(__name__)

CSV_PATH = MAPPING_DIR / "disease_caution_reviewed.csv"
ENVELOPE_CSV = MAPPING_DIR / "eval_envelope_drugs.csv"
FIELDS = [
    "sentence_id", "caution_type", "disease_code", "review_status", "review_note", "kind", "word", "is_in_efficacy", "drug_count", "demo_items",
    "example_items", "source_fields", "heading", "sentence",
]

SELECT_SQL = """
SELECT d.item_seq, d.item_name, d.efficacy_doc, e.atpn_warn, e.atpn, e.intrc, d.caution_doc
FROM drug d LEFT JOIN drug_easy_info e USING (item_seq)
WHERE d.item_seq = ANY(%s) ORDER BY d.item_seq
"""

Key = tuple[str, str]   # (sentence_id, 질환 코드 또는 LACTATION)


@dataclass
class DrugResult:
    item_seq: str
    item_name: str
    efficacy: str
    is_checked: bool   # 주의사항 글이 하나라도 있으면 True
    found: list[tuple[str, Found]]   # (출처 칸, 문장)


@dataclass
class Group:
    first: Found
    drugs: dict[str, DrugResult] = field(default_factory=dict)
    sources: Counter = field(default_factory=Counter)


def read_drugs(item_seqs: set[str]) -> list[DrugResult]:
    results = []
    with psycopg.connect(DATABASE_URL) as conn:
        conn.read_only = True
        for item_seq, name, efficacy, *easy, caution_doc in conn.execute(SELECT_SQL, (sorted(item_seqs),)):
            texts = [*zip(EASY_FIELDS, easy, strict=True), ("NB_DOC", caution_doc)]
            results.append(DrugResult(
                item_seq, " ".join(name.split()), efficacy or "", any(has_content(text) for _, text in texts),
                [(source, found) for source, text in texts for found in find_cautions(text)],
            ))
    return results


def group_cautions(drugs: list[DrugResult], extracted: bool = True) -> dict[Key, Group]:
    groups: dict[Key, Group] = {}
    for drug in drugs:
        for source, found in drug.found:
            if (found.kind is not None) != extracted:
                continue
            group = groups.setdefault((sentence_id(found.sentence, found.heading), found.code), Group(found))
            if group.first.is_joined and not found.is_joined:
                group.first = found   # 낱말 중간에서 줄이 바뀐 문장보다 온전한 원문을 보여 준다
            group.drugs[drug.item_seq] = drug
            group.sources[source] += 1
    return groups


def read_reviews(path: Path) -> dict[Key, tuple[str, str]]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for line, row in enumerate(rows, start=2):
        if row["review_status"] not in STATUSES:
            raise ValueError(f"{path.name} {line}번째 줄: 알 수 없는 review_status {row['review_status']!r}")
    return {(row["sentence_id"], row["disease_code"] or LACTATION): (row["review_status"], row["review_note"]) for row in rows}


def make_rows(groups: dict[Key, Group], reviews: dict[Key, tuple[str, str]], demo: set[str]) -> list[dict[str, object]]:
    """시연 약의 문장을 맨 앞에, 나머지는 약이 많은 순서로 둔다. 같은 문장의 질환은 이어서 둔다."""
    rows = []
    for key, group in groups.items():
        status, note = reviews.get(key, (PENDING, ""))
        first, is_lactation = group.first, key[1] == LACTATION
        rows.append({
            "sentence_id": key[0], "caution_type": LACTATION if is_lactation else "DISEASE", "disease_code": "" if is_lactation else key[1],
            "review_status": status, "review_note": note, "kind": first.kind or first.reason, "word": first.word,
            # 약이 치료하는 질환이면 주의 문장이 아닐 수 있어 검수할 때 다시 본다
            "is_in_efficacy": "Y" if any(TERMS[key[1]].search(d.efficacy) for d in group.drugs.values()) else "",
            "drug_count": len(group.drugs), "demo_items": " / ".join(f"{d.item_name}({s})" for s, d in group.drugs.items() if s in demo),
            "example_items": " / ".join(f"{d.item_name}({d.item_seq})" for d in list(group.drugs.values())[:3]),
            "source_fields": " / ".join(f"{source} {count}" for source, count in group.sources.most_common()),
            "heading": first.heading, "sentence": first.sentence,
        })
    demo_ids = {r["sentence_id"] for r in rows if r["demo_items"]}
    counts = {r["sentence_id"]: 0 for r in rows}
    for r in rows:
        counts[r["sentence_id"]] = max(counts[r["sentence_id"]], r["drug_count"])
    codes = list(TERMS)
    return sorted(rows, key=lambda r: (r["sentence_id"] not in demo_ids, -counts[r["sentence_id"]], r["sentence_id"], codes.index(r["disease_code"] or LACTATION)))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def envelope_item_seqs() -> set[str]:
    with ENVELOPE_CSV.open(encoding="utf-8-sig", newline="") as f:
        return {row["item_seq"] for row in csv.DictReader(f)}


def log_summary(drugs: list[DrugResult]) -> None:
    states = Counter()
    for drug in drugs:
        counts = Counter(found.code for _, found in drug.found if found.kind)
        states["문장 있음" if counts else "글은 있으나 문장 없음" if drug.is_checked else "글이 없어 확인 못 함"] += 1
        log.info("%s(%s): %s", drug.item_name, drug.item_seq, dict(counts) or "없음")
    log.info("약 %d개: %s", len(drugs), dict(states))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--excluded", type=Path, help="뽑지 않은 문장을 저장할 CSV 경로")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    reviews = read_reviews(CSV_PATH)
    demo = demo_item_seqs()
    targets = demo | envelope_item_seqs()
    drugs = read_drugs(targets)
    if missing := targets - {d.item_seq for d in drugs}:
        raise SystemExit(f"DB에 없는 약이 있어 멈췄습니다: {', '.join(sorted(missing))}")
    log_summary(drugs)

    rows = make_rows(group_cautions(drugs), reviews, demo)
    keys = {(r["sentence_id"], r["disease_code"] or LACTATION) for r in rows}
    if lost := {key for key, (status, _) in reviews.items() if status != PENDING} - keys:
        # 규칙이나 원문이 바뀌어 사라진 문장. 검수 결과를 말없이 지우지 않는다
        raise SystemExit(f"검수한 {len(lost)}줄이 이번 결과에 없어 저장하지 않았습니다: {sorted(lost)[:5]}")
    write_csv(CSV_PATH, rows)
    log.info("검수표 %d줄, 문장 %d개 → %s", len(rows), len({r["sentence_id"] for r in rows}), CSV_PATH)
    if args.excluded:
        excluded = make_rows(group_cautions(drugs, extracted=False), {}, demo)
        write_csv(args.excluded, excluded)
        log.info("뽑지 않은 %d줄 → %s", len(excluded), args.excluded)


if __name__ == "__main__":
    main()
