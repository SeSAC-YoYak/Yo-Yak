from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import setup_logging
from app.core.tracing import shutdown_langfuse
from app.routers import chat, health


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    shutdown_langfuse()


def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(
        title="Yo-약 AI 서버",
        description="약봉투 인식, 검색·그래프, 상담, 안전 확인 (메인 서버만 호출)",
        version=get_settings().app_version,
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    # 라우터는 기능별로 여기에 붙인다. SYS-01(/ai/v1/health)은 인증 없음, 나머지 /ai/v1은 InternalApiKey.
    app.include_router(health.router)
    app.include_router(chat.router)
    return app


app = create_app()
