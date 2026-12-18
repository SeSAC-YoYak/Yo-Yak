from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.exceptions import DependencyUnavailableError
from app.core.security import InternalApiKey
from app.retrieval.hybrid_search import HybridSearcher
from app.schemas.common import ApiResponse
from app.schemas.search import SearchRequest, SearchResponseData
from app.services.search_service import SearchService

router = APIRouter(prefix="/ai/v1", tags=["검색"], dependencies=[InternalApiKey])

SEARCHED_MESSAGE = "검색을 마쳤어요."


def get_search_service(request: Request) -> SearchService:
    """서버 시작 때 만든 검색기(app.state.hybrid_searcher)를 쓴다.

    검색기는 Kiwi 모델·사전을 읽느라 만들 때 40초쯤(12/18 로컬 측정) 걸려 요청마다 만들지 않는다.
    준비되지 않았으면(DB 없이 띄운 개발 서버 등) 503 AI_UNAVAILABLE.
    """
    searcher: HybridSearcher | None = getattr(
        request.app.state, "hybrid_searcher", None
    )
    if searcher is None:
        raise DependencyUnavailableError("search")
    return SearchService(searcher)


@router.post(
    "/search",
    summary="의약품 정보 검색 (SRC-01)",
    description=(
        "e약은요·허가정보 문서 조각을 키워드(약 이름)와 벡터(의미)로 찾아 RRF로 합친다. "
        "근거로 쓸 결과가 없으면 hasEvidence false와 빈 results (200). "
        "임베딩 API가 실패하면 키워드 결과만 돌려주고 searchTypeUsed를 NAME으로 표시한다. "
        "리랭커(useRerank)는 아직 없다."
    ),
    response_model=ApiResponse[SearchResponseData],
)
async def search_documents(
    body: SearchRequest,
    service: Annotated[SearchService, Depends(get_search_service)],
) -> ApiResponse[SearchResponseData]:
    data = await service.search(body)
    return ApiResponse.ok(data, SEARCHED_MESSAGE)
