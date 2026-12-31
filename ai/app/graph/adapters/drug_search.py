"""REG-10 의약품 이름 검색(DrugSearchService, #61)을 상담 그래프의 DrugFinder로 감싼다."""

from collections.abc import Callable

from app.graph.adapters.base import DrugCandidate
from app.schemas.drug_search import DrugSearchType
from app.services.drug_search_service import DrugSearchService

# REG-10 limit 기본값. pick_confirmed가 '결과가 하나뿐'인지 봐야 해서 1로 줄이지 않는다
DRUG_SEARCH_LIMIT = 10


class SearchDrugFinder:
    """type=ALL: 처방약 이름도 찾아야 추가 복용에서 처방약인지 알고 거절한다.

    DB 실패는 DependencyUnavailableError로 올라가고, 상담은 503으로 끝난다.
    """

    def __init__(self, create_service: Callable[[], DrugSearchService]) -> None:
        self._create_service = create_service

    async def find(self, name: str) -> list[DrugCandidate]:
        data = await self._create_service().search(
            name, DrugSearchType.ALL, DRUG_SEARCH_LIMIT
        )
        return [
            DrugCandidate(
                item_seq=item.item_seq,
                item_name=item.item_name,
                similarity=item.similarity,
                is_corrected=data.is_corrected,
                etc_otc=item.etc_otc,
            )
            for item in data.results
        ]
