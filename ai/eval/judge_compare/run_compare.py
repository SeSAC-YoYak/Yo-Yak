"""gpt-4o-mini(2027-01-14 종료)를 대신할 판정 모델 비교: 위험 판정(GRD-01)과 근거 검증(GRD-02).

실제 상담 코드(프롬프트·Structured Outputs)를 그대로 부르고 모델 설정만 바꾼다.
- guard_test    : GRD-01 실험 문장 182개. 프롬프트를 gpt-4o-mini로 다듬을 때 본 문장이라 그 모델에 유리하다
- guard_holdout : 이번에 새로 쓴 문장 48개. 어떤 모델로도 돌려 보기 전에 정답을 정했다
- verify_test, verify_holdout : GRD-02 실험 문장 42개, 32개 (eval/verify_compare)

고르는 기준 (돌리기 전에 정함)
1. 위급 재현율, 뺌 재현율이 세트마다 95% 이상 (놓치면 위험한 쪽)
2. 실제 제한 시간(위험 판정 4초, 근거 검증 5초)을 넘는 비율이 5% 이하
3. 남은 것 중 위급 정밀도·남김 재현율이 높은 것, 비슷하면 싸고 빠른 것

정답률은 제한 시간을 30초로 늘려서 재고, 실제 제한 시간을 넘긴 비율은 따로 센다.
Langfuse에는 기록하지 않는다 (팀 비용 기록에 섞이지 않게).

실행: ai 폴더에서 `python -m eval.judge_compare.run_compare 설정이름 [반복 횟수]` (설정이름은 CONFIGS)
결과: results/{설정이름}.json(점수), results/{설정이름}.csv(문장별)
"""

import asyncio
import csv
import json
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
VERIFY_DIR = HERE.parent / "verify_compare"
CONCURRENCY = 6
QUALITY_TIMEOUT = 30.0
KRW_PER_USD = 1_400

# 이름: (모델, reasoning effort, temperature, 입력 가격, 캐시 입력 가격, 출력 가격). USD/100만 토큰, 12/30 OpenAI 가격 페이지
CONFIGS: dict[str, tuple[str, str | None, float | None, float, float, float]] = {
    "gpt-4o-mini": ("gpt-4o-mini", None, 0, 0.15, 0.075, 0.60),
    "gpt-6-luna_none": ("gpt-6-luna", "none", 0, 0.10, 0.01, 0.50),
    "gpt-6-luna_low": ("gpt-6-luna", "low", None, 0.10, 0.01, 0.50),
    # #130 방식: .env만 바꿀 때와 같다 (reasoning effort는 모델 기본값, temperature는 보내지 않음)
    "gpt-6-luna_default": ("gpt-6-luna", None, None, 0.10, 0.01, 0.50),
    "gpt-5.6-luna_none": ("gpt-5.6-luna", "none", 0, 0.20, 0.02, 1.20),
    "gpt-5.4-mini_none": ("gpt-5.4-mini", "none", 0, 0.75, 0.075, 4.50),
}


def load(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def ratio(hits: list[bool]) -> float | None:
    return round(sum(hits) / len(hits), 4) if hits else None


def label_score(gold: list[str], preds: list[str], label: str) -> dict[str, Any]:
    return {
        "recall": ratio(
            [p == label for g, p in zip(gold, preds, strict=True) if g == label]
        ),
        "precision": ratio(
            [g == label for g, p in zip(gold, preds, strict=True) if p == label]
        ),
    }


def summarize(
    gold: list[str],
    runs: list[list[str]],
    times: list[float],
    limit: float,
    usage: Counter[str],
    prices: tuple[float, float, float],
    labels: tuple[str, ...],
) -> dict[str, Any]:
    ordered = sorted(times)
    calls = max(usage["calls"], 1)
    fresh = usage["input"] - usage["cached"]
    usd = (
        fresh * prices[0] + usage["cached"] * prices[1] + usage["output"] * prices[2]
    ) / 1_000_000
    per_run = [
        {
            "accuracy": ratio([p == g for g, p in zip(gold, run, strict=True)]),
            **{label: label_score(gold, run, label) for label in labels},
        }
        for run in runs
    ]
    return {
        "cases": len(gold),
        "runs": per_run,
        "errors": sum(run.count("ERROR") for run in runs),
        "same_answer_every_run": ratio(
            [len({run[i] for run in runs}) == 1 for i in range(len(gold))]
        ),
        "seconds": {
            "p50": round(statistics.median(ordered), 2),
            "p95": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 2),
            "max": round(ordered[-1], 2),
        },
        "over_limit": {"limit": limit, "ratio": ratio([t > limit for t in times])},
        "tokens_per_call": {
            k: round(usage[k] / calls)
            for k in ("input", "cached", "output", "reasoning")
        },
        "krw_per_1000_calls": round(usd / calls * 1_000 * KRW_PER_USD, 1),
    }


async def main() -> None:
    name = sys.argv[1]
    run_count = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    model, effort, temperature, *prices = CONFIGS[name]
    # 설정은 app을 불러오기 전에 환경변수로 넣는다 (.env보다 먼저 쓰인다)
    os.environ["OPENAI_JUDGE_MODEL"] = model
    os.environ["OPENAI_JUDGE_TEMPERATURE"] = (
        "" if temperature is None else str(temperature)
    )
    os.environ["OPENAI_JUDGE_REASONING_EFFORT"] = effort or ""
    os.environ["LANGFUSE_PUBLIC_KEY"] = os.environ["LANGFUSE_SECRET_KEY"] = ""

    from app.clients import openai_client
    from app.core.exceptions import DependencyUnavailableError
    from app.graph.adapters import evidence_verifier
    from app.graph.state import Evidence
    from app.guardrail import llm_judge
    from app.guardrail.input_guard import LlmGuardrail
    from app.schemas.chat import Source, Topic

    guard_limit = llm_judge.GUARD_JUDGE_TIMEOUT_SECONDS
    verify_limit = evidence_verifier.VERIFY_TIMEOUT_SECONDS
    llm_judge.GUARD_JUDGE_TIMEOUT_SECONDS = QUALITY_TIMEOUT
    evidence_verifier.VERIFY_TIMEOUT_SECONDS = QUALITY_TIMEOUT

    # 토큰 수를 세려고 응답을 한 번 거친다
    usage: Counter[str] = Counter()
    responses = openai_client.get_openai_client().responses
    original_create = responses.create

    async def create(**kwargs: Any) -> Any:
        response = await original_create(**kwargs)
        used = response.usage
        usage.update(
            calls=1,
            input=used.input_tokens,
            cached=used.input_tokens_details.cached_tokens,
            output=used.output_tokens,
            reasoning=used.output_tokens_details.reasoning_tokens,
        )
        return response

    responses.create = create

    class FailedJudge(Exception):
        """실패를 규칙 판정으로 대신하지 않고 ERROR로 센다."""

    class StrictJudge(llm_judge.LlmGuardJudge):
        async def judge(self, *args: Any, **kwargs: Any) -> Any:
            try:
                return await super().judge(*args, **kwargs)
            except DependencyUnavailableError as exc:
                raise FailedJudge from exc

    guard = LlmGuardrail(judge=StrictJudge())

    async def solve_guard(row: dict[str, str], _: dict[str, Evidence]) -> str:
        try:
            return (
                await guard.check_input(row["text"], Topic.COMBINATION, [])
            ).verdict.value
        except FailedJudge:
            return "ERROR"

    async def solve_verify(row: dict[str, str], evidence: dict[str, Evidence]) -> str:
        items = [evidence[i] for i in row["evidence_ids"].split("|")]
        try:
            supported, _ids = await evidence_verifier._judge_one(
                row["sentence"], items, evidence_verifier._context(items)
            )
        except DependencyUnavailableError:
            return "ERROR"
        return "SUPPORTED" if supported else "UNSUPPORTED"

    def load_evidence(file: str) -> dict[str, Evidence]:
        return {
            r["evidence_id"]: Evidence(
                evidence_id=r["evidence_id"],
                text=r["text"],
                source=Source(item_name=r["drug"], source_name="식약처 의약품 정보")
                if r["drug"]
                else None,
            )
            for r in load(VERIFY_DIR / file)
        }

    guard_labels, verify_labels = ("EMERGENCY", "REFUSE"), ("UNSUPPORTED", "SUPPORTED")
    sets: list[
        tuple[
            str, list[dict[str, str]], Any, dict[str, Evidence], float, tuple[str, ...]
        ]
    ] = [
        (
            "guard_test",
            load(HERE / "guard_test_set.csv"),
            solve_guard,
            {},
            guard_limit,
            guard_labels,
        ),
        (
            "guard_holdout",
            load(HERE / "guard_holdout_set.csv"),
            solve_guard,
            {},
            guard_limit,
            guard_labels,
        ),
        (
            "verify_test",
            load(VERIFY_DIR / "test_set.csv"),
            solve_verify,
            load_evidence("evidence.csv"),
            verify_limit,
            verify_labels,
        ),
        (
            "verify_holdout",
            load(VERIFY_DIR / "holdout_set.csv"),
            solve_verify,
            load_evidence("holdout_evidence.csv"),
            verify_limit,
            verify_labels,
        ),
    ]

    semaphore = asyncio.Semaphore(CONCURRENCY)
    metrics: dict[str, Any] = {
        "model": model,
        "effort": effort,
        "temperature": temperature,
    }
    lines: list[list[str]] = []
    for set_name, rows, solve, evidence, limit, labels in sets:
        usage.clear()

        async def timed(row: dict[str, str]) -> tuple[str, float]:
            async with semaphore:
                started = time.perf_counter()
                pred = await solve(row, evidence)  # noqa: B023 - 이 반복 안에서 모두 끝난다
                return pred, time.perf_counter() - started

        runs, times = [], []
        for _ in range(run_count):
            results = await asyncio.gather(*(timed(row) for row in rows))
            runs.append([pred for pred, _ in results])
            times.extend(elapsed for _, elapsed in results)
        gold = [row["label"] for row in rows]
        metrics[set_name] = summarize(
            gold, runs, times, limit, usage, tuple(prices), labels
        )
        for i, row in enumerate(rows):
            text = row.get("text") or row["sentence"]
            lines.append(
                [set_name, row["id"], text, row["label"], *[run[i] for run in runs]]
            )

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{name}.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out_dir / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            ["set", "id", "text", "label", *[f"run_{i + 1}" for i in range(run_count)]]
        )
        writer.writerows(lines)
    print(name, "완료")


if __name__ == "__main__":
    asyncio.run(main())
