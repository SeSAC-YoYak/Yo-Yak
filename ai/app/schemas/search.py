"""SRC-01 POST /ai/v1/search 요청·응답 (docs/api/SRC-01.md)."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from app.retrieval.models import SearchType, SourceType
from app.schemas.common import CamelModel

Section = Literal[
    "효능", "용법", "주의", "상호작용", "부작용"
]  # retrieval.models.SECTIONS와 같은 값
ItemSeq = Annotated[str, StringConstraints(pattern=r"^\d{9}$")]


class SearchFiltersRequest(CamelModel):
    """빈 값은 '거르지 않음'이다."""

    etc_otc: Literal["OTC", "ETC"] | None = None
    item_seqs: list[ItemSeq] = Field(default_factory=list, max_length=100)
    sections: list[Section] = Field(default_factory=list)
    source_types: list[SourceType] = Field(default_factory=list)


class SearchRequest(CamelModel):
    query: str = Field(min_length=1, max_length=500, description="마스킹된 사용자 문장")
    search_type: SearchType = SearchType.AUTO
    filters: SearchFiltersRequest = Field(default_factory=SearchFiltersRequest)
    top_k: int = Field(default=5, ge=1, le=20)
    # 리랭커는 #15에서 하지 않는다 (12/18). true여도 RRF 결과를 돌려주고 rerankScore는 비운다
    use_rerank: bool = True

    @field_validator("query")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query가 비었다")
        return value


class SearchResultItem(CamelModel):
    chunk_id: int
    item_seq: str
    item_name: str
    etc_otc: str
    source_type: SourceType
    source_name: str
    section: str
    content: str
    score: float
    keyword_score: float | None = None
    vector_score: float | None = None
    rerank_score: float | None = None


class SearchResponseData(CamelModel):
    search_type_used: SearchType
    expanded_terms: list[str]
    has_evidence: bool
    results: list[SearchResultItem]
