"""SRC-01 하이브리드 검색(SearchService)을 상담 그래프의 DocumentSearcher로 감싼다.

상담은 같은 서버 안이라 /ai/v1/search를 HTTP로 부르지 않고 서비스를 바로 부른다
"""

from app.graph.state import Evidence, SubQuestion
from app.retrieval.models import SearchType
from app.schemas.chat import Source
from app.schemas.search import SearchFiltersRequest, SearchRequest
from app.services.search_service import SearchService

# SRC-01 topK 기본값
DOCUMENT_TOP_K = 5
# [임시] 증상 문의는 성분이 같은 제품이 여러 개 나와 SRC-01 최대값으로 찾는다
SYMPTOM_TOP_K = 20


class SearchDocumentSearcher:
    """DB·임베딩 실패는 DependencyUnavailableError로 올라가고, 상담은 503으로 끝난다."""

    def __init__(self, service: SearchService) -> None:
        self._service = service

    async def search(self, sub_question: SubQuestion) -> list[Evidence]:
        is_open_symptom_search = (
            sub_question.search_type == SearchType.SYMPTOM
            and not sub_question.item_seqs
        )
        data = await self._service.search(
            SearchRequest(
                query=sub_question.text,
                search_type=SearchType(sub_question.search_type),
                filters=SearchFiltersRequest(
                    etc_otc=sub_question.etc_otc,
                    item_seqs=list(sub_question.item_seqs),
                    sections=list(sub_question.sections),
                ),
                top_k=SYMPTOM_TOP_K if is_open_symptom_search else DOCUMENT_TOP_K,
            )
        )
        # 결과가 있어도 근거로 쓰기 어렵다고 판단한 검색이면 쓰지 않는다 (SRC-01 hasEvidence)
        if not data.has_evidence:
            return []
        return [
            Evidence(
                evidence_id=f"SRC:{item.chunk_id}",
                text=item.content,
                source=Source(
                    item_seq=item.item_seq,
                    item_name=item.item_name,
                    source_name=item.source_name,
                    section=item.section,
                ),
            )
            for item in data.results
        ]
