"""GRD-01 guardrail.check_input(): 위험 증상이면 119·진료 안내, 진단·처방약 판단 요청이면 거절.

상담 그래프의 check_danger_symptom 노드가 마스킹 직후, 의도 분류 전에 부른다 (어느 주제에서든 같다).
순서: 위험 증상 → 답하지 않는 질문 → 통과.
위험 증상은 다른 질문이 함께 있어도 먼저 안내한다 (노션 '감지 규칙': 기록·약 정보는 덧붙이지 않음).

[다음 작업] 명세의 '애매하면 분류 모델' 단계는 아직 없다. 지금은 규칙(YAML)만으로 판정한다.
"""

import logging

from app.graph.adapters.base import GuardrailResult
from app.graph.state import GuardVerdict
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


class RuleGuardrail:
    """규칙(data/guardrail/*.yaml)으로 판정한다. OpenAI를 부르지 않는다."""

    def __init__(
        self,
        danger: DangerRules | None = None,
        refusal: RefusalRules | None = None,
    ) -> None:
        self._danger = danger or load_danger_rules()
        self._refusal = refusal or load_refusal_rules()

    async def check_input(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> GuardrailResult:
        return self.check(text)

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
