"""OpenAI 공통 호출 모듈: 클라이언트, 설정, 제한 시간, 오류 변환, 로그, 글 생성, 구조화 응답, 임베딩.

실제 OpenAI를 부르지 않는다. MockTransport가 네트워크 대신 응답한다.
"""

import asyncio
import base64
import json
import logging
from collections.abc import Callable
from enum import StrEnum

import httpx
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel

from app.clients import openai_client
from app.clients.masking import PiiType
from app.clients.openai_client import (
    ChatTurn,
    call_with_tools,
    embed_texts,
    generate_text,
    parse_structured,
)
from app.clients.tool_calling import ToolCall, ToolStep, ToolTurn, to_tool_spec
from app.core.exceptions import DependencyUnavailableError
from tests.conftest import make_settings

FAKE_KEY = "sk-test-fake-key"
PROMPT = "환자 홍길동 비밀 입력"

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def use_settings(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    def apply(**overrides: object) -> None:
        settings = make_settings(**overrides)
        monkeypatch.setattr(openai_client, "get_settings", lambda: settings)

    return apply


@pytest.fixture
def mock_api(
    use_settings: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> Callable[[Handler], list[httpx.Request]]:
    """실제 설정으로 만든 클라이언트에서 네트워크만 가짜로 바꾼다. 받은 요청 목록을 돌려준다."""

    def apply(handler: Handler) -> list[httpx.Request]:
        use_settings(openai_api_key=FAKE_KEY)
        requests: list[httpx.Request] = []

        async def record(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            result = handler(request)
            return await result if asyncio.iscoroutine(result) else result

        client = openai_client.get_openai_client().with_options(
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(record))
        )
        monkeypatch.setattr(openai_client, "get_openai_client", lambda: client)
        return requests

    return apply


async def _send(client: AsyncOpenAI) -> object:
    return await client.responses.create(model="test-model", input=PROMPT, store=False)


def _error(status: int, code: str) -> httpx.Response:
    # 실제 API처럼 오류 메시지에 키 일부와 입력이 섞여 오는 경우를 흉내 낸다
    return httpx.Response(
        status,
        headers={"x-request-id": "req_test"},
        json={"error": {"message": f"{FAKE_KEY} {PROMPT}", "code": code}},
    )


# ---------- 클라이언트 ----------


def test_client_is_reused_without_retry(use_settings) -> None:
    use_settings(openai_api_key=FAKE_KEY)

    client = openai_client.get_openai_client()

    assert openai_client.get_openai_client() is client
    assert client.max_retries == 0
    assert client.api_key == FAKE_KEY


def test_missing_key_is_unavailable_and_recovers_after_setting(
    use_settings, caplog
) -> None:
    with pytest.raises(DependencyUnavailableError) as error:
        openai_client.get_openai_client()

    assert error.value.dependency == "openai"
    assert "OPENAI_API_KEY" in caplog.text

    # 실패는 캐시하지 않는다
    use_settings(openai_api_key=FAKE_KEY)
    assert openai_client.get_openai_client().api_key == FAKE_KEY


@pytest.mark.asyncio
async def test_close_closes_and_next_call_makes_new_client(use_settings) -> None:
    use_settings(openai_api_key=FAKE_KEY)
    client = openai_client.get_openai_client()

    await openai_client.close_openai_client()

    assert client.is_closed()
    assert openai_client.get_openai_client() is not client


@pytest.mark.asyncio
async def test_close_without_client_does_nothing() -> None:
    # 키가 없고 한 번도 쓰지 않은 서버도 정상 종료돼야 한다
    await openai_client.close_openai_client()


# ---------- 모델 ----------


def test_model_argument_wins_over_setting(use_settings) -> None:
    use_settings(openai_model="from-setting")

    assert openai_client._resolve_model("from-call") == "from-call"
    assert openai_client._resolve_model(None) == "from-setting"


def test_missing_model_is_unavailable(caplog) -> None:
    with pytest.raises(DependencyUnavailableError):
        openai_client._resolve_model(None)

    assert "OPENAI_MODEL" in caplog.text


# ---------- 호출 ----------


@pytest.mark.asyncio
async def test_success_returns_result(mock_api) -> None:
    requests = mock_api(lambda _: httpx.Response(200, json={"id": "resp_test"}))

    # SDK는 첫 호출 때 내부 모듈을 불러온다. 느린 환경에서 그 시간만으로 실패하지 않게 넉넉히 둔다
    response = await openai_client._request("test", 10, _send)

    assert response.id == "resp_test"
    assert len(requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "code", "level"),
    [
        (400, "invalid_request", logging.ERROR),
        (401, "invalid_api_key", logging.ERROR),
        (403, "forbidden", logging.ERROR),
        (404, "model_not_found", logging.ERROR),
        (408, "timeout", logging.WARNING),
        (409, "conflict", logging.WARNING),
        (429, "rate_limit_exceeded", logging.WARNING),
        (500, "server_error", logging.WARNING),
        (503, "overloaded", logging.WARNING),
    ],
)
async def test_api_error_is_converted_without_retry(
    mock_api, caplog, status: int, code: str, level: int
) -> None:
    requests = mock_api(lambda _: _error(status, code))

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(DependencyUnavailableError) as error,
    ):
        await openai_client._request("test", 1, _send)

    assert len(requests) == 1
    assert error.value.dependency == "openai"
    assert error.value.__suppress_context__

    record = next(r for r in caplog.records if r.name == openai_client.__name__)
    assert record.levelno == level
    assert f"status={status}, code={code}, requestId=req_test" in record.getMessage()
    # SDK 로그(DEBUG)까지 포함해 키와 입력이 남지 않는다
    assert FAKE_KEY not in caplog.text
    assert PROMPT not in caplog.text


@pytest.mark.asyncio
async def test_connection_error_is_converted_without_retry(mock_api, caplog) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"{FAKE_KEY} {PROMPT}", request=request)

    requests = mock_api(refuse)

    with pytest.raises(DependencyUnavailableError):
        await openai_client._request("test", 1, _send)

    assert len(requests) == 1
    assert "type=APIConnectionError" in caplog.text
    assert FAKE_KEY not in caplog.text
    assert PROMPT not in caplog.text


@pytest.mark.asyncio
async def test_timeout_is_converted(mock_api, caplog) -> None:
    async def hang(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json={})

    requests = mock_api(hang)

    with pytest.raises(DependencyUnavailableError):
        await openai_client._request("test", 0.05, _send)

    assert len(requests) == 1
    assert "type=TimeoutError" in caplog.text


@pytest.mark.asyncio
async def test_outer_timeout_is_not_converted(mock_api, caplog) -> None:
    # 상담 전체 제한 시간이 먼저 끝나면 OpenAI 실패로 바꾸지 않는다
    async def hang(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json={})

    mock_api(hang)

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05):
            await openai_client._request("test", 5, _send)

    assert "OpenAI 호출 실패" not in caplog.text


@pytest.mark.asyncio
async def test_programming_error_is_not_hidden(mock_api) -> None:
    mock_api(lambda _: httpx.Response(200, json={}))

    async def broken(_: AsyncOpenAI) -> None:
        raise KeyError("bug")

    with pytest.raises(KeyError):
        await openai_client._request("test", 1, broken)


def test_uncaught_failure_is_503_common_format(client_factory) -> None:
    client = client_factory()

    @client.app.get("/test/openai")
    async def call_openai() -> None:
        await openai_client._request("test", 1, _send)  # 키 없음

    response = client.get("/test/openai")

    assert response.status_code == 503
    assert response.json()["errorCode"] == "AI_UNAVAILABLE"
    assert "openai" not in response.text.lower()


# ---------- 글 생성 ----------


def _reply(
    *content: dict[str, object],
    status: str = "completed",
    incomplete_reason: str | None = None,
    commentary: str | None = None,
) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "resp_test",
            "object": "response",
            "status": status,
            "incomplete_details": (
                {"reason": incomplete_reason} if incomplete_reason else None
            ),
            "output": [
                *(
                    [
                        {
                            "id": "msg_commentary",
                            "type": "message",
                            "role": "assistant",
                            "status": "completed",
                            "phase": "commentary",
                            "content": [_text(commentary)],
                        }
                    ]
                    if commentary
                    else []
                ),
                {
                    "id": "msg_test",
                    "type": "message",
                    "role": "assistant",
                    "status": status,
                    "content": list(content),
                },
            ],
        },
    )


def _text(text: str) -> dict[str, object]:
    return {"type": "output_text", "text": text, "annotations": []}


async def _generate(**overrides: object) -> str:
    arguments: dict[str, object] = {
        "instructions": "테스트 프롬프트",
        "user_input": "머리가 아파요",
        "timeout": 1,
        "model": "test-model",
    }
    return await generate_text(**(arguments | overrides))


@pytest.mark.asyncio
async def test_generate_text_sends_minimal_request(mock_api) -> None:
    requests = mock_api(lambda _: _reply(_text(" 답변이에요.\n")))

    assert await _generate() == "답변이에요."

    assert requests[0].url.path.endswith("/responses")
    # 정하지 않은 temperature·max_output_tokens는 null로도 보내지 않는다
    assert json.loads(requests[0].content) == {
        "model": "test-model",
        "instructions": "테스트 프롬프트",
        "input": [{"role": "user", "content": "머리가 아파요"}],
        "store": False,
    }


@pytest.mark.asyncio
async def test_generate_text_sends_given_options(mock_api) -> None:
    requests = mock_api(lambda _: _reply(_text("답변")))

    # 0도 정한 값이다
    await _generate(temperature=0, max_output_tokens=300)

    body = json.loads(requests[0].content)
    assert body["temperature"] == 0
    assert body["max_output_tokens"] == 300


@pytest.mark.asyncio
async def test_generate_text_masks_user_text(mock_api) -> None:
    requests = mock_api(lambda _: _reply(_text("답변")))

    await _generate(
        user_input="홍길동님 약이 어지러워요",
        context="이 약은 두통에 사용합니다.",
        history=[
            ChatTurn("user", "010-1234-5678로 알려 주세요"),
            ChatTurn("assistant", "가나다의원에서 받은 약인가요?"),
        ],
    )

    assert json.loads(requests[0].content)["input"] == [
        {"role": "user", "content": "[연락처]로 알려 주세요"},
        {"role": "assistant", "content": "[병원]에서 받은 약인가요?"},
        {"role": "user", "content": "[참고 자료]\n이 약은 두통에 사용합니다."},
        {"role": "user", "content": "[이름]님 약이 어지러워요"},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (_reply(_text("")), "empty"),
        (_reply(_text(" \n")), "empty"),
        (_reply(), "empty"),
        (_reply({"type": "refusal", "refusal": PROMPT}), "refusal"),
        (_reply(_text(PROMPT), {"type": "refusal", "refusal": PROMPT}), "refusal"),
        (
            _reply(
                _text(PROMPT),
                status="incomplete",
                incomplete_reason="max_output_tokens",
            ),
            "incomplete:max_output_tokens",
        ),
        (
            _reply(status="incomplete", incomplete_reason="content_filter"),
            "incomplete:content_filter",
        ),
        (_reply(_text(PROMPT), status="failed"), "failed:None"),
    ],
)
async def test_generate_text_rejects_unusable_response(
    mock_api, caplog, response: httpx.Response, reason: str
) -> None:
    requests = mock_api(lambda _: response)

    with pytest.raises(DependencyUnavailableError):
        await _generate()

    assert len(requests) == 1
    assert f"operation=generate_text, reason={reason}" in caplog.text
    # 모델이 쓴 글은 로그에 남기지 않는다
    assert PROMPT not in caplog.text


@pytest.mark.asyncio
async def test_generate_text_converts_api_error(mock_api, caplog) -> None:
    mock_api(lambda _: _error(429, "rate_limit_exceeded"))

    with pytest.raises(DependencyUnavailableError):
        await _generate()

    assert "operation=generate_text" in caplog.text


@pytest.mark.asyncio
async def test_generate_text_without_model_does_not_call_api(mock_api) -> None:
    requests = mock_api(lambda _: _reply(_text("답변")))

    with pytest.raises(DependencyUnavailableError):
        await _generate(model=None)

    assert requests == []


@pytest.mark.asyncio
async def test_generate_text_converts_timeout_without_retry(mock_api, caplog) -> None:
    async def hang(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return _reply(_text("답변"))

    requests = mock_api(hang)

    with pytest.raises(DependencyUnavailableError):
        await _generate(timeout=0.05)

    assert len(requests) == 1
    assert "operation=generate_text, type=TimeoutError" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [_reply(_text("비밀 응답")), _error(400, "invalid_request")],
    ids=["success", "failure"],
)
async def test_generate_text_never_logs_content(
    mock_api, caplog, response: httpx.Response
) -> None:
    mock_api(lambda _: response)

    with caplog.at_level(logging.DEBUG):
        try:
            await _generate(
                instructions="비밀 프롬프트",
                user_input="비밀 질문 010-1234-5678",
                context="비밀 자료",
                history=[ChatTurn("user", "비밀 대화")],
            )
        except DependencyUnavailableError:
            pass

    assert "비밀" not in caplog.text
    assert "010-1234-5678" not in caplog.text
    assert FAKE_KEY not in caplog.text


# ---------- context 안전망 ----------


async def _sent_context(mock_api, context: str) -> str:
    requests = mock_api(lambda _: _reply(_text("답변")))
    await _generate(context=context)
    content = json.loads(requests[0].content)["input"][0]["content"]
    return content.removeprefix("[참고 자료]\n")


@pytest.mark.asyncio
async def test_context_guard_masks_and_logs_types_only(mock_api, caplog) -> None:
    sent = await _sent_context(
        mock_api,
        "환자 900101-1234567, 전화 010-1234-5678 또는 02-123-4567, 오늘 ○○정 1정",
    )

    assert sent == "환자 [주민번호], 전화 [연락처] 또는 [연락처], 오늘 ○○정 1정"
    assert "operation=generate_text, types=RESIDENT_ID:1, CONTACT:2" in caplog.text
    for secret in ("900101", "1234567", "5678", "123-4567"):
        assert secret not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "context",
    [
        # 약 이름·용량·날짜·기간
        "오늘 노바스크정5밀리그람(암로디핀베실산염) 1정 복용 기록이 있어요.",
        "우루사정100밀리그램 1회 1정, 1일 3회 식후 30분",
        "조제일 2026-12-15, 복용 기간 2026-12-15 ~ 2026-12-21 (7일분)",
        "조제일 20261215, 품목기준코드 200000001",
        # 공공 의약품 문서에 나오는 숫자 표기
        "1일 최대 4,000mg, 1회 0.5-1.0mL",
        "1일 1600-1800mg을 초과하지 않는다.",
        "비타민 D 1600-1800 IU, 헤파린 1800-1855단위, 1600-1899㎎",
        "만 12세 이상 1회 1-2정, 4-6시간 간격",
        "CYP3A4 억제제와 병용 시 AUC 1.5-2.0배 증가 (n=120-150)",
        "이상반응이 계속되면 의사 또는 약사와 상담하고 119에 연락하십시오.",
        # 이름·병원명은 안전망 대상이 아니다. 부르는 쪽에서 먼저 가려야 한다
        "행복한내과에서 홍길동님에게 처방",
    ],
)
async def test_context_guard_keeps_other_text(mock_api, caplog, context: str) -> None:
    assert await _sent_context(mock_api, context) == context
    assert "개인정보를 가림" not in caplog.text


@pytest.mark.asyncio
async def test_context_guard_types_can_be_extended(mock_api, monkeypatch) -> None:
    monkeypatch.setattr(openai_client, "CONTEXT_GUARD_TYPES", frozenset(PiiType))

    sent = await _sent_context(mock_api, "행복한내과에서 홍길동님에게 처방")

    assert sent == "[병원]에서 [이름]님에게 처방"


# ---------- 구조화 응답 ----------


class SampleIntent(StrEnum):
    SYMPTOM = "SYMPTOM"
    RECORD = "RECORD"


class IntentResult(BaseModel):
    intent: SampleIntent


class SampleMedicine(BaseModel):
    name: str
    daily_frequency: int | None


class SampleEnvelope(BaseModel):
    medicines: list[SampleMedicine]


INTENT_JSON = '{"intent": "SYMPTOM"}'
# 실제 사진이 아니다
FAKE_IMAGE = b"fake-image-bytes"
FAKE_IMAGE_BASE64 = base64.b64encode(FAKE_IMAGE).decode()


async def _parse(**overrides: object) -> BaseModel:
    arguments: dict[str, object] = {
        "instructions": "테스트 프롬프트",
        "schema": IntentResult,
        "user_input": "머리가 아파요",
        "timeout": 1,
        "model": "test-model",
    }
    return await parse_structured(**(arguments | overrides))


@pytest.mark.asyncio
async def test_parse_structured_classifies_text(mock_api) -> None:
    requests = mock_api(lambda _: _reply(_text(INTENT_JSON)))

    assert await _parse() == IntentResult(intent=SampleIntent.SYMPTOM)

    body = json.loads(requests[0].content)
    output_format = body.pop("text")["format"]
    assert output_format["type"] == "json_schema"
    assert output_format["strict"] is True
    assert output_format["schema"]["required"] == ["intent"]
    # 정하지 않은 temperature·max_output_tokens·reasoning은 null로도 보내지 않는다
    assert body == {
        "model": "test-model",
        "instructions": "테스트 프롬프트",
        "input": [{"role": "user", "content": "머리가 아파요"}],
        "store": False,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("media_type", ["image/jpeg", "image/png"])
async def test_parse_structured_reads_image(mock_api, media_type: str) -> None:
    reply = {
        "medicines": [
            {"name": "가나다정", "daily_frequency": 3},
            {"name": "라마바정", "daily_frequency": None},
        ]
    }
    requests = mock_api(lambda _: _reply(_text(json.dumps(reply, ensure_ascii=False))))

    result = await _parse(
        schema=SampleEnvelope,
        user_input=None,
        image=FAKE_IMAGE,
        image_media_type=media_type,
    )

    assert isinstance(result, SampleEnvelope)
    assert result.model_dump() == reply
    assert json.loads(requests[0].content)["input"] == [
        {
            "role": "user",
            "content": [
                {
                    "type": "input_image",
                    "image_url": f"data:{media_type};base64,{FAKE_IMAGE_BASE64}",
                    "detail": "auto",
                }
            ],
        }
    ]


@pytest.mark.asyncio
async def test_parse_structured_masks_and_guards_with_image(mock_api, caplog) -> None:
    requests = mock_api(lambda _: _reply(_text(INTENT_JSON)))

    await _parse(
        user_input="홍길동님 약이에요",
        image=FAKE_IMAGE,
        image_media_type="image/png",
        context="문의 010-1234-5678",
        history=[ChatTurn("user", "가나다의원에서 받았어요")],
        temperature=0,
        max_output_tokens=200,
        reasoning_effort="none",
    )

    body = json.loads(requests[0].content)
    assert body["temperature"] == 0
    assert body["reasoning"] == {"effort": "none"}
    assert body["max_output_tokens"] == 200
    history, context, question = body["input"]
    assert history == {"role": "user", "content": "[병원]에서 받았어요"}
    assert context == {"role": "user", "content": "[참고 자료]\n문의 [연락처]"}
    assert question["content"][0] == {
        "type": "input_text",
        "text": "[이름]님 약이에요",
    }
    assert question["content"][1]["type"] == "input_image"
    assert "operation=parse_structured, types=CONTACT:1" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        {"user_input": None},
        {"user_input": "  "},
        {"image": FAKE_IMAGE},
        {"image": FAKE_IMAGE, "image_media_type": "image/gif"},
        {"image": b"", "image_media_type": "image/png"},
        {"image_media_type": "image/png"},
    ],
    ids=[
        "no-input",
        "blank-input",
        "no-media-type",
        "unsupported-media-type",
        "empty-image",
        "media-type-only",
    ],
)
async def test_parse_structured_wrong_argument_is_value_error(
    mock_api, arguments: dict[str, object]
) -> None:
    requests = mock_api(lambda _: _reply(_text(INTENT_JSON)))

    # 외부 장애(DependencyUnavailableError)와 구분한다
    with pytest.raises(ValueError):
        await _parse(**arguments)

    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (_reply(_text('{"intent": "비밀"}')), "invalid_format:enum"),
        (_reply(_text('{"other": "비밀"}')), "invalid_format:missing"),
        (_reply(_text("비밀 글")), "invalid_format:json_invalid"),
        (_reply(_text("")), "empty"),
        (_reply({"type": "refusal", "refusal": "비밀"}), "refusal"),
        # 잘린 JSON은 형식 오류가 아니라 잘린 이유로 남는다
        (
            _reply(
                _text('{"intent": "비'),
                status="incomplete",
                incomplete_reason="max_output_tokens",
            ),
            "incomplete:max_output_tokens",
        ),
        # 형식이 맞아도 끝까지 만들어지지 않은 응답은 쓰지 않는다
        (
            _reply(
                _text(INTENT_JSON),
                status="incomplete",
                incomplete_reason="content_filter",
            ),
            "incomplete:content_filter",
        ),
    ],
)
async def test_parse_structured_rejects_unusable_response(
    mock_api, caplog, response: httpx.Response, reason: str
) -> None:
    requests = mock_api(lambda _: response)

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(DependencyUnavailableError) as error,
    ):
        await _parse()

    assert len(requests) == 1
    assert error.value.__cause__ is None
    assert f"operation=parse_structured, reason={reason}" in caplog.text
    assert "비밀" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [400, 429, 500])
async def test_parse_structured_converts_api_error_without_logging_input(
    mock_api, caplog, status: int
) -> None:
    requests = mock_api(lambda _: _error(status, "test_error"))

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(DependencyUnavailableError),
    ):
        await _parse(user_input=PROMPT, image=FAKE_IMAGE, image_media_type="image/png")

    assert len(requests) == 1
    assert "operation=parse_structured, type=" in caplog.text
    for secret in (PROMPT, FAKE_KEY, FAKE_IMAGE_BASE64, "테스트 프롬프트"):
        assert secret not in caplog.text


@pytest.mark.asyncio
async def test_parse_structured_converts_timeout_without_retry(
    mock_api, caplog
) -> None:
    async def hang(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return _reply(_text(INTENT_JSON))

    requests = mock_api(hang)

    with pytest.raises(DependencyUnavailableError):
        await _parse(timeout=0.05)

    assert len(requests) == 1
    assert "operation=parse_structured, type=TimeoutError" in caplog.text


@pytest.mark.asyncio
async def test_commentary_is_not_part_of_answer(mock_api) -> None:
    mock_api(lambda _: _reply(_text(INTENT_JSON), commentary="확인해 볼게요."))

    assert await _parse() == IntentResult(intent=SampleIntent.SYMPTOM)
    assert await _generate() == INTENT_JSON


# ---------- 임베딩 ----------

DIMENSIONS = 1536


def _vector(value: float, size: int = DIMENSIONS) -> list[float]:
    return [value] * size


def _embeddings(*items: tuple[int, list[float] | None]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "object": "list",
            "model": "text-embedding-3-large",
            "data": [
                {"object": "embedding", "index": index, "embedding": vector}
                for index, vector in items
            ],
        },
    )


@pytest.mark.asyncio
async def test_embed_single_text(mock_api) -> None:
    requests = mock_api(lambda _: _embeddings((0, _vector(0.5))))

    assert await embed_texts(["두통"], timeout=1) == [_vector(0.5)]

    assert requests[0].url.path.endswith("/embeddings")
    # store는 Responses API 전용이라 보내지 않는다
    assert json.loads(requests[0].content) == {
        "model": "text-embedding-3-large",
        "input": ["두통"],
        "dimensions": DIMENSIONS,
        "encoding_format": "float",
    }


@pytest.mark.asyncio
async def test_embed_restores_input_order_by_index(mock_api) -> None:
    requests = mock_api(
        lambda _: _embeddings((2, _vector(0.3)), (0, _vector(0.1)), (1, _vector(0.2)))
    )

    vectors = await embed_texts(["가", "나", "다"], timeout=1)

    assert [vector[0] for vector in vectors] == [0.1, 0.2, 0.3]
    assert all(len(vector) == DIMENSIONS for vector in vectors)
    assert json.loads(requests[0].content)["input"] == ["가", "나", "다"]
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_embed_empty_list_does_not_call_api(mock_api) -> None:
    requests = mock_api(lambda _: _embeddings())

    assert await embed_texts([], timeout=1) == []
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "sent"),
    [
        ({}, "[이름]님 [연락처]"),
        ({"mask": True}, "[이름]님 [연락처]"),
        ({"mask": False}, "홍길동님 010-1234-5678"),
    ],
    ids=["default", "mask", "no-mask"],
)
async def test_embed_masks_unless_disabled(
    mock_api, arguments: dict[str, bool], sent: str
) -> None:
    requests = mock_api(lambda _: _embeddings((0, _vector(0.1))))

    await embed_texts(["홍길동님 010-1234-5678"], timeout=1, **arguments)

    assert json.loads(requests[0].content)["input"] == [sent]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("texts", "error"),
    [("두통", TypeError), ([""], ValueError), (["두통", " \n"], ValueError)],
    ids=["single-string", "empty-text", "blank-text"],
)
async def test_embed_wrong_argument_is_not_unavailable(
    mock_api, texts: object, error: type[Exception]
) -> None:
    requests = mock_api(lambda _: _embeddings((0, _vector(0.1))))

    with pytest.raises(error):
        await embed_texts(texts, timeout=1)

    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (_embeddings(), "index_mismatch"),
        (_embeddings((0, _vector(0.1))), "index_mismatch"),
        (_embeddings((0, _vector(0.1)), (0, _vector(0.2))), "index_mismatch"),
        (_embeddings((1, _vector(0.1)), (2, _vector(0.2))), "index_mismatch"),
        (
            _embeddings((0, _vector(0.1)), (1, _vector(0.2)), (1, _vector(0.3))),
            "index_mismatch",
        ),
        (httpx.Response(200, json={"object": "list"}), "index_mismatch"),
        (
            _embeddings((0, _vector(0.1)), (1, _vector(0.2, size=3072))),
            "dimension_mismatch",
        ),
        (_embeddings((0, _vector(0.1)), (1, [])), "dimension_mismatch"),
        (_embeddings((0, _vector(0.1)), (1, None)), "dimension_mismatch"),
    ],
    ids=[
        "no-vectors",
        "missing-vector",
        "duplicate-index",
        "shifted-index",
        "extra-vector",
        "no-data",
        "wrong-dimension",
        "empty-vector",
        "null-vector",
    ],
)
async def test_embed_rejects_abnormal_response(
    mock_api, caplog, response: httpx.Response, reason: str
) -> None:
    requests = mock_api(lambda _: response)

    with pytest.raises(DependencyUnavailableError):
        await embed_texts(["가", "나"], timeout=1)

    assert len(requests) == 1
    assert f"operation=embed_texts, reason={reason}" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [400, 429, 500])
async def test_embed_converts_api_error_without_retry(
    mock_api, caplog, status: int
) -> None:
    requests = mock_api(lambda _: _error(status, "test_error"))

    with pytest.raises(DependencyUnavailableError):
        await embed_texts(["두통"], timeout=1)

    assert len(requests) == 1
    assert "operation=embed_texts, type=" in caplog.text


@pytest.mark.asyncio
async def test_embed_converts_timeout_without_retry(mock_api, caplog) -> None:
    async def hang(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return _embeddings((0, _vector(0.1)))

    requests = mock_api(hang)

    with pytest.raises(DependencyUnavailableError):
        await embed_texts(["두통"], timeout=0.05)

    assert len(requests) == 1
    assert "operation=embed_texts, type=TimeoutError" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        _embeddings((0, _vector(0.123456))),
        _embeddings((0, _vector(0.123456, size=3))),
        _error(400, "invalid_request"),
    ],
    ids=["success", "abnormal", "failure"],
)
async def test_embed_never_logs_text_or_vector(
    mock_api, caplog, response: httpx.Response
) -> None:
    mock_api(lambda _: response)

    with caplog.at_level(logging.DEBUG):
        try:
            await embed_texts([PROMPT], timeout=1, mask=False)
        except DependencyUnavailableError:
            pass

    for secret in (PROMPT, FAKE_KEY, "0.123456"):
        assert secret not in caplog.text


# ---------- 도구 호출 ----------


class SearchInput(BaseModel):
    """약을 찾는다."""

    name: str


REASONING_ITEM = {
    "id": "rs_1",
    "type": "reasoning",
    "summary": [],
    "encrypted_content": "encrypted",
}
CALL_ITEM = {
    "id": "fc_1",
    "type": "function_call",
    "call_id": "call_1",
    "name": "search",
    "arguments": '{"name": "○○정"}',
    "status": "completed",
}


def _output(*items: dict[str, object]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "resp_test",
            "object": "response",
            "status": "completed",
            "output": list(items),
        },
    )


async def _call_tools(**overrides: object) -> ToolTurn:
    arguments: dict[str, object] = {
        "instructions": "테스트 프롬프트",
        "user_input": "○○정 찾아줘",
        "tools": [to_tool_spec("search", SearchInput)],
        "tool_choice": "required",
        "timeout": 1,
        "model": "test-model",
    }
    return await call_with_tools(**(arguments | overrides))


@pytest.mark.asyncio
async def test_call_with_tools_sends_tools_and_reads_calls(mock_api) -> None:
    requests = mock_api(lambda _: _output(REASONING_ITEM, CALL_ITEM))

    turn = await _call_tools()

    assert turn.calls == (ToolCall("call_1", "search", '{"name": "○○정"}'),)
    assert turn.text == ""
    # SDK의 응답 객체를 내보내지 않는다
    assert turn.provider_items == (REASONING_ITEM, CALL_ITEM)
    body = json.loads(requests[0].content)
    assert body["tool_choice"] == "required"
    assert body["store"] is False
    (tool,) = body["tools"]
    assert (tool["type"], tool["name"], tool["strict"]) == ("function", "search", True)
    assert tool["description"] == "약을 찾는다."
    assert tool["parameters"]["required"] == ["name"]


@pytest.mark.asyncio
async def test_call_with_tools_returns_results_after_original_output(mock_api) -> None:
    """추론 내용과 고른 도구를 받은 그대로 돌려준 뒤 실행 결과를 붙인다. 연락처는 한 번 더 가린다"""
    requests = mock_api(
        lambda _: (
            _output(REASONING_ITEM, CALL_ITEM)
            if len(requests) == 1
            else _reply(_text("답변이에요."))
        )
    )
    first = await _call_tools()

    turn = await _call_tools(
        steps=[ToolStep(first, ("근거 010-1234-5678",))], tool_choice="auto"
    )

    assert (turn.text, turn.calls) == ("답변이에요.", ())
    question, *rest = json.loads(requests[1].content)["input"]
    assert question == {"role": "user", "content": "○○정 찾아줘"}
    assert rest == [
        REASONING_ITEM,
        CALL_ITEM,
        {
            "type": "function_call_output",
            "call_id": "call_1",
            "output": "근거 [연락처]",
        },
    ]


@pytest.mark.asyncio
async def test_call_with_tools_matches_results_by_call_id(mock_api) -> None:
    requests = mock_api(lambda _: _reply(_text("답변이에요.")))
    calls = (ToolCall("call_1", "search", "{}"), ToolCall("call_2", "search", "{}"))

    await _call_tools(steps=[ToolStep(ToolTurn(calls=calls), ("결과 1", "결과 2"))])

    _, *results = json.loads(requests[0].content)["input"]
    assert [(item["call_id"], item["output"]) for item in results] == [
        ("call_1", "결과 1"),
        ("call_2", "결과 2"),
    ]


@pytest.mark.asyncio
async def test_call_with_tools_rejects_empty_response(mock_api) -> None:
    mock_api(lambda _: _output(REASONING_ITEM))

    with pytest.raises(DependencyUnavailableError):
        await _call_tools()
