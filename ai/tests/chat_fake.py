"""상담 그래프 테스트용 가짜 어댑터와 요청 견본. 외부 호출을 하지 않는다."""

import asyncio
from dataclasses import replace
from typing import Any

from app.graph.adapters.base import (
    DependencyUnavailableError,
    DosageLimit,
    DrugCandidate,
    DrugMention,
    GuardrailResult,
    IngredientAmount,
    SafetyCheckOutcome,
)
from app.graph.deps import ChatDeps
from app.graph.state import Evidence, GuardVerdict, SubQuestion
from app.schemas.chat import (
    ActionCard,
    ChatRequest,
    HistoryItem,
    Intent,
    Profile,
    Source,
    Topic,
)

NOW = "2026-12-21T13:20:00+09:00"

# 추가 복용 테스트용 일반약 (시연용 가상 데이터). make_request(..., medications=[OTC_MEDICATION])
OTC_SEQ = "200000010"
OTC_MEDICATION: dict[str, Any] = {
    "medicationId": 50,
    "itemSeq": OTC_SEQ,
    "displayName": "◎◎정",
    "medicationType": "OTC",
    "doseAmount": 1,
    "doseUnit": "정",
    "durationType": "AS_NEEDED",
}


def make_request(topic: Topic, content: str, **context: Any) -> ChatRequest:
    """CHT-06 요청 예시를 바탕으로 한 시연용 가상 데이터 (실제 처방 정보 아님)."""
    body: dict[str, Any] = {
        "sessionId": 120,
        "topic": topic.value,
        "content": content,
        "history": [],
        "context": {
            "now": NOW,
            "profile": {"birthDate": "1954-03-02", "diseaseCodes": ["HYPERTENSION"]},
            "medications": [
                {
                    "medicationId": 31,
                    "itemSeq": "200000001",
                    "displayName": "○○정",
                    "medicationType": "PRESCRIPTION",
                    "prescriptionName": "감기약",
                    "doseAmount": 1,
                    "doseUnit": "정",
                    "dailyFrequency": 3,
                    "durationType": "CUSTOM",
                    "schedules": [
                        {
                            "timingType": "AFTER_MEAL",
                            "slotType": "LUNCH",
                            "offsetMinutes": 30,
                        }
                    ],
                },
                {
                    "medicationId": 40,
                    "itemSeq": "200000099",
                    "displayName": "△△ 비타민",
                    "medicationType": "SUPPLEMENT",
                    "doseAmount": 1,
                    "doseUnit": "정",
                    "durationType": "CONTINUOUS",
                },
            ],
            "todayDoses": [],
            "yesterdayDoses": [],
            **context,
        },
    }
    return ChatRequest.model_validate(body)


def make_source(item_seq: str = "200000004", section: str = "효능") -> Source:
    return Source(
        item_seq=item_seq,
        item_name="○○정",
        source_name="식약처 의약품개요정보(e약은요)",
        section=section,
    )


def make_ingredient(code: str, name: str) -> IngredientAmount:
    """함량은 증상 문의에서 쓰지 않아 비워 둔다"""
    return IngredientAmount(
        ingredient_code=code,
        ingredient_name=name,
        active_amount=None,
        salt_amount=None,
        unit=None,
        per_amount=None,
        per_unit=None,
    )


class RecordingMasker:
    def __init__(self, replace_from: str = "", replace_to: str = "") -> None:
        self.replace_from = replace_from
        self.replace_to = replace_to

    async def mask(self, text: str) -> str:
        if not self.replace_from:
            return text
        return text.replace(self.replace_from, self.replace_to)


class FakeGuardrail:
    def __init__(self, result: GuardrailResult | None = None) -> None:
        self.result = result or GuardrailResult(verdict=GuardVerdict.PASS)
        self.texts: list[str] = []

    async def check_input(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> GuardrailResult:
        self.texts.append(text)
        return self.result


class FakeClassifier:
    def __init__(self, intent: Intent) -> None:
        self.intent = intent
        self.texts: list[str] = []

    async def classify(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> Intent:
        self.texts.append(text)
        return self.intent


class BrokenClassifier:
    async def classify(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> Intent:
        raise DependencyUnavailableError("openai")


class FakeDrugNameExtractor:
    def __init__(self, mentions: list[DrugMention] | None = None) -> None:
        self.mentions = mentions or []
        self.texts: list[str] = []

    async def extract(self, text: str) -> list[DrugMention]:
        self.texts.append(text)
        return self.mentions


class BrokenDrugNameExtractor:
    async def extract(self, text: str) -> list[DrugMention]:
        raise DependencyUnavailableError("openai")


class FakeDrugFinder:
    """이름마다 돌려줄 후보를 정해 둔다. 정하지 않은 이름은 빈 리스트"""

    def __init__(self, results: dict[str, list[DrugCandidate]] | None = None) -> None:
        self.results = results or {}
        self.names: list[str] = []

    async def find(self, name: str) -> list[DrugCandidate]:
        self.names.append(name)
        return self.results.get(name, [])


class FakeDosageLimitFinder:
    """약마다 돌려줄 DRG-02 값을 정해 둔다. 정하지 않은 약은 None"""

    def __init__(self, limits: dict[str, DosageLimit] | None = None) -> None:
        self.limits = limits or {}
        self.calls: list[tuple[str, int | None]] = []

    async def find(self, item_seq: str, age: int | None) -> DosageLimit | None:
        self.calls.append((item_seq, age))
        return self.limits.get(item_seq)


class FakeIngredientFinder:
    """약마다 돌려줄 DRG-01 성분을 정해 둔다. 정하지 않은 약은 결과에서 빠진다"""

    def __init__(
        self, ingredients: dict[str, list[IngredientAmount]] | None = None
    ) -> None:
        self.ingredients = ingredients or {}
        self.calls: list[list[str]] = []

    async def find(self, item_seqs: list[str]) -> dict[str, list[IngredientAmount]]:
        self.calls.append(item_seqs)
        return {s: self.ingredients[s] for s in item_seqs if s in self.ingredients}


class FakeSearcher:
    def __init__(self, evidence: list[Evidence] | None = None) -> None:
        self.evidence = evidence or []
        self.calls: list[SubQuestion] = []

    async def search(self, sub_question: SubQuestion) -> list[Evidence]:
        self.calls.append(sub_question)
        return self.evidence


class FakeAlcoholFinder:
    def __init__(self, evidence: list[Evidence] | None = None) -> None:
        self.evidence = evidence or []
        self.calls: list[list[str]] = []

    async def find(self, item_seqs: list[str]) -> list[Evidence]:
        self.calls.append(item_seqs)
        return self.evidence


class FakeSafetyChecker:
    def __init__(self, outcome: SafetyCheckOutcome | None = None) -> None:
        self.outcome = outcome or SafetyCheckOutcome()
        self.calls: list[dict[str, Any]] = []

    async def check(
        self,
        profile: Profile,
        current_item_seqs: list[str],
        candidate_item_seqs: list[str],
        checks: list[str],
    ) -> SafetyCheckOutcome:
        self.calls.append(
            {
                "current": current_item_seqs,
                "candidate": candidate_item_seqs,
                "checks": checks,
            }
        )
        return self.outcome


class FakeWriter:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.call_count = 0

    async def write(
        self, question: str, intent: Intent, evidence: list[Evidence]
    ) -> str:
        self.call_count += 1
        return self.answer


class FakePlanner:
    def __init__(self, card: ActionCard | None) -> None:
        self.card = card

    async def plan(
        self, intent: Intent, request: ChatRequest, masked_content: str
    ) -> ActionCard | None:
        return self.card


class SlowSearcher:
    async def search(self, sub_question: SubQuestion) -> list[Evidence]:
        await asyncio.sleep(5)
        return []


class BrokenSearcher:
    async def search(self, sub_question: SubQuestion) -> list[Evidence]:
        raise DependencyUnavailableError("search")


def make_deps(**overrides: Any) -> ChatDeps:
    return replace(ChatDeps(), **overrides)


def make_symptom_deps(**overrides: Any) -> ChatDeps:
    """증상 문의가 답변까지 가는 묶음: 두통에 쓰는 일반약 하나, 성분 하나, SAF-01 경고 없음"""
    source = make_source()
    defaults: dict[str, Any] = {
        "intent_classifier": FakeClassifier(Intent.SYMPTOM_INQUIRY),
        "document_searcher": FakeSearcher(
            [Evidence("SRC:10231", "이 약은 두통, 치통, 발열 등에 사용합니다.", source)]
        ),
        "ingredient_finder": FakeIngredientFinder(
            {source.item_seq: [make_ingredient("M040702", "아세트아미노펜")]}
        ),
        "safety_checker": FakeSafetyChecker(
            SafetyCheckOutcome(checked_item_seqs=(source.item_seq,))
        ),
    }
    return make_deps(**{**defaults, **overrides})


class FakeQueryPlanner:
    def __init__(self, sub_questions: list[SubQuestion] | None = None) -> None:
        self.sub_questions = sub_questions or []

    async def plan(
        self, text: str, intent: Intent, request: ChatRequest
    ) -> list[SubQuestion]:
        return self.sub_questions


class BrokenQueryPlanner:
    async def plan(
        self, text: str, intent: Intent, request: ChatRequest
    ) -> list[SubQuestion]:
        raise DependencyUnavailableError("openai")


class FakeLlm:
    """clients/openai_client.parse_structured 대신 쓴다. 넘긴 인자를 그대로 남긴다."""

    def __init__(self, result: Any = None) -> None:
        self.result = result
        self.calls: list[dict[str, Any]] = []

    async def parse_structured(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.result
