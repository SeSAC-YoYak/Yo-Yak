"""Langfuse 기록 (CHT-06 traceId). 키가 없으면 기록하지 않는다."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from langfuse import Langfuse

from app.core.config import get_settings

StepValue = str | int | bool

# 지금 실행 중인 상담 단계에 덧붙일 값. 단계 밖이거나 기록을 끄면 None
_step_values: ContextVar[dict[str, StepValue] | None] = ContextVar(
    "step_values", default=None
)


@lru_cache
def get_langfuse() -> Langfuse | None:
    settings = get_settings()
    if settings.langfuse_public_key is None or settings.langfuse_secret_key is None:
        return None
    # langfuse 5.x는 주소 인자 이름이 base_url이다. .env 이름(LANGFUSE_HOST)은 그대로 둔다
    return Langfuse(
        public_key=settings.langfuse_public_key.get_secret_value(),
        secret_key=settings.langfuse_secret_key.get_secret_value(),
        base_url=settings.langfuse_host,
    )


def shutdown_langfuse() -> None:
    """서버가 꺼질 때 아직 보내지 않은 기록을 보낸다."""
    langfuse = get_langfuse()
    if langfuse is not None:
        langfuse.shutdown()


@contextmanager
def collect_step_values() -> Iterator[dict[str, StepValue]]:
    """이 안에서 record_step으로 넘긴 값을 모은다."""
    values: dict[str, StepValue] = {}
    token = _step_values.set(values)
    try:
        yield values
    finally:
        _step_values.reset(token)


def record_step(**values: StepValue) -> None:
    """상담 단계 기록에 값을 덧붙인다. 노드 결과(state)에 없는 값만 쓴다 (예: 대신한 방법으로 넘어감).

    문장·약 이름·건강 정보는 넘기지 않는다. 개수·여부·고정된 코드만 남긴다 (코드 컨벤션 8번)
    """
    current = _step_values.get()
    if current is not None:
        current.update(values)
