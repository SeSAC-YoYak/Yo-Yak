"""REG-10 의약품 이름 검색(DrugSearchService, #61)을 상담 그래프의 DrugFinder로 감싼다."""

import re
from collections.abc import Callable

from app.graph.adapters.base import DrugCandidate
from app.schemas.drug_search import DrugSearchType
from app.services.drug_search_service import EXPORT_ONLY_PATTERN, DrugSearchService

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
        candidates = [
            DrugCandidate(
                item_seq=item.item_seq,
                item_name=item.item_name,
                similarity=item.similarity,
                is_corrected=data.is_corrected,
                etc_otc=item.etc_otc,
            )
            for item in data.results
        ]
        # 이름이 같은 수출용이 있으면 정확한 이름을 말해도 하나로 정하지 못한다 ('판콜에이내복액').
        # 국내에서 팔지 않는 약이라 빼고, 수출용만 찾았으면 그대로 둔다
        domestic = [
            c for c in candidates if not re.search(EXPORT_ONLY_PATTERN, c.item_name)
        ]
        return domestic or candidates
