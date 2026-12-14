from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.core.exceptions import RETRY_LATER_MESSAGE, ErrorCode
from app.schemas.common import ApiResponse
from app.schemas.health import ComponentStatus, HealthData
from app.services.health_service import HealthService

# SYS-01: 인증 불필요 (내부 네트워크에서만 열림). InternalApiKey를 붙이지 않는다.
router = APIRouter(prefix="/ai/v1", tags=["시스템"])

HEALTHY_MESSAGE = "정상이에요."


def get_health_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthService:
    return HealthService(settings)


@router.get(
    "/health",
    summary="AI 서버 상태 확인 (SYS-01)",
    description=(
        "PostgreSQL·Neo4j 연결 상태와 OpenAI 키 설정 여부를 돌려준다. "
        "OpenAI는 호출하지 않는다. 하나라도 DOWN이면 503."
    ),
    response_model=ApiResponse[HealthData],
    responses={
        503: {
            "model": ApiResponse[HealthData],
            "description": "status DOWN. 같은 본문에 어떤 구성요소가 DOWN인지 표시",
        }
    },
)
async def get_health(
    service: Annotated[HealthService, Depends(get_health_service)],
) -> JSONResponse:
    data = await service.check()

    if data.status == ComponentStatus.UP:
        body = ApiResponse.ok(data, HEALTHY_MESSAGE)
        status_code = 200
    else:
        # [임시 · 팀 협의 필요] 명세는 '503 + 같은 본문에 DOWN 구성요소 표시'까지만 정한다.
        # success·message·errorCode는 공통 실패 형식(AI_UNAVAILABLE)을 따르고 data는 유지한다.
        body = ApiResponse[HealthData](
            success=False,
            data=data,
            message=RETRY_LATER_MESSAGE,
            error_code=ErrorCode.AI_UNAVAILABLE.name,
        )
        status_code = ErrorCode.AI_UNAVAILABLE.status_code

    return JSONResponse(
        status_code=status_code, content=body.model_dump(mode="json", by_alias=True)
    )
