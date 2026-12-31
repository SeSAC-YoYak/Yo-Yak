"""Langfuse 기록 (CHT-06 traceId). 키가 없으면 기록하지 않는다."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache

from langfuse import Langfuse

from app.core.config import get_settings

StepValue = str | int | bool


@dataclass
class StepNotes:
    """상담 단계 하나를 실행하는 동안 모은 값."""

    values: dict[str, StepValue] = field(default_factory=dict)
    prompt_versions: dict[str, str] = field(default_factory=dict)


# 지금 실행 중인 상담 단계의 메모. 단계 밖이거나 기록을 끄면 None
_step_notes: ContextVar[StepNotes | None] = ContextVar("step_notes", default=None)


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
def collect_step_notes() -> Iterator[StepNotes]:
    """이 안에서 record_step·record_prompt로 넘긴 값을 모은다."""
    notes = StepNotes()
    token = _step_notes.set(notes)
    try:
        yield notes
    finally:
        _step_notes.reset(token)


def record_step(**values: StepValue) -> None:
    """상담 단계 기록에 값을 덧붙인다. 노드 결과(state)에 없는 값만 쓴다 (예: 대신한 방법으로 넘어감).

    문장·약 이름·건강 정보는 넘기지 않는다. 개수·여부·고정된 코드만 남긴다 (코드 컨벤션 8번)
    """
    notes = _step_notes.get()
    if notes is not None:
        notes.values.update(values)


def record_prompt(name: str, version: str) -> None:
    """상담 단계에서 쓴 프롬프트 이름과 버전을 남긴다. 프롬프트 내용은 남기지 않는다."""
    notes = _step_notes.get()
    if notes is not None:
        notes.prompt_versions[name] = version
