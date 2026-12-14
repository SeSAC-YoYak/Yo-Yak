import asyncio
import logging

import psycopg
from neo4j import AsyncGraphDatabase, RoutingControl

from app.core.config import Settings
from app.core.exceptions import describe_exception
from app.schemas.health import ComponentStatus, HealthComponents, HealthData, KeyStatus

logger = logging.getLogger(__name__)

# 구성요소 하나를 확인하는 최대 시간(초). 메인 서버·Docker healthcheck가 오래 기다리지 않게 짧게 둔다.
DEFAULT_TIMEOUT_SECONDS = 3.0
# pg_stat_activity에서 헬스 체크 연결을 구분하기 위한 이름
PG_APPLICATION_NAME = "yoyak-ai-health"


class HealthService:
    """SYS-01: PostgreSQL·Neo4j 연결 상태와 OpenAI 키 설정 여부를 확인한다.

    - DB에는 읽기 전용으로 'SELECT 1' / 'RETURN 1'만 보낸다.
    - OpenAI는 비용이 들어 호출하지 않고 키가 있는지만 본다 (SYS-01).
    - 실패 원인은 로그에 예외 종류만 남긴다. 접속 주소·계정·비밀번호는 남기지 않는다.
    """

    def __init__(
        self, settings: Settings, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    ) -> None:
        self.settings = settings
        self.timeout_seconds = timeout_seconds

    async def check(self) -> HealthData:
        postgres, neo4j = await asyncio.gather(
            self.check_postgres(), self.check_neo4j()
        )
        is_up = postgres == ComponentStatus.UP and neo4j == ComponentStatus.UP
        return HealthData(
            status=ComponentStatus.UP if is_up else ComponentStatus.DOWN,
            components=HealthComponents(
                postgres=postgres,
                neo4j=neo4j,
                openai_key=self.check_openai_key(),
            ),
            version=self.settings.app_version,
        )

    def check_openai_key(self) -> KeyStatus:
        if self.settings.openai_api_key is None:
            return KeyStatus.MISSING
        return KeyStatus.CONFIGURED

    async def check_postgres(self) -> ComponentStatus:
        if self.settings.database_url is None:
            logger.warning(
                "헬스 체크: component=postgres, result=DOWN, reason=NOT_CONFIGURED"
            )
            return ComponentStatus.DOWN
        try:
            # psycopg 비동기 연결은 Windows 기본 이벤트 루프에서 동작하지 않아 스레드에서 동기로 확인한다
            await asyncio.wait_for(
                asyncio.to_thread(
                    self._ping_postgres, self.settings.database_url.get_secret_value()
                ),
                timeout=self.timeout_seconds,
            )
        except Exception as exc:  # noqa: BLE001 - 어떤 실패든 DOWN으로 본다
            self._log_failure("postgres", exc)
            return ComponentStatus.DOWN
        return ComponentStatus.UP

    def _ping_postgres(self, conninfo: str) -> None:
        timeout_ms = int(self.timeout_seconds * 1000)
        # with 블록이 끝나면 연결이 닫힌다 (성공·실패 모두)
        with psycopg.connect(
            conninfo,
            connect_timeout=max(1, int(self.timeout_seconds)),
            application_name=PG_APPLICATION_NAME,
            # 읽기 전용 트랜잭션 + 조회 시간 제한
            options=f"-c default_transaction_read_only=on -c statement_timeout={timeout_ms}",
        ) as conn:
            row = conn.execute("SELECT 1").fetchone()
            if row != (1,):
                raise RuntimeError("unexpected result")

    async def check_neo4j(self) -> ComponentStatus:
        if self.settings.neo4j_password is None:
            logger.warning(
                "헬스 체크: component=neo4j, result=DOWN, reason=NOT_CONFIGURED"
            )
            return ComponentStatus.DOWN
        try:
            await asyncio.wait_for(self._ping_neo4j(), timeout=self.timeout_seconds)
        except Exception as exc:  # noqa: BLE001 - 어떤 실패든 DOWN으로 본다
            self._log_failure("neo4j", exc)
            return ComponentStatus.DOWN
        return ComponentStatus.UP

    async def _ping_neo4j(self) -> None:
        driver = AsyncGraphDatabase.driver(
            self.settings.neo4j_uri,
            auth=(
                self.settings.neo4j_user,
                self.settings.neo4j_password.get_secret_value(),
            ),
            connection_timeout=self.timeout_seconds,
            connection_acquisition_timeout=self.timeout_seconds,
            max_transaction_retry_time=0,
        )
        # async with 블록이 끝나면(시간 초과로 취소돼도) 드라이버와 연결이 닫힌다
        async with driver:
            records, _, _ = await driver.execute_query(
                "RETURN 1 AS ok", routing_=RoutingControl.READ
            )
            if not records or records[0]["ok"] != 1:
                raise RuntimeError("unexpected result")

    @staticmethod
    def _log_failure(component: str, exc: BaseException) -> None:
        exc_types, _ = describe_exception(exc)
        logger.warning(
            "헬스 체크: component=%s, result=DOWN, type=%s", component, exc_types
        )
