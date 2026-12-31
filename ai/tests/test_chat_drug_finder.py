"""REG-10 이름 검색 어댑터(SearchDrugFinder) 테스트. DB 없이 가짜 검색 서비스로 본다."""

from types import SimpleNamespace
from typing import Any

import pytest

from app.core.exceptions import DependencyUnavailableError
from app.graph.adapters.base import DrugCandidate
from app.graph.adapters.drug_search import DRUG_SEARCH_LIMIT, SearchDrugFinder
from app.routers.chat import get_chat_service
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

    found = await SearchDrugFinder(lambda: service).find("◎◎졍")

    # 처방약도 찾아야 추가 복용에서 거절할 수 있다
    assert service.calls == [("◎◎졍", DrugSearchType.ALL, DRUG_SEARCH_LIMIT)]
    assert found == [
        DrugCandidate("200000010", "◎◎정", 0.42, is_corrected=True, etc_otc="OTC"),
        DrugCandidate("200000030", "◎◎정이알", 0.42, is_corrected=True, etc_otc="ETC"),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("names", "expected"),
    [
        # '수출명'만 함께 적힌 약은 국내에서 파는 약이다
        (["◎◎정", "◎◎정(수출용)", "◎◎정(수출명:□□)"], ["◎◎정", "◎◎정(수출명:□□)"]),
        (["◎◎정(수출용)"], ["◎◎정(수출용)"]),
    ],
)
async def test_finder_leaves_out_export_only_drugs(
    names: list[str], expected: list[str]
) -> None:
    data = DrugSearchData(
        query="◎◎정",
        is_corrected=False,
        corrected_query=None,
        results=[make_item(f"20000001{i}", n, "OTC") for i, n in enumerate(names)],
    )
    service = FakeDrugSearchService(data)

    found = await SearchDrugFinder(lambda: service).find("◎◎정")

    assert [c.item_name for c in found] == expected


@pytest.mark.asyncio
async def test_finder_returns_empty_list_when_nothing_found() -> None:
    data = DrugSearchData(
        query="없는약", is_corrected=False, corrected_query=None, results=[]
    )

    service = FakeDrugSearchService(data)

    assert await SearchDrugFinder(lambda: service).find("없는약") == []


@pytest.mark.asyncio
async def test_chat_uses_real_finder_and_fails_without_db() -> None:
    state = SimpleNamespace(db_pool=None)
    request: Any = SimpleNamespace(app=SimpleNamespace(state=state))
    # DB가 없어도 상담 서비스는 만들어진다 (119 안내)
    finder = get_chat_service(request).deps.drug_finder

    with pytest.raises(DependencyUnavailableError) as raised:
        await finder.find("○○정")

    assert raised.value.dependency == "database"
