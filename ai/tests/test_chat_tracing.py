"""CHT-06 traceId. Langfuse 키가 없으면 기록하지 않고, 있으면 마스킹한 문장만 남기는지 확인한다.

실제 Langfuse 서버로 보내지 않고 메모리에 모은 기록만 본다.
"""

import json
import uuid
from collections.abc import Iterator

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from pydantic import SecretStr

from app.core.tracing import get_langfuse
from app.graph.state import Evidence
from app.schemas.chat import Intent, Topic
from app.services.chat_service import ChatService
from tests.chat_fake import (
    FakeClassifier,
    FakeSearcher,
    RecordingMasker,
    make_deps,
    make_request,
    make_source,
)
from tests.conftest import make_settings

# 시연용 가상 인물 이름 (실제 개인정보 아님)
RAW_NAME = "홍길동"


def readable(value: object) -> str:
    """Langfuse는 입력·출력을 JSON 문자열(한글은 \\uXXXX)로 담는다. 한글로 풀어 비교한다."""
    if isinstance(value, str):
        try:
            return json.dumps(json.loads(value), ensure_ascii=False)
        except ValueError:
            return value
    return str(value)


def symptom_deps():
    evidence = Evidence(
        "SRC:10231", "이 약은 두통, 치통, 발열 등에 사용합니다.", make_source()
    )
    return make_deps(
        masker=RecordingMasker(RAW_NAME, "***"),
        intent_classifier=FakeClassifier(Intent.SYMPTOM_INQUIRY),
        document_searcher=FakeSearcher([evidence]),
    )


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def langfuse(exporter: InMemorySpanExporter) -> Iterator[Langfuse]:
    # 테스트 전용 가짜 키. 보내는 곳은 메모리(exporter)라 네트워크를 쓰지 않는다.
    # Langfuse는 public_key가 같으면 먼저 만든(이미 닫힌) 클라이언트를 다시 쓰므로 테스트마다 다른 키를 쓴다
    client = Langfuse(
        public_key=f"pk-lf-test-{uuid.uuid4().hex}",
        secret_key="sk-lf-test",
        base_url="http://localhost:9",
        span_exporter=exporter,
    )
    yield client
    client.shutdown()


def test_no_langfuse_client_without_keys() -> None:
    assert get_langfuse() is None


def test_langfuse_client_with_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.core.tracing.get_settings",
        lambda: make_settings(
            langfuse_public_key=SecretStr("pk-lf-test"),
            langfuse_secret_key=SecretStr("sk-lf-test"),
            langfuse_host="http://localhost:9",
        ),
    )
    assert isinstance(get_langfuse(), Langfuse)
    get_langfuse().shutdown()


@pytest.mark.asyncio
async def test_trace_id_is_none_without_langfuse() -> None:
    service = ChatService(deps=symptom_deps())

    data = await service.reply(
        make_request(Topic.SYMPTOM, f"{RAW_NAME}인데 두통약 뭐 있어?")
    )

    assert data.trace_id is None


@pytest.mark.asyncio
async def test_trace_records_only_masked_text(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    service = ChatService(deps=symptom_deps(), langfuse=langfuse)

    data = await service.reply(
        make_request(Topic.SYMPTOM, f"{RAW_NAME}인데 두통약 뭐 있어?")
    )
    langfuse.flush()

    spans = exporter.get_finished_spans()
    root = next(span for span in spans if span.name == "chat_reply")
    assert data.trace_id == format(root.context.trace_id, "032x")

    recorded = " ".join(
        readable(value) for span in spans for value in (span.attributes or {}).values()
    )
    assert "***인데 두통약 뭐 있어?" in recorded
    assert RAW_NAME not in recorded
    # 요청 context의 건강 정보(질환 코드)·약 이름도 남지 않는다
    assert "HYPERTENSION" not in recorded
    assert "○○정" not in recorded


class BrokenClassifier:
    """예상하지 못한 예외. 메시지에 사용자 원문이 섞인 경우를 흉내 낸다."""

    async def classify(self, text, topic, history):
        raise ValueError(f"unexpected input: {text}")


def everything_recorded(spans) -> str:
    """속성·상태 메시지·예외 이벤트까지 기록된 것을 모두 모은다."""
    parts = [readable(v) for span in spans for v in (span.attributes or {}).values()]
    parts += [str(span.status.description) for span in spans]
    parts += [str(event.attributes) for span in spans for event in span.events]
    return " ".join(parts)


@pytest.mark.asyncio
async def test_unexpected_error_leaves_only_type_name(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    service = ChatService(
        deps=make_deps(
            masker=RecordingMasker(RAW_NAME, "***"),
            intent_classifier=BrokenClassifier(),
        ),
        langfuse=langfuse,
    )

    # 예외는 지금처럼 부르는 쪽으로 그대로 올라간다
    with pytest.raises(ValueError):
        await service.reply(
            make_request(Topic.SYMPTOM, f"{RAW_NAME}인데 두통약 뭐 있어?")
        )
    langfuse.flush()

    spans = exporter.get_finished_spans()
    root = next(span for span in spans if span.name == "chat_reply")
    attributes = dict(root.attributes or {})
    assert attributes["langfuse.observation.level"] == "ERROR"
    assert attributes["langfuse.observation.status_message"] == "ValueError"
    # 예외 메시지(원문 포함)는 어디에도 남지 않는다 (코드 컨벤션 8번)
    recorded = everything_recorded(spans)
    assert RAW_NAME not in recorded
    assert "unexpected input" not in recorded


@pytest.mark.asyncio
async def test_failed_trace_keeps_topic(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    service = ChatService(
        deps=make_deps(intent_classifier=BrokenClassifier()), langfuse=langfuse
    )

    with pytest.raises(ValueError):
        await service.reply(make_request(Topic.SYMPTOM, "두통약 뭐 있어?"))
    langfuse.flush()

    root = next(s for s in exporter.get_finished_spans() if s.name == "chat_reply")
    trace_input = json.loads(
        str(dict(root.attributes or {})["langfuse.observation.input"])
    )
    assert trace_input == {"topic": "SYMPTOM", "hasImage": False}
