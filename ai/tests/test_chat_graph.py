"""상담 그래프 경로 테스트. 가짜 어댑터로 노드 순서와 분기만 확인한다."""

from typing import Any

import pytest
from langgraph.runtime import Runtime

from app.graph.adapters.base import GuardrailResult, SafetyCheckOutcome
from app.graph.adapters.stubs import SubstringVerifier
from app.graph.builder import build_chat_graph
from app.graph.deps import ChatDeps
from app.graph.messages import (
    CLOSING_NOTICE,
    NO_EVIDENCE_REPLY,
    REGISTER_GUIDE_REPLY,
    off_topic_reply,
)
from app.graph.nodes.answer import retrieve_evidence
from app.graph.routing import (
    ACTION_INTENTS,
    ALWAYS_ALLOWED_INTENTS,
    GUIDE_INTENTS,
    TOPIC_INTENTS,
)
from app.graph.state import (
    ChatState,
    Evidence,
    GuardVerdict,
    RetrievalRoute,
    SubQuestion,
)
from app.schemas.chat import (
    ActionCard,
    ActionType,
    CardType,
    ChatRequest,
    Intent,
    ResponseType,
    Topic,
)
from tests.chat_fake import (
    FakeAlcoholFinder,
    FakeClassifier,
    FakeGuardrail,
    FakePlanner,
    FakeSafetyChecker,
    FakeSearcher,
    FakeWriter,
    RecordingMasker,
    make_deps,
    make_request,
    make_source,
)

GRAPH = build_chat_graph()

SYMPTOM_EVIDENCE = Evidence(
    evidence_id="SRC:10231",
    text="이 약은 두통, 치통, 발열 등에 사용합니다.",
    source=make_source(),
)


async def run(request: ChatRequest, deps: ChatDeps) -> dict[str, Any]:
    return await GRAPH.ainvoke({"request": request, "has_image": False}, context=deps)


# ---------- 표 ----------


def test_every_intent_belongs_to_one_topic_or_is_always_allowed() -> None:
    for intent in Intent:
        topics = [t for t, intents in TOPIC_INTENTS.items() if intent in intents]
        assert (len(topics) == 1) != (intent in ALWAYS_ALLOWED_INTENTS), intent


def test_action_intents_match_action_types() -> None:
    # 12/14 회의 2: 카드는 상위 4개. 의도 값과 actionType 값이 같아야 메인 서버가 그대로 저장한다
    assert {i.value for i in ACTION_INTENTS} <= {a.value for a in ActionType}
    assert not ACTION_INTENTS & GUIDE_INTENTS


# ---------- ① 마스킹 ----------


@pytest.mark.asyncio
async def test_masked_text_is_used_after_masking() -> None:
    guardrail = FakeGuardrail()
    classifier = FakeClassifier(Intent.SYMPTOM_INQUIRY)
    deps = make_deps(
        masker=RecordingMasker("010-1234-5678", "[연락처]"),
        guardrail=guardrail,
        intent_classifier=classifier,
    )
    state = await run(make_request(Topic.SYMPTOM, "010-1234-5678 머리 아파"), deps)

    assert state["masked_content"] == "[연락처] 머리 아파"
    assert guardrail.texts == ["[연락처] 머리 아파"]
    assert classifier.texts == ["[연락처] 머리 아파"]


# ---------- ② 위험 증상·거절 ----------


@pytest.mark.asyncio
async def test_emergency_ends_before_intent_classification() -> None:
    classifier = FakeClassifier(Intent.SYMPTOM_INQUIRY)
    deps = make_deps(
        guardrail=FakeGuardrail(
            GuardrailResult(
                verdict=GuardVerdict.EMERGENCY, reply="지금 바로 119에 전화하세요."
            )
        ),
        intent_classifier=classifier,
    )
    state = await run(make_request(Topic.COMBINATION, "가슴이 답답하고 숨이 차"), deps)

    assert state["response_type"] == ResponseType.EMERGENCY
    assert state["content"] == "지금 바로 119에 전화하세요."
    assert [c.card_type for c in state["cards"]] == [CardType.EMERGENCY]
    assert state["sources"] == []
    assert classifier.texts == []


@pytest.mark.asyncio
async def test_refusal_uses_guardrail_reply() -> None:
    reply = "진단이나 처방약 용량은 답하기 어려워요. 의사·약사와 상담해 주세요."
    deps = make_deps(
        guardrail=FakeGuardrail(
            GuardrailResult(verdict=GuardVerdict.REFUSE, reply=reply)
        )
    )
    state = await run(make_request(Topic.OTHER, "혈압약 반으로 줄여도 돼?"), deps)

    assert state["response_type"] == ResponseType.REFUSAL
    assert state["content"] == reply
    assert state["intent"] == Intent.UNKNOWN


# ---------- ③ 주제 확인 ----------


@pytest.mark.asyncio
async def test_off_topic_question_is_not_answered() -> None:
    searcher = FakeSearcher([SYMPTOM_EVIDENCE])
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.RECORD_DOSE),
        document_searcher=searcher,
    )
    state = await run(make_request(Topic.COMBINATION, "점심 약 먹었어"), deps)

    assert state["response_type"] == ResponseType.OFF_TOPIC
    assert state["content"] == off_topic_reply(Topic.RECORD_DOSE)
    assert state["cards"][0].card_type == CardType.TOPIC_SWITCH
    assert state["cards"][0].topic == Topic.RECORD_DOSE
    assert searcher.calls == []


@pytest.mark.asyncio
async def test_register_request_guides_to_add_screen() -> None:
    deps = make_deps(intent_classifier=FakeClassifier(Intent.REGISTER_MEDICATION))
    state = await run(make_request(Topic.MANAGE_MED, "타이레놀 새로 등록해 줘"), deps)

    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == REGISTER_GUIDE_REPLY
    assert state["cards"][0].card_type == CardType.ADD_MEDICATION
    assert state["action_card"] is None


@pytest.mark.asyncio
async def test_recommendation_is_refused_in_any_topic() -> None:
    deps = make_deps(intent_classifier=FakeClassifier(Intent.RECOMMENDATION))
    state = await run(make_request(Topic.SYMPTOM, "어떤 영양제 먹으면 좋아?"), deps)

    assert state["response_type"] == ResponseType.REFUSAL


# ---------- 확인 카드 ----------


@pytest.mark.asyncio
async def test_action_intent_returns_one_action_card() -> None:
    card = ActionCard(
        action_type=ActionType.RECORD_DOSE,
        medication_id=31,
        payload={"slotType": "LUNCH"},
    )
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.RECORD_DOSE),
        action_planner=FakePlanner(card),
    )
    state = await run(make_request(Topic.RECORD_DOSE, "점심 약 먹었어"), deps)

    assert state["response_type"] == ResponseType.ACTION_CARD
    assert state["action_card"] == card
    assert state["cards"] == []


@pytest.mark.asyncio
async def test_action_without_target_asks_again() -> None:
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.STOP_MEDICATION),
        action_planner=FakePlanner(None),
    )
    state = await run(make_request(Topic.MANAGE_MED, "그 약 이제 안 먹어"), deps)

    assert state["response_type"] == ResponseType.ANSWER
    assert state["action_card"] is None


# ---------- ④~⑥ 근거 찾기·답변·검증 ----------


@pytest.mark.asyncio
async def test_symptom_question_searches_otc_efficacy_and_answers_with_source() -> None:
    searcher = FakeSearcher([SYMPTOM_EVIDENCE])
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=searcher,
    )
    state = await run(make_request(Topic.SYMPTOM, "머리가 아프고 열이 나요"), deps)

    (sub_question,) = searcher.calls
    assert sub_question.route == RetrievalRoute.DOCUMENT_SEARCH
    assert sub_question.search_type == "SYMPTOM"
    assert sub_question.etc_otc == "OTC"
    assert state["response_type"] == ResponseType.ANSWER
    assert state["content"] == f"{SYMPTOM_EVIDENCE.text} {CLOSING_NOTICE}"
    # 정책정의서 4번: 증상 문의는 제품명을 보내지 않는다
    assert state["sources"] == [
        SYMPTOM_EVIDENCE.source.model_copy(update={"item_name": None})
    ]


@pytest.mark.asyncio
async def test_no_evidence_skips_answer_generation() -> None:
    writer = FakeWriter("만든 답변")
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.DRUG_INFO),
        document_searcher=FakeSearcher([]),
        answer_writer=writer,
    )
    state = await run(make_request(Topic.OTHER, "○○정은 무슨 약이야?"), deps)

    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert state["content"] == NO_EVIDENCE_REPLY
    assert writer.call_count == 0


@pytest.mark.asyncio
async def test_unsupported_answer_becomes_no_evidence() -> None:
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=FakeSearcher([SYMPTOM_EVIDENCE]),
        answer_writer=FakeWriter("근거에 없는 내용이에요."),
    )
    state = await run(make_request(Topic.SYMPTOM, "머리 아파"), deps)

    assert state["response_type"] == ResponseType.NO_EVIDENCE
    assert state["sources"] == []


@pytest.mark.asyncio
async def test_alcohol_question_checks_current_medicines_without_supplements() -> None:
    finder = FakeAlcoholFinder(
        [
            Evidence(
                "ALC:200000001:0",
                "술과 함께 복용하지 않는다.",
                make_source("200000001", "주의"),
            )
        ]
    )
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.ALCOHOL_CHECK),
        alcohol_caution_finder=finder,
    )
    state = await run(make_request(Topic.COMBINATION, "술 한잔해도 돼?"), deps)

    assert finder.calls == [["200000001"]]
    assert state["response_type"] == ResponseType.ANSWER


@pytest.mark.asyncio
async def test_safety_check_is_skipped_until_candidate_drug_is_known() -> None:
    checker = FakeSafetyChecker(
        SafetyCheckOutcome(warnings=({"warningType": "DUPLICATE_INGREDIENT"},))
    )
    deps = make_deps(
        intent_classifier=FakeClassifier(Intent.COMBINATION_CHECK),
        safety_checker=checker,
    )
    state = await run(
        make_request(Topic.COMBINATION, "감기약이랑 같이 먹어도 돼?"), deps
    )

    # 약 이름 → itemSeq 찾기 전이라 SAF-01은 부르지 않는다 (candidateItemSeqs 필수)
    assert checker.calls == []
    assert state["response_type"] == ResponseType.NO_EVIDENCE


@pytest.mark.asyncio
async def test_extra_dose_uses_today_records_as_evidence() -> None:
    today = [
        {
            "doseRecordId": 9020,
            "medicationId": 31,
            "slotId": 88,
            "slotType": "LUNCH",
            "doseStatus": "TAKEN",
            "takenAt": "2026-12-21T13:05:00+09:00",
            "doseAmount": 1,
            "doseUnit": "정",
        }
    ]
    deps = make_deps(intent_classifier=FakeClassifier(Intent.EXTRA_DOSE_CHECK))
    state = await run(
        make_request(Topic.EXTRA_DOSE, "하나 더 먹어도 돼?", todayDoses=today), deps
    )

    assert [e.evidence_id for e in state["evidence"]] == ["REC:9020"]
    assert state["content"].startswith("오늘 ○○정 1정 복용 기록이 있어요.")
    assert state["sources"] == []


@pytest.mark.asyncio
async def test_default_stub_deps_run_to_the_end() -> None:
    state = await run(make_request(Topic.COMBINATION, "같이 먹어도 돼?"), ChatDeps())

    assert state["intent"] == Intent.COMBINATION_CHECK
    assert state["response_type"] == ResponseType.NO_EVIDENCE


# ---------- 임시 검증기 ----------


@pytest.mark.asyncio
async def test_substring_verifier_removes_forbidden_phrase() -> None:
    evidence = [Evidence("SRC:1", "이 약은 두통에 사용합니다. 이 약 드세요.")]
    result = await SubstringVerifier().verify(
        "이 약은 두통에 사용합니다. 이 약 드세요.", evidence, None
    )

    assert result.verified_answer == "이 약은 두통에 사용합니다."
    assert result.blocked_phrases == ("이 약 드세요",)
    assert result.evidence_ids == ("SRC:1",)


@pytest.mark.asyncio
async def test_same_type_warnings_on_one_drug_are_all_kept() -> None:
    # 후보 약 하나가 먹는 약 두 개와 각각 성분이 겹치면 DUPLICATE_INGREDIENT가 2건
    first = Evidence("SAF:DUPLICATE_INGREDIENT:200000004:0", "성분이 겹쳐요 1", None)
    second = Evidence("SAF:DUPLICATE_INGREDIENT:200000004:1", "성분이 겹쳐요 2", None)
    checker = FakeSafetyChecker(SafetyCheckOutcome(evidence=(first, second)))
    state: ChatState = {
        "request": make_request(Topic.COMBINATION, "이 약 같이 먹어도 돼?"),
        "sub_questions": [
            SubQuestion(
                "이 약 같이 먹어도 돼?",
                RetrievalRoute.SAFETY_CHECK,
                candidate_item_seqs=("200000004",),
            )
        ],
    }

    result = await retrieve_evidence(
        state, Runtime(context=make_deps(safety_checker=checker))
    )

    assert result["evidence"] == [first, second]
