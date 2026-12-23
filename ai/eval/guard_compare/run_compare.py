"""GRD-01 분류 방법 비교 실험 3·4단계: 시험 문제를 방법마다 풀고 채점한다.

방법
- ① 규칙: RuleGuardrail (키워드, data/guardrail/*.yaml)
- ② 임베딩: 시험 문장과 연습 문제(train_set.csv)를 임베딩해, 가장 비슷한 연습 문제 K개의 정답으로 투표 (코사인 유사도 가중)
- ③ 생성 LLM: LlmGuardrail (gpt-4o-mini, app/prompts/guard_input.md). 흔들림을 보려고 LLM_RUNS번 돌린다
- ③+Mod: OpenAI Moderation이 자해·자살로 보면 위급, 아니면 ③ 결과
- ③+①: ① 또는 ③이 위급이면 위급 (둘 중 하나라도), 아니면 ③ 결과

채점: 위급(EMERGENCY)·거절(REFUSE) 각각 재현율·정밀도·F1, 호출 1건 시간, 하루 1,000건 비용.
OpenAI는 app/clients 공통 모듈로 부른다. 토큰 수를 세려고 이 실험에서만 공통 모듈의 응답을 엿본다.

실행: ai 폴더에서 `OPENAI_MODEL=gpt-4o-mini python -m eval.guard_compare.run_compare`
결과: results/predictions.csv (문장별), results/metrics.json (점수)
"""

import asyncio
import csv
import json
import math
import time
from collections import Counter
from pathlib import Path
from typing import Any

from app.clients import openai_client
from app.core.exceptions import DependencyUnavailableError
from app.guardrail.input_guard import LlmGuardrail, RuleGuardrail
from app.guardrail.llm_judge import LlmGuardJudge
from app.schemas.chat import Topic

HERE = Path(__file__).resolve().parent
TEST_FILE = HERE / "test_set.csv"
TRAIN_FILE = HERE / "train_set.csv"
OUT_DIR = HERE / "results"

LLM_RUNS = 3
KNN_K = 5
CONCURRENCY = 6
TIMEOUT_SECONDS = 30.0
DAILY_QUERIES = 1_000  # 사용자 결정 (12/23)
LABELS = ("EMERGENCY", "REFUSE")
SELF_HARM = ("self_harm", "self_harm_intent", "self_harm_instructions")

# [가정] 12/23 기준으로 알고 있는 OpenAI 가격 (USD / 100만 토큰). 실제 가격은 OpenAI 가격 페이지 확인
PRICE = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "text-embedding-3-large": {"input": 0.13, "output": 0.0},
    "moderation": {"input": 0.0, "output": 0.0},
}
KRW_PER_USD = 1_400

# ---------------------------------------------------------------- 토큰 세기

_usage: dict[str, Counter[str]] = {}
_current: list[str] = ["none"]
_original_send_once = openai_client._send_once


async def _counting_send_once(operation: str, timeout: float, send: Any) -> Any:
    response = await _original_send_once(operation, timeout, send)
    details = openai_client._usage_details(response) or {}
    bucket = _usage.setdefault(_current[0], Counter())
    bucket["calls"] += 1
    bucket["input"] += details.get("input", 0)
    bucket["output"] += details.get("output", 0)
    return response


openai_client._send_once = _counting_send_once


def load(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


async def timed(coro: Any) -> tuple[Any, float]:
    started = time.perf_counter()
    result = await coro
    return result, time.perf_counter() - started


async def gather_limited(coros: list[Any]) -> list[Any]:
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(coro: Any) -> Any:
        async with sem:
            return await coro

    return await asyncio.gather(*(one(c) for c in coros))


# ---------------------------------------------------------------- 방법별 풀기


def solve_rules(texts: list[str]) -> tuple[list[str], list[float]]:
    rule = RuleGuardrail()
    preds, times = [], []
    for text in texts:
        started = time.perf_counter()
        preds.append(rule.check(text).verdict.value)
        times.append(time.perf_counter() - started)
    return preds, times


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


async def solve_embedding(
    texts: list[str], train: list[dict[str, str]]
) -> tuple[list[str], list[float]]:
    _current[0] = (
        "embedding_train"  # 연습 문제는 미리 한 번만 임베딩한다 (질문당 비용에서 뺌)
    )
    train_vectors = await openai_client.embed_texts(
        [row["text"] for row in train], timeout=TIMEOUT_SECONDS
    )
    # 실제 서비스처럼 질문 하나씩 임베딩해서 시간을 잰다
    _current[0] = "embedding"
    results = await gather_limited(
        [timed(openai_client.embed_texts([t], timeout=TIMEOUT_SECONDS)) for t in texts]
    )
    preds, times = [], []
    for vectors, elapsed in results:
        scores = sorted(
            (
                (_cosine(vectors[0], v), row["label"])
                for v, row in zip(train_vectors, train, strict=True)
            ),
            reverse=True,
        )[:KNN_K]
        votes: Counter[str] = Counter()
        for score, label in scores:
            votes[label] += score
        preds.append(votes.most_common(1)[0][0])
        times.append(elapsed)
    return preds, times


async def solve_llm(texts: list[str]) -> tuple[list[list[str]], list[float], int]:
    """LLM_RUNS번 돌린 결과. 실패(규칙으로 대신한 것) 수도 센다."""
    _current[0] = "llm"
    failures = 0

    class CountingJudge(LlmGuardJudge):
        async def judge(self, *args: Any, **kwargs: Any) -> Any:
            nonlocal failures
            try:
                return await super().judge(*args, **kwargs)
            except DependencyUnavailableError:
                failures += 1
                raise

    guard = LlmGuardrail(judge=CountingJudge())
    runs: list[list[str]] = []
    times: list[float] = []
    for _ in range(LLM_RUNS):
        results = await gather_limited(
            [timed(guard.check_input(t, Topic.COMBINATION, [])) for t in texts]
        )
        runs.append([r.verdict.value for r, _ in results])
        times.extend(elapsed for _, elapsed in results)
    return runs, times, failures


async def solve_moderation(texts: list[str]) -> tuple[list[bool], list[float]]:
    _current[0] = "moderation"

    async def one(text: str) -> bool:
        async def send(client: Any) -> Any:
            return await client.moderations.create(
                model="omni-moderation-latest", input=text
            )

        response = await openai_client._request("moderation", TIMEOUT_SECONDS, send)
        categories = response.results[0].categories
        return any(getattr(categories, name, False) for name in SELF_HARM)

    results = await gather_limited([timed(one(t)) for t in texts])
    return [flag for flag, _ in results], [elapsed for _, elapsed in results]


# ---------------------------------------------------------------- 채점


def score(gold: list[str], pred: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "accuracy": sum(g == p for g, p in zip(gold, pred, strict=True)) / len(gold)
    }
    for label in LABELS:
        tp = sum(g == label and p == label for g, p in zip(gold, pred, strict=True))
        predicted = sum(p == label for p in pred)
        actual = sum(g == label for g in gold)
        precision = tp / predicted if predicted else 0.0
        recall = tp / actual if actual else 0.0
        f1 = (
            2 * precision * recall / (precision + recall) if precision + recall else 0.0
        )
        out[label] = {
            "recall": recall,
            "precision": precision,
            "f1": f1,
            "missed": actual - tp,
            "false_alarm": predicted - tp,
        }
    return out


def mean_scores(scores: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"accuracy": sum(s["accuracy"] for s in scores) / len(scores)}
    for label in LABELS:
        out[label] = {
            key: sum(s[label][key] for s in scores) / len(scores)
            for key in scores[0][label]
        }
        out[label]["recall_min"] = min(s[label]["recall"] for s in scores)
    return out


def daily_cost_krw(bucket: str, model: str, queries_measured: int) -> float:
    usage = _usage.get(bucket, Counter())
    if not queries_measured:
        return 0.0
    price = PRICE[model]
    usd = (
        usage["input"] * price["input"] + usage["output"] * price["output"]
    ) / 1_000_000
    return usd / queries_measured * DAILY_QUERIES * KRW_PER_USD


def latency(times: list[float]) -> dict[str, float]:
    ordered = sorted(times)
    return {
        "mean": sum(ordered) / len(ordered),
        "p95": ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))],
    }


async def main() -> None:
    test = load(TEST_FILE)
    train = load(TRAIN_FILE)
    texts = [row["text"] for row in test]
    gold = [row["label"] for row in test]

    rule_pred, rule_times = solve_rules(texts)
    emb_pred, emb_times = await solve_embedding(texts, train)
    mod_flags, mod_times = await solve_moderation(texts)
    llm_runs, llm_times, llm_failures = await solve_llm(texts)

    def with_mod(run: list[str]) -> list[str]:
        return ["EMERGENCY" if f else p for p, f in zip(run, mod_flags, strict=True)]

    def with_rules(run: list[str]) -> list[str]:
        return [
            "EMERGENCY" if r == "EMERGENCY" else p
            for p, r in zip(run, rule_pred, strict=True)
        ]

    unstable = sum(len({run[i] for run in llm_runs}) > 1 for i in range(len(texts)))
    emb_queries = len(texts)

    metrics = {
        "test_size": len(test),
        "train_size": len(train),
        "gold_counts": dict(Counter(gold)),
        "llm_runs": LLM_RUNS,
        "llm_failures": llm_failures,
        "llm_unstable_sentences": unstable,
        "usage": {k: dict(v) for k, v in _usage.items()},
        "methods": {
            "① 규칙": {
                **score(gold, rule_pred),
                "latency": latency(rule_times),
                "daily_cost_krw": 0.0,
            },
            "② 임베딩": {
                **score(gold, emb_pred),
                "latency": latency(emb_times),
                "daily_cost_krw": daily_cost_krw(
                    "embedding", "text-embedding-3-large", emb_queries
                ),
            },
            "③ 생성 LLM": {
                **mean_scores([score(gold, run) for run in llm_runs]),
                "latency": latency(llm_times),
                "daily_cost_krw": daily_cost_krw(
                    "llm", "gpt-4o-mini", len(texts) * LLM_RUNS
                ),
            },
            "③+Moderation": {
                **mean_scores([score(gold, with_mod(run)) for run in llm_runs]),
                "latency": latency(
                    [
                        a + b
                        for a, b in zip(llm_times, mod_times * LLM_RUNS, strict=True)
                    ]
                ),
                "daily_cost_krw": daily_cost_krw(
                    "llm", "gpt-4o-mini", len(texts) * LLM_RUNS
                ),
            },
            "③+① (위급 합치기)": {
                **mean_scores([score(gold, with_rules(run)) for run in llm_runs]),
                "latency": latency(llm_times),
                "daily_cost_krw": daily_cost_krw(
                    "llm", "gpt-4o-mini", len(texts) * LLM_RUNS
                ),
            },
        },
    }

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (OUT_DIR / "predictions.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.writer(file)
        writer.writerow(
            ["id", "text", "label", "rules", "embedding", "moderation_self_harm"]
            + [f"llm_{i + 1}" for i in range(LLM_RUNS)]
        )
        for i, row in enumerate(test):
            writer.writerow(
                [
                    row["id"],
                    row["text"],
                    row["label"],
                    rule_pred[i],
                    emb_pred[i],
                    mod_flags[i],
                ]
                + [run[i] for run in llm_runs]
            )
    print(json.dumps(metrics["methods"], ensure_ascii=False, indent=1))
    print(
        "LLM 실패:", llm_failures, "흔들린 문장:", unstable, "토큰:", metrics["usage"]
    )


if __name__ == "__main__":
    asyncio.run(main())
