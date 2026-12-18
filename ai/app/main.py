import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.clients.openai_client import close_openai_client
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import setup_logging
from app.core.tracing import shutdown_langfuse
from app.routers import chat, health

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """서버가 종료될 때 외부 연결을 닫고 남은 Langfuse 기록을 보낸다.

    쓰지 않은 클라이언트는 만들지 않는다.
    """
    try:
        yield
    finally:
        try:
            await close_openai_client()
        except Exception as exc:  # noqa: BLE001 - 연결 닫기 실패가 서버 종료를 막지 않게 한다
            logger.warning("OpenAI 클라이언트 종료 실패: type=%s", type(exc).__name__)
        try:
            shutdown_langfuse()
        except Exception as exc:  # noqa: BLE001 - 기록 전송 실패가 서버 종료를 막지 않게 한다
            logger.warning("Langfuse 종료 실패: type=%s", type(exc).__name__)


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
