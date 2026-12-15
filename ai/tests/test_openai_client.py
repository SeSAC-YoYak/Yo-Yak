"""OpenAI 공통 호출 모듈: 클라이언트, 설정, 제한 시간, 오류 변환, 로그.

실제 OpenAI를 부르지 않는다. MockTransport가 네트워크 대신 응답한다.
"""

import asyncio
import logging
from collections.abc import Callable

import httpx
import pytest
from openai import AsyncOpenAI

from app.clients import openai_client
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

    response = await openai_client._request("test", 1, _send)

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
