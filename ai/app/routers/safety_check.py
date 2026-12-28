from typing import Annotated

from fastapi import APIRouter, Depends
from neo4j import AsyncDriver
from psycopg_pool import ConnectionPool

from app.core.db import get_db_pool
from app.core.graph_db import get_neo4j_driver
from app.core.security import InternalApiKey
from app.retrieval.safety_data import SafetyDataReader
from app.schemas.common import ApiResponse
from app.schemas.safety_check import SafetyCheckData, SafetyCheckRequest
from app.services.safety_check_service import SafetyCheckService

router = APIRouter(prefix="/ai/v1", tags=["안전 확인"], dependencies=[InternalApiKey])

CHECKED_MESSAGE = "확인을 마쳤어요."


def get_safety_check_service(
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
    driver: Annotated[AsyncDriver, Depends(get_neo4j_driver)],
) -> SafetyCheckService:
    return SafetyCheckService(SafetyDataReader(pool), driver)


@router.post(
    "/safety-check",
    summary="등록 전 안전 확인 (SAF-01)",
    description=(
        "등록하려는 약을 지금 먹는 약, 함께 보낸 다른 후보, 약 알레르기와 대조한다. "
        "지금은 병용금기·같은 성분 중복·알레르기만 확인하고, 나머지 항목은 uncheckedChecks로 알린다. "
        "uncheckedItems가 하나라도 있으면 등록할 수 없다 (REG-07)."
    ),
    response_model=ApiResponse[SafetyCheckData],
)
async def check_safety(
    body: SafetyCheckRequest,
    service: Annotated[SafetyCheckService, Depends(get_safety_check_service)],
) -> ApiResponse[SafetyCheckData]:
    data = await service.check(body)
    return ApiResponse.ok(data, CHECKED_MESSAGE)
