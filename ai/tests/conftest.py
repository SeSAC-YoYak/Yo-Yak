from collections.abc import Callable, Iterator

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.clients import openai_client
from app.core import db, graph_db, tracing
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, ErrorCode
from app.core.security import InternalApiKey
from app.core.tracing import get_langfuse
from app.graph.adapters import evidence_verifier
from app.guardrail import llm_judge
from app.main import create_app
from app.schemas.common import ApiResponse, CamelModel

# 테스트 전용 가짜 키. 실제 운영 키가 아니다.
TEST_INTERNAL_KEY = "test-internal-key"


def make_settings(**overrides: object) -> Settings:
    # _env_file=None: 개발자 PC의 ai/.env를 읽지 않고 넘긴 값만 쓴다
    return Settings(_env_file=None, **overrides)


class EchoData(CamelModel):
    item_seq: str


def build_test_routes() -> APIRouter:
    """공통 응답·예외·인증을 확인하기 위한 테스트 전용 라우트 (실제 앱에는 없음)."""
    router = APIRouter(prefix="/test")

    @router.get("/internal", dependencies=[InternalApiKey])
    async def internal_only() -> ApiResponse[EchoData]:
        return ApiResponse.ok(EchoData(item_seq="200000001"), "정상이에요.")

    @router.get("/validate")
    async def validate(count: int) -> ApiResponse[int]:
        return ApiResponse.ok(count, "정상이에요.")

    @router.get("/ai-unavailable")
    async def ai_unavailable() -> None:
        raise AppException(ErrorCode.AI_UNAVAILABLE)

    @router.get("/boom")
    async def boom() -> None:
        raise RuntimeError("민감한 내부 정보 secret-detail")

    return router


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # 개발자 PC에 설정된 OS 환경변수가 테스트 결과를 바꾸지 않게 지운다
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    get_settings.cache_clear()
    get_langfuse.cache_clear()


@pytest.fixture(autouse=True)
def isolate_openai(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # 개발자 PC의 ai/.env에 실제 키가 있어도 테스트가 그 키로 OpenAI를 부르지 않게 한다
    monkeypatch.setattr(openai_client, "get_settings", make_settings)
    # 판정 모델·temperature도 개발자 PC의 ai/.env가 아니라 기본값으로 시험한다
    monkeypatch.setattr(llm_judge, "get_settings", make_settings)
    monkeypatch.setattr(evidence_verifier, "get_settings", make_settings)
    # 테스트가 get_openai_client를 바꿔 끼워도 원래 함수의 캐시를 비운다
    clear_client = openai_client.get_openai_client.cache_clear
    clear_client()
    yield
    clear_client()


@pytest.fixture(autouse=True)
def isolate_database(monkeypatch: pytest.MonkeyPatch) -> None:
    # 개발자 PC의 ai/.env에 DATABASE_URL이 있어도 서버 시작(lifespan)이 실제 DB에 연결하고
    # 검색기(Kiwi)를 준비하지 않게 한다. DB를 쓰는 테스트는 직접 풀을 만든다
    monkeypatch.setattr(db, "get_settings", make_settings)


@pytest.fixture(autouse=True)
def isolate_neo4j(monkeypatch: pytest.MonkeyPatch) -> None:
    # 개발자 PC의 ai/.env에 NEO4J_PASSWORD가 있어도 서버 시작(lifespan)이 실제 Neo4j를 조회하지 않게 한다
    monkeypatch.setattr(graph_db, "get_settings", make_settings)


@pytest.fixture(autouse=True)
def isolate_langfuse(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # 개발자 PC의 ai/.env에 실제 키가 있어도 테스트가 그 키로 Langfuse에 보내지 않게 한다
    monkeypatch.setattr(tracing, "get_settings", make_settings)
    get_langfuse.cache_clear()
    yield
    get_langfuse.cache_clear()


@pytest.fixture
def client_factory() -> Callable[..., TestClient]:
    def factory(internal_api_key: str | None = TEST_INTERNAL_KEY) -> TestClient:
        app: FastAPI = create_app()
        app.include_router(build_test_routes())
        key = SecretStr(internal_api_key) if internal_api_key is not None else None
        app.dependency_overrides[get_settings] = lambda: make_settings(
            internal_api_key=key
        )
        return TestClient(app, raise_server_exceptions=False)

    return factory
