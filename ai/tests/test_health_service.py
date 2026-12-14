"""SYS-01 HealthService. 실제 DB 대신 가짜 연결(모킹)과 닫힌 포트(테스트용 설정)로 확인한다."""

import asyncio
import time

import psycopg
import pytest
from neo4j.exceptions import AuthError, ServiceUnavailable

from app.schemas.health import ComponentStatus, KeyStatus
from app.services.health_service import PG_APPLICATION_NAME, HealthService
from tests.conftest import make_settings

PG_SECRET = "pg-secret-pw-123"
NEO_SECRET = "neo-secret-pw-456"
# 닫힌 포트(1번)로 접속 실패를 만든다. 외부 네트워크는 쓰지 않는다.
UNREACHABLE_DB_URL = f"postgresql://yoyak:{PG_SECRET}@127.0.0.1:1/yoyak"
UNREACHABLE_NEO4J_URI = "bolt://127.0.0.1:1"


def configured_settings(**overrides):
    values = {
        "database_url": "postgresql://yoyak:dummy@localhost:5432/yoyak",
        "neo4j_password": "dummy-neo4j-password",
    }
    values.update(overrides)
    return make_settings(**values)


# ---------- 가짜 PostgreSQL 연결 ----------


class FakePgConnection:
    def __init__(self, result=(1,), execute_error: Exception | None = None):
        self.result = result
        self.execute_error = execute_error
        self.closed = False
        self.executed: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.closed = True
        return False

    def execute(self, sql: str):
        self.executed.append(sql)
        if self.execute_error is not None:
            raise self.execute_error
        return self

    def fetchone(self):
        return self.result


def patch_pg_connect(monkeypatch, connection=None, error=None, delay=0.0):
    calls: list[dict] = []

    def fake_connect(conninfo, **kwargs):
        calls.append(kwargs)
        if delay:
            time.sleep(delay)
        if error is not None:
            raise error
        return connection

    monkeypatch.setattr(psycopg, "connect", fake_connect)
    return calls


# ---------- 가짜 Neo4j 드라이버 ----------


class FakeNeo4jDriver:
    def __init__(self, records=None, error: Exception | None = None, hang=False):
        self.records = [{"ok": 1}] if records is None else records
        self.error = error
        self.hang = hang
        self.closed = False
        self.routing = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        self.closed = True
        return False

    async def execute_query(self, query, routing_=None):
        self.routing = routing_
        if self.hang:
            await asyncio.sleep(30)
        if self.error is not None:
            raise self.error
        return self.records, None, None


def patch_neo4j_driver(monkeypatch, driver):
    monkeypatch.setattr(
        "app.services.health_service.AsyncGraphDatabase.driver",
        lambda *args, **kwargs: driver,
    )


# ---------- OpenAI 키 ----------


def test_openai_key_missing_without_calling_openai():
    assert HealthService(make_settings()).check_openai_key() == KeyStatus.MISSING


def test_openai_key_configured():
    settings = make_settings(openai_api_key="sk-test-dummy")

    assert HealthService(settings).check_openai_key() == KeyStatus.CONFIGURED


# ---------- PostgreSQL ----------


@pytest.mark.asyncio
async def test_postgres_up_read_only_and_connection_closed(monkeypatch):
    conn = FakePgConnection()
    calls = patch_pg_connect(monkeypatch, connection=conn)

    status = await HealthService(configured_settings()).check_postgres()

    assert status == ComponentStatus.UP
    assert conn.executed == ["SELECT 1"]
    assert conn.closed is True
    assert "default_transaction_read_only=on" in calls[0]["options"]
    assert "statement_timeout=3000" in calls[0]["options"]
    assert calls[0]["connect_timeout"] == 3
    assert calls[0]["application_name"] == PG_APPLICATION_NAME


@pytest.mark.asyncio
async def test_postgres_query_error_is_down_and_connection_closed(monkeypatch):
    conn = FakePgConnection(execute_error=psycopg.errors.QueryCanceled())
    patch_pg_connect(monkeypatch, connection=conn)

    status = await HealthService(configured_settings()).check_postgres()

    assert status == ComponentStatus.DOWN
    assert conn.closed is True


@pytest.mark.asyncio
async def test_postgres_unexpected_result_is_down(monkeypatch):
    conn = FakePgConnection(result=None)
    patch_pg_connect(monkeypatch, connection=conn)

    assert (
        await HealthService(configured_settings()).check_postgres()
        == ComponentStatus.DOWN
    )
    assert conn.closed is True


@pytest.mark.asyncio
async def test_postgres_connect_error_is_down(monkeypatch):
    patch_pg_connect(monkeypatch, error=psycopg.OperationalError("refused"))

    assert (
        await HealthService(configured_settings()).check_postgres()
        == ComponentStatus.DOWN
    )


@pytest.mark.asyncio
async def test_postgres_slow_connect_times_out(monkeypatch):
    patch_pg_connect(monkeypatch, connection=FakePgConnection(), delay=1.5)
    service = HealthService(configured_settings(), timeout_seconds=0.2)

    started = time.perf_counter()
    status = await service.check_postgres()

    assert status == ComponentStatus.DOWN
    assert time.perf_counter() - started < 1.0


@pytest.mark.asyncio
async def test_postgres_not_configured_is_down_without_connecting(monkeypatch):
    calls = patch_pg_connect(monkeypatch, connection=FakePgConnection())

    status = await HealthService(make_settings(neo4j_password="x")).check_postgres()

    assert status == ComponentStatus.DOWN
    assert calls == []


@pytest.mark.asyncio
async def test_postgres_unreachable_port_is_down_and_log_has_no_secret(caplog):
    settings = make_settings(database_url=UNREACHABLE_DB_URL)

    with caplog.at_level("WARNING"):
        status = await HealthService(settings, timeout_seconds=1.0).check_postgres()

    assert status == ComponentStatus.DOWN
    assert "component=postgres, result=DOWN" in caplog.text
    assert PG_SECRET not in caplog.text
    assert "127.0.0.1" not in caplog.text


# ---------- Neo4j ----------


@pytest.mark.asyncio
async def test_neo4j_up_read_routing_and_driver_closed(monkeypatch):
    driver = FakeNeo4jDriver()
    patch_neo4j_driver(monkeypatch, driver)

    status = await HealthService(configured_settings()).check_neo4j()

    assert status == ComponentStatus.UP
    assert str(driver.routing).upper().endswith("READ")
    assert driver.closed is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [ServiceUnavailable("down"), AuthError("bad auth"), RuntimeError("x")]
)
async def test_neo4j_errors_are_down_and_driver_closed(monkeypatch, error):
    driver = FakeNeo4jDriver(error=error)
    patch_neo4j_driver(monkeypatch, driver)

    assert (
        await HealthService(configured_settings()).check_neo4j() == ComponentStatus.DOWN
    )
    assert driver.closed is True


@pytest.mark.asyncio
async def test_neo4j_unexpected_result_is_down(monkeypatch):
    driver = FakeNeo4jDriver(records=[])
    patch_neo4j_driver(monkeypatch, driver)

    assert (
        await HealthService(configured_settings()).check_neo4j() == ComponentStatus.DOWN
    )
    assert driver.closed is True


@pytest.mark.asyncio
async def test_neo4j_hanging_query_times_out_and_driver_closed(monkeypatch):
    driver = FakeNeo4jDriver(hang=True)
    patch_neo4j_driver(monkeypatch, driver)
    service = HealthService(configured_settings(), timeout_seconds=0.2)

    started = time.perf_counter()
    status = await service.check_neo4j()

    assert status == ComponentStatus.DOWN
    assert time.perf_counter() - started < 1.0
    # 시간 초과로 취소돼도 드라이버가 닫혀야 한다
    assert driver.closed is True


@pytest.mark.asyncio
async def test_neo4j_not_configured_is_down_without_connecting(monkeypatch):
    driver = FakeNeo4jDriver()
    patch_neo4j_driver(monkeypatch, driver)

    status = await HealthService(make_settings(database_url="x")).check_neo4j()

    assert status == ComponentStatus.DOWN
    assert driver.routing is None


@pytest.mark.asyncio
async def test_neo4j_unreachable_port_is_down_and_log_has_no_secret(caplog):
    settings = make_settings(neo4j_uri=UNREACHABLE_NEO4J_URI, neo4j_password=NEO_SECRET)

    with caplog.at_level("WARNING"):
        status = await HealthService(settings, timeout_seconds=1.0).check_neo4j()

    assert status == ComponentStatus.DOWN
    assert NEO_SECRET not in caplog.text


# ---------- 전체 상태 ----------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("pg", "neo", "expected"),
    [
        (ComponentStatus.UP, ComponentStatus.UP, ComponentStatus.UP),
        (ComponentStatus.DOWN, ComponentStatus.UP, ComponentStatus.DOWN),
        (ComponentStatus.UP, ComponentStatus.DOWN, ComponentStatus.DOWN),
        (ComponentStatus.DOWN, ComponentStatus.DOWN, ComponentStatus.DOWN),
    ],
)
async def test_overall_status_down_if_any_db_down(monkeypatch, pg, neo, expected):
    service = HealthService(make_settings())

    async def fake_pg():
        return pg

    async def fake_neo():
        return neo

    monkeypatch.setattr(service, "check_postgres", fake_pg)
    monkeypatch.setattr(service, "check_neo4j", fake_neo)

    data = await service.check()

    assert data.status == expected
    assert data.components.postgres == pg
    assert data.components.neo4j == neo
    # OpenAI 키가 없어도(MISSING) 전체 상태는 DB만으로 정한다
    assert data.components.openai_key == KeyStatus.MISSING
    assert data.version == "0.1.0"
