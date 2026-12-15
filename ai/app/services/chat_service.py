"""CHT-06 상담 답변 생성: 상담 그래프를 시간 제한 안에서 실행하고 응답 모양으로 바꾼다"""

import asyncio
import logging
from typing import Any

from langfuse import Langfuse, propagate_attributes
from langgraph.graph.state import CompiledStateGraph

from app.core.exceptions import AppException, ErrorCode
from app.core.tracing import get_langfuse
from app.graph.adapters.base import DependencyUnavailableError
from app.graph.builder import get_chat_graph
from app.graph.deps import ChatDeps
from app.schemas.chat import ChatRequest, ChatResponseData, Intent

logger = logging.getLogger(__name__)

# '상담 응답 시간': 10초, 사진이 있는 메시지만 20초
CHAT_TIMEOUT_SECONDS = 10.0
CHAT_WITH_IMAGE_TIMEOUT_SECONDS = 20.0

# Langfuse에 남기는 응답 칸. 출처·카드는 약 정보가 섞여 있어 남기지 않는다 (코드 컨벤션 8번)
TRACE_OUTPUT_FIELDS = {"intent", "response_type", "content"}


class ChatService:
    def __init__(
        self,
        deps: ChatDeps | None = None,
        graph: CompiledStateGraph | None = None,
        timeout_seconds: float = CHAT_TIMEOUT_SECONDS,
        image_timeout_seconds: float = CHAT_WITH_IMAGE_TIMEOUT_SECONDS,
        langfuse: Langfuse | None = None,
    ) -> None:
        self.deps = deps or ChatDeps()
        self.graph = graph or get_chat_graph()
        self.timeout_seconds = timeout_seconds
        self.image_timeout_seconds = image_timeout_seconds
        self.langfuse = langfuse or get_langfuse()

    async def reply(
        self, request: ChatRequest, has_image: bool = False
    ) -> ChatResponseData:
        if self.langfuse is None:
            state = await self._run_graph(request, has_image)
            return to_response_data(state)

        with (
            propagate_attributes(session_id=str(request.session_id)),
            self.langfuse.start_as_current_observation(
                name="chat_reply", as_type="chain"
            ) as span,
        ):
            state = await self._run_graph(request, has_image)
            data = to_response_data(state, trace_id=span.trace_id)
            # 원문·건강 정보(request.context)는 넘기지 않고 마스킹한 문장만 남긴다 (CHT-06, 코드 컨벤션 8번)
            span.update(
                input={
                    "maskedContent": data.masked_content,
                    "topic": request.topic.value,
                    "hasImage": has_image,
                },
                output=data.model_dump(
                    mode="json", by_alias=True, include=TRACE_OUTPUT_FIELDS
                ),
            )
            return data

    async def _run_graph(self, request: ChatRequest, has_image: bool) -> dict[str, Any]:
        timeout = self.image_timeout_seconds if has_image else self.timeout_seconds
        try:
            async with asyncio.timeout(timeout):
                return await self.graph.ainvoke(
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


def to_response_data(
    state: dict[str, Any], trace_id: str | None = None
) -> ChatResponseData:
    intent: Intent = state.get("intent", Intent.UNKNOWN)
    return ChatResponseData(
        masked_content=state["masked_content"],
        intent=intent.value,
        response_type=state["response_type"],
        content=state["content"],
        sources=state.get("sources", []),
        cards=state.get("cards", []),
        action_card=state.get("action_card"),
        trace_id=trace_id,
    )
