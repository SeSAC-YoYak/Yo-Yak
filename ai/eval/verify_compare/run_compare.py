"""GRD-02 문장별 근거 검증 방법 비교: 시험 문제(test_set.csv)를 방법마다 풀고 채점한다.

방법
- ① 글자 비교: 지금 들어 있는 임시 SubstringVerifier 방식 (문장이 근거 원문에 글자 그대로 있어야 통과)
- ③ LLM: 문장 하나씩 판단 (app/prompts/verify_evidence.md). 흔들림을 보려고 LLM_RUNS번 돌린다
- (② 임베딩은 '먹어도 돼요'와 '먹으면 안 돼요'를 비슷하다고 봐서 뺐다)

채점
- 빼기 재현율: 빼야 할(UNSUPPORTED) 문장 중 실제로 뺀 비율. 안전에 가장 중요하다
- 살리기 재현율: 통과해야 할(SUPPORTED) 문장 중 실제로 남긴 비율. 낮으면 "확인된 정보가 없어요"가 잦아진다
- 유형별 정답률, 호출 1건 시간, 토큰 수
OpenAI는 app/clients 공통 모듈로 부른다. 토큰 수를 세려고 이 실험에서만 공통 모듈의 응답을 엿본다.

실행: ai 폴더에서 `python -m eval.verify_compare.run_compare [test|holdout]` (모델은 상담과 같은 OPENAI_JUDGE_MODEL)
- test: 프롬프트를 고칠 때 본 문제 (test_set.csv + evidence.csv)
- holdout: 프롬프트를 고친 뒤 처음 푼 문제 (holdout_set.csv + holdout_evidence.csv). 이 점수가 진짜 실력이다
결과: results/predictions_{세트}_{모델}.csv (문제별), results/metrics_{세트}_{모델}.json (점수)
"""

import asyncio
import csv
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.clients import openai_client

# 실패를 ERROR로 세려고 글자 비교 대신하기 전의 _judge_one을 직접 부른다
from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.graph.adapters.evidence_verifier import _context, _judge_one
from app.graph.state import Evidence
from app.schemas.chat import Source

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "results"
LLM_RUNS = 3
CONCURRENCY = 6

# ---------------------------------------------------------------- 토큰 세기

_tokens: Counter[str] = Counter()
_original_send_once = openai_client._send_once


async def _counting_send_once(operation: str, timeout: float, send: Any) -> Any:
    response = await _original_send_once(operation, timeout, send)
    details = openai_client._usage_details(response) or {}
    _tokens["calls"] += 1
    _tokens["input"] += details.get("input", 0)
    _tokens["output"] += details.get("output", 0)
    return response


openai_client._send_once = _counting_send_once


def load(name: str) -> list[dict[str, str]]:
    with (HERE / name).open(encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def evidence_of(row: dict[str, str], evidence: dict[str, Evidence]) -> list[Evidence]:
    return [evidence[i] for i in row["evidence_ids"].split("|")]


# ---------------------------------------------------------------- 방법별 풀기


def solve_substring(
    rows: list[dict[str, str]], evidence: dict[str, Evidence]
) -> list[str]:
    preds = []
    for row in rows:
        found = any(row["sentence"] in e.text for e in evidence_of(row, evidence))
        preds.append("SUPPORTED" if found else "UNSUPPORTED")
    return preds


async def solve_llm(
    rows: list[dict[str, str]], evidence: dict[str, Evidence]
) -> tuple[list[str], list[float]]:
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(row: dict[str, str]) -> tuple[str, float]:
        async with sem:
            started = time.perf_counter()
            try:
                evs = evidence_of(row, evidence)
                supported, _ = await _judge_one(row["sentence"], evs, _context(evs))
                pred = "SUPPORTED" if supported else "UNSUPPORTED"
            except DependencyUnavailableError:
                pred = "ERROR"
            return pred, time.perf_counter() - started

    results = await asyncio.gather(*(one(r) for r in rows))
    return [p for p, _ in results], [t for _, t in results]


# ---------------------------------------------------------------- 채점


def score(rows: list[dict[str, str]], preds: list[str]) -> dict[str, Any]:
    gold = [r["label"] for r in rows]

    def recall(label: str) -> float:
        hits = [p == g for p, g in zip(preds, gold, strict=True) if g == label]
        return round(sum(hits) / len(hits), 3)

    by_category: dict[str, list[bool]] = defaultdict(list)
    for row, pred in zip(rows, preds, strict=True):
        by_category[row["category"]].append(pred == row["label"])
    return {
        "accuracy": round(
            sum(p == g for p, g in zip(preds, gold, strict=True)) / len(rows), 3
        ),
        "remove_recall": recall("UNSUPPORTED"),
        "keep_recall": recall("SUPPORTED"),
        "errors": preds.count("ERROR"),
        "by_category": {c: f"{sum(v)}/{len(v)}" for c, v in by_category.items()},
    }


def latency(times: list[float]) -> dict[str, float]:
    ordered = sorted(times)
    return {
        "p50": round(statistics.median(ordered), 2),
        "p95": round(ordered[int(len(ordered) * 0.95) - 1], 2),
        "max": round(ordered[-1], 2),
    }


SETS = {
    "test": ("test_set.csv", "evidence.csv"),
    "holdout": ("holdout_set.csv", "holdout_evidence.csv"),
}


async def main() -> None:
    set_name = sys.argv[1] if len(sys.argv) > 1 else "test"
    set_file, evidence_file = SETS[set_name]
    model = get_settings().openai_judge_model
    # 실제 상담처럼 약 설명서·확인 결과 근거에는 출처(약 이름)를 붙이고, 내 기록(REC·DOSE)에는 붙이지 않는다
    evidence = {
        r["evidence_id"]: Evidence(
            evidence_id=r["evidence_id"],
            text=r["text"],
            source=Source(item_name=r["drug"], source_name="식약처 의약품 정보")
            if r["drug"]
            else None,
        )
        for r in load(evidence_file)
    }
    rows = load(set_file)

    substring = solve_substring(rows, evidence)
    llm_runs: list[list[str]] = []
    llm_times: list[float] = []
    for _ in range(LLM_RUNS):
        preds, times = await solve_llm(rows, evidence)
        llm_runs.append(preds)
        llm_times.extend(times)

    # 3번 모두 같은 답을 낸 문제 비율
    stable = sum(
        len({run[i] for run in llm_runs}) == 1 for i in range(len(rows))
    ) / len(rows)
    metrics = {
        "model": model,
        "cases": len(rows),
        "substring": score(rows, substring),
        "llm": [score(rows, run) for run in llm_runs],
        "llm_stable_ratio": round(stable, 3),
        "llm_latency_seconds": latency(llm_times),
        "llm_tokens_per_call": {
            "input": round(_tokens["input"] / max(_tokens["calls"], 1)),
            "output": round(_tokens["output"] / max(_tokens["calls"], 1)),
        },
    }

    OUT_DIR.mkdir(exist_ok=True)
    safe_model = f"{set_name}_" + model.replace("/", "_")
    with (OUT_DIR / f"predictions_{safe_model}.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "id",
                "category",
                "sentence",
                "label",
                "substring",
                *[f"llm_{i + 1}" for i in range(LLM_RUNS)],
            ]
        )
        for i, row in enumerate(rows):
            writer.writerow(
                [
                    row["id"],
                    row["category"],
                    row["sentence"],
                    row["label"],
                    substring[i],
                    *[run[i] for run in llm_runs],
                ]
            )
    (OUT_DIR / f"metrics_{safe_model}.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
