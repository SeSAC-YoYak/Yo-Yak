"""OpenAI로 질문을 나누고 답변을 쓰는 어댑터

OpenAI는 app/clients/ 공통 모듈로만 부른다 (코드 컨벤션 6번).
여기서는 그 모듈에 필요한 두 메서드(LlmClient)만 가정한다. 프롬프트는 app/prompts/ 파일.
"""

from functools import cache
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from app.graph.state import Evidence, RetrievalRoute, SubQuestion
from app.schemas.chat import ChatRequest, HistoryItem, Intent

PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"

# 질문 분해에 넘기는 최근 대화 수 (되묻기에 대한 답을 이어 이해하는 데만 쓴다)
PLAN_HISTORY_SIZE = 4
# [임시] 답변 생성에 넘기는 근거 개수 (프롬프트 길이·응답 시간)
MAX_ANSWER_EVIDENCE = 8


class LlmClient(Protocol):
    """clients/ 공통 OpenAI 모듈에 필요한 것 (유지수 담당, 협의 필요)"""

    async def parse[T: BaseModel](
        self, *, system: str, user: str, output_type: type[T]
    ) -> T: ...

    async def complete(self, *, system: str, user: str) -> str: ...


@cache
def load_prompt(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 질문 분해


class PlannedSubQuestion(BaseModel):
    """Structured Outputs 형식. strict 모드라 모든 칸을 필수로 둔다."""

    text: str = Field(description="하위 질문. 사용자 문장에 있는 표현만 쓴다")
    route: RetrievalRoute
    search_type: Literal["AUTO", "NAME", "SYMPTOM"]
    sections: list[Literal["효능", "용법", "주의", "상호작용", "부작용"]]
    medication_ids: list[int] = Field(
        description="[먹는 약]에서 고른 medicationId. 없으면 빈 배열"
    )


class RetrievalPlan(BaseModel):
    is_multi_step: bool
    sub_questions: list[PlannedSubQuestion]


def _format_history(history: list[HistoryItem]) -> str:
    if not history:
        return "- 없음"
    return "\n".join(f"- {h.role}: {h.content}" for h in history)


def _plan_input(text: str, intent: Intent, request: ChatRequest) -> str:
    medications = "\n".join(
        f"- medicationId={m.medication_id}, 이름={m.display_name}, "
        f"처방 이름={m.prescription_name or '-'}, 종류={m.medication_type.value}"
        for m in request.context.medications
    )
    return (
        f"[의도] {intent.value}\n"
        f"[먹는 약]\n{medications or '- 없음'}\n"
        f"[최근 대화]\n{_format_history(request.history[-PLAN_HISTORY_SIZE:])}\n"
        f"[질문]\n{text}"
    )


class LlmQueryPlanner:
    """복합 질문만 나눈다. 단일 질문이면 빈 리스트 → 그래프가 의도별 기본 경로를 쓴다."""

    def __init__(self, llm: LlmClient) -> None:
        self.llm = llm

    async def plan(
        self, text: str, intent: Intent, request: ChatRequest
    ) -> list[SubQuestion]:
        result = await self.llm.parse(
            system=load_prompt("plan_retrieval"),
            user=_plan_input(text, intent, request),
            output_type=RetrievalPlan,
        )
        if not result.is_multi_step:
            return []
        # LLM이 품목기준코드를 지어내지 않게 medicationId만 고르게 하고 여기서 바꾼다
        item_seq_by_id = {
            m.medication_id: m.item_seq
            for m in request.context.medications
            if m.item_seq
        }
        return [
            SubQuestion(
                text=q.text,
                route=q.route,
                search_type=q.search_type,
                sections=tuple(q.sections),
                item_seqs=tuple(
                    item_seq_by_id[i] for i in q.medication_ids if i in item_seq_by_id
                ),
            )
            for q in result.sub_questions
        ]


# ---------------------------------------------------------------- 답변 생성


class LlmAnswerWriter:
    """근거만으로 답변 초안을 쓴다. 근거로 답할 수 없으면 빈 문자열 → 그래프가 NO_EVIDENCE로 바꾼다."""

    def __init__(self, llm: LlmClient) -> None:
        self.llm = llm

    async def write(
        self, question: str, intent: Intent, evidence: list[Evidence]
    ) -> str:
        blocks = "\n".join(
            f'<근거 id="{e.evidence_id}">{e.text}</근거>'
            for e in evidence[:MAX_ANSWER_EVIDENCE]
        )
        answer = await self.llm.complete(
            system=load_prompt("write_answer"),
            user=f"[의도] {intent.value}\n[질문]\n{question}\n[근거]\n{blocks}",
        )
        return answer.strip()
