"""그래프 실행 때 넘기는 의존 묶음 (LangGraph context_schema)

노드는 runtime.context로 어댑터를 꺼내 쓴다
테스트는 가짜 어댑터를 넣은 ChatDeps를 넘긴다
실제 구현이 들어오면 여기 기본값만 바꾼다
"""

from dataclasses import dataclass, field

from app.clients.masking import RegexMasker
from app.graph.adapters.base import (
    ActionPlanner,
    AgentModel,
    AlcoholCautionFinder,
    AnswerWriter,
    DocumentSearcher,
    DosageLimitFinder,
    DrugFinder,
    DrugNameExtractor,
    Guardrail,
    IngredientFinder,
    IntentClassifier,
    Masker,
    QueryPlanner,
    SafetyChecker,
    Verifier,
)
from app.graph.adapters.evidence_verifier import LlmVerifier
from app.graph.adapters.llm import LlmAgentModel
from app.graph.adapters.stubs import (
    EmptyAlcoholCautionFinder,
    EmptyDocumentSearcher,
    EmptyDosageLimitFinder,
    EmptyDrugFinder,
    EmptyIngredientFinder,
    EmptySafetyChecker,
    EvidenceEchoAnswerWriter,
    NoActionPlanner,
    NoDrugNameExtractor,
    NoQueryPlanner,
    TopicDefaultIntentClassifier,
)
from app.guardrail.input_guard import LlmGuardrail


@dataclass(frozen=True)
class ChatDeps:
    masker: Masker = field(default_factory=RegexMasker)
    guardrail: Guardrail = field(default_factory=LlmGuardrail)
    agent_model: AgentModel = field(default_factory=LlmAgentModel)
    intent_classifier: IntentClassifier = field(
        default_factory=TopicDefaultIntentClassifier
    )
    drug_name_extractor: DrugNameExtractor = field(default_factory=NoDrugNameExtractor)
    drug_finder: DrugFinder = field(default_factory=EmptyDrugFinder)
    dosage_limit_finder: DosageLimitFinder = field(
        default_factory=EmptyDosageLimitFinder
    )
    ingredient_finder: IngredientFinder = field(default_factory=EmptyIngredientFinder)
    document_searcher: DocumentSearcher = field(default_factory=EmptyDocumentSearcher)
    safety_checker: SafetyChecker = field(default_factory=EmptySafetyChecker)
    alcohol_caution_finder: AlcoholCautionFinder = field(
        default_factory=EmptyAlcoholCautionFinder
    )
    answer_writer: AnswerWriter = field(default_factory=EvidenceEchoAnswerWriter)
    verifier: Verifier = field(default_factory=LlmVerifier)
    action_planner: ActionPlanner = field(default_factory=NoActionPlanner)
    query_planner: QueryPlanner = field(default_factory=NoQueryPlanner)
