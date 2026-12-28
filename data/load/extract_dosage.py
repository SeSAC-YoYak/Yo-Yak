"""규칙으로 읽지 못한 먹는 일반의약품의 용법 글을 LLM으로 나눠 검수용 CSV에 더한다 (이슈 #88).

LLM이 뽑은 값은 바로 DB에 넣지 않는다. 코드로 원문과 맞춰 본 뒤 PENDING으로 저장하고,
사람이 원문과 비교해 APPROVED로 바꾼 글만 load_dosage_limit.py가 적재한다.
같은 용법 글을 쓰는 약이 많아 글 하나를 한 번만 검수한다.

data/load 폴더에서 실행 (저장소 루트에서 pip install -e ./ai, OpenAI 키는 ai/.env):
    python extract_dosage.py --dry-run          # OpenAI를 부르지 않고 대상 글만 확인
    python extract_dosage.py --limit 100        # 약이 많이 겹치는 글부터 100개. CSV에 이미 있는 글은 건너뜀
    python extract_dosage.py --item-seq 1983... # 특정 약의 글
    python extract_dosage.py --evaluate 60      # 규칙으로 읽은 글을 풀게 해 정확도 확인 (CSV는 바꾸지 않음)
"""
import argparse
import asyncio
import csv
import logging
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Literal

import psycopg
from app.clients.openai_client import close_openai_client, parse_structured
from app.core.exceptions import DependencyUnavailableError
from config import DATABASE_URL
from dosage_limit import DosageLimit, normalize_usage, parse_usage
from load_dosage_limit import SOURCE_SQL, choose_limits
from pydantic import BaseModel
from reviewed_dosage import (
    CSV_PATH,
    FIELDS,
    PENDING,
    SKIP,
    InvalidRow,
    count_from_interval,
    count_from_daily_max,
    read_rows,
    to_number,
    to_usage_limits,
    usage_id,
)

log = logging.getLogger(__name__)

MODEL = "gpt-6-luna"
PROMPT_PATH = Path(__file__).parent / "prompts" / "extract_usage.md"
TIMEOUT_SECONDS = 60.0
CONCURRENCY = 5

# 바르거나 넣는 약은 '1회 몇 정'으로 나타낼 수 없다
_NOT_ORAL_NAME = re.compile(
    r"크림|연고|로션|(?<!알마)겔(?!포스|정|현탁)|파스|패취|패치|플라스타|카타플라스마|점안|점이|점비|비액|나잘|스프레이|외용|질정|질좌|좌제|좌약"
    r"|가글|가그린|샴푸|네일|밴드|습포|소독|에탄올|과산화|거즈|치약|첩부|안연고|세정|관장|안약|에어로솔|에어로졸|스왑|껌|구강|트로키"
)
_ORAL_TEXT = re.compile(r"복용|경구|먹|마신|씹")
_NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?(?:/\d+)?")


class UsageRow(BaseModel):
    quotes: list[str]
    age_from: int | None
    age_to: int | None
    dose_min: str
    dose_max: str
    dose_unit: str
    ingredient: str | None
    freq_min: int | None
    freq_max: int | None
    interval_hours: int | None
    daily_max: str | None
    daily_max_unit: str | None


class UsageExtraction(BaseModel):
    """칸 순서대로 만들어지므로 reason을 맨 앞에 둔다."""

    reason: str
    skip_reason: Literal[
        "NONE", "BY_SYMPTOM", "BY_WEIGHT", "CHANGES_OVER_TIME", "SPECIAL_PATIENT",
        "SEVERAL_WAYS", "AGE_UNCLEAR", "NOT_ORAL", "NOT_STATED",
    ]
    rows: list[UsageRow]


def is_oral(item_name: str, usage_doc: str | None) -> bool:
    return not _NOT_ORAL_NAME.search(re.sub(r"\(.*", "", item_name)) and bool(_ORAL_TEXT.search(usage_doc or ""))


def _numbers(text: str) -> set[str]:
    return {str(to_number(found)) for found in _NUMBER.findall(normalize_usage(text)) if not re.search(r"/0+$", found)}


def _squeeze(text: str) -> str:
    return re.sub(r"\s+", "", normalize_usage(text))


def _has_amount(text: str, low: str, high: str, unit: str) -> bool:
    """'1~2정'처럼 숫자 바로 뒤에 단위가 붙어 있는지. 숫자만 보면 '1일 2회'의 2를 1회량으로 잘못 옮겨도 지나친다."""
    to_number(low), to_number(high)  # 숫자가 아니면 InvalidRow
    unit = re.escape(normalize_usage(unit))
    first, last = (rf"(?<![\d.,/]){re.escape(normalize_usage(value))}" for value in (low, high))
    amount = rf"{last}\s*{unit}" if low == high else rf"{first}\s*(?:{unit})?~{last}\s*{unit}"
    return bool(unit) and re.search(amount, text, re.IGNORECASE) is not None


def check_row(row: UsageRow, usage_doc: str) -> None:
    """값이 원문에 실제로 적혀 있는지. 아니면 InvalidRow."""
    if not row.quotes or any(not _squeeze(q) or _squeeze(q) not in _squeeze(usage_doc) for q in row.quotes):
        raise InvalidRow("근거 구절이 원문에 없음")
    quoted = normalize_usage(" ".join(row.quotes))
    found = _numbers(quoted)
    if not _has_amount(quoted, row.dose_min, row.dose_max, row.dose_unit):
        raise InvalidRow(f"1회량 {row.dose_min}~{row.dose_max}{row.dose_unit}이(가) 근거 구절에 없음")
    if row.daily_max is not None and not _has_amount(quoted, row.daily_max, row.daily_max, row.daily_max_unit or ""):
        raise InvalidRow(f"하루 최대 {row.daily_max}이(가) 근거 구절에 없음")
    if row.interval_hours is not None and str(row.interval_hours) not in found:
        raise InvalidRow("간격이 근거 구절에 없음")
    # '15세 미만' → 14, '30개월 이상' → 3, '24개월 미만' → 1
    months = {int(n) for n in re.findall(r"(\d+)\s*개월", normalize_usage(" ".join(row.quotes)))}
    for age, near, from_months in (
        (row.age_from, -1, {-(-n // 12) for n in months}), (row.age_to, 1, {n // 12 - 1 for n in months}),
    ):
        if age and not {str(age), str(age + near)} & found and age not in from_months:
            raise InvalidRow(f"나이 {age}이(가) 근거 구절에 없음")


def unused_numbers(rows: list[UsageRow], usage_doc: str) -> list[str]:
    """원문에는 있는데 어느 줄에도 쓰지 않은 숫자. 빠뜨린 나이나 조건이 있는지 검수할 때 본다."""
    used = {"1"}
    for row in rows:
        for value in (row.dose_min, row.dose_max, row.daily_max):
            if value is not None:
                used.add(str(to_number(value)))
        for number in (row.freq_min, row.freq_max, row.interval_hours):
            used.add(str(number))
        for age in (row.age_from, row.age_to):
            if age is not None:
                used |= {str(age), str(age - 1), str(age + 1)}
    return sorted(_numbers(usage_doc) - used, key=lambda n: (len(n), n))


def to_csv_rows(extraction: UsageExtraction, usage_doc: str, item_name: str, item_count: int) -> list[dict[str, str]]:
    """LLM 결과 → CSV 줄. 넣을 수 없거나 원문과 맞지 않으면 SKIP 한 줄."""
    base = dict.fromkeys(FIELDS, "") | {
        "usage_id": usage_id(usage_doc), "item_count": str(item_count), "example_item": item_name, "usage_text": usage_doc.strip(),
    }
    if extraction.skip_reason != "NONE" or not extraction.rows:
        reason = "NOT_STATED" if extraction.skip_reason == "NONE" else extraction.skip_reason
        return [base | {"review_status": SKIP, "skip_reason": reason}]
    try:
        rows = []
        for row in extraction.rows:
            check_row(row, usage_doc)
            freq_min, freq_max = row.freq_min, row.freq_max or row.freq_min
            notes = []
            if freq_max is None and row.interval_hours:
                freq_min, freq_max = count_from_interval(row.interval_hours, row.daily_max is not None)
                notes.append(f"횟수는 {row.interval_hours}시간 간격으로 계산")
            elif freq_max is None:
                freq_min, freq_max = count_from_daily_max(row.dose_min, row.dose_unit, row.daily_max, row.daily_max_unit)
                notes.append("횟수는 하루 최대로 계산")
            rows.append(base | {
                "age_from": "" if row.age_from is None else str(row.age_from),
                "age_to": "" if row.age_to is None else str(row.age_to),
                "dose_min": row.dose_min, "dose_max": row.dose_max, "dose_unit": row.dose_unit,
                "ingredient": row.ingredient or "",
                "freq_min": str(freq_min if freq_min is not None else freq_max), "freq_max": str(freq_max),
                "daily_max": row.daily_max or "", "daily_max_unit": row.daily_max_unit or "",
                "quote": " / ".join(row.quotes), "note": "; ".join(notes), "review_status": PENDING,
            })
        if extra := unused_numbers(extraction.rows, usage_doc):
            rows[0]["note"] = "; ".join(filter(None, [rows[0]["note"], f"쓰지 않은 숫자: {', '.join(extra)}"]))
        to_usage_limits(rows)  # 나이가 겹치거나 형식이 맞지 않는지
        return rows
    except InvalidRow as exc:
        return [base | {"review_status": SKIP, "skip_reason": "CHECK_FAILED", "note": str(exc)}]


async def extract(usage_doc: str, model: str) -> UsageExtraction:
    # 식약처 공공 문서라 개인정보가 없다. user_input은 이름처럼 보이는 글자를 가리므로 원문은 context로 넘긴다
    return await parse_structured(
        instructions=PROMPT_PATH.read_text(encoding="utf-8"),
        schema=UsageExtraction,
        user_input="[용법 글]을 표로 옮긴다.",
        context=f"[용법 글]\n{usage_doc}",
        model=model,
        timeout=TIMEOUT_SECONDS,
    )


async def extract_all(texts: list[str], model: str) -> list[UsageExtraction | None]:
    """글마다 결과. OpenAI가 실패한 글은 None (CSV에 넣지 않으므로 다시 실행하면 다시 시도한다)."""
    semaphore = asyncio.Semaphore(CONCURRENCY)

    async def one(text: str) -> UsageExtraction | None:
        async with semaphore:
            try:
                return await extract(text, model)
            except DependencyUnavailableError:
                return None

    try:
        return await asyncio.gather(*(one(text) for text in texts))
    finally:
        await close_openai_client()


def group_unread(drugs: list[tuple]) -> list[list[tuple]]:
    """규칙으로 읽지 못한 먹는 약을 용법 글이 같은 것끼리 묶어, 약이 많은 순서로."""
    groups: dict[str, list[tuple]] = defaultdict(list)
    for drug in drugs:
        if is_oral(drug[1], drug[2]) and not choose_limits(*drug[1:4]).limits:
            groups[usage_id(drug[2])].append(drug)
    return sorted(groups.values(), key=lambda group: (-len(group), group[0][0]))


def _value_key(limit: DosageLimit) -> tuple:
    return (limit.age_from, limit.age_to, limit.dose_min, limit.dose_max, limit.dose_unit, limit.freq_min, limit.freq_max, limit.daily_max)


def evaluate(drugs: list[tuple], size: int, model: str, seed: int) -> None:
    """규칙으로 읽은 서로 다른 글을 LLM에 풀게 해 값이 같은지 센다. 규칙으로 읽히는 쉬운 글이라는 점을 감안한다."""
    known = {usage_id(d[2]): (d[1], d[2], limits) for d in drugs if d[2] and (limits := parse_usage(d[2]).limits)}
    sample = random.Random(seed).sample(sorted(known), min(size, len(known)))
    results = asyncio.run(extract_all([known[key][1] for key in sample], model))
    counts: dict[str, int] = defaultdict(int)
    for key, extraction in zip(sample, results, strict=True):
        name, text, expected = known[key]
        if extraction is None:
            counts["호출 실패"] += 1
            continue
        rows = to_csv_rows(extraction, text, name, 1)
        if rows[0]["review_status"] == SKIP:
            counts["건너뜀"] += 1
            log.info("건너뜀 %s: %s %s | %s", name, rows[0]["skip_reason"], rows[0]["note"], text[:150].replace("\n", " / "))
        elif {_value_key(limit) for limit in to_usage_limits(rows)} == {_value_key(limit) for limit in expected}:
            counts["같음"] += 1
        else:
            counts["다름"] += 1
            log.info("다름 %s | %s\n  규칙 %s\n  LLM  %s", name, text[:300].replace("\n", " / "),
                     [tuple(map(str, _value_key(x))) for x in expected], [tuple(map(str, _value_key(x))) for x in to_usage_limits(rows)])
    log.info("%s 정확도 확인 %d개: %s", model, len(sample), dict(counts))


def append_rows(rows: list[dict[str, str]]) -> None:
    is_new = not CSV_PATH.exists()
    with CSV_PATH.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="용법 글을 LLM으로 나눠 검수용 CSV에 더하기")
    parser.add_argument("--limit", type=int, default=100, help="약이 많이 겹치는 글부터 몇 개")
    parser.add_argument("--item-seq", nargs="+", help="이 약들의 글만")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--dry-run", action="store_true", help="OpenAI를 부르지 않고 대상만 확인")
    parser.add_argument("--evaluate", type=int, metavar="N", help="규칙으로 읽은 글 N개로 정확도 확인")
    parser.add_argument("--seed", type=int, default=88, help="--evaluate에서 뽑는 글을 바꿀 때")
    args = parser.parse_args()

    with psycopg.connect(DATABASE_URL) as conn:
        conn.read_only = True
        drugs = conn.execute(SOURCE_SQL).fetchall()
    if args.evaluate:
        evaluate(drugs, args.evaluate, args.model, args.seed)
        return
    done = {row["usage_id"] for row in read_rows()}
    groups = [group for group in group_unread(drugs) if usage_id(group[0][2]) not in done]
    if args.item_seq:
        groups = [group for group in groups if any(drug[0] in args.item_seq for drug in group)]
    groups = groups[: args.limit]
    log.info("대상 글 %d개, 약 %d개", len(groups), sum(map(len, groups)))
    if args.dry_run or not groups:
        return
    results = asyncio.run(extract_all([group[0][2] for group in groups], args.model))
    rows: list[dict[str, str]] = []
    counts: dict[str, int] = defaultdict(int)
    for group, extraction in zip(groups, results, strict=True):
        if extraction is None:
            counts["호출 실패"] += 1
            continue
        found = to_csv_rows(extraction, group[0][2], group[0][1], len(group))
        counts[found[0]["skip_reason"] or PENDING] += 1
        rows.extend(found)
    append_rows(rows)
    log.info("CSV에 %d줄 더함. 글 수: %s", len(rows), dict(counts))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    main()
