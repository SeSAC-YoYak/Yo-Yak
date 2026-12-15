"""OpenAI 공통 호출 모듈. OpenAI는 이 파일로만 부른다 (git-convention Python 규칙).

- 자동 재시도는 하지 않는다. 재시도와 대체 동작은 부르는 서비스가 정한다.
- 제한 시간은 호출마다 받는다. 연결부터 응답을 다 읽을 때까지의 전체 시간이다.
- 실패는 모두 DependencyUnavailableError("openai")로 바꾼다 (503 AI_UNAVAILABLE).
- 로그에는 실패 종류만 남긴다. 예외 메시지에는 입력 내용이나 키 일부가 섞일 수 있어
  남기지 않는다 (코드 컨벤션 8번).
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from functools import lru_cache

from openai import APIStatusError, AsyncOpenAI, OpenAIError

from app.core.config import get_settings
from app.core.exceptions import DependencyUnavailableError

logger = logging.getLogger(__name__)

DEPENDENCY = "openai"


@lru_cache
def get_openai_client() -> AsyncOpenAI:
    """처음 부를 때 한 번 만들고 다시 쓴다. 키가 없어도 서버는 떠야 하므로 미리 만들지 않는다."""
    api_key = get_settings().openai_api_key
    if api_key is None:
        logger.error("OpenAI 설정 없음: OPENAI_API_KEY")
        raise DependencyUnavailableError(DEPENDENCY)
    return AsyncOpenAI(api_key=api_key.get_secret_value(), max_retries=0)


async def close_openai_client() -> None:
    """만든 클라이언트가 있으면 연결을 닫는다. 이후 호출은 새 클라이언트를 만든다."""
    if get_openai_client.cache_info().currsize == 0:
        return
    client = get_openai_client()
    get_openai_client.cache_clear()
    await client.close()


def _resolve_model(model: str | None) -> str:
    """호출할 때 정한 모델이 없으면 OPENAI_MODEL을 쓴다."""
    resolved = model or get_settings().openai_model
    if resolved is None:
        logger.error("OpenAI 설정 없음: OPENAI_MODEL")
        raise DependencyUnavailableError(DEPENDENCY)
    return resolved


async def _request[T](
    operation: str, timeout: float, send: Callable[[AsyncOpenAI], Awaitable[T]]
) -> T:
    """send를 제한 시간 안에 한 번 실행하고, 실패를 공통 예외로 바꾼다.

    operation은 로그에 남길 고정된 이름이다 (예: "generate_text").
    부르는 쪽이 작업을 취소하면(상담 10초 제한 등) 취소를 그대로 전달한다.
    """
    client = get_openai_client()
    started = time.perf_counter()
    try:
        async with asyncio.timeout(timeout):
            return await send(client)
    except (OpenAIError, TimeoutError) as exc:
        _log_failure(operation, exc, time.perf_counter() - started)
        # from None: 원래 예외의 메시지가 traceback으로 남지 않게 한다
        raise DependencyUnavailableError(DEPENDENCY) from None


def _log_failure(operation: str, exc: Exception, elapsed: float) -> None:
    status = code = request_id = None
    if isinstance(exc, APIStatusError):
        status, code, request_id = exc.status_code, exc.code, exc.request_id
    # 4xx(키·모델·요청 형식 오류)는 다시 불러도 풀리지 않으므로 ERROR. 408·409·429는 일시적이다.
    needs_fix = (
        status is not None and 400 <= status < 500 and status not in (408, 409, 429)
    )
    logger.log(
        logging.ERROR if needs_fix else logging.WARNING,
        "OpenAI 호출 실패: operation=%s, type=%s, status=%s, code=%s, requestId=%s, "
        "elapsedMs=%d",
        operation,
        type(exc).__name__,
        status,
        code,
        request_id,
        elapsed * 1000,
    )
