"""서버 시작·종료: 종료할 때 OpenAI 클라이언트를 닫는다. 실제 OpenAI를 부르지 않는다."""

import asyncio
import logging
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.clients import openai_client
from app.main import create_app, lifespan
from tests.conftest import make_settings

FAKE_KEY = "sk-test-fake-key"


@pytest.fixture
def created_clients(monkeypatch: pytest.MonkeyPatch) -> list[openai_client.AsyncOpenAI]:
    """키가 설정된 서버에서 새로 만들어진 OpenAI 클라이언트 목록."""
    monkeypatch.setattr(
        openai_client, "get_settings", lambda: make_settings(openai_api_key=FAKE_KEY)
    )
    created: list[openai_client.AsyncOpenAI] = []
    original = openai_client.AsyncOpenAI

    def record(**kwargs: object) -> openai_client.AsyncOpenAI:
        client = original(**kwargs)
        created.append(client)
        return client

    monkeypatch.setattr(openai_client, "AsyncOpenAI", record)
    return created


def test_used_client_is_closed_on_shutdown(created_clients) -> None:
    with TestClient(create_app()):
        client = openai_client.get_openai_client()
        assert not client.is_closed()

    assert client.is_closed()
    assert created_clients == [client]


def test_unused_client_is_not_created_on_shutdown(created_clients) -> None:
    with TestClient(create_app()) as client:
        assert client.get("/openapi.json").status_code == 200

    assert created_clients == []


def test_shutdown_without_key_is_silent(caplog) -> None:
    with caplog.at_level(logging.WARNING), TestClient(create_app()):
        pass

    assert "OpenAI" not in caplog.text


def test_client_is_closed_when_server_stops_by_error(created_clients) -> None:
    with pytest.raises(RuntimeError, match="stop"), TestClient(create_app()):
        client = openai_client.get_openai_client()
        raise RuntimeError("stop")

    assert client.is_closed()


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [RuntimeError, asyncio.CancelledError])
async def test_client_is_closed_when_lifespan_is_interrupted(
    created_clients, error: type[BaseException]
) -> None:
    # 정상 종료 절차 없이 예외나 취소로 끝나도 닫고, 원래 예외는 그대로 올린다
    with pytest.raises(error):
        async with lifespan(create_app()):
            client = openai_client.get_openai_client()
            raise error

    assert client.is_closed()


def test_close_failure_does_not_break_shutdown(
    created_clients, monkeypatch, caplog
) -> None:
    async def fail() -> None:
        raise RuntimeError(f"닫기 실패 {FAKE_KEY}")

    with TestClient(create_app()):
        client = openai_client.get_openai_client()
        monkeypatch.setattr(client, "close", fail)

    assert "OpenAI 클라이언트 종료 실패: type=RuntimeError" in caplog.text
    assert FAKE_KEY not in caplog.text
    # 실패해도 닫다 만 클라이언트를 다시 쓰지 않는다
    assert openai_client.get_openai_client() is not client


def test_restarted_server_uses_new_client(created_clients) -> None:
    for _ in range(2):
        with TestClient(create_app()):
            openai_client.get_openai_client()

    assert len(created_clients) == 2
    assert all(client.is_closed() for client in created_clients)


def test_requests_and_error_responses_still_work(
    client_factory: Callable[..., TestClient],
) -> None:
    with client_factory() as client:
        assert client.get("/test/ai-unavailable").status_code == 503
        assert client.get("/test/boom").status_code == 500
        assert client.get("/test/internal").status_code == 401
