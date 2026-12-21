from typing import Annotated

from fastapi import APIRouter, Depends, Query
from psycopg_pool import ConnectionPool
from pydantic import StringConstraints

from app.core.db import get_db_pool
from app.core.security import InternalApiKey
from app.schemas.common import ApiResponse
from app.schemas.drug_search import DrugSearchData, DrugSearchType
from app.services.drug_search_service import DrugSearchService

router = APIRouter(
    prefix="/ai/v1/drugs", tags=["의약품"], dependencies=[InternalApiKey]
)

SEARCHED_MESSAGE = "검색했어요."
# 제어 문자(NUL 등)가 든 검색어는 받지 않는다. 탭·줄바꿈은 붙여 넣을 때 섞일 수 있고 정규화에서 공백으로 지워진다
NO_CONTROL_CHARACTERS = r"^[^\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\x9F]*$"


def get_drug_search_service(
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
) -> DrugSearchService:
    return DrugSearchService(pool)


@router.get(
    "/search",
    summary="의약품 이름 검색 (REG-10)",
    description=(
        "검색어를 정규화해 정확 일치 → 부분 일치 → 오타 보정 순으로 찾는다. "
        "오타를 보정해서 찾았으면 isCorrected가 true이고 correctedQuery에 그 이름이 들어간다. "
        "함량만 떼고 찾은 것은 보정이 아니다. "
        "허가가 끝난 약과 수출용은 뒤에 나온다. 결과가 없으면 빈 results (200)."
    ),
    response_model=ApiResponse[DrugSearchData],
)
async def search_drugs(
    q: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=50,
            pattern=NO_CONTROL_CHARACTERS,
        ),
        Query(description="의약품 검색어 1~50자 (제어 문자 불가)"),
    ],
    service: Annotated[DrugSearchService, Depends(get_drug_search_service)],
    search_type: Annotated[
        DrugSearchType, Query(alias="type", description="OTC(기본) / ALL")
    ] = DrugSearchType.OTC,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> ApiResponse[DrugSearchData]:
    data = await service.search(q, search_type, limit)
    return ApiResponse.ok(data, SEARCHED_MESSAGE)
