"""PostgreSQL 공용 연결 풀. 서버 시작 때 lifespan이 만들어 app.state.db_pool에 둔다.

검색(SRC-01)과 의약품 검색·매칭(REG-09/10)이 같은 풀을 쓴다 (12/18 유지수님 협의).
psycopg 비동기 연결은 Windows 기본 이벤트 루프에서 동작하지 않아 동기 풀을 쓰고,
부르는 쪽이 asyncio.to_thread로 스레드에서 실행한다.

DB 설정이 없거나 연결이 안 돼도 서버는 뜬다 (SYS-01로 상태를 볼 수 있게).
풀은 연결을 기다리지 않고 열리고, 끊긴 연결은 뒤에서 다시 만든다.
"""

import logging

from fastapi import Request
from psycopg_pool import ConnectionPool

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError

logger = logging.getLogger(__name__)

# 우선값. 부하 테스트 결과로 조정한다 (12/18 유지수님 협의)
POOL_MIN_SIZE = 1
POOL_MAX_SIZE = 5
POOL_TIMEOUT_SECONDS = (
    3.0  # 풀에서 연결을 받기까지 기다리는 최대 시간. 넘으면 PoolTimeout
)
CONNECT_TIMEOUT_SECONDS = 3  # 새 연결을 만들 때 기다리는 최대 시간
STATEMENT_TIMEOUT_MS = 5_000  # 쿼리 하나의 최대 실행 시간 (검색 쿼리 실측 1초 이내)
APPLICATION_NAME = "yoyak-ai"  # pg_stat_activity에서 AI 서버 연결을 구분한다
POOL_NAME = "yoyak-ai"


def create_db_pool() -> ConnectionPool | None:
    """DATABASE_URL이 없으면 None. 연결을 기다리지 않고 연다."""
    database_url = get_settings().database_url
    if database_url is None:
        logger.warning("DB 설정 없음: DATABASE_URL. DB를 쓰는 기능은 503으로 응답한다")
        return None
    pool = ConnectionPool(
        database_url.get_secret_value(),
        min_size=POOL_MIN_SIZE,
        max_size=POOL_MAX_SIZE,
        timeout=POOL_TIMEOUT_SECONDS,
        # 빌려줄 때마다 연결이 살아 있는지 확인한다. DB가 재시작돼 끊긴 연결을 버리고 새로 만든다
        check=ConnectionPool.check_connection,
        kwargs={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "application_name": APPLICATION_NAME,
            "options": f"-c statement_timeout={STATEMENT_TIMEOUT_MS}",
        },
        name=POOL_NAME,
        open=False,
    )
    # wait=False: DB가 꺼져 있어도 서버 시작을 막지 않는다. 풀이 뒤에서 계속 연결을 시도한다
    pool.open(wait=False)
    logger.info("DB 연결 풀 시작: minSize=%d, maxSize=%d", POOL_MIN_SIZE, POOL_MAX_SIZE)
    return pool


def close_db_pool(pool: ConnectionPool | None) -> None:
    if pool is not None:
        pool.close(timeout=POOL_TIMEOUT_SECONDS)


def get_db_pool(request: Request) -> ConnectionPool:
    """라우터 의존성. 풀이 없으면(DB 설정 없음) 503 AI_UNAVAILABLE."""
    pool: ConnectionPool | None = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise DependencyUnavailableError("database")
    return pool
