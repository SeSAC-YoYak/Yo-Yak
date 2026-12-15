"""CHT-06 상담 답변 생성: 상담 그래프를 시간 제한 안에서 실행하고 응답 모양으로 바꾼다"""

import asyncio
import logging
from typing import Any

from langgraph.graph.state import CompiledStateGraph

from app.core.exceptions import AppException, ErrorCode
from app.graph.adapters.base import DependencyUnavailableError
from app.graph.builder import get_chat_graph
from app.graph.deps import ChatDeps
from app.schemas.chat import ChatRequest, ChatResponseData, Intent

logger = logging.getLogger(__name__)

# '상담 응답 시간': 10초, 사진이 있는 메시지만 20초
CHAT_TIMEOUT_SECONDS = 10.0
CHAT_WITH_IMAGE_TIMEOUT_SECONDS = 20.0


class ChatService:
    def __init__(
        self,
        deps: ChatDeps | None = None,
        graph: CompiledStateGraph | None = None,
        timeout_seconds: float = CHAT_TIMEOUT_SECONDS,
        image_timeout_seconds: float = CHAT_WITH_IMAGE_TIMEOUT_SECONDS,
    ) -> None:
        self.deps = deps or ChatDeps()
        self.graph = graph or get_chat_graph()
        self.timeout_seconds = timeout_seconds
        self.image_timeout_seconds = image_timeout_seconds

    async def reply(
        self, request: ChatRequest, has_image: bool = False
    ) -> ChatResponseData:
        timeout = self.image_timeout_seconds if has_image else self.timeout_seconds
        try:
            async with asyncio.timeout(timeout):
                state = await self.graph.ainvoke(
                    {"request": request, "has_image": has_image}, context=self.deps
                )
        except TimeoutError:
            logger.warning(
                "상담 시간 초과: sessionId=%s, timeoutSeconds=%s",
                request.session_id,
                timeout,
            )
            raise AppException(ErrorCode.AI_UNAVAILABLE) from None
        except DependencyUnavailableError as exc:
            # 예외 메시지는 남기지 않는다 (요청 값, 접속 문자열이 섞일 수 있음)
            logger.warning(
                "상담 외부 의존 실패: sessionId=%s, type=%s",
                request.session_id,
                type(exc).__name__,
            )
            raise AppException(ErrorCode.AI_UNAVAILABLE) from None
        return to_response_data(state)


def to_response_data(state: dict[str, Any]) -> ChatResponseData:
    intent: Intent = state.get("intent", Intent.UNKNOWN)
    return ChatResponseData(
        masked_content=state["masked_content"],
        intent=intent.value,
        response_type=state["response_type"],
        content=state["content"],
        sources=state.get("sources", []),
        cards=state.get("cards", []),
        action_card=state.get("action_card"),
        # TODO(12/16 Langfuse 연동): 그래프 실행 추적 ID
        trace_id=None,
    )
