"""상담 그래프 상태

노드는 필요한 값만 읽고 바꾼 값만 돌려준다 (LangGraph 기본 덮어쓰기)
병렬로 같은 칸을 쓰는 노드가 없어 리스트 칸에도 합치기 함수(reducer)를 두지 않는다
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TypedDict

from app.clients.tool_calling import ToolStep, ToolTurn
from app.schemas.chat import ActionCard, Card, ChatRequest, Intent, ResponseType, Source


class GuardVerdict(StrEnum):
    """GRD-01 check_input() verdict 값"""

    PASS = "PASS"
    EMERGENCY = "EMERGENCY"
    REFUSE = "REFUSE"


class RetrievalRoute(StrEnum):
    """하위 질문 하나를 어디서 찾을지 (CHT-06: 그래프 SAF-01·SAF-03 / 문서 SRC-01 / 내 기록)"""

    SAFETY_CHECK = "SAFETY_CHECK"  # SAF-01 병용금기, 같은 성분 등
    ALCOHOL_CAUTION = "ALCOHOL_CAUTION"  # SAF-03 음주 주의
    DOCUMENT_SEARCH = "DOCUMENT_SEARCH"  # SRC-01 하이브리드 검색
    # 요청 context(먹는 약, 복용 기록). 일정, 기록은 검색하지 않는다
    MY_RECORD = "MY_RECORD"


class Agent(StrEnum):
    """담당 Agent ('상담 라우팅 Agent' 질문 주제와 담당 Agent 표)

    그래프 안에서 분기·로그에만 쓰고 CHT-06 응답에는 넣지 않는다
    """

    DOSE_RECORD = "DOSE_RECORD"  # 복약 기록·변경 Agent (확인 카드)
    COMBINATION = "COMBINATION"  # 병용 확인 Agent (음주 질문 포함)
    EXTRA_DOSE = "EXTRA_DOSE"  # 추가 복용 Agent
    SYMPTOM = "SYMPTOM"  # 증상 문의 Agent
    SIDE_EFFECT = "SIDE_EFFECT"  # 부작용 문의 Agent (기록하지 않음)
    INFO_SEARCH = "INFO_SEARCH"  # 약 정보·질병 검색 Agent (Should)
    # 담당 Agent 없이 고정 문구로 답한다 (등록 안내, 추천 거절, 답변 범위 안내, 되묻기)
    # 대화형 약 등록 Agent는 Could라 그 전까지 등록 요청도 여기서 안내한다
    GUIDE = "GUIDE"


# 증상 하나 = 매핑표(symptom_efficacy.csv)의 허가 효능 용어들. 예: ("두통", "편두통", "머리무거움")
Symptom = tuple[str, ...]


@dataclass(frozen=True)
class SubQuestion:
    """질문 분해 결과 하나. 경로마다 필요한 값만 채운다."""

    text: str
    route: RetrievalRoute
    search_type: str = "AUTO"  # SRC-01 searchType: AUTO / NAME / SYMPTOM
    sections: tuple[str, ...] = ()  # SRC-01 filters.sections
    etc_otc: str | None = None  # SRC-01 filters.etcOtc (증상 문의는 OTC만)
    item_seqs: tuple[str, ...] = ()  # SRC-01 filters.itemSeqs, SAF-03 itemSeqs
    candidate_item_seqs: tuple[str, ...] = ()  # SAF-01 candidateItemSeqs
    checks: tuple[str, ...] = ()  # SAF-01 checks
    # text로 근거를 찾지 못하면 하나씩 다시 찾을 검색어 (증상 문의의 허가 효능 용어)
    fallback_texts: tuple[str, ...] = ()
    # 증상 문의만 채운다. 효능에 이 용어가 적힌 약을 성분 구성마다 하나씩 찾는다.
    # 질문 분해(LLM)가 만든 질문은 비어 있어 일반 검색으로 찾는다
    efficacy_terms: tuple[str, ...] = ()
    # efficacy_terms로 찾을 때 뺄 약 (처방약으로 등록한 약)
    exclude_item_seqs: tuple[str, ...] = ()


@dataclass(frozen=True)
class Evidence:
    """답변 근거 하나 = GRD-02 verify_evidence()의 evidence 입력

    evidence_id 형식: SRC:{chunkId} / SAF:{warningType}:{itemSeq}:{relatedItemSeq}:{순번} / ALC:{itemSeq}:{순번} / REC:{doseRecordId}
    / LIM:{itemSeq}:{성분코드} (하루 최대 용량) / DOSE:{itemSeq}:{성분코드} (오늘 복용량 계산)
    / ING:{itemSeq} (증상 문의 성분 안내. 그 성분이 든 일반의약품 하나의 효능이 출처)
    순번은 0부터, SAF는 같은 warningType/itemSeq/relatedItemSeq 경고끼리(상대 약이 없으면 '-'), ALC는 약 하나의 sentences[] 안에서 매긴다
    retrieve_evidence가 ID로 중복을 지우므로, 서로 다른 근거는 ID가 달라야 한다
    """

    evidence_id: str
    text: str
    source: Source | None = None  # 내 기록(REC) 근거는 출처 태그가 없다


class ChatState(TypedDict, total=False):
    # 입력
    request: ChatRequest
    has_image: bool
    # 마스킹
    masked_content: str
    # 위험 증상·답변 범위 (GRD-01)
    guard_verdict: GuardVerdict
    # 의도 분류·주제 확인, 담당 Agent
    intent: Intent
    agent: Agent
    # 증상 문의: 질문에서 찾은 증상 (매핑표의 허가 효능 용어)
    symptoms: list[Symptom]
    # 병용 확인·추가 복용: 질문 속 약을 DB 약으로 확정한 것 (병용 확인은 SAF-01 candidateItemSeqs)
    candidate_item_seqs: list[str]
    # 질문 분해 및 경로 선택, 근거
    sub_questions: list[SubQuestion]
    evidence: list[Evidence]
    # agent: 이번에 모델이 고른 도구(또는 답변), 지금까지 고른 도구와 결과
    agent_turn: ToolTurn
    agent_steps: list[ToolStep]
    # 답변 끝에 코드가 그대로 붙일 안내 (ToolResult.notices)
    notices: list[str]
    # 답변 생성
    draft_answer: str
    # 응답 (CHT-06 data). 이 칸이 채워지면 build_response로 끝낸다
    response_type: ResponseType
    content: str
    sources: list[Source]
    cards: list[Card]
    action_card: ActionCard | None
