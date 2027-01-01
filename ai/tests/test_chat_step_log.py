"""상담 단계별 기록. 단계 이름·판정·개수는 남고, 건강 정보·약 이름·근거 원문은 남지 않는지 확인한다.

실제 Langfuse 서버로 보내지 않고 메모리에 모은 기록만 본다.
"""

import json
import logging
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.clients.tool_calling import ToolCall, ToolTurn
from app.core.exceptions import AppException, DependencyUnavailableError
from app.core.tracing import record_prompt, record_step
from app.graph import step_log
from app.graph.adapters import evidence_verifier, llm
from app.graph.adapters.evidence_verifier import LlmVerifier
from app.graph.agent_builder import build_agent_graph
from app.graph.builder import build_chat_graph
from app.guardrail import llm_judge
from app.guardrail.input_guard import LlmGuardrail
from app.schemas.chat import Topic
from app.services.chat_service import ChatService
from tests.chat_fake import (
    BrokenClassifier,
    BrokenQueryPlanner,
    FakeGuardrail,
    RecordingMasker,
    SlowSearcher,
    make_deps,
    make_request,
    make_symptom_deps,
)

QUESTION = "두통약 뭐 있어?"


@pytest.fixture(autouse=True)
def use_old_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    """예전 상담 순서(builder.py)의 단계 이름으로 확인한다. agent 흐름은 그래프를 직접 넘겨 확인한다."""
    monkeypatch.setattr("app.services.chat_service.get_agent_graph", build_chat_graph)


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def langfuse(
    exporter: InMemorySpanExporter, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Langfuse]:
    # 테스트 전용 가짜 키. public_key가 같으면 이미 닫힌 클라이언트를 다시 쓰므로 매번 바꾼다
    client = Langfuse(
        public_key=f"pk-lf-test-{uuid.uuid4().hex}",
        secret_key="sk-lf-test",
        base_url="http://localhost:9",
        span_exporter=exporter,
    )
    monkeypatch.setattr(step_log, "get_langfuse", lambda: client)
    yield client
    client.shutdown()


def spans_of(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> dict[str, ReadableSpan]:
    langfuse.flush()
    return {span.name: span for span in exporter.get_finished_spans()}


def output_of(span: ReadableSpan) -> dict[str, Any]:
    return json.loads(str((span.attributes or {})["langfuse.observation.output"]))


def level_of(span: ReadableSpan) -> object:
    return (span.attributes or {}).get("langfuse.observation.level")


@pytest.mark.asyncio
async def test_records_each_step_under_chat_reply(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    service = ChatService(
        deps=make_symptom_deps(guardrail=FakeGuardrail()), langfuse=langfuse
    )

    await service.reply(make_request(Topic.SYMPTOM, QUESTION))

    spans = spans_of(langfuse, exporter)
    root = spans.pop("chat_reply")
    assert {
        "mask_input",
        "check_danger_symptom",
        "classify_intent",
        "retrieve_evidence",
        "verify_evidence",
        "build_response",
    } <= set(spans)
    assert all(s.parent.span_id == root.context.span_id for s in spans.values())
    assert output_of(spans["check_danger_symptom"]) == {"guardVerdict": "PASS"}
    assert output_of(spans["classify_intent"]) == {"intent": "SYMPTOM_INQUIRY"}
    assert output_of(spans["retrieve_evidence"])["evidenceCount"] > 0
    assert output_of(spans["verify_evidence"])["responseType"] == "ANSWER"


@pytest.mark.asyncio
async def test_steps_leave_only_values_and_counts(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    service = ChatService(
        deps=make_symptom_deps(guardrail=FakeGuardrail()), langfuse=langfuse
    )

    data = await service.reply(make_request(Topic.SYMPTOM, QUESTION))

    spans = spans_of(langfuse, exporter)
    # 가린 질문과 답변은 지금처럼 chat_reply에만 남는다
    del spans["chat_reply"]
    allowed = {
        *step_log._VALUE_FIELDS.values(),
        *step_log._COUNT_FIELDS.values(),
        "routes",
        "keptCount",
        "removedCount",
        "blockedCount",
        "masked",
    }
    for span in spans.values():
        assert set(output_of(span)) <= allowed
        assert "langfuse.observation.input" not in (span.attributes or {})
    recorded = json.dumps(
        [output_of(span) for span in spans.values()], ensure_ascii=False
    )
    assert QUESTION not in recorded
    assert data.content not in recorded
    assert "○○정" not in recorded
    assert "HYPERTENSION" not in recorded


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content", "masked"), [(f"홍길동인데 {QUESTION}", True), (QUESTION, False)]
)
async def test_mask_step_records_only_whether_masked(
    langfuse: Langfuse, exporter: InMemorySpanExporter, content: str, masked: bool
) -> None:
    service = ChatService(
        deps=make_symptom_deps(
            guardrail=FakeGuardrail(), masker=RecordingMasker("홍길동", "[이름]")
        ),
        langfuse=langfuse,
    )

    await service.reply(make_request(Topic.SYMPTOM, content))

    assert output_of(spans_of(langfuse, exporter)["mask_input"]) == {"masked": masked}


class BrokenJudge:
    async def judge(self, text, topic, history, rules):
        raise DependencyUnavailableError("openai")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("overrides", "step"),
    [
        ({"guardrail": LlmGuardrail(judge=BrokenJudge())}, "check_danger_symptom"),
        ({"intent_classifier": BrokenClassifier()}, "classify_intent"),
        ({"query_planner": BrokenQueryPlanner()}, "plan_retrieval"),
    ],
)
async def test_fallback_is_marked_as_warning(
    langfuse: Langfuse,
    exporter: InMemorySpanExporter,
    overrides: dict[str, Any],
    step: str,
) -> None:
    """LLM이 실패하면 답은 나가지만 대신한 방법으로 넘어간 단계가 기록에 보여야 한다."""
    service = ChatService(deps=make_symptom_deps(**overrides), langfuse=langfuse)

    await service.reply(make_request(Topic.SYMPTOM, QUESTION))

    spans = spans_of(langfuse, exporter)
    assert output_of(spans[step])["fallback"] is True
    assert level_of(spans[step]) == "WARNING"
    # 다른 단계에는 섞이지 않는다
    assert "fallback" not in output_of(spans["verify_evidence"])
    assert level_of(spans["verify_evidence"]) != "WARNING"


@pytest.mark.asyncio
async def test_verify_step_records_removed_count(
    langfuse: Langfuse,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(**_: Any) -> None:
        raise DependencyUnavailableError("openai")

    monkeypatch.setattr(evidence_verifier, "parse_structured", broken)

    class Writer:
        async def write(self, *_: Any) -> str:
            return "근거에 없는 말이에요. 이것도 근거에 없어요."

    service = ChatService(
        deps=make_symptom_deps(verifier=LlmVerifier(), answer_writer=Writer()),
        langfuse=langfuse,
    )
    await service.reply(make_request(Topic.SYMPTOM, QUESTION))

    assert output_of(spans_of(langfuse, exporter)["verify_evidence"]) == {
        "responseType": "NO_EVIDENCE",
        "sourceCount": 0,
        "keptCount": 0,
        "removedCount": 2,
        "blockedCount": 0,
        "fallback": True,
        "failedCount": 2,
    }


@pytest.mark.asyncio
async def test_timed_out_step_is_marked_as_error(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    service = ChatService(
        deps=make_symptom_deps(document_searcher=SlowSearcher()),
        timeout_seconds=0.2,
        langfuse=langfuse,
    )

    with pytest.raises(AppException):
        await service.reply(make_request(Topic.SYMPTOM, QUESTION))

    spans = spans_of(langfuse, exporter)
    assert level_of(spans["retrieve_evidence"]) == "ERROR"
    assert level_of(spans["classify_intent"]) != "ERROR"


@pytest.mark.asyncio
async def test_step_error_leaves_only_type_name(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    class LeakyClassifier:
        async def classify(self, text, topic, history):
            raise ValueError(f"unexpected input: {text}")

    service = ChatService(
        deps=make_deps(intent_classifier=LeakyClassifier()), langfuse=langfuse
    )
    with pytest.raises(ValueError):
        await service.reply(make_request(Topic.SYMPTOM, QUESTION))

    span = spans_of(langfuse, exporter)["classify_intent"]
    attributes = dict(span.attributes or {})
    assert attributes["langfuse.observation.status_message"] == "ValueError"
    assert "unexpected input" not in f"{attributes} {span.status.description}"
    assert not span.events


@pytest.mark.asyncio
async def test_summary_error_does_not_break_the_step(
    langfuse: Langfuse,
    exporter: InMemorySpanExporter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """요약할 수 없는 값을 돌려줘도 노드 결과는 그대로 나가고 경고만 남는다 (#194 리뷰)."""

    async def odd_step() -> dict[str, Any]:
        record_step(masked=True)
        return {"intent": None, "content": "비밀 문장"}

    with caplog.at_level(logging.WARNING, logger=step_log.__name__):
        update = await step_log.traced(odd_step)()

    assert update == {"intent": None, "content": "비밀 문장"}
    assert "step=odd_step, type=AttributeError" in caplog.text
    assert "비밀 문장" not in caplog.text
    # 요약은 빠져도 단계와 따로 남긴 값은 기록된다
    assert output_of(spans_of(langfuse, exporter)["odd_step"]) == {"masked": True}


@pytest.mark.asyncio
async def test_agent_graph_records_chosen_tools(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    """agent 흐름도 같은 방식으로 남는다. 도구는 이름만 남긴다."""

    class Model:
        async def decide(self, text, request, steps, tool_choice):
            if steps:
                return ToolTurn(text="오늘 ○○정 1정 복용 기록이 있어요.")
            call = ToolCall("call_1", "get_today_records", "{}")
            return ToolTurn(calls=(call,))

    dose = {
        "doseRecordId": 9020,
        "medicationId": 31,
        "doseStatus": "TAKEN",
        "doseAmount": 1,
        "doseUnit": "정",
    }
    service = ChatService(
        deps=make_deps(agent_model=Model(), guardrail=FakeGuardrail()),
        graph=build_agent_graph(),
        langfuse=langfuse,
    )
    await service.reply(make_request(Topic.OTHER, "오늘 약 먹었어?", todayDoses=[dose]))
    langfuse.flush()

    steps = [s for s in exporter.get_finished_spans() if s.name != "chat_reply"]
    assert [s.name for s in steps] == [
        "mask_input",
        "check_danger_symptom",
        "choose_next_step",
        "run_tools",
        "choose_next_step",
        "verify_evidence",
        "build_response",
    ]
    assert output_of(steps[2]) == {"tools": ["get_today_records"]}
    assert output_of(steps[3])["evidenceCount"] == 1
    assert output_of(steps[4]) == {"tools": []}
    assert "○○정" not in json.dumps([output_of(s) for s in steps], ensure_ascii=False)


@pytest.mark.asyncio
async def test_records_prompt_version_of_the_step(
    langfuse: Langfuse,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """프롬프트를 쓴 단계에 이름과 버전만 남는다. 실패한 호출도 어떤 프롬프트였는지 남는다."""

    async def broken(**_: Any) -> None:
        raise DependencyUnavailableError("openai")

    monkeypatch.setattr(llm_judge, "parse_structured", broken)
    service = ChatService(deps=make_symptom_deps(), langfuse=langfuse)

    await service.reply(make_request(Topic.SYMPTOM, QUESTION))

    spans = spans_of(langfuse, exporter)
    text, version = llm._read_prompt("guard_input")
    attributes = dict(spans["check_danger_symptom"].attributes or {})
    recorded = attributes["langfuse.observation.metadata.prompt_guard_input"]
    assert json.loads(str(recorded)) == version
    assert text[:30] not in str(attributes)
    # 프롬프트를 쓰지 않은 단계에는 섞이지 않는다
    assert "prompt_" not in str(dict(spans["mask_input"].attributes or {}))


def test_prompt_version_changes_with_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "PROMPT_DIR", tmp_path)
    file = tmp_path / "sample.md"
    versions = []
    for text in ("의심되면 뺀다", "의심되면 남긴다", "의심되면 뺀다"):
        file.write_text(text, encoding="utf-8")
        llm._read_prompt.cache_clear()
        versions.append(llm._read_prompt("sample")[1])
    llm._read_prompt.cache_clear()

    assert versions[0] != versions[1]
    assert versions[0] == versions[2]


def test_recording_outside_a_step_does_nothing() -> None:
    record_step(fallback=True)
    record_prompt("sample", "a3f2")
