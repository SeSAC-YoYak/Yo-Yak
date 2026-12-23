"""REG-10 GET /ai/v1/drugs/search 응답 (docs/api/REG-10.md)."""

from enum import StrEnum

from app.schemas.common import CamelModel


class DrugSearchType(StrEnum):
    OTC = "OTC"  # 일반의약품만 (이름 검색 등록)
    ALL = "ALL"  # 전문·일반의약품 전체 (약봉투 인식 결과 수정)


class DrugSearchItem(CamelModel):
    item_seq: str
    item_name: str
    entp_name: str | None
    etc_otc: str
    ingredient_names: list[str]
    similarity: float


class DrugSearchData(CamelModel):
    query: str
    is_corrected: bool
    corrected_query: str | None
    results: list[DrugSearchItem]
