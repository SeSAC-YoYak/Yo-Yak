"""Langfuse 기록 (CHT-06 traceId). 키가 없으면 기록하지 않는다."""

from functools import lru_cache

from langfuse import Langfuse

from app.core.config import get_settings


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
