"""Neo4j 공용 드라이버. 서버 시작 때 lifespan이 만들어 app.state.neo4j_driver에 둔다.

병용금기 그래프(#50)를 등록 전 확인(SAF-01)·약 서랍 경고(SAF-02)가 함께 쓴다.
드라이버는 연결 묶음을 가진 무거운 객체라 요청마다 만들지 않고 서버에 하나만 둔다.
(SYS-01 헬스 체크는 연결 상태만 보려고 매번 새로 만들어 닫는다. health_service.py)

Neo4j 설정이 없거나 꺼져 있어도 서버는 뜬다. 드라이버는 만들 때 연결하지 않고
첫 쿼리 때 연결하므로, Neo4j가 늦게 떠도 서버 시작을 막지 않는다.
"""

import logging

from fastapi import Request
from neo4j import AsyncDriver, AsyncGraphDatabase

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError

logger = logging.getLogger(__name__)

# 우선값. 부하 테스트 결과로 조정한다 (core/db.py와 같은 기준)
MAX_CONNECTION_POOL_SIZE = 5
CONNECTION_TIMEOUT_SECONDS = 3.0  # 새 연결을 만들 때 기다리는 최대 시간
# 묶음에서 연결을 받기까지 기다리는 최대 시간
CONNECTION_ACQUISITION_TIMEOUT_SECONDS = 3.0
# 일시적 오류(TransientError)를 다시 시도하는 최대 시간. 기본 30초는 상담 전체 제한(10초)보다 길다
MAX_TRANSACTION_RETRY_SECONDS = 3.0


def create_neo4j_driver() -> AsyncDriver | None:
    """NEO4J_PASSWORD가 없으면 None. 연결은 첫 쿼리 때 한다."""
    settings = get_settings()
    if settings.neo4j_password is None:
        logger.warning(
            "Neo4j 설정 없음: NEO4J_PASSWORD. 그래프를 쓰는 기능은 503으로 응답한다"
        )
        return None
    driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password.get_secret_value()),
        max_connection_pool_size=MAX_CONNECTION_POOL_SIZE,
        connection_timeout=CONNECTION_TIMEOUT_SECONDS,
        connection_acquisition_timeout=CONNECTION_ACQUISITION_TIMEOUT_SECONDS,
        max_transaction_retry_time=MAX_TRANSACTION_RETRY_SECONDS,
        # 서버 안내 알림(INFORMATION)은 받지 않는다. 경고 이상만 로그에 남긴다
        notifications_min_severity="WARNING",
    )
    logger.info("Neo4j 드라이버 시작: maxPoolSize=%d", MAX_CONNECTION_POOL_SIZE)
    return driver


async def close_neo4j_driver(driver: AsyncDriver | None) -> None:
    if driver is not None:
        await driver.close()


def get_neo4j_driver(request: Request) -> AsyncDriver:
    """라우터 의존성. 드라이버가 없으면(Neo4j 설정 없음) 503 AI_UNAVAILABLE."""
    driver: AsyncDriver | None = getattr(request.app.state, "neo4j_driver", None)
    if driver is None:
        raise DependencyUnavailableError("neo4j")
    return driver
