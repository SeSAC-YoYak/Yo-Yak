from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import ValidationError

from app.core.exceptions import AppException, ErrorCode
from app.core.security import InternalApiKey
from app.schemas.chat import ChatRequest, ChatResponseData
from app.schemas.common import ApiResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/ai/v1", tags=["상담"], dependencies=[InternalApiKey])

REPLIED_MESSAGE = "답변했어요."


def get_chat_service() -> ChatService:
    return ChatService()


@router.post(
    "/chat",
    summary="상담 답변 생성 (CHT-06)",
    description=(
        "메인 서버(CHT-02)가 부른다. multipart의 payload(JSON 문자열)와 image(선택)를 받아 "
        "상담 그래프를 실행한다. 저장이 필요한 요청은 actionCard로만 돌려주고 DB에 쓰지 않는다. "
        "거절·119 안내·근거 없음도 200이다."
    ),
    response_model=ApiResponse[ChatResponseData],
)
async def create_chat_reply(
    payload: Annotated[str, Form(description="ChatRequest JSON")],
    service: Annotated[ChatService, Depends(get_chat_service)],
    image: Annotated[
        UploadFile | None, File(description="약 상자 사진 (선택). 저장하지 않는다")
    ] = None,
) -> ApiResponse[ChatResponseData]:
    try:
        request = ChatRequest.model_validate_json(payload)
    except ValidationError:
        # 어떤 값이 틀렸는지는 응답·로그에 남기지 않는다
        raise AppException(ErrorCode.INVALID_INPUT) from None

    has_image = image is not None
    if image is not None:
        # TODO(약 상자 인식 REG-08 연결 때): 메모리에서만 읽어 인식에 넘기고 바로 버린다
        await image.close()

    data = await service.reply(request, has_image=has_image)
    return ApiResponse.ok(data, REPLIED_MESSAGE)
