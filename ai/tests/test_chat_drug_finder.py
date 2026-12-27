"""REG-10 이름 검색 어댑터(SearchDrugFinder) 테스트. DB 없이 가짜 검색 서비스로 본다."""

import pytest

from app.graph.adapters.base import DrugCandidate
from app.graph.adapters.drug_search import DRUG_SEARCH_LIMIT, SearchDrugFinder
from app.schemas.drug_search import DrugSearchData, DrugSearchItem, DrugSearchType


class FakeDrugSearchService:
    def __init__(self, data: DrugSearchData) -> None:
        self.data = data
        self.calls: list[tuple[str, DrugSearchType, int]] = []

    async def search(
        self, query: str, search_type: DrugSearchType, limit: int
    ) -> DrugSearchData:
        self.calls.append((query, search_type, limit))
        return self.data


def make_item(item_seq: str, item_name: str, etc_otc: str) -> DrugSearchItem:
    return DrugSearchItem(
        item_seq=item_seq,
        item_name=item_name,
        entp_name="○○제약",
        etc_otc=etc_otc,
        ingredient_names=["아세트아미노펜"],
        similarity=0.42,
    )


@pytest.mark.asyncio
async def test_finder_searches_all_drugs_and_keeps_etc_otc_and_correction() -> None:
    data = DrugSearchData(
        query="◎◎졍",
        is_corrected=True,
        corrected_query="◎◎정",
        results=[
            make_item("200000010", "◎◎정", "OTC"),
            make_item("200000030", "◎◎정이알", "ETC"),
        ],
    )
    service = FakeDrugSearchService(data)

    found = await SearchDrugFinder(service).find("◎◎졍")

    # 처방약도 찾아야 추가 복용에서 거절할 수 있다
    assert service.calls == [("◎◎졍", DrugSearchType.ALL, DRUG_SEARCH_LIMIT)]
    assert found == [
        DrugCandidate("200000010", "◎◎정", 0.42, is_corrected=True, etc_otc="OTC"),
        DrugCandidate("200000030", "◎◎정이알", 0.42, is_corrected=True, etc_otc="ETC"),
    ]


@pytest.mark.asyncio
async def test_finder_returns_empty_list_when_nothing_found() -> None:
    data = DrugSearchData(
        query="없는약", is_corrected=False, corrected_query=None, results=[]
    )

    assert await SearchDrugFinder(FakeDrugSearchService(data)).find("없는약") == []
