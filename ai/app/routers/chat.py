from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import ValidationError

from app.core.db import get_db_pool
from app.core.exceptions import AppException, ErrorCode
from app.core.graph_db import get_neo4j_driver
from app.core.security import InternalApiKey
from app.graph.adapters.document_search import SearchDocumentSearcher
from app.graph.adapters.drug_search import SearchDrugFinder
from app.graph.adapters.ingredient_lookup import ServiceIngredientFinder
from app.graph.adapters.safety_check import ServiceSafetyChecker
from app.graph.deps import ChatDeps
from app.routers.drugs import get_drug_info_service, get_drug_search_service
from app.routers.safety_check import get_safety_check_service
from app.routers.search import get_search_service
from app.schemas.chat import ChatRequest, ChatResponseData
from app.schemas.common import ApiResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/ai/v1", tags=["상담"], dependencies=[InternalApiKey])

REPLIED_MESSAGE = "답변했어요."


def get_chat_service(request: Request) -> ChatService:
    # DB·Neo4j·검색기는 Depends로 받지 않고 조회·검색할 때 꺼낸다. 없을 때도 119 안내는 답해야 한다
    safety_checker = ServiceSafetyChecker(
        lambda: get_safety_check_service(
            get_db_pool(request), get_neo4j_driver(request)
        )
    )
    ingredient_finder = ServiceIngredientFinder(
        lambda: get_drug_info_service(get_db_pool(request))
    )
    drug_finder = SearchDrugFinder(
        lambda: get_drug_search_service(get_db_pool(request))
    )
    document_searcher = SearchDocumentSearcher(lambda: get_search_service(request))
    return ChatService(
        ChatDeps(
            safety_checker=safety_checker,
            ingredient_finder=ingredient_finder,
            drug_finder=drug_finder,
            document_searcher=document_searcher,
        )
    )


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
