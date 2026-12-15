from collections.abc import Callable

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, ErrorCode
from app.core.security import InternalApiKey
from app.core.tracing import get_langfuse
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
