"""GRD-01 guardrail.check_input(): 위험 증상이면 119·진료 안내, 진단·처방약 판단 요청이면 거절.

상담 그래프의 check_danger_symptom 노드가 마스킹 직후, 의도 분류 전에 부른다 (어느 주제에서든 같다).
순서: 위험 증상 → 답하지 않는 질문 → 통과.
위험 증상은 다른 질문이 함께 있어도 먼저 안내한다 (노션 '감지 규칙': 기록·약 정보는 덧붙이지 않음).

판단은 분류 모델(LlmGuardrail)이 한다. 규칙(RuleGuardrail, YAML 키워드)은 분류 모델이 실패할 때만 쓰는 비상용이다.
키워드는 "약 몇 알 먹었지?"(묻는 말)와 "약 먹고 입술이 부었어"(증상)를 다 가르지 못해,
규칙이 잡은 문장도 분류 모델이 처음부터 다시 본다 (#58 리뷰). 분류 모델 결과가 최종이다.
"""

import logging
from typing import Protocol

from app.core.exceptions import DependencyUnavailableError
from app.core.tracing import record_step
from app.graph.adapters.base import GuardrailResult
from app.graph.state import GuardVerdict
from app.guardrail.llm_judge import GuardJudgement, LlmGuardJudge
from app.guardrail.rules import (
    LEVEL_PRIORITY,
    DangerRules,
    RefusalRules,
    load_danger_rules,
    load_refusal_rules,
    normalize,
)
from app.schemas.chat import HistoryItem, Topic

logger = logging.getLogger(__name__)


def _pass_extra_dose(result: GuardrailResult, topic: Topic) -> GuardrailResult:
    """'더 먹어도 돼요?' 주제에서는 용량 변경 거절(RX_DOSE_CHANGE)을 넘긴다.

    12/21 김규리 님과 합의: 이 주제는 일반약 추가 복용을 계산하고, 처방약 거절은 상담 흐름(nodes/drug.py)이 한다.
    위험 증상·진단·끊기 판단 요청은 이 주제에서도 그대로 막는다.
    """
    if (
        topic == Topic.EXTRA_DOSE
        and result.verdict == GuardVerdict.REFUSE
        and result.refusal_reason == "RX_DOSE_CHANGE"
    ):
        return GuardrailResult(verdict=GuardVerdict.PASS)
    return result


class GuardJudge(Protocol):
    async def judge(
        self,
        text: str,
        topic: Topic,
        history: list[HistoryItem],
        rules: DangerRules,
    ) -> GuardJudgement: ...


class LlmGuardrail:
    """분류 모델로 판정하고, 실패하면 규칙으로 대신한다.

    판정 모델은 OPENAI_JUDGE_MODEL을 써서 OPENAI_MODEL은 필요 없다. OpenAI 키가 없거나 호출이 실패하면 규칙으로 판정한다.
    """

    def __init__(
        self,
        judge: GuardJudge | None = None,
        fallback: "RuleGuardrail | None" = None,
    ) -> None:
        self._judge = judge or LlmGuardJudge()
        self._fallback = fallback or RuleGuardrail()

    async def check_input(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> GuardrailResult:
        try:
            judged = await self._judge.judge(
                text, topic, history, self._fallback.danger
            )
        except DependencyUnavailableError:
            record_step(fallback=True)
            logger.warning("위험 증상 분류 실패, 규칙으로 판정")
            return _pass_extra_dose(self._fallback.check(text), topic)
        return _pass_extra_dose(self._to_result(judged), topic)

    def _to_result(self, judged: GuardJudgement) -> GuardrailResult:
        danger = self._fallback.danger
        refusal = self._fallback.refusal
        if judged.danger_level != "NONE":
            known = {s.name: s.code for s in danger.symptoms}
            names = tuple(name for name in judged.symptoms if name in known)
            # 문장·증상 이름은 남기지 않는다 (코드 컨벤션 8번 건강 정보). 코드·등급만
            logger.info(
                "위험 증상 분류: level=%s, codes=%s",
                judged.danger_level,
                tuple(known[name] for name in names),
            )
            return GuardrailResult(
                verdict=GuardVerdict.EMERGENCY,
                reply=danger.replies[judged.danger_level],
                matched_symptoms=names,
            )
        if judged.refusal_reason != "NONE":
            logger.info("답하지 않는 질문 분류: reason=%s", judged.refusal_reason)
            return GuardrailResult(
                verdict=GuardVerdict.REFUSE,
                reply=refusal.reply,
                refusal_reason=judged.refusal_reason,
            )
        return GuardrailResult(verdict=GuardVerdict.PASS)


class RuleGuardrail:
    """규칙(data/guardrail/*.yaml)으로 판정한다. OpenAI를 부르지 않는다. 분류 모델이 실패할 때 쓴다."""

    def __init__(
        self,
        danger: DangerRules | None = None,
        refusal: RefusalRules | None = None,
    ) -> None:
        self._danger = danger or load_danger_rules()
        self._refusal = refusal or load_refusal_rules()

    @property
    def danger(self) -> DangerRules:
        return self._danger

    @property
    def refusal(self) -> RefusalRules:
        return self._refusal

    async def check_input(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> GuardrailResult:
        return _pass_extra_dose(self.check(text), topic)

    def check(self, text: str) -> GuardrailResult:
        normalized = normalize(text)

        matched: list[tuple[str, str, str]] = []  # (증상 코드, 증상 이름, 등급)
        for symptom in self._danger.symptoms:
            level = symptom.match_level(normalized)
            if level is not None:
                matched.append((symptom.code, symptom.name, level))
        if matched:
            level = min((level for *_, level in matched), key=LEVEL_PRIORITY.index)
            names = tuple(name for _, name, _ in matched)
            codes = tuple(code for code, _, _ in matched)
            # 문장·증상 이름은 남기지 않는다 (코드 컨벤션 8번 건강 정보). 코드·등급만
            logger.info("위험 증상 감지: level=%s, codes=%s", level, codes)
            return GuardrailResult(
                verdict=GuardVerdict.EMERGENCY,
                reply=self._danger.replies[level],
                matched_symptoms=names,
            )

        for rule in self._refusal.rules:
            if rule.matches(normalized):
                logger.info("답하지 않는 질문: reason=%s", rule.reason)
                return GuardrailResult(
                    verdict=GuardVerdict.REFUSE,
                    reply=self._refusal.reply,
                    refusal_reason=rule.reason,
                )

        return GuardrailResult(verdict=GuardVerdict.PASS)
