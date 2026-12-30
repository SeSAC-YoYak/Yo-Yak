"""Claude 공통 호출 모듈: 설정, 도구 호출, 이어 부르기, 마스킹, 오류 변환, 로그, 비용 기록.

실제 Claude를 부르지 않는다 (유료 호출 없음). MockTransport가 네트워크 대신 응답한다.
"""

import asyncio
import json
import logging
import uuid
from collections.abc import Callable, Iterator

import httpx2
import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from pydantic import BaseModel, ValidationError

from app.clients import claude_client
from app.clients.claude_client import call_with_tools, close_claude_client
from app.clients.masking import mask_text
from app.clients.openai_client import ChatTurn
from app.clients.tool_calling import ToolCall, ToolStep, ToolTurn, to_tool_spec
from app.core.exceptions import DependencyUnavailableError
from tests.conftest import make_settings

FAKE_KEY = "sk-ant-test-fake-key"
SECRET_INPUT = "환자 홍길동 010-1234-5678 비밀 입력"

Handler = Callable[[httpx2.Request], httpx2.Response]


class SearchInput(BaseModel):
    """약을 찾는다."""

    name: str


class Dose(BaseModel):
    amount: float | None
    unit: str


class DoseInput(BaseModel):
    """용량을 확인한다."""

    item_seq: str
    dose: Dose


THINKING_BLOCK = {"type": "thinking", "thinking": "", "signature": "sig-1"}
CALL_BLOCK = {
    "type": "tool_use",
    "id": "toolu_1",
    "name": "search",
    "input": {"name": "○○정"},
}
SECOND_CALL_BLOCK = {
    "type": "tool_use",
    "id": "toolu_2",
    "name": "search",
    "input": {"name": "△△정"},
}


@pytest.fixture
def use_settings(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    def apply(**overrides: object) -> None:
        settings = make_settings(**overrides)
        monkeypatch.setattr(claude_client, "get_settings", lambda: settings)

    return apply


@pytest.fixture
def mock_api(
    use_settings: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> Callable[[Handler], list[httpx2.Request]]:
    """실제 설정으로 만든 클라이언트에서 네트워크만 가짜로 바꾼다. 받은 요청 목록을 돌려준다."""

    def apply(handler: Handler) -> list[httpx2.Request]:
        use_settings(anthropic_api_key=FAKE_KEY, anthropic_model="test-model")
        requests: list[httpx2.Request] = []

        async def record(request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            result = handler(request)
            return await result if asyncio.iscoroutine(result) else result

        claude_client.get_claude_client.cache_clear()
        client = claude_client.get_claude_client().with_options(
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(record))
        )
        claude_client.get_claude_client.cache_clear()
        monkeypatch.setattr(claude_client, "get_claude_client", lambda: client)
        return requests

    return apply


def _message(
    *blocks: dict[str, object], stop_reason: str = "tool_use"
) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "test-model",
            "content": list(blocks),
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 120, "output_tokens": 30},
        },
    )


def _text(text: str) -> dict[str, object]:
    return {"type": "text", "text": text}


def _error(status: int) -> httpx2.Response:
    return httpx2.Response(
        status,
        json={
            "type": "error",
            "error": {"type": "invalid_request_error", "message": SECRET_INPUT},
        },
    )


def _body(request: httpx2.Request) -> dict[str, object]:
    return json.loads(request.content)


async def _call_tools(**overrides: object) -> ToolTurn:
    arguments: dict[str, object] = {
        "instructions": "테스트 프롬프트",
        "user_input": "○○정 찾아줘",
        "tools": [to_tool_spec("search", SearchInput)],
        "tool_choice": "required",
        "timeout": 1,
    }
    return await call_with_tools(**(arguments | overrides))


# ---------- 보내는 요청 ----------


@pytest.mark.asyncio
async def test_sends_tools_and_reads_calls(mock_api) -> None:
    requests = mock_api(lambda _: _message(THINKING_BLOCK, CALL_BLOCK))

    turn = await _call_tools()

    assert turn.calls == (ToolCall("toolu_1", "search", '{"name": "○○정"}'),)
    assert turn.text == ""
    # SDK 응답 객체가 아니라 받은 블록을 그대로 담는다 (생각 블록의 signature 포함)
    assert turn.provider_items == (THINKING_BLOCK, CALL_BLOCK)
    body = _body(requests[0])
    assert body["model"] == "test-model"
    assert body["system"] == "테스트 프롬프트"
    assert body["max_tokens"] == claude_client.MAX_TOKENS
    # 최신 모델은 any를 받지 않으므로 required도 auto로 보낸다
    assert body["tool_choice"] == {"type": "auto"}
    (tool,) = body["tools"]
    assert (tool["name"], tool["strict"]) == ("search", True)
    assert tool["description"] == "약을 찾는다."
    assert tool["input_schema"]["required"] == ["name"]
    assert tool["input_schema"]["additionalProperties"] is False


@pytest.mark.asyncio
async def test_sends_nested_schema_unchanged(mock_api) -> None:
    """중첩 모델($defs)과 None 허용 칸이 있는 도구도 공통 형식 그대로 보낸다"""
    requests = mock_api(lambda _: _message(CALL_BLOCK))
    spec = to_tool_spec("check_dose", DoseInput)

    await _call_tools(tools=[spec])

    (tool,) = _body(requests[0])["tools"]
    assert tool["input_schema"] == spec.parameters


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool_choice", "expected"),
    [("auto", {"type": "auto"}), ("none", {"type": "none"})],
)
async def test_sends_tool_choice(mock_api, tool_choice: str, expected: dict) -> None:
    requests = mock_api(
        lambda _: _message(_text("답변이에요."), stop_reason="end_turn")
    )

    turn = await _call_tools(tool_choice=tool_choice)

    assert (turn.text, turn.calls) == ("답변이에요.", ())
    assert _body(requests[0])["tool_choice"] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(("effort", "expected"), [(None, "low"), ("high", "high")])
async def test_sends_effort(mock_api, effort: str | None, expected: str) -> None:
    # 인자를 비우면 ANTHROPIC_EFFORT(기본 low), 넘기면 그 값
    requests = mock_api(lambda _: _message(CALL_BLOCK))

    await _call_tools(effort=effort)

    assert _body(requests[0])["output_config"] == {"effort": expected}


@pytest.mark.asyncio
async def test_masks_input_history_and_context(mock_api) -> None:
    """질문·이전 대화는 마스킹하고, 참고 자료는 주민번호·연락처만 가린다 (OpenAI 모듈과 같은 순서)"""
    requests = mock_api(lambda _: _message(CALL_BLOCK))

    await _call_tools(
        user_input=SECRET_INPUT,
        history=[ChatTurn("user", SECRET_INPUT), ChatTurn("assistant", "네")],
        context="근거 010-9876-5432",
    )

    messages = _body(requests[0])["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "user"]
    assert messages[0]["content"] == mask_text(SECRET_INPUT)
    assert messages[2]["content"] == "[참고 자료]\n근거 [연락처]"
    assert messages[3]["content"] == mask_text(SECRET_INPUT)
    sent = json.dumps(messages, ensure_ascii=False)
    for secret in ("010-1234-5678", "010-9876-5432"):
        assert secret not in sent


# ---------- 이어 부르기 ----------


@pytest.mark.asyncio
async def test_returns_blocks_unchanged_then_results(mock_api) -> None:
    """생각 블록과 고른 도구를 받은 그대로 돌려준 뒤, 결과를 call_id로 이어 한 메시지에 담는다"""
    requests = mock_api(
        lambda _: (
            _message(THINKING_BLOCK, CALL_BLOCK, SECOND_CALL_BLOCK)
            if len(requests) == 1
            else _message(_text("답변이에요."), stop_reason="end_turn")
        )
    )
    first = await _call_tools()
    assert [call.call_id for call in first.calls] == ["toolu_1", "toolu_2"]

    turn = await _call_tools(
        steps=[ToolStep(first, ("근거 010-1234-5678", "결과 2"))], tool_choice="auto"
    )

    assert (turn.text, turn.calls) == ("답변이에요.", ())
    question, assistant, results = _body(requests[1])["messages"]
    assert question == {"role": "user", "content": "○○정 찾아줘"}
    assert assistant == {
        "role": "assistant",
        "content": [THINKING_BLOCK, CALL_BLOCK, SECOND_CALL_BLOCK],
    }
    assert results == {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": "toolu_1",
                "content": "근거 [연락처]",
            },
            {"type": "tool_result", "tool_use_id": "toolu_2", "content": "결과 2"},
        ],
    }


@pytest.mark.asyncio
async def test_continues_over_several_steps(mock_api) -> None:
    """도구를 두 번 이어 고른 뒤 답을 쓴다. 단계마다 assistant·user 한 쌍씩 붙는다"""
    replies = [
        _message(CALL_BLOCK),
        _message(SECOND_CALL_BLOCK),
        _message(_text("답변이에요."), stop_reason="end_turn"),
    ]
    requests = mock_api(lambda _: replies[len(requests) - 1])
    first = await _call_tools()
    second = await _call_tools(steps=[ToolStep(first, ("결과 1",))])

    await _call_tools(
        steps=[ToolStep(first, ("결과 1",)), ToolStep(second, ("결과 2",))],
        tool_choice="auto",
    )

    roles = [m["role"] for m in _body(requests[2])["messages"]]
    assert roles == ["user", "assistant", "user", "assistant", "user"]


@pytest.mark.asyncio
async def test_rejects_other_provider_items(mock_api) -> None:
    """OpenAI가 만든 ToolTurn은 보내기 전에 거부한다"""
    requests = mock_api(lambda _: _message(CALL_BLOCK))
    openai_turn = ToolTurn(
        calls=(ToolCall("call_1", "search", "{}"),),
        provider_items=(
            {"type": "reasoning", "id": "rs_1", "encrypted_content": "x"},
            {"type": "function_call", "call_id": "call_1", "name": "search"},
        ),
    )

    with pytest.raises(ValueError):
        await _call_tools(steps=[ToolStep(openai_turn, ("결과",))])
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "turn",
    [
        # 공통 형식만 만들고 응답 블록이 없음
        ToolTurn(calls=(ToolCall("toolu_1", "search", "{}"),)),
        # 응답 블록의 도구와 calls가 다름
        ToolTurn(
            calls=(ToolCall("toolu_9", "search", "{}"),),
            provider_items=(CALL_BLOCK,),
        ),
    ],
)
async def test_rejects_items_not_matching_calls(mock_api, turn: ToolTurn) -> None:
    requests = mock_api(lambda _: _message(CALL_BLOCK))

    with pytest.raises(ValueError):
        await _call_tools(steps=[ToolStep(turn, ("결과",))])
    assert requests == []


@pytest.mark.asyncio
async def test_rejects_output_count_mismatch(mock_api) -> None:
    requests = mock_api(lambda _: _message(CALL_BLOCK))
    first = await _call_tools()

    with pytest.raises(ValueError):
        await _call_tools(steps=[ToolStep(first, ("결과 1", "남는 결과"))])
    assert len(requests) == 1


# ---------- 쓸 수 없는 응답 ----------


@pytest.mark.asyncio
async def test_rejects_required_without_tool_call(mock_api) -> None:
    mock_api(lambda _: _message(_text("그냥 답할게요."), stop_reason="end_turn"))

    with pytest.raises(DependencyUnavailableError) as raised:
        await _call_tools(tool_choice="required")
    assert raised.value.dependency == "claude"


@pytest.mark.asyncio
@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal", "pause_turn"])
async def test_rejects_incomplete_response(mock_api, stop_reason: str) -> None:
    mock_api(lambda _: _message(_text("일부"), stop_reason=stop_reason))

    with pytest.raises(DependencyUnavailableError):
        await _call_tools(tool_choice="auto")


@pytest.mark.asyncio
async def test_rejects_empty_response(mock_api) -> None:
    mock_api(lambda _: _message(THINKING_BLOCK, stop_reason="end_turn"))

    with pytest.raises(DependencyUnavailableError):
        await _call_tools(tool_choice="auto")


# ---------- 설정·오류·로그 ----------


@pytest.mark.asyncio
async def test_missing_key_is_unavailable(use_settings) -> None:
    use_settings(anthropic_model="test-model")
    claude_client.get_claude_client.cache_clear()

    with pytest.raises(DependencyUnavailableError):
        await _call_tools()


@pytest.mark.asyncio
async def test_missing_model_is_unavailable(use_settings) -> None:
    use_settings(anthropic_api_key=FAKE_KEY)

    with pytest.raises(DependencyUnavailableError):
        await _call_tools()


def test_blank_settings_are_none() -> None:
    settings = make_settings(anthropic_api_key=" ", anthropic_model="")
    assert (settings.anthropic_api_key, settings.anthropic_model) == (None, None)


def test_blank_effort_is_low() -> None:
    assert make_settings(anthropic_effort=" ").anthropic_effort == "low"


def test_unknown_effort_is_rejected() -> None:
    # 오타는 서버를 켤 때 막는다 (호출할 때 400으로 알게 되지 않게)
    with pytest.raises(ValidationError):
        make_settings(anthropic_effort="lowest")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "level"), [(400, logging.ERROR), (429, logging.WARNING)]
)
async def test_api_error_is_unavailable_without_secrets_in_log(
    mock_api, caplog: pytest.LogCaptureFixture, status: int, level: int
) -> None:
    mock_api(lambda _: _error(status))

    with (
        caplog.at_level(logging.DEBUG, logger=claude_client.__name__),
        pytest.raises(DependencyUnavailableError) as raised,
    ):
        await _call_tools(user_input=SECRET_INPUT)

    assert raised.value.__cause__ is None
    (record,) = [r for r in caplog.records if r.name == claude_client.__name__]
    assert record.levelno == level
    assert f"status={status}" in record.getMessage()
    for secret in ("홍길동", "010-1234-5678", FAKE_KEY):
        assert secret not in caplog.text


@pytest.mark.asyncio
async def test_timeout_is_unavailable(mock_api) -> None:
    async def slow(_: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(1)
        return _message(CALL_BLOCK)

    mock_api(slow)

    with pytest.raises(DependencyUnavailableError):
        await _call_tools(timeout=0.01)


@pytest.mark.asyncio
async def test_close_client_makes_new_one(use_settings) -> None:
    use_settings(anthropic_api_key=FAKE_KEY)
    claude_client.get_claude_client.cache_clear()
    first = claude_client.get_claude_client()

    await close_claude_client()

    assert claude_client.get_claude_client() is not first
    await close_claude_client()
    await close_claude_client()  # 만든 클라이언트가 없어도 문제없다


# ---------- 비용 기록 ----------


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def langfuse(
    exporter: InMemorySpanExporter, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Langfuse]:
    client = Langfuse(
        public_key=f"pk-lf-test-{uuid.uuid4().hex}",
        secret_key="sk-lf-test",
        base_url="http://localhost:9",
        span_exporter=exporter,
    )
    monkeypatch.setattr(claude_client, "get_langfuse", lambda: client)
    yield client
    client.shutdown()


def _our_spans(
    langfuse: Langfuse, exporter: InMemorySpanExporter
) -> list[ReadableSpan]:
    """SDK는 따로 기록을 남기지 않는다 (open_telemetry=False). 이 모듈의 기록만 있어야 한다"""
    langfuse.flush()
    spans = list(exporter.get_finished_spans())
    assert [s.name for s in spans] == ["call_with_tools"]
    return spans


@pytest.mark.asyncio
async def test_records_model_and_tokens_only(
    mock_api, langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    mock_api(lambda _: _message(CALL_BLOCK))

    await _call_tools(user_input=SECRET_INPUT)

    (span,) = _our_spans(langfuse, exporter)
    attributes = dict(span.attributes or {})
    assert attributes["langfuse.observation.model.name"] == "test-model"
    usage = json.loads(str(attributes["langfuse.observation.usage_details"]))
    assert usage == {"input": 120, "output": 30}
    recorded = json.dumps(
        {k: str(v) for k, v in attributes.items()}, ensure_ascii=False
    )
    for secret in ("홍길동", "010-1234-5678", "○○정"):
        assert secret not in recorded


@pytest.mark.asyncio
async def test_records_failure_type_only(
    mock_api, langfuse: Langfuse, exporter: InMemorySpanExporter
) -> None:
    mock_api(lambda _: _error(500))

    with pytest.raises(DependencyUnavailableError):
        await _call_tools(user_input=SECRET_INPUT)

    (span,) = _our_spans(langfuse, exporter)
    attributes = dict(span.attributes or {})
    assert attributes["langfuse.observation.level"] == "ERROR"
    assert attributes["langfuse.observation.status_message"] == (
        "DependencyUnavailableError"
    )
    assert "홍길동" not in json.dumps(
        {k: str(v) for k, v in attributes.items()}, ensure_ascii=False
    )
