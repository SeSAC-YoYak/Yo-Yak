"""검색(SRC-01) 입력 필터와 결과 조각. 키워드·벡터 검색이 같은 형식을 쓴다."""
from dataclasses import dataclass
from enum import StrEnum


class SourceType(StrEnum):
    """doc_chunk.source_type (schema.sql CHECK와 같은 값)"""

    EASY = "EASY"
    PERMIT_EE = "PERMIT_EE"
    PERMIT_UD = "PERMIT_UD"
    PERMIT_NB = "PERMIT_NB"


class SearchType(StrEnum):
    """SRC-01 searchType"""

    AUTO = "AUTO"        # 키워드 + 벡터. 약 이름이 보이면 키워드 가중치를 높인다
    NAME = "NAME"        # 키워드만 (임베딩 실패 때도 이 값으로 표시)
    SYMPTOM = "SYMPTOM"  # 키워드(증상→효능 확장) + 벡터


# SRC-01 filters.sections 값 (doc_chunk.section)
SECTIONS = frozenset({"효능", "용법", "주의", "상호작용", "부작용"})

# 답변에 그대로 표시하는 출처 이름 (docs/api의 sourceName 값과 같게)
SOURCE_NAMES = {
    SourceType.EASY: "식약처 의약품개요정보(e약은요)",
    SourceType.PERMIT_EE: "식약처 의약품 제품 허가정보",
    SourceType.PERMIT_UD: "식약처 의약품 제품 허가정보",
    SourceType.PERMIT_NB: "식약처 의약품 제품 허가정보",
}


@dataclass(frozen=True)
class SearchFilters:
    """SRC-01 filters. 빈 값은 '거르지 않음'이다."""

    etc_otc: str | None = None              # OTC / ETC. 증상 문의는 OTC만
    item_seqs: tuple[str, ...] = ()
    sections: tuple[str, ...] = ()
    source_types: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChunkHit:
    """검색된 문서 조각 하나 (SRC-01 results[] 한 줄의 재료)."""

    chunk_id: int
    item_seq: str
    item_name: str
    etc_otc: str
    source_type: SourceType
    section: str
    content: str        # 맥락 접두어 제외 (SRC-01)
    score: float

    @property
    def source_name(self) -> str:
        return SOURCE_NAMES[self.source_type]
