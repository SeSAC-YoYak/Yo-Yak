"""Neo4j 공용 드라이버(app/core/graph_db.py)와 서버 시작·종료 때의 드라이버.

실제 Neo4j 없이 돈다. 드라이버는 만들 때 연결하지 않으므로 아무도 듣지 않는 주소로도 만들어진다.
"""

import logging
import time

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core import graph_db
from app.core.exceptions import DependencyUnavailableError
from app.main import create_app
from tests.conftest import make_settings

# 아무도 듣지 않는 포트. 연결은 바로 거절된다
UNREACHABLE_URI = "bolt://127.0.0.1:1"
SECRET_PASSWORD = "secret-neo4j-password"


def use_neo4j(monkeypatch: pytest.MonkeyPatch, password: str | None) -> None:
    settings = make_settings(
        neo4j_uri=UNREACHABLE_URI,
        neo4j_password=SecretStr(password) if password else None,
    )
    monkeypatch.setattr(graph_db, "get_settings", lambda: settings)


# --- create_neo4j_driver ---


def test_no_password_means_no_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    use_neo4j(monkeypatch, None)
    assert graph_db.create_neo4j_driver() is None


@pytest.mark.asyncio
async def test_driver_settings_and_does_not_wait_for_neo4j(
    monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    use_neo4j(monkeypatch, SECRET_PASSWORD)
    started = time.perf_counter()
    driver = graph_db.create_neo4j_driver()
    try:
        assert driver is not None
        # Neo4j가 꺼져 있어도 기다리지 않는다
        assert time.perf_counter() - started < 1.0
    finally:
        await graph_db.close_neo4j_driver(driver)
    assert SECRET_PASSWORD not in caplog.text


@pytest.mark.asyncio
async def test_close_none_is_noop() -> None:
    await graph_db.close_neo4j_driver(None)


# --- get_neo4j_driver ---


class FakeRequest:
    def __init__(self, driver: object) -> None:
        self.app = type(
            "App", (), {"state": type("State", (), {"neo4j_driver": driver})()}
        )()


def test_get_driver_without_driver_is_503() -> None:
    with pytest.raises(DependencyUnavailableError) as raised:
        graph_db.get_neo4j_driver(FakeRequest(None))  # type: ignore[arg-type]
    assert raised.value.dependency == "neo4j"
    assert raised.value.error_code.status_code == 503


def test_get_driver_returns_driver() -> None:
    driver = object()
    assert graph_db.get_neo4j_driver(FakeRequest(driver)) is driver  # type: ignore[arg-type]


# --- 서버 시작·종료 ---


def test_server_starts_without_neo4j_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    use_neo4j(monkeypatch, None)
    app = create_app()
    with TestClient(app):
        assert app.state.neo4j_driver is None


class FakeDriver:
    def __init__(self) -> None:
        self.closed = False

    async def execute_query(self, *args: object, **kwargs: object) -> tuple:
        return [], None, []  # 서버 시작 때 미리 조회 (warm_up_graph)

    async def close(self) -> None:
        self.closed = True


def test_driver_is_closed_on_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    driver = FakeDriver()
    monkeypatch.setattr("app.main.create_neo4j_driver", lambda: driver)
    app = create_app()
    with TestClient(app):
        assert app.state.neo4j_driver is driver
    assert driver.closed


def test_driver_create_failure_does_not_stop_server(
    monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    def broken() -> None:
        raise ValueError(f"bad uri {SECRET_PASSWORD}")

    monkeypatch.setattr("app.main.create_neo4j_driver", broken)
    app = create_app()
    with caplog.at_level(logging.WARNING), TestClient(app):
        assert app.state.neo4j_driver is None
    assert "Neo4j 드라이버 생성 실패: type=ValueError" in caplog.text
    assert SECRET_PASSWORD not in caplog.text


def test_driver_close_failure_does_not_skip_other_shutdown(
    monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    class BrokenDriver(FakeDriver):
        async def close(self) -> None:
            raise RuntimeError("close failed")

    monkeypatch.setattr("app.main.create_neo4j_driver", lambda: BrokenDriver())
    with TestClient(create_app()):
        pass
    assert "Neo4j 드라이버 종료 실패: type=RuntimeError" in caplog.text
