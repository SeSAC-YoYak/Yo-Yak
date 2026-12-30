"""도구 이름과 입력을 받아 실제로 실행하는 함수.

도구를 연결할 때는 실행 함수를 만들어 TOOL_RUNNERS에 더한다. agent 노드와 프롬프트는 바꾸지 않는다.
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any

from langgraph.runtime import Runtime

from app.clients.masking import mask_text
from app.graph.deps import ChatDeps
from app.graph.nodes.answer import find_my_record_evidence
from app.graph.nodes.route import reply_guide
from app.graph.state import ChatState
from app.graph.tools import (
    GetTodayRecords,
    GuideKind,
    ReplyGuide,
    ToolInput,
    ToolResult,
    ToolStatus,
    find_intent,
)

logger = logging.getLogger(__name__)

RunTool = Callable[[Any, ChatState, Runtime[ChatDeps]], Awaitable[ToolResult]]

GUIDE_STATUSES: dict[GuideKind, ToolStatus] = {
    GuideKind.REGISTER_MEDICATION: ToolStatus.GUIDED,
    GuideKind.RECOMMENDATION: ToolStatus.REFUSED,
    GuideKind.OUT_OF_SCOPE: ToolStatus.REFUSED,
    GuideKind.UNKNOWN: ToolStatus.ASK_USER,
}


async def run_get_today_records(
    tool_input: GetTodayRecords, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    # 공통 모듈은 도구 결과의 이름·병원명을 가리지 않아, 기록으로 만든 글은 여기서 가린다
    return ToolResult.from_evidence(
        replace(e, text=mask_text(e.text))
        for e in find_my_record_evidence(state["request"])
    )


async def run_reply_guide(
    tool_input: ReplyGuide, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    # 문구는 지금 상담 순서가 쓰는 것과 같다 (nodes/route.py)
    guide = reply_guide({**state, "intent": find_intent(tool_input)})
    return ToolResult(
        GUIDE_STATUSES[tool_input.kind],
        reply=guide["content"],
        cards=tuple(guide.get("cards", ())),
    )


TOOL_RUNNERS: dict[type[ToolInput], RunTool] = {
    GetTodayRecords: run_get_today_records,
    ReplyGuide: run_reply_guide,
}


async def run_tool(
    tool_input: ToolInput | None, state: ChatState, runtime: Runtime[ChatDeps]
) -> ToolResult:
    """입력 형식이 틀렸거나 아직 연결하지 않은 도구는 '근거 없음'으로 돌려준다."""
    runner = TOOL_RUNNERS.get(type(tool_input))
    if runner is None:
        logger.warning("실행할 수 없는 도구: type=%s", type(tool_input).__name__)
        return ToolResult.from_evidence([])
    result = await runner(tool_input, state, runtime)
    # 약 이름·증상이 든 입력은 남기지 않는다 (코드 컨벤션 8번)
    logger.info(
        "도구 실행: sessionId=%s, tool=%s, status=%s, evidenceCount=%d, noticeCount=%d",
        state["request"].session_id,
        type(tool_input).__name__,
        result.status.value,
        len(result.evidence),
        len(result.notices),
    )
    return result
