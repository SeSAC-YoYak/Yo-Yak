"""상담 그래프 상태

노드는 필요한 값만 읽고 바꾼 값만 돌려준다 (LangGraph 기본 덮어쓰기)
병렬로 같은 칸을 쓰는 노드가 없어 리스트 칸에도 합치기 함수(reducer)를 두지 않는다
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TypedDict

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


@dataclass(frozen=True)
class Evidence:
    """답변 근거 하나 = GRD-02 verify_evidence()의 evidence 입력

    evidence_id 형식: SRC:{chunkId} / SAF:{warningType}:{itemSeq}:{순번} / ALC:{itemSeq}:{순번} / REC:{doseRecordId}
    순번은 0부터, SAF는 같은 warningType/itemSeq 경고끼리, ALC는 약 하나의 sentences[] 안에서 매긴다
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
    # 의도 분류·주제 확인
    intent: Intent
    # 질문 분해 및 경로 선택, 근거
    sub_questions: list[SubQuestion]
    evidence: list[Evidence]
    # 답변 생성
    draft_answer: str
    # 응답 (CHT-06 data). 이 칸이 채워지면 build_response로 끝낸다
    response_type: ResponseType
    content: str
    sources: list[Source]
    cards: list[Card]
    action_card: ActionCard | None
