"""어댑터 임시 구현. 실제 모듈이 들어오기 전 그래프를 끝까지 돌려 보기 위한 것이다.

외부 호출(OpenAI·DB·Neo4j)을 하지 않는다. 시연·배포에 쓰지 않는다.
"""

import re
from typing import Any

from app.graph.adapters.base import (
    DosageLimit,
    DrugCandidate,
    DrugMention,
    GuardrailResult,
    IngredientAmount,
    SafetyCheckOutcome,
    VerifyResult,
)
from app.graph.routing import TOPIC_DEFAULT_INTENT
from app.graph.state import Evidence, GuardVerdict, SubQuestion
from app.schemas.chat import (
    ActionCard,
    ChatRequest,
    HistoryItem,
    Intent,
    Profile,
    Topic,
)

# GRD-02 설명의 금지 표현 + SAF-03의 '마셔도 돼요' (정책정의서 4번, NFR-006)
FORBIDDEN_PHRASES = ("먹어도 돼요", "이 약 드세요", "마셔도 돼요")

SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
# 임시 답변에 넣는 근거 개수
MAX_ECHO_EVIDENCE = 3


class PassThroughMasker:
    """그대로 돌려준다. 상담 질문은 메인 서버가 AI 서버로 보내기 전에 가린다 (정책정의서 4번, 12/11).

    유지수 담당 마스킹 모듈이 들어오면 교체해 AI 서버에서도 한 번 더 가린다.
    """

    async def mask(self, text: str) -> str:
        return text


class PassGuardrail:
    """항상 PASS. GRD-01(김성은)이 들어오기 전까지만 쓴다."""

    async def check_input(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> GuardrailResult:
        return GuardrailResult(verdict=GuardVerdict.PASS)


class TopicDefaultIntentClassifier:
    """고른 주제로만 의도를 정한다. OpenAI 없이 그래프를 돌릴 때 쓴다.

    실제 분류는 llm.LlmIntentClassifier
    """

    async def classify(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> Intent:
        return TOPIC_DEFAULT_INTENT[topic]


class NoDrugNameExtractor:
    """약 이름을 찾지 않는다. 그래프는 약 이름을 되묻는다. 실제 구현은 llm.LlmDrugNameExtractor"""

    async def extract(self, text: str) -> list[DrugMention]:
        return []


class EmptyDrugFinder:
    """찾은 약이 없다고 돌려준다. 실제 구현은 drug_search.SearchDrugFinder (DB 연결 풀이 필요)"""

    async def find(self, name: str) -> list[DrugCandidate]:
        return []


class EmptyDosageLimitFinder:
    """하루 최대 용량을 모른다고 돌려준다. 그래프는 '확인된 정보가 없어요'로 답한다. DRG-02로 교체"""

    async def find(self, item_seq: str, age: int | None) -> DosageLimit | None:
        return None


class EmptyIngredientFinder:
    """성분을 모른다고 돌려준다. DRG-01로 교체"""

    async def find(self, item_seqs: list[str]) -> dict[str, list[IngredientAmount]]:
        return {}


class EmptyDocumentSearcher:
    async def search(self, sub_question: SubQuestion) -> list[Evidence]:
        return []


class EmptySafetyChecker:
    async def check(
        self,
        profile: Profile,
        current_item_seqs: list[str],
        candidate_item_seqs: list[str],
        checks: list[str],
    ) -> SafetyCheckOutcome:
        return SafetyCheckOutcome()


class EmptyAlcoholCautionFinder:
    async def find(self, item_seqs: list[str]) -> list[Evidence]:
        return []


class EvidenceEchoAnswerWriter:
    """근거 문장을 그대로 이어 붙인다. 12/15 clients/ + prompts/ 답변 생성으로 교체."""

    async def write(
        self, question: str, intent: Intent, evidence: list[Evidence]
    ) -> str:
        return " ".join(e.text for e in evidence[:MAX_ECHO_EVIDENCE])


class SubstringVerifier:
    """근거 원문 안에 그대로 있는 문장만 남기고 금지 표현 문장은 뺀다. GRD-02(김성은)로 교체."""

    async def verify(
        self,
        answer: str,
        evidence: list[Evidence],
        user_context: dict[str, Any] | None,
    ) -> VerifyResult:
        kept: list[str] = []
        removed: list[str] = []
        blocked: list[str] = []
        used_ids: list[str] = []
        for sentence in SENTENCE_BOUNDARY.split(answer.strip()):
            if not sentence:
                continue
            hits = [p for p in FORBIDDEN_PHRASES if p in sentence]
            if hits:
                blocked.extend(hits)
                removed.append(sentence)
                continue
            ids = [e.evidence_id for e in evidence if sentence in e.text]
            if not ids:
                removed.append(sentence)
                continue
            kept.append(sentence)
            used_ids.extend(i for i in ids if i not in used_ids)
        return VerifyResult(
            has_evidence=bool(kept),
            verified_answer=" ".join(kept),
            evidence_ids=tuple(used_ids),
            removed_sentences=tuple(removed),
            blocked_phrases=tuple(blocked),
        )


class NoActionPlanner:
    """확인 카드를 만들지 않는다. 5주차 말로 복용 체크·대화로 수정 작업에서 교체."""

    async def plan(
        self, intent: Intent, request: ChatRequest, masked_content: str
    ) -> ActionCard | None:
        return None


class NoQueryPlanner:
    """나누지 않는다. 그래프가 의도별 기본 경로(규칙)를 쓴다."""

    async def plan(
        self, text: str, intent: Intent, request: ChatRequest
    ) -> list[SubQuestion]:
        return []
