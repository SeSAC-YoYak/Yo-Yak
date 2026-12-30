"""상담 그래프가 부르는 모듈의 입출력 약속 (Protocol).

다른 담당자의 실제 구현이 들어오면 그 구현을 이 약속에 맞게 감싸 ChatDeps에 넣는다.
그래프·노드 코드는 바꾸지 않는다.

| 어댑터 | 명세 | 담당 | 연결 예정 (WBS) |
| --- | --- | --- | --- |
| Masker | 상담 질문 마스킹 (정책정의서 4번) | 유지수 | 12/18 |
| Guardrail | GRD-01 guardrail.check_input() (app/guardrail/ LlmGuardrail, 연결됨) | 김성은 | 분류 모델이 판정, 실패하면 규칙(RuleGuardrail) |
| SafetyChecker | SAF-01 SafetyCheckService | 한수민 | 12/30 adapters/safety_check.py (연결됨) |
| AlcoholCautionFinder | SAF-03 /ai/v1/alcohol-cautions | 한수민 | 4주차 |
| AnswerWriter | 답변 생성 (clients/ 공통 OpenAI 모듈 + prompts/) | 김규리 | 12/15 |
| Verifier | GRD-02 verifier.verify_evidence() | 김성은 | 5주차 |
| ActionPlanner | 확인 카드 payload (CHT-04와 맞춤) | 김규리 | 5주차 말로 복용 체크 |
| AgentModel | 도구 고르기·답변 쓰기 (clients/ 도구 호출 + prompts/chat_agent.md) | 김규리 | 12/30 |
| QueryPlanner | 질문 분해·경로 선택 (에이전트형 RAG) | 김규리 | 12/15 |
| IntentClassifier | 의도 분류 (clients/ Structured Outputs + prompts/) | 김규리 | 12/16 |
| DrugNameExtractor | 질문 속 약 이름 찾기 (clients/ Structured Outputs + prompts/) | 김규리 | 12/21 |
| DrugFinder | REG-10 DrugSearchService | 유지수 | 12/22 adapters/drug_search.py |
| DosageLimitFinder | DRG-02 /ai/v1/drugs/{itemSeq}/dosage-limits | 한수민 | DRG-02 구현 이후 |
| IngredientFinder | DRG-01 DrugInfoService | 한수민 | 12/30 adapters/ingredient_lookup.py (연결됨) |
| DocumentSearcher | SRC-01 /ai/v1/search | 한수민 | 12/23 adapters/document_search.py |
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol

from app.clients.tool_calling import ToolChoice, ToolStep, ToolTurn

# 정의는 core/exceptions.py에 있다. 기존 import 경로를 유지하려고 여기서도 내보낸다.
from app.core.exceptions import DependencyUnavailableError  # noqa: F401
from app.graph.state import Evidence, GuardVerdict, SubQuestion
from app.schemas.chat import (
    ActionCard,
    ChatRequest,
    HistoryItem,
    Intent,
    Profile,
    Topic,
)
from app.schemas.safety_check import UncheckedItem


@dataclass(frozen=True)
class GuardrailResult:
    """GRD-01 GuardrailResult. card는 그래프가 verdict로 만든다."""

    verdict: GuardVerdict
    reply: str | None = None
    refusal_reason: str | None = None  # DIAGNOSIS / RX_DOSE_CHANGE / RX_STOP_DECISION
    matched_symptoms: tuple[str, ...] = ()


@dataclass(frozen=True)
class VerifyResult:
    """GRD-02 VerifyResult 중 그래프가 쓰는 값."""

    has_evidence: bool
    verified_answer: str
    evidence_ids: tuple[
        str, ...
    ] = ()  # 남은 문장들이 기댄 근거 ID. 출처 태그를 이것으로 고른다
    removed_sentences: tuple[str, ...] = ()
    blocked_phrases: tuple[str, ...] = ()


@dataclass(frozen=True)
class SafetyCheckOutcome:
    """SAF-01 결과를 근거와 화면 경고로 나눈 것."""

    evidence: tuple[Evidence, ...] = ()
    warnings: tuple[
        dict[str, Any], ...
    ] = ()  # SAF-01 warnings에 그 약의 itemSeq·itemName을 더한 것 (CHECK_RESULT 카드)
    # results[].checked가 true인 후보 약. 여기 없으면 확인하지 못한 약이라 증상 문의에서 안내하지 않는다
    checked_item_seqs: tuple[str, ...] = ()
    # results[].notices에 그 약의 itemSeq를 더한 것. 문구에 약 이름이 없어 함께 담는다
    # 경고는 아니지만 다 확인하지 못했다는 안내 등 (12/28 추가)
    notices: tuple[dict[str, Any], ...] = ()
    # uncheckedChecks 그대로. 이 사용자에게 필요한데 확인하지 못한 항목
    unchecked_checks: tuple[str, ...] = ()
    # uncheckedItems 그대로. 후보 약뿐 아니라 지금 먹는 약도 온다 (그 약과의 병용금기를 확인하지 못함)
    unchecked_items: tuple[UncheckedItem, ...] = ()


@dataclass(frozen=True)
class DrugMention:
    """질문에서 찾은 약 이름 하나 (병용 확인)"""

    name: str  # 사용자 문장에 쓰인 그대로
    # 제품 이름이면 True. '감기약' 같은 종류 이름, '아세트아미노펜' 같은 성분 이름은 False
    is_product_name: bool


@dataclass(frozen=True)
class DrugCandidate:
    """REG-10 results[]중 그래프가 사용하는 값"""

    item_seq: str
    item_name: str
    similarity: float  # 0~1, 정확 일치는 1.0
    # REG-10 isCorrected: 오타를 보정해 찾은 결과. 응답 전체 값이라 어댑터가 결과마다 같은 값을 넣는다
    is_corrected: bool = False
    # REG-10 etcOtc: OTC / ETC. 모르면 None (추가 복용에서는 처방약처럼 거절한다)
    etc_otc: str | None = None


@dataclass(frozen=True)
class IngredientAmount:
    """DRG-01 ingredients[] 하나. perAmount perUnit(1정, 100mL 등)에 든 양을 출처별로 받는다 (12/22 결정)

    itemNameAmount는 기준을 알 수 없어 합산에 쓰지 않으므로 받지 않는다.
    """

    # mtralCode(M코드). 같은 성분도 약마다 다를 수 있어 이 값만으로 묶지 않는다
    ingredient_code: str
    ingredient_name: str  # DUR 규칙(ingredientDailyMax)과는 이 이름으로 맞춘다
    # 유효성분 기준. 염이 아닌 성분(성분명 = DUR 성분명)은 saltAmount와 같은 값
    active_amount: float | None
    salt_amount: float | None  # 염 기준 원료 함량
    unit: str | None  # 두 값의 공통 단위. 환산할 수 있으면 mg
    per_amount: float | None  # 함량의 기준 분량 (1정 → 1, 100mL 중 → 100)
    per_unit: str | None  # 정 / 캡슐 / 포 / mL / g / 회. 복용량 단위와 같은 말
    # durCodes(D코드) 전부. 연결이 없으면 빈 값.
    # 하나라도 겹치거나 ingredient_code가 같으면 같은 성분이다 (DRG-01 12/29)
    dur_codes: tuple[str, ...] = ()


class MaxBasis(str, Enum):
    """DRG-02 ingredientDailyMax[].basis: 최대량이 어느 함량 기준으로 적혔는지"""

    SALT = "SALT"
    ACTIVE = "ACTIVE"
    UNKNOWN = "UNKNOWN"


class MaxPeriod(str, Enum):
    DAY = "DAY"
    WEEK = "WEEK"


@dataclass(frozen=True)
class IngredientDailyMax:
    """DRG-02 ingredientDailyMax[] 하나 (DUR 용량주의). 복합제 규칙은 성분별로 나눠 온다"""

    ingredient_name: str
    max_daily_qty: str | None  # DUR 원문 (MAX_QTY)
    max_amount: float | None  # 숫자 하나로 만들 수 없으면 None
    max_unit: str | None  # 환산할 수 있으면 mg
    basis: MaxBasis
    period: MaxPeriod
    condition: str | None  # 적용 조건 원문 ('고령자' 등)
    source_name: str


@dataclass(frozen=True)
class DosageLimit:
    """DRG-02 data 중 추가 복용 계산에 쓰는 값. 범위 값은 나이에 맞는 applied에서 가져온다"""

    item_seq: str
    item_name: str
    dose_unit: str | None = None  # applied.doseUnit (정 / 캡슐 / 포 / mL)
    dose_max: float | None = None  # applied.doseMax: 1회 최대량
    daily_max: float | None = None  # applied.dailyMax
    daily_max_unit: str | None = None
    # DUR_CAPACITY / UD_DOC / CALCULATED / EASY_DOC / EASY_CALCULATED
    limit_source: str | None = None
    ingredient_daily_max: tuple[IngredientDailyMax, ...] = ()


class Masker(Protocol):
    async def mask(self, text: str) -> str: ...


class Guardrail(Protocol):
    async def check_input(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> GuardrailResult: ...


class IntentClassifier(Protocol):
    async def classify(
        self, text: str, topic: Topic, history: list[HistoryItem]
    ) -> Intent: ...


class DrugNameExtractor(Protocol):
    """질문에 쓰인 약 이름만 뽑는다. 없으면 빈 리스트. itemSeq 확정은 하지 않는다."""

    async def extract(self, text: str) -> list[DrugMention]: ...


class DrugFinder(Protocol):
    """REG-10. 이름 하나로 DB 약 후보를 찾는다 (type=ALL: 전문·일반 전체). 없으면 빈 리스트."""

    async def find(self, name: str) -> list[DrugCandidate]: ...


class DosageLimitFinder(Protocol):
    """DRG-02. 나이에 맞는 허가 용법과 하루 최대 용량. DB에 없는 약이면 None"""

    async def find(self, item_seq: str, age: int | None) -> DosageLimit | None: ...


class IngredientFinder(Protocol):
    """DRG-01 ingredients. 약마다 주성분과 함량. 모르는 약은 결과에서 뺀다"""

    async def find(self, item_seqs: list[str]) -> dict[str, list[IngredientAmount]]: ...


class DocumentSearcher(Protocol):
    """SRC-01. results[]를 Evidence(SRC:{chunkId}, content, Source)로 바꿔 돌려준다."""

    async def search(self, sub_question: SubQuestion) -> list[Evidence]: ...


class SafetyChecker(Protocol):
    """SAF-01. warnings[]마다 Evidence(SAF:{warningType}:{itemSeq}:{relatedItemSeq}:{순번})
    text에는 message와 약 이름, 성분, evidence.text를 함께 적는다. 상대 약이 없으면 relatedItemSeq 자리는 '-'

    같은 약/같은 종류 경고가 여러 개일 수 있다 (예: DUPLICATE_INGREDIENT 2건, 질환별 DISEASE)
    순번은 같은 warningType/itemSeq/relatedItemSeq 경고끼리 SAF-01 응답 순서대로 0부터 매긴다
    """

    async def check(
        self,
        profile: Profile,
        current_item_seqs: list[str],
        candidate_item_seqs: list[str],
        checks: list[str],
    ) -> SafetyCheckOutcome: ...


class AlcoholCautionFinder(Protocol):
    """SAF-03. hasCaution이 true인 약의 sentences[]만 Evidence(ALC:{itemSeq}:{순번})로.

    hasCaution false는 '술과 문제없다'가 아니라 '확인된 정보 없음'이다. 근거로 만들지 않는다.
    """

    async def find(self, item_seqs: list[str]) -> list[Evidence]: ...


class AnswerWriter(Protocol):
    """근거만으로 답변 초안을 쓴다. 약사 확인 문장은 그래프가 붙이므로 넣지 않는다."""

    async def write(
        self, question: str, intent: Intent, evidence: list[Evidence]
    ) -> str: ...


class Verifier(Protocol):
    async def verify(
        self,
        answer: str,
        evidence: list[Evidence],
        user_context: dict[str, Any] | None,
    ) -> VerifyResult: ...


class ActionPlanner(Protocol):
    """확인 카드 하나를 만든다 (12/14 회의 5: 한 답변에 카드 1장). 대상을 못 고르면 None."""

    async def plan(
        self, intent: Intent, request: ChatRequest, masked_content: str
    ) -> ActionCard | None: ...


class AgentModel(Protocol):
    """질문과 지금까지의 도구 결과를 보고, 다음 도구를 고르거나 답을 쓴다."""

    async def decide(
        self,
        text: str,
        request: ChatRequest,
        steps: list[ToolStep],
        tool_choice: ToolChoice,
    ) -> ToolTurn: ...


class QueryPlanner(Protocol):
    """복합 질문을 하위 질문으로 나눈다
    단일 질문이거나 판단이 어려우면 빈 리스트

    돌려준 하위 질문은 그래프가 규칙(허용 경로, OTC, 먹는 약)으로 다시 거른다
    """

    async def plan(
        self, text: str, intent: Intent, request: ChatRequest
    ) -> list[SubQuestion]: ...
