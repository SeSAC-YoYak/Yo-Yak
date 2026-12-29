from typing import Annotated

from fastapi import APIRouter, Depends, Query
from psycopg_pool import ConnectionPool
from pydantic import AfterValidator, StringConstraints

from app.core.db import get_db_pool
from app.core.security import InternalApiKey
from app.retrieval.drug_data import DrugDataReader
from app.schemas.common import ApiResponse
from app.schemas.drug_info import DosageLimitsData, DrugField, DrugInfoData
from app.schemas.drug_search import DrugSearchData, DrugSearchType
from app.schemas.search import ItemSeq
from app.services.drug_info_service import DrugInfoService
from app.services.drug_search_service import DrugSearchService

router = APIRouter(
    prefix="/ai/v1/drugs", tags=["의약품"], dependencies=[InternalApiKey]
)

SEARCHED_MESSAGE = "검색했어요."
FOUND_MESSAGE = "조회했어요."
MAX_AGE = 150
# 제어 문자(NUL 등)가 든 검색어는 받지 않는다. 탭·줄바꿈은 붙여 넣을 때 섞일 수 있고 정규화에서 공백으로 지워진다
NO_CONTROL_CHARACTERS = r"^[^\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\x9F]*$"


def get_drug_search_service(
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
) -> DrugSearchService:
    return DrugSearchService(pool)


def get_drug_info_service(
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
) -> DrugInfoService:
    return DrugInfoService(DrugDataReader(pool))


def check_fields(value: str | None) -> str | None:
    """모르는 이름이 있으면 ValueError → 400 INVALID_INPUT."""
    parse_fields(value)
    return value


def parse_fields(value: str | None) -> frozenset[DrugField]:
    """'ingredients,info' → 요청한 부분. 없거나 비었으면 전체."""
    names = [name.strip() for name in (value or "").split(",") if name.strip()]
    return frozenset(DrugField(name) for name in names) or frozenset(DrugField)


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


# '/search'보다 아래에 있어야 한다. 먼저 등록하면 'search'를 품목기준코드로 읽는다
@router.get(
    "/{item_seq}",
    summary="의약품 정보 조회 (DRG-01)",
    description=(
        "허가 정보, 성분·함량, 효능·용법·주의사항과 출처를 돌려준다. "
        "일반의약품은 e약은요, 처방약과 e약은요에 없는 일반의약품은 허가정보다. "
        "fields로 요청하지 않은 부분은 null이다. 없는 약은 404 DRUG_NOT_FOUND."
    ),
    response_model=ApiResponse[DrugInfoData],
)
async def get_drug(
    item_seq: ItemSeq,
    service: Annotated[DrugInfoService, Depends(get_drug_info_service)],
    fields: Annotated[
        str | None,
        AfterValidator(check_fields),
        Query(description="쉼표로 구분: ingredients, info. 없으면 전체"),
    ] = None,
) -> ApiResponse[DrugInfoData]:
    data = await service.get_info(item_seq, parse_fields(fields))
    return ApiResponse.ok(data, FOUND_MESSAGE)


@router.get(
    "/{item_seq}/dosage-limits",
    summary="허가 용법·하루 최대 용량 조회 (DRG-02)",
    description=(
        "age가 있으면 그 나이의 범위를 applied에, 없으면 나이별 범위 전체를 limits에 담는다. "
        "ingredientDailyMax는 이 약의 제형과 성분 구성에 맞는 DUR 용량주의다. "
        "maxAmount가 null이면 판정에 쓰지 않는다. 없는 약은 404 DRUG_NOT_FOUND."
    ),
    response_model=ApiResponse[DosageLimitsData],
)
async def get_dosage_limits(
    item_seq: ItemSeq,
    service: Annotated[DrugInfoService, Depends(get_drug_info_service)],
    age: Annotated[int | None, Query(ge=0, le=MAX_AGE, description="만 나이")] = None,
) -> ApiResponse[DosageLimitsData]:
    data = await service.get_dosage_limits(item_seq, age)
    return ApiResponse.ok(data, FOUND_MESSAGE)
