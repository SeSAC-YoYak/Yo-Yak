import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.clients.claude_client import close_claude_client
from app.clients.openai_client import close_openai_client
from app.core.config import get_settings
from app.core.db import close_db_pool, create_db_pool
from app.core.exceptions import register_exception_handlers
from app.core.graph_db import close_neo4j_driver, create_neo4j_driver
from app.core.logging_config import setup_logging
from app.core.tracing import shutdown_langfuse
from app.retrieval.dur_graph import warm_up_graph
from app.routers import chat, drugs, health, prescriptions, safety_check, search
from app.services.search_service import start_search_preparation

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """시작: DB 연결 풀과 Neo4j 드라이버를 만들고 검색기·그래프 준비를 뒤에서 시작한다.
    종료: 준비를 멈추고 DB 풀·Neo4j 드라이버·OpenAI 클라이언트를 닫고 남은 Langfuse 기록을 보낸다.

    DB·Neo4j가 없거나 꺼져 있어도 서버는 뜬다 (SYS-01로 상태 확인, 그것을 쓰는 기능은 503).
    종료 단계는 하나가 실패해도 다음 단계를 계속한다. 쓰지 않은 클라이언트는 만들지 않는다.
    """
    try:
        app.state.db_pool = create_db_pool()
    except Exception as exc:  # noqa: BLE001 - DB 설정 오류가 서버 시작을 막지 않게 한다
        logger.warning("DB 연결 풀 생성 실패: type=%s", type(exc).__name__)
        app.state.db_pool = None
    try:
        app.state.neo4j_driver = create_neo4j_driver()
    except Exception as exc:  # noqa: BLE001 - Neo4j 설정 오류(잘못된 URI 등)가 서버 시작을 막지 않게 한다
        logger.warning("Neo4j 드라이버 생성 실패: type=%s", type(exc).__name__)
        app.state.neo4j_driver = None
    search_task = start_search_preparation(app)
    graph_task = (
        asyncio.create_task(warm_up_graph(app.state.neo4j_driver), name="warm-up-graph")
        if app.state.neo4j_driver is not None
        else None
    )
    try:
        yield
    finally:
        if graph_task is not None:
            graph_task.cancel()
            with suppress(asyncio.CancelledError):
                await graph_task
        if search_task is not None:
            # 준비 중인 스레드(Kiwi 로딩)는 끝까지 돌지만 결과를 쓰지 않는다
            search_task.cancel()
            with suppress(asyncio.CancelledError):
                await search_task
        try:
            await asyncio.to_thread(close_db_pool, app.state.db_pool)
        except Exception as exc:  # noqa: BLE001 - 풀 닫기 실패가 다른 종료 단계를 막지 않게 한다
            logger.warning("DB 연결 풀 종료 실패: type=%s", type(exc).__name__)
        try:
            await close_neo4j_driver(app.state.neo4j_driver)
        except Exception as exc:  # noqa: BLE001 - 드라이버 닫기 실패가 다른 종료 단계를 막지 않게 한다
            logger.warning("Neo4j 드라이버 종료 실패: type=%s", type(exc).__name__)
        try:
            await close_openai_client()
        except Exception as exc:  # noqa: BLE001 - 연결 닫기 실패가 서버 종료를 막지 않게 한다
            logger.warning("OpenAI 클라이언트 종료 실패: type=%s", type(exc).__name__)
        try:
            await close_claude_client()
        except Exception as exc:  # noqa: BLE001 - 연결 닫기 실패가 서버 종료를 막지 않게 한다
            logger.warning("Claude 클라이언트 종료 실패: type=%s", type(exc).__name__)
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
    app.include_router(search.router)
    app.include_router(drugs.router)
    app.include_router(prescriptions.router)
    app.include_router(safety_check.router)
    return app


app = create_app()
