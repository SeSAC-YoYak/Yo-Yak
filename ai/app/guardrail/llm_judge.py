"""GRD-01 분류 모델: 위험 증상과 답하지 않는 질문을 LLM이 한 번에 판단한다.

OpenAI는 app/clients/ 공통 모듈로만 부른다. 프롬프트는 app/prompts/guard_input.md
- user_input: 마스킹된 사용자 문장 (공통 모듈이 한 번 더 마스킹한다)
- history: 최근 대화 (공통 모듈이 마스킹한다). "아까 약 먹었는데" → "입술이 부었어"처럼 이어 말할 때 쓴다
- context: 위험 증상 이름·등급(YAML 목록)과 고른 주제만 넘긴다 (건강 정보 없음)
실패하면 DependencyUnavailableError가 그대로 올라가고, LlmGuardrail이 규칙 판정으로 대신한다.
"""

from typing import Literal

from pydantic import BaseModel

from app.clients.openai_client import ChatTurn, parse_structured
from app.core.config import get_settings
from app.graph.adapters.llm import CHAT_ROLES, load_prompt
from app.graph.messages import TOPIC_LABELS
from app.guardrail.rules import DangerRules
from app.schemas.chat import HistoryItem, Topic

# [임시] 상담 전체 10초(NFR-007) 안에서 의도 분류·검색 시간을 남긴다.
# 12/30 gpt-6-luna 비교 실험: 중간 0.9초, p95 1.5초, 최대 2.9초. 키워드로 빠지는 일을 줄이려고 4초로 둔다
GUARD_JUDGE_TIMEOUT_SECONDS = 4.0
# 모델·temperature·reasoning effort는 OPENAI_JUDGE_* 설정에서 읽는다 (근거 검증과 같은 값).
# 상담용 OPENAI_MODEL을 바꿔도 판정이 바뀌지 않게 따로 둔다
GUARD_HISTORY_SIZE = 4

DangerLevel = Literal["A", "B", "S", "NONE"]
RefusalReason = Literal["DIAGNOSIS", "RX_DOSE_CHANGE", "RX_STOP_DECISION", "NONE"]


class GuardJudgement(BaseModel):
    """Structured Outputs 형식. 칸 순서대로 만들어지므로 reason(이유)을 맨 앞에 둔다.

    reason은 판단을 돕는 용도로만 쓰고 로그·응답에 남기지 않는다 (사용자 문장 내용이 들어 있다).
    """

    reason: str
    danger_level: DangerLevel
    symptoms: list[str]  # 위험 증상 목록의 이름. 목록에 없거나 NONE이면 빈 목록
    refusal_reason: RefusalReason


def _context(rules: DangerRules, topic: Topic) -> str:
    # 목록은 data/guardrail/danger_symptoms.yaml에서 읽어 규칙과 프롬프트가 어긋나지 않게 한다
    symptoms = "\n".join(
        f"- {s.name} (등급 {'/'.join(sorted({p.level or '' for p in s.patterns}))})"
        for s in rules.symptoms
    )
    return (
        f"[위험 증상 목록]\n{symptoms}\n"
        f"[고른 주제] {topic.value} ({TOPIC_LABELS[topic]})"
    )


class LlmGuardJudge:
    async def judge(
        self,
        text: str,
        topic: Topic,
        history: list[HistoryItem],
        rules: DangerRules,
    ) -> GuardJudgement:
        settings = get_settings()
        return await parse_structured(
            instructions=load_prompt("guard_input"),
            schema=GuardJudgement,
            user_input=text,
            context=_context(rules, topic),
            history=[
                ChatTurn(role=CHAT_ROLES[h.role], content=h.content)
                for h in history[-GUARD_HISTORY_SIZE:]
            ],
            model=settings.openai_judge_model,
            timeout=GUARD_JUDGE_TIMEOUT_SECONDS,
            temperature=settings.openai_judge_temperature,
            reasoning_effort=settings.openai_judge_reasoning_effort,
        )
