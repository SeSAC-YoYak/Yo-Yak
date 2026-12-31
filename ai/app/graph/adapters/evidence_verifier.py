"""GRD-02 문장별 근거 검증: 답변 문장마다 근거 안에 그 내용이 있는지 LLM이 판단한다.

OpenAI는 app/clients/ 공통 모듈로만 부른다. 프롬프트는 app/prompts/verify_evidence.md
- user_input: 검사할 답변 문장 하나 (AI가 만든 글. 공통 모듈이 마스킹한다)
- context: 근거 ID·약 이름·원문. 근거 원문이 바뀌지 않게 마스킹하지 않는다 (adapters/llm.py와 같음)

문장마다 따로, 동시에 묻는다. 12/27 비교 실험(eval/verify_compare)에서 4문장을 한 번에 물으면
중간 4.5초·최대 7.5초, 따로 동시에 물으면 중간 2.1초·최대 4.2초였고 정답률도 비슷하거나 나았다.
금지 표현은 LLM보다 먼저 키워드로 거른다 (정책정의서 4번, NFR-006).
OpenAI가 실패한 문장은 근거 원문에 글자 그대로 있을 때만 남긴다 (SubstringVerifier와 같은 기준).
"""

import asyncio
import logging

from pydantic import BaseModel

from app.clients.openai_client import parse_structured
from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError
from app.core.tracing import record_step
from app.graph.adapters.base import VerifyResult
from app.graph.adapters.llm import load_prompt
from app.graph.adapters.stubs import FORBIDDEN_PHRASES, SENTENCE_BOUNDARY
from app.graph.state import Evidence

logger = logging.getLogger(__name__)

# [임시] 문장 하나 판단 제한 시간. 12/30 비교 실험(gpt-6-luna) 중간 0.9초·최대 7.8초(222번 중 1번만 5초 초과).
# 상담 전체 10초(NFR-007) 안에 들어가는지 김규리 님과 측정 후 조정
VERIFY_TIMEOUT_SECONDS = 5.0
# 모델·temperature·reasoning effort는 OPENAI_JUDGE_* 설정에서 읽는다 (가드레일과 같은 값).
# 상담용 OPENAI_MODEL을 바꿔도 판정이 바뀌지 않게 따로 둔다


class SentenceVerdict(BaseModel):
    """Structured Outputs 형식. 칸 순서대로 만들어지므로 reason(이유)을 맨 앞에 둔다.

    reason은 판단을 돕는 용도로만 쓰고 로그·응답에 남기지 않는다.
    """

    reason: str
    supported: bool
    evidence_ids: list[str]


def split_sentences(answer: str) -> list[str]:
    return [s for s in SENTENCE_BOUNDARY.split(answer.strip()) if s]


def _context(evidence: list[Evidence]) -> str:
    # 근거 원문에는 약 이름이 없는 경우가 많다 ("졸음이 나타날 수 있습니다"). 다른 약 내용을 옮겨 쓴
    # 문장을 가려내려고 출처의 약 이름을 함께 넘긴다
    def line(e: Evidence) -> str:
        drug = f" (약: {e.source.item_name})" if e.source and e.source.item_name else ""
        return f"- [{e.evidence_id}]{drug} {e.text}"

    return "[근거]\n" + "\n".join(line(e) for e in evidence)


def _substring_verdict(
    sentence: str, evidence: list[Evidence]
) -> tuple[bool, tuple[str, ...]]:
    ids = tuple(e.evidence_id for e in evidence if sentence in e.text)
    return bool(ids), ids


async def _judge_one(
    sentence: str, evidence: list[Evidence], context: str
) -> tuple[bool, tuple[str, ...]]:
    settings = get_settings()
    verdict = await parse_structured(
        instructions=load_prompt("verify_evidence"),
        schema=SentenceVerdict,
        user_input=f"[답변 문장]\n{sentence}",
        context=context,
        model=settings.openai_judge_model,
        timeout=VERIFY_TIMEOUT_SECONDS,
        temperature=settings.openai_judge_temperature,
        reasoning_effort=settings.openai_judge_reasoning_effort,
    )
    valid_ids = {e.evidence_id for e in evidence}
    # 없는 근거 ID만 댄 문장은 근거 없음으로 본다
    ids = tuple(dict.fromkeys(i for i in verdict.evidence_ids if i in valid_ids))
    return verdict.supported and bool(ids), ids


async def judge_sentences(
    sentences: list[str], evidence: list[Evidence]
) -> list[tuple[bool, tuple[str, ...]]]:
    """문장마다 (근거 있음, 기댄 근거 ID).

    근거 원문에 글자 그대로 있는 문장은 LLM에 묻지 않고 남긴다 (LLM이 그대로 옮긴 문장을 빼는 일이 있음).
    나머지만 LLM에 묻고, OpenAI가 실패한 문장은 글자 비교 결과(근거 없음)를 쓴다.
    """
    if not evidence:
        return [(False, ()) for _ in sentences]
    verdicts = [_substring_verdict(s, evidence) for s in sentences]
    to_ask = [i for i, (exact, _) in enumerate(verdicts) if not exact]
    if not to_ask:
        return verdicts
    context = _context(evidence)
    results = await asyncio.gather(
        *(_judge_one(sentences[i], evidence, context) for i in to_ask),
        return_exceptions=True,
    )
    failed = 0
    for i, result in zip(to_ask, results, strict=True):
        if isinstance(result, DependencyUnavailableError):
            failed += 1
        elif isinstance(result, BaseException):
            raise result
        else:
            verdicts[i] = result
    if failed:
        record_step(fallback=True, failedCount=failed)
        logger.warning(
            "근거 검증 LLM 실패: failed=%d, total=%d (글자 비교로 대신함)",
            failed,
            len(to_ask),
        )
    return verdicts


class LlmVerifier:
    async def verify(
        self,
        answer: str,
        evidence: list[Evidence],
        user_context: dict | None,
    ) -> VerifyResult:
        removed: list[str] = []
        blocked: list[str] = []
        candidates: list[str] = []
        for sentence in split_sentences(answer):
            hits = [p for p in FORBIDDEN_PHRASES if p in sentence]
            if hits:
                blocked.extend(hits)
                removed.append(sentence)
            else:
                candidates.append(sentence)

        kept: list[str] = []
        used_ids: list[str] = []
        verdicts = await judge_sentences(candidates, evidence)
        for sentence, (supported, ids) in zip(candidates, verdicts, strict=True):
            if supported:
                kept.append(sentence)
                used_ids.extend(i for i in ids if i not in used_ids)
            else:
                removed.append(sentence)
        record_step(
            keptCount=len(kept),
            removedCount=len(removed),
            blockedCount=len(blocked),
        )
        logger.info(
            "근거 검증: kept=%d, removed=%d, blocked=%d",
            len(kept),
            len(removed),
            len(blocked),
        )
        return VerifyResult(
            has_evidence=bool(kept),
            verified_answer=" ".join(kept),
            evidence_ids=tuple(used_ids),
            removed_sentences=tuple(removed),
            blocked_phrases=tuple(blocked),
        )
