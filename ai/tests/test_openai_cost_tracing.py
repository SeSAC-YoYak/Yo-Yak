"""NFR-013 비용 기록. OpenAI 호출마다 모델 이름과 토큰 수만 Langfuse에 남는지 확인한다.

실제 OpenAI·Langfuse를 부르지 않는다. OpenAI는 MockTransport, Langfuse 기록은 메모리에 모은다.
"""

import json
import uuid
from collections.abc import Iterator

import httpx
import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.clients import openai_client
from app.clients.openai_client import call_with_tools, embed_texts, generate_text
from app.core.exceptions import DependencyUnavailableError
from tests.test_openai_client import (  # noqa: F401 - pytest fixture 재사용
    DIMENSIONS,
    FAKE_KEY,
    PROMPT,
    _error,
    _vector,
    mock_api,
    use_settings,
)


@pytest.fixture
def fake_openai(mock_api):  # noqa: F811 - test_openai_client의 fixture를 이름만 바꿔 쓴다
    return mock_api


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def langfuse(
    exporter: InMemorySpanExporter, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Langfuse]:
    # 테스트 전용 가짜 키. Langfuse는 public_key가 같으면 먼저 만든(이미 닫힌) 클라이언트를
    # 다시 쓰므로 테스트마다 다른 키를 쓴다
    client = Langfuse(
        public_key=f"pk-lf-test-{uuid.uuid4().hex}",
        secret_key="sk-lf-test",
        base_url="http://localhost:9",
        span_exporter=exporter,
    )
    monkeypatch.setattr(openai_client, "get_langfuse", lambda: client)
    yield client
    client.shutdown()


def _finished(langfuse: Langfuse, exporter: InMemorySpanExporter) -> list[ReadableSpan]:
    langfuse.flush()
    return list(exporter.get_finished_spans())


def _attributes(span: ReadableSpan) -> dict[str, object]:
    return dict(span.attributes or {})


def _usage(span: ReadableSpan) -> dict[str, int]:
    return json.loads(str(_attributes(span)["langfuse.observation.usage_details"]))


def _readable(spans: list[ReadableSpan]) -> str:
    """기록 전체를 한 문자열로. JSON 속 한글(\\uXXXX)도 풀어서 비교한다."""
    values = []
    for span in spans:
        for value in _attributes(span).values():
            try:
                values.append(json.dumps(json.loads(str(value)), ensure_ascii=False))
            except ValueError:
                values.append(str(value))
    return " ".join(values)


def _reply_with_usage(text: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "resp_test",
            "object": "response",
            "status": "completed",
            "output": [
                {
                    "id": "msg_test",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [
                        {"type": "output_text", "text": text, "annotations": []}
                    ],
                }
            ],
            "usage": {
                "input_tokens": 120,
                "input_tokens_details": {"cached_tokens": 0},
                "output_tokens": 30,
                "output_tokens_details": {"reasoning_tokens": 0},
                "total_tokens": 150,
            },
        },
    )


async def _generate() -> str:
    return await generate_text(
        instructions="테스트 프롬프트",
        user_input=PROMPT,
        timeout=1,
        model="test-model",
    )


@pytest.mark.asyncio
async def test_generate_text_records_model_and_tokens_only(
    fake_openai, langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    fake_openai(lambda _: _reply_with_usage("비밀 답변이에요"))

    await _generate()

    [span] = _finished(langfuse, exporter)
    assert span.name == "generate_text"
    assert _attributes(span)["langfuse.observation.type"] == "generation"
    assert _attributes(span)["langfuse.observation.model.name"] == "test-model"
    assert _usage(span) == {"input": 120, "output": 30}
    # 질문·답변 글은 남기지 않는다 (코드 컨벤션 8번)
    recorded = _readable([span])
    assert "홍길동" not in recorded
    assert "비밀" not in recorded


@pytest.mark.asyncio
async def test_tool_call_records_model_and_tokens_only(
    fake_openai, langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    fake_openai(lambda _: _reply_with_usage("비밀 답변이에요"))

    await call_with_tools(
        instructions="테스트 프롬프트",
        user_input=PROMPT,
        tools=[],
        tool_choice="auto",
        timeout=1,
        model="test-model",
    )

    [span] = _finished(langfuse, exporter)
    assert span.name == "call_with_tools"
    assert _attributes(span)["langfuse.observation.model.name"] == "test-model"
    assert _usage(span) == {"input": 120, "output": 30}
    recorded = _readable([span])
    assert "홍길동" not in recorded
    assert "비밀" not in recorded


@pytest.mark.asyncio
async def test_embedding_records_input_tokens(
    fake_openai, langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    fake_openai(
        lambda _: httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"object": "embedding", "index": 0, "embedding": _vector(0.5)}
                ],
                "model": "text-embedding-3-large",
                "usage": {"prompt_tokens": 7, "total_tokens": 7},
            },
        )
    )

    assert len((await embed_texts(["두통"], timeout=1))[0]) == DIMENSIONS

    [span] = _finished(langfuse, exporter)
    assert span.name == "embed_texts"
    assert (
        _attributes(span)["langfuse.observation.model.name"] == "text-embedding-3-large"
    )
    assert _usage(span) == {"input": 7}


@pytest.mark.asyncio
async def test_failure_is_marked_without_error_message(
    fake_openai, langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    fake_openai(lambda _: _error(500, "server_error"))

    with pytest.raises(DependencyUnavailableError):
        await _generate()

    [span] = _finished(langfuse, exporter)
    assert _attributes(span)["langfuse.observation.level"] == "ERROR"
    # OpenAI 오류 메시지에 섞인 키·입력은 남기지 않는다
    recorded = _readable([span]) + " ".join(
        str(event.attributes) for event in span.events
    )
    assert FAKE_KEY not in recorded
    assert "홍길동" not in recorded


@pytest.mark.asyncio
async def test_unexpected_error_keeps_only_type_name(
    langfuse: Langfuse,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 공통 예외로 바뀌지 않은 예외도 메시지 없이 타입 이름만 남는다
    async def broken_send(*_args: object) -> None:
        raise ValueError("홍길동 010-1234-5678")

    monkeypatch.setattr(openai_client, "_send_once", broken_send)

    with pytest.raises(ValueError):
        await _generate()

    [span] = _finished(langfuse, exporter)
    attributes = _attributes(span)
    assert attributes["langfuse.observation.level"] == "ERROR"
    assert attributes["langfuse.observation.status_message"] == "ValueError"
    recorded = _readable([span]) + " ".join(
        str(event.attributes) for event in span.events
    )
    assert "홍길동" not in recorded


@pytest.mark.asyncio
async def test_call_inside_chat_is_nested_under_chat_reply(
    fake_openai, langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    fake_openai(lambda _: _reply_with_usage("답변"))

    with langfuse.start_as_current_observation(name="chat_reply", as_type="chain"):
        await _generate()

    spans = {span.name: span for span in _finished(langfuse, exporter)}
    parent = spans["generate_text"].parent
    assert parent is not None
    assert parent.span_id == spans["chat_reply"].context.span_id


@pytest.mark.asyncio
async def test_no_record_without_langfuse(
    fake_openai, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_openai(lambda _: _reply_with_usage("답변"))
    monkeypatch.setattr(openai_client, "get_langfuse", lambda: None)

    assert await _generate() == "답변"
