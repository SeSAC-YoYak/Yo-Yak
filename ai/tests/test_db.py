"""공용 DB 연결 풀(app/core/db.py)과 서버 시작·종료 때의 풀·검색기 준비.

실제 DB 없이 돈다. 연결이 안 되는 주소로 '서버가 DB 없이도 뜨는지'를 확인한다.
"""

import asyncio
import logging
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.clients import openai_client
from app.core import db
from app.core.config import get_settings
from app.main import create_app
from app.services import search_service
from tests.conftest import TEST_INTERNAL_KEY, make_settings

# 아무도 듣지 않는 포트. 연결은 바로 거절된다
UNREACHABLE_URL = "postgresql://yoyak:secret-password@127.0.0.1:1/yoyak"
HEADERS = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}


def use_database_url(monkeypatch: pytest.MonkeyPatch, url: str | None) -> None:
    value = SecretStr(url) if url else None
    monkeypatch.setattr(db, "get_settings", lambda: make_settings(database_url=value))


# --- create_db_pool ---


def test_no_database_url_means_no_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    use_database_url(monkeypatch, None)
    assert db.create_db_pool() is None


def test_pool_settings_and_does_not_wait_for_db(
    monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    use_database_url(monkeypatch, UNREACHABLE_URL)
    started = time.perf_counter()
    pool = db.create_db_pool()
    try:
        assert pool is not None
        assert time.perf_counter() - started < 1.0  # DB가 꺼져 있어도 기다리지 않는다
        assert (pool.min_size, pool.max_size) == (1, 5)
        assert pool.timeout == db.POOL_TIMEOUT_SECONDS
        assert pool.kwargs["options"] == "-c statement_timeout=5000"
        assert pool.kwargs["connect_timeout"] == db.CONNECT_TIMEOUT_SECONDS
        assert pool.check is not None  # 끊긴 연결을 버리고 다시 만든다
    finally:
        db.close_db_pool(pool)
    assert "secret-password" not in caplog.text


def test_pool_timeout_is_psycopg_error(monkeypatch: pytest.MonkeyPatch) -> None:
    # 검색 코드는 psycopg.Error를 503(search)으로 바꾼다. 풀 대기 시간 초과도 여기에 걸려야 한다
    import psycopg

    use_database_url(monkeypatch, UNREACHABLE_URL)
    monkeypatch.setattr(db, "POOL_TIMEOUT_SECONDS", 0.2)
    pool = db.create_db_pool()
    try:
        with pytest.raises(psycopg.Error), pool.connection():  # type: ignore[union-attr]
            pass
    finally:
        db.close_db_pool(pool)


# --- 서버 시작·종료 ---


def test_server_starts_without_db_and_search_is_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_database_url(monkeypatch, None)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(
        internal_api_key=TEST_INTERNAL_KEY
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        assert app.state.db_pool is None
        assert app.state.hybrid_searcher is None
        # 상태 확인(SYS-01)은 응답한다. DB 설정이 없으니 DOWN(503)
        health = client.get("/ai/v1/health")
        assert health.status_code == 503
        assert health.json()["data"]["components"]["postgres"] == "DOWN"
        search = client.post(
            "/ai/v1/search", json={"query": "노바스크"}, headers=HEADERS
        )
        assert search.status_code == 503
        assert search.json()["errorCode"] == "AI_UNAVAILABLE"


def test_server_starts_with_unreachable_db(monkeypatch: pytest.MonkeyPatch) -> None:
    use_database_url(monkeypatch, UNREACHABLE_URL)
    monkeypatch.setattr(db, "POOL_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(search_service, "PREPARE_RETRY_SECONDS", 60.0)
    app = create_app()
    started = time.perf_counter()
    with TestClient(app):
        assert time.perf_counter() - started < 2.0
        assert app.state.db_pool is not None
        assert app.state.hybrid_searcher is None
    assert app.state.db_pool.closed


class FakePool:
    def __init__(self) -> None:
        self.closed = False

    def close(self, timeout: float = 0) -> None:
        self.closed = True


def test_searcher_is_prepared_in_background_and_pool_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool, searcher = FakePool(), object()
    monkeypatch.setattr("app.main.create_db_pool", lambda: pool)
    monkeypatch.setattr(
        search_service,
        "create_hybrid_searcher",
        lambda p: searcher if p is pool else None,
    )
    app = create_app()
    with TestClient(app):
        for _ in range(100):
            if app.state.hybrid_searcher is not None:
                break
            time.sleep(0.01)
        assert app.state.hybrid_searcher is searcher
    assert pool.closed


@pytest.mark.asyncio
async def test_preparation_retries_until_db_is_back(caplog) -> None:
    calls: list[int] = []
    searcher = object()

    def flaky(pool: Any) -> object:
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("db down")
        return searcher

    app = create_app()
    original = search_service.create_hybrid_searcher
    search_service.create_hybrid_searcher = flaky  # type: ignore[assignment]
    try:
        with caplog.at_level(logging.WARNING):
            await asyncio.wait_for(
                search_service.prepare_hybrid_searcher(
                    app, FakePool(), retry_seconds=0
                ),
                5,
            )  # type: ignore[arg-type]
    finally:
        search_service.create_hybrid_searcher = original  # type: ignore[assignment]
    assert len(calls) == 3
    assert app.state.hybrid_searcher is searcher
    assert "검색기 준비 실패" in caplog.text and "type=ConnectionError" in caplog.text


@pytest.mark.asyncio
async def test_preparation_stops_on_missing_file(caplog) -> None:
    """매핑표가 없는 배포 설정 오류는 기다려도 풀리지 않는다. error로 남기고 다시 시도하지 않는다."""
    calls: list[int] = []

    def missing_file(pool: Any) -> object:
        calls.append(1)
        raise FileNotFoundError("/secret/path/symptom_efficacy.csv")

    app = create_app()
    app.state.hybrid_searcher = None
    original = search_service.create_hybrid_searcher
    search_service.create_hybrid_searcher = missing_file  # type: ignore[assignment]
    try:
        with caplog.at_level(logging.WARNING):
            await asyncio.wait_for(
                search_service.prepare_hybrid_searcher(
                    app, FakePool(), retry_seconds=0
                ),
                5,
            )  # type: ignore[arg-type]
    finally:
        search_service.create_hybrid_searcher = original  # type: ignore[assignment]
    assert len(calls) == 1
    assert app.state.hybrid_searcher is None
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errors and "type=FileNotFoundError" in errors[0].getMessage()
    assert "/secret/path" not in caplog.text  # 경로는 남기지 않는다


def test_shutdown_stops_preparation_that_never_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool = FakePool()
    monkeypatch.setattr("app.main.create_db_pool", lambda: pool)

    def always_fail(p: Any) -> object:
        raise ConnectionError("db down")

    monkeypatch.setattr(search_service, "create_hybrid_searcher", always_fail)
    monkeypatch.setattr(search_service, "PREPARE_RETRY_SECONDS", 60.0)
    started = time.perf_counter()
    with TestClient(create_app()):
        pass
    assert (
        time.perf_counter() - started < 5.0
    )  # 재시도 대기(60초)에 종료가 묶이지 않는다
    assert pool.closed


def test_pool_close_failure_does_not_skip_openai_close(
    monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    class BrokenPool(FakePool):
        def close(self, timeout: float = 0) -> None:
            raise RuntimeError("close failed")

    monkeypatch.setattr("app.main.create_db_pool", lambda: BrokenPool())
    monkeypatch.setattr(search_service, "create_hybrid_searcher", lambda p: object())
    monkeypatch.setattr(
        openai_client,
        "get_settings",
        lambda: make_settings(openai_api_key="sk-test-fake-key"),
    )
    with TestClient(create_app()):
        client = openai_client.get_openai_client()
    assert "DB 연결 풀 종료 실패: type=RuntimeError" in caplog.text
    assert client.is_closed()
