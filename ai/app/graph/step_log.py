"""상담 단계별 기록 (Langfuse). chat_reply 아래에 노드마다 이름·걸린 시간·짧은 결과를 남긴다.

상태(state)에는 건강 정보·약 이름·근거 원문이 섞여 있어 통째로 남기지 않는다.
_summarize에 적은 판정 값·개수·도구 이름만 남긴다 (코드 컨벤션 8번)
"""

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

from app.core.tracing import StepNotes, collect_step_notes, get_langfuse

logger = logging.getLogger(__name__)

# 그대로 남기는 상태값(Enum)과 기록에 쓸 이름
_VALUE_FIELDS = {
    "guard_verdict": "guardVerdict",
    "intent": "intent",
    "agent": "agent",
    "response_type": "responseType",
}
# 내용은 빼고 개수만 남기는 목록과 기록에 쓸 이름
_COUNT_FIELDS = {
    "symptoms": "symptomCount",
    "candidate_item_seqs": "candidateCount",
    "evidence": "evidenceCount",
    "sources": "sourceCount",
}


def _summarize(update: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {
        name: update[key].value for key, name in _VALUE_FIELDS.items() if key in update
    }
    summary |= {
        name: len(update[key]) for key, name in _COUNT_FIELDS.items() if key in update
    }
    if "sub_questions" in update:
        summary["routes"] = [q.route.value for q in update["sub_questions"]]
    if "agent_turn" in update:
        summary["tools"] = [call.name for call in update["agent_turn"].calls]
    return summary


def _summarize_safely(step: str, update: dict[str, Any]) -> dict[str, Any]:
    """요약하지 못해도 상담은 이어 간다. 기록 때문에 성공한 단계가 실패하면 안 된다."""
    try:
        return _summarize(update)
    except Exception as exc:  # noqa: BLE001 - 어떤 오류든 상담을 막지 않는다
        # 예외 메시지에는 상태값이 섞일 수 있어 타입 이름만 남긴다
        logger.warning(
            "상담 단계 요약 실패: step=%s, type=%s", step, type(exc).__name__
        )
        return {}


def _to_metadata(notes: StepNotes) -> dict[str, str] | None:
    # 프롬프트마다 칸을 나눠, 화면에서 버전으로 걸러 고치기 전과 뒤를 비교할 수 있게 한다
    return {
        f"prompt_{name}": version for name, version in notes.prompt_versions.items()
    } or None


def traced(
    node: Callable[..., dict[str, Any] | Awaitable[dict[str, Any]]],
) -> Callable[..., Awaitable[dict[str, Any]]]:
    """노드를 감싸 기록을 남긴다. Langfuse 키가 없으면 노드만 실행한다."""

    # wraps: LangGraph가 원래 노드의 인자(runtime)와 타입을 그대로 읽게 한다
    @wraps(node)
    async def run(*args: Any, **kwargs: Any) -> dict[str, Any]:
        langfuse = get_langfuse()
        if langfuse is None:
            return await _call(node, *args, **kwargs)
        update: dict[str, Any] = {}
        failure: BaseException | None = None
        with (
            langfuse.start_as_current_observation(
                name=node.__name__, as_type="span"
            ) as span,
            collect_step_notes() as notes,
        ):
            try:
                update = await _call(node, *args, **kwargs)
            # CancelledError: 상담 제한 시간(10초)에 걸려 멈춘 단계도 구분한다
            except (Exception, asyncio.CancelledError) as exc:  # noqa: BLE001 - 아래에서 그대로 다시 올린다
                # 예외 메시지(원문이 섞일 수 있음)는 남기지 않고 타입 이름만 남긴다
                span.update(
                    output=notes.values,
                    metadata=_to_metadata(notes),
                    level="ERROR",
                    status_message=type(exc).__name__,
                )
                failure = exc
            else:
                span.update(
                    output={**_summarize_safely(node.__name__, update), **notes.values},
                    metadata=_to_metadata(notes),
                    # 대신한 방법으로 넘어간 단계는 화면에서 노란색으로 보이게 한다
                    level="WARNING" if notes.values.get("fallback") else None,
                )
        if failure is not None:
            raise failure
        return update

    return run


async def _call(node: Callable[..., Any], *args: Any, **kwargs: Any) -> dict[str, Any]:
    result = node(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result
