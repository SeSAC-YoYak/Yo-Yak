"""OpenAI로 의도를 고르고, 질문을 나누고, 답변을 쓰는 어댑터

OpenAI는 app/clients/ 공통 모듈로만 부른다. 프롬프트는 app/prompts/ 파일
공통 모듈에 넘기는 곳:
- user_input: 사용자 질문. 공통 모듈이 마스킹한다
- history: 최근 대화. 공통 모듈이 마스킹한다
- context: 고른 주제·의도·먹는 약·근거. 근거 원문이 바뀌지 않게 통째로 마스킹하지 않고,
  사용자가 직접 쓴 처방 이름만 mask_text를 거친다
"""

from functools import cache
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.clients.masking import mask_text
from app.clients.openai_client import ChatTurn, call_with_tools, parse_structured
from app.clients.tool_calling import ToolChoice, ToolStep, ToolTurn
from app.core.tracing import record_prompt
from app.graph.adapters.base import DrugMention
from app.graph.messages import TOPIC_LABELS
from app.graph.routing import TOPIC_INTENTS
from app.graph.state import Evidence, RetrievalRoute, SubQuestion
from app.graph.tools import TOOL_SPECS
from app.schemas.chat import ChatRequest, HistoryItem, Intent, Topic

PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"

# [임시] 호출마다 제한 시간(초). 상담 전체 10초(NFR-007) 안에 의도 분류·검색·검증 시간을 남긴다.
# 의도 분류·질문 분해는 실패해도 주제 기본 의도·기본 경로로 돌아가므로 짧게 둔다.
# 실제 모델로 재 보고 조정한다
INTENT_TIMEOUT_SECONDS = 2.0
PLAN_TIMEOUT_SECONDS = 2.0
EXTRACT_TIMEOUT_SECONDS = 2.0
ANSWER_TIMEOUT_SECONDS = 5.0
# 도구를 고를 때와 답을 쓸 때 한 번씩, 보통 두 번 부른다
AGENT_TIMEOUT_SECONDS = 4.0

# 의도 분류·질문 분해에 넘기는 최근 대화 수 (되묻기에 대한 답을 이어 이해하는 데만 쓴다)
INTENT_HISTORY_SIZE = 4
PLAN_HISTORY_SIZE = 4
# [임시] 답변 생성에 넘기는 근거 개수 (프롬프트 길이·응답 시간)
MAX_ANSWER_EVIDENCE = 8

CHAT_ROLES: dict[str, Literal["user", "assistant"]] = {
    "USER": "user",
    "ASSISTANT": "assistant",
}


@cache
def _read_prompt(name: str) -> tuple[str, str]:
    """프롬프트와 버전. 버전은 내용으로 만들어 한 글자만 고쳐도 바뀐다."""
    text = (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    return text, sha256(text.encode()).hexdigest()[:8]


def load_prompt(name: str) -> str:
    text, version = _read_prompt(name)
    record_prompt(name, version)
    return text


def _to_turns(history: list[HistoryItem]) -> list[ChatTurn]:
    return [ChatTurn(role=CHAT_ROLES[h.role], content=h.content) for h in history]


# ---------------------------------------------------------------- 의도 분류


class IntentResult(BaseModel):
    """Structured Outputs 형식. Intent 값 중 하나만 고를 수 있다."""

    intent: Intent


def _intent_context(topic: Topic) -> str:
    # 주제별 의도는 routing.TOPIC_INTENTS에서 읽어 프롬프트와 표가 어긋나지 않게 한다
    intents = ", ".join(i.value for i in Intent if i in TOPIC_INTENTS[topic])
    return (
        f"[고른 주제] {topic.value} ({TOPIC_LABELS[topic]})\n[이 주제의 의도] {intents}"
    )


class LlmIntentClassifier:
    """고른 주제를 참고해 의도 하나를 고른다.

    다른 주제의 의도도 고를 수 있다. 그래야 check_topic_match가 주제 바꾸기를 안내한다.
    OpenAI 실패는 DependencyUnavailableError로 올라가고, 그래프가 주제 기본 의도로 대신한다.
    """

    async def classify(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> Intent:
        result = await parse_structured(
            instructions=load_prompt("classify_intent"),
            schema=IntentResult,
            user_input=text,
            context=_intent_context(topic),
            history=_to_turns(history[-INTENT_HISTORY_SIZE:]),
            timeout=INTENT_TIMEOUT_SECONDS,
        )
        return result.intent


# ---------------------------------------------------------------- 약 이름 찾기 (병용 확인)


class ExtractedDrugName(BaseModel):
    name: str = Field(description="사용자 문장에 쓰인 그대로의 약 이름")
    is_product_name: bool = Field(
        description="제품 이름이면 true, 종류 이름이나 성분 이름이면 false"
    )


class DrugNameExtraction(BaseModel):
    """Structured Outputs 형식. 약 이름이 없으면 빈 배열"""

    names: list[ExtractedDrugName]


class LlmDrugNameExtractor:
    """질문에 쓰인 약 이름만 뽑는다. itemSeq 확정은 코드(REG-10 이름 검색)가 한다.

    OpenAI 실패는 DependencyUnavailableError로 올라가고, 그래프가 약 이름을 되묻는다.
    """

    async def extract(self, text: str) -> list[DrugMention]:
        result = await parse_structured(
            instructions=load_prompt("extract_drug_names"),
            schema=DrugNameExtraction,
            user_input=text,
            timeout=EXTRACT_TIMEOUT_SECONDS,
        )
        return [
            DrugMention(n.name.strip(), n.is_product_name)
            for n in result.names
            if n.name.strip()
        ]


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


def _plan_context(intent: Intent, request: ChatRequest) -> str:
    # 질문 분해에 필요한 칸만 넘긴다. 처방 이름은 사용자가 쓴 글이라 마스킹한다
    medications = "\n".join(
        f"- medicationId={m.medication_id}, 이름={m.display_name}, "
        f"처방 이름={mask_text(m.prescription_name) if m.prescription_name else '-'}, "
        f"종류={m.medication_type.value}"
        for m in request.context.medications
    )
    return f"[의도] {intent.value}\n[먹는 약]\n{medications or '- 없음'}"


class LlmQueryPlanner:
    """복합 질문만 나눈다. 단일 질문이면 빈 리스트 → 그래프가 의도별 기본 경로를 쓴다.

    OpenAI 실패는 DependencyUnavailableError로 올라가고, 그래프가 기본 경로로 대신한다.
    """

    async def plan(
        self, text: str, intent: Intent, request: ChatRequest
    ) -> list[SubQuestion]:
        result = await parse_structured(
            instructions=load_prompt("plan_retrieval"),
            schema=RetrievalPlan,
            user_input=text,
            context=_plan_context(intent, request),
            history=_to_turns(request.history[-PLAN_HISTORY_SIZE:]),
            timeout=PLAN_TIMEOUT_SECONDS,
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


class AnswerDraft(BaseModel):
    """Structured Outputs 형식. 공통 모듈은 빈 응답을 503으로 바꾸므로,
    근거로 답할 수 없다는 것을 빈 글 대신 has_answer로 받는다."""

    has_answer: bool = Field(description="<근거>로 질문에 답할 수 있으면 true")
    answer: str = Field(description="답변. has_answer가 false면 빈 문자열")


class LlmAnswerWriter:
    """근거만으로 답변 초안을 쓴다. 근거로 답할 수 없으면 빈 문자열 → 그래프가 NO_EVIDENCE로 바꾼다."""

    async def write(
        self, question: str, intent: Intent, evidence: list[Evidence]
    ) -> str:
        blocks = "\n".join(
            f'<근거 id="{e.evidence_id}">{e.text}</근거>'
            for e in evidence[:MAX_ANSWER_EVIDENCE]
        )
        draft = await parse_structured(
            instructions=load_prompt("write_answer"),
            schema=AnswerDraft,
            user_input=question,
            # 근거는 공공 의약품 문서라 마스킹하지 않는다 (병원명 마스킹이 원문을 바꾼다)
            context=f"[의도] {intent.value}\n{blocks}",
            timeout=ANSWER_TIMEOUT_SECONDS,
        )
        return draft.answer.strip() if draft.has_answer else ""


# ---------------------------------------------------------------- agent (도구 고르기·답변 쓰기)


class LlmAgentModel:
    """부를 때마다 같은 프롬프트(chat_agent)와 도구 목록을 보낸다. 달라지는 것은 steps뿐이다.

    먹는 약·건강 정보·기록(request.context)은 보내지 않는다. 필요하면 도구가 찾아 결과로 넘긴다.
    OpenAI 실패는 DependencyUnavailableError로 올라가고, 상담이 503으로 끝난다.
    """

    async def decide(
        self,
        text: str,
        request: ChatRequest,
        steps: list[ToolStep],
        tool_choice: ToolChoice,
    ) -> ToolTurn:
        return await call_with_tools(
            instructions=load_prompt("chat_agent"),
            history=_to_turns(request.history),
            context=f"[고른 주제] {TOPIC_LABELS[request.topic]}",
            user_input=text,
            steps=steps,
            tools=TOOL_SPECS,
            tool_choice=tool_choice,
            timeout=AGENT_TIMEOUT_SECONDS,
        )
