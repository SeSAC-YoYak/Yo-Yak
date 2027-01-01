"""SRC-01 하이브리드 검색(SearchService)을 상담 그래프의 DocumentSearcher로 감싼다.

상담은 같은 서버 안이라 /ai/v1/search를 HTTP로 부르지 않고 서비스를 바로 부른다
"""

import asyncio
from collections.abc import Callable
from itertools import zip_longest

from app.graph.state import Evidence, SubQuestion
from app.graph.symptom_match import find_efficacy_terms
from app.retrieval.models import ChunkHit, SearchType
from app.schemas.chat import Source
from app.schemas.search import SearchFiltersRequest, SearchRequest
from app.services.search_service import SearchService

# SRC-01 topK 기본값
DOCUMENT_TOP_K = 5
# [임시] 증상 문의는 성분 구성마다 하나씩 받아 SAF-01로 거르므로 SRC-01 최대값으로 찾는다
SYMPTOM_TOP_K = 20


def _efficacy_filter(sub_question: SubQuestion) -> Callable[[ChunkHit], bool]:
    """효능에 물어본 증상이 적힌 약인지. pick_candidates와 같은 규칙(find_efficacy_terms)으로 본다"""
    terms = set(sub_question.efficacy_terms)
    excluded = set(sub_question.exclude_item_seqs)
    return lambda chunk: (
        chunk.item_seq not in excluded
        and not terms.isdisjoint(find_efficacy_terms(chunk.content))
    )


class SearchDocumentSearcher:
    """DB·임베딩 실패는 DependencyUnavailableError로 올라가고, 상담은 503으로 끝난다."""

    def __init__(self, create_service: Callable[[], SearchService]) -> None:
        self._create_service = create_service

    async def search(self, sub_question: SubQuestion) -> list[Evidence]:
        found = await self._search_text(sub_question, sub_question.text)
        if found or not sub_question.fallback_texts:
            return found
        # '구역 구토 메스꺼'처럼 이어 붙이면 근거를 못 찾는 증상이 있다 (#108 리뷰).
        # 용어마다 다시 찾고, 한 용어가 자리를 다 차지하지 않게 순위대로 번갈아 담는다
        results = await asyncio.gather(
            *(self._search_text(sub_question, t) for t in sub_question.fallback_texts)
        )
        mixed = [e for group in zip_longest(*results) for e in group if e]
        return list({e.evidence_id: e for e in mixed}.values())[:SYMPTOM_TOP_K]

    async def _search_text(
        self, sub_question: SubQuestion, text: str
    ) -> list[Evidence]:
        is_open_symptom_search = (
            sub_question.search_type == SearchType.SYMPTOM
            and not sub_question.item_seqs
        )
        data = await self._create_service().search(
            SearchRequest(
                query=text,
                search_type=SearchType(sub_question.search_type),
                filters=SearchFiltersRequest(
                    etc_otc=sub_question.etc_otc,
                    item_seqs=list(sub_question.item_seqs),
                    sections=list(sub_question.sections),
                ),
                top_k=SYMPTOM_TOP_K if is_open_symptom_search else DOCUMENT_TOP_K,
            ),
            combination_filter=(
                _efficacy_filter(sub_question) if sub_question.efficacy_terms else None
            ),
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
