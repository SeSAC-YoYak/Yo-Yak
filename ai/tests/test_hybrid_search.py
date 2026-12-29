"""하이브리드 검색(RRF 합치기·근거 기준·실패 처리) 테스트. DB·OpenAI 없이 돈다."""

from dataclasses import replace

import psycopg
import pytest

from app.core.exceptions import DependencyUnavailableError
from app.retrieval.hybrid_search import (
    CANDIDATE_LIMIT,
    COMBINATION_CANDIDATE_LIMIT,
    MIN_VECTOR_SCORE,
    NAME_KEYWORD_WEIGHT,
    RRF_K,
    HybridSearcher,
    fuse,
    has_evidence,
    keep_one_per_combination,
)
from app.retrieval.keyword_search import KeywordQuery, KeywordSearchResult
from app.retrieval.models import ChunkHit, SearchFilters, SearchType, SourceType


def hit(chunk_id: int, score: float = 0.5) -> ChunkHit:
    return ChunkHit(
        chunk_id=chunk_id,
        item_seq="200610660",
        item_name="노바스크정5밀리그람(암로디핀베실산염)",
        etc_otc="ETC",
        source_type=SourceType.PERMIT_NB,
        section="상호작용",
        content=f"조각 {chunk_id}",
        score=score,
    )


class FakeKeyword:
    def __init__(
        self,
        hits: tuple[ChunkHit, ...] = (),
        brands: tuple[str, ...] = (),
        error: Exception | None = None,
        key_matched_ids: frozenset[int] | None = None,
    ):
        self.result = KeywordSearchResult(
            query=KeywordQuery(
                tokens=("자몽",), expanded_terms=("암로디핀",), brands=brands
            ),
            hits=hits,
            # 기본은 모든 조각에 핵심어가 맞은 것으로 둔다
            key_matched_ids=(
                frozenset(h.chunk_id for h in hits)
                if key_matched_ids is None
                else key_matched_ids
            ),
        )
        self.error = error
        self.limits: list[int] = []

    async def search(
        self, text: str, filters: SearchFilters, limit: int
    ) -> KeywordSearchResult:
        self.limits.append(limit)
        if self.error:
            raise self.error
        return self.result


class FakeVector:
    def __init__(self, hits: tuple[ChunkHit, ...] = (), error: Exception | None = None):
        self.hits = hits
        self.error = error
        self.calls = 0

    async def search(
        self, text: str, filters: SearchFilters, limit: int
    ) -> tuple[ChunkHit, ...]:
        self.calls += 1
        if self.error:
            raise self.error
        return self.hits


def searcher(keyword: FakeKeyword, vector: FakeVector) -> HybridSearcher:
    return HybridSearcher(keyword, vector)  # type: ignore[arg-type]


# --- fuse ---


def test_fuse_ranks_chunk_found_by_both_first() -> None:
    fused = fuse((hit(1), hit(2)), (hit(3), hit(2)))
    assert [h.chunk.chunk_id for h in fused] == [2, 1, 3]
    top = fused[0]
    assert top.score == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 2))
    assert top.keyword_score is not None and top.vector_score is not None


def test_fuse_keeps_raw_scores_per_search() -> None:
    fused = {h.chunk.chunk_id: h for h in fuse((hit(1, 0.01),), (hit(2, 0.45),))}
    assert (fused[1].keyword_score, fused[1].vector_score) == (0.01, None)
    assert (fused[2].keyword_score, fused[2].vector_score) == (None, 0.45)


def test_fuse_keyword_weight_lifts_keyword_hit() -> None:
    # 같은 1위끼리면 동점 → 조각 ID순. 키워드 가중치를 주면 키워드 1위가 앞선다
    assert [h.chunk.chunk_id for h in fuse((hit(9),), (hit(1),))] == [1, 9]
    assert [
        h.chunk.chunk_id for h in fuse((hit(9),), (hit(1),), keyword_weight=2.0)
    ] == [9, 1]


# --- has_evidence ---


def test_evidence_by_vector_score() -> None:
    assert has_evidence(fuse((), (hit(1, MIN_VECTOR_SCORE),)), used_vector=True)
    assert not has_evidence(
        fuse((), (hit(1, MIN_VECTOR_SCORE - 0.01),)), used_vector=True
    )


def test_evidence_by_overlap_even_with_low_vector_score() -> None:
    assert has_evidence(fuse((hit(1),), (hit(1, 0.3),)), used_vector=True)


def test_keyword_only_hits_are_not_evidence_when_vector_used() -> None:
    # '강아지 산책 몇 번' 같은 질문: 키워드는 흔한 단어로 걸리지만 벡터와 겹치지 않는다
    assert not has_evidence(fuse((hit(1),), (hit(2, 0.36),)), used_vector=True)


def test_brand_match_by_keyword_is_evidence() -> None:
    # '타이레놀'처럼 약 이름만 묻는 질문: 벡터는 관련 없는 조각(낮은 유사도)이라 겹치지 않는다
    hits = fuse((hit(1),), (hit(2, 0.31),))
    assert has_evidence(hits, used_vector=True, brands=("노바스크",))
    # 질문의 브랜드와 다른 약만 키워드로 찾았으면 근거가 아니다
    assert not has_evidence(hits, used_vector=True, brands=("타이레놀",))
    # 브랜드가 벡터에만 걸린 경우는 브랜드 규칙으로 보지 않는다
    assert not has_evidence(
        fuse((), (hit(2, 0.31),)), used_vector=True, brands=("노바스크",)
    )


def test_keyword_only_needs_key_term_match() -> None:
    # 벡터 없이(NAME·임베딩 실패)는 핵심어(브랜드·성분명·효능 용어)가 맞은 조각이 있어야 근거
    hits = fuse((hit(1), hit(2)), ())
    assert has_evidence(hits, used_vector=False, key_matched_ids=frozenset({2}))
    # '오늘 날씨 어때?'처럼 흔한 단어만 맞은 조각뿐이면 근거 없음
    assert not has_evidence(hits, used_vector=False)
    assert not has_evidence([], used_vector=False, key_matched_ids=frozenset({1}))


# --- HybridSearcher ---


@pytest.mark.asyncio
async def test_auto_uses_both_and_cuts_top_k() -> None:
    keyword = FakeKeyword(hits=(hit(1), hit(2), hit(3)))
    vector = FakeVector(hits=(hit(3, 0.5), hit(4, 0.45)))
    result = await searcher(keyword, vector).search(
        "노바스크 자몽", SearchFilters(), top_k=2
    )

    assert result.search_type_used is SearchType.AUTO
    assert result.expanded_terms == ("암로디핀",)
    assert result.has_evidence
    assert [h.chunk.chunk_id for h in result.hits] == [3, 1]
    assert keyword.limits == [CANDIDATE_LIMIT]
    assert vector.calls == 1


@pytest.mark.asyncio
async def test_auto_with_brand_weights_keyword() -> None:
    keyword = FakeKeyword(hits=(hit(9),), brands=("노바스크",))
    vector = FakeVector(hits=(hit(1, 0.5),))
    result = await searcher(keyword, vector).search(
        "노바스크 자몽", SearchFilters(), top_k=5
    )
    assert [h.chunk.chunk_id for h in result.hits] == [9, 1]
    assert result.hits[0].score == pytest.approx(NAME_KEYWORD_WEIGHT / (RRF_K + 1))


@pytest.mark.asyncio
async def test_symptom_does_not_weight_keyword_even_with_brand() -> None:
    keyword = FakeKeyword(hits=(hit(9),), brands=("노바스크",))
    vector = FakeVector(hits=(hit(1, 0.5),))
    result = await searcher(keyword, vector).search(
        "머리 아파", SearchFilters(), 5, SearchType.SYMPTOM
    )
    assert result.search_type_used is SearchType.SYMPTOM
    assert [h.chunk.chunk_id for h in result.hits] == [1, 9]


@pytest.mark.asyncio
async def test_name_skips_vector() -> None:
    vector = FakeVector(hits=(hit(1, 0.9),))
    result = await searcher(FakeKeyword(hits=(hit(2),)), vector).search(
        "노바스크", SearchFilters(), 5, SearchType.NAME
    )
    assert vector.calls == 0
    assert result.search_type_used is SearchType.NAME
    assert [h.chunk.chunk_id for h in result.hits] == [2]
    assert result.hits[0].vector_score is None


@pytest.mark.asyncio
async def test_embedding_failure_falls_back_to_keyword() -> None:
    # SRC-01: 임베딩 API 실패 → 200, 키워드 결과만, searchTypeUsed NAME
    vector = FakeVector(error=DependencyUnavailableError("openai"))
    result = await searcher(FakeKeyword(hits=(hit(2),)), vector).search(
        "노바스크", SearchFilters(), 5
    )
    assert result.search_type_used is SearchType.NAME
    assert result.has_evidence
    assert [h.chunk.chunk_id for h in result.hits] == [2]


@pytest.mark.asyncio
@pytest.mark.parametrize("failing", ["keyword", "vector"])
async def test_db_failure_raises_search_unavailable(failing: str) -> None:
    error = DependencyUnavailableError("search")
    keyword = FakeKeyword(hits=(hit(1),), error=error if failing == "keyword" else None)
    vector = FakeVector(
        hits=(hit(1, 0.5),), error=error if failing == "vector" else None
    )
    with pytest.raises(DependencyUnavailableError) as exc_info:
        await searcher(keyword, vector).search("노바스크", SearchFilters(), 5)
    assert exc_info.value.dependency == "search"


@pytest.mark.asyncio
async def test_unexpected_error_is_not_swallowed() -> None:
    vector = FakeVector(error=psycopg.ProgrammingError("bug"))
    with pytest.raises(psycopg.ProgrammingError):
        await searcher(FakeKeyword(hits=(hit(1),)), vector).search(
            "노바스크", SearchFilters(), 5
        )


@pytest.mark.asyncio
async def test_no_evidence_returns_empty_hits() -> None:
    # SRC-01: 기준 미달 → hasEvidence false, results 빈 배열
    keyword = FakeKeyword(hits=(hit(1),))
    vector = FakeVector(hits=(hit(2, 0.2),))
    result = await searcher(keyword, vector).search(
        "그거 괜찮아요?", SearchFilters(), 5
    )
    assert not result.has_evidence
    assert result.hits == ()


@pytest.mark.asyncio
async def test_name_without_key_term_has_no_evidence() -> None:
    keyword = FakeKeyword(hits=(hit(1), hit(2)), key_matched_ids=frozenset())
    result = await searcher(keyword, FakeVector()).search(
        "오늘 날씨 어때?", SearchFilters(), 5, SearchType.NAME
    )
    assert not result.has_evidence and result.hits == ()


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", ["NAME", SearchType.NAME])
async def test_search_type_accepts_plain_string(raw: str) -> None:
    # 상담 그래프는 문자열로 넘긴다. "NAME"도 벡터를 건너뛰어야 한다
    vector = FakeVector(hits=(hit(1, 0.9),))
    result = await searcher(FakeKeyword(hits=(hit(2),)), vector).search(
        "노바스크", SearchFilters(), 5, raw
    )
    assert vector.calls == 0
    assert result.search_type_used is SearchType.NAME


@pytest.mark.asyncio
async def test_auto_string_still_weights_brand() -> None:
    keyword = FakeKeyword(hits=(hit(9),), brands=("노바스크",))
    result = await searcher(keyword, FakeVector(hits=(hit(1),))).search(
        "노바스크", SearchFilters(), 5, "AUTO"
    )
    assert result.hits[0].chunk.chunk_id == 9


@pytest.mark.asyncio
async def test_unknown_search_type_raises() -> None:
    with pytest.raises(ValueError):
        await searcher(FakeKeyword(), FakeVector()).search(
            "노바스크", SearchFilters(), 5, "name"
        )


# --- 성분 구성별 검색 (증상 문의) ---

COMBINATIONS = {
    "A1": frozenset({"D1"}),
    "A2": frozenset({"D1"}),
    "B1": frozenset({"D1", "D2"}),
}


def item_hit(chunk_id: int, item_seq: str, score: float = 0.5) -> ChunkHit:
    return replace(hit(chunk_id, score), item_seq=item_seq)


class RecordingVector(FakeVector):
    def __init__(self, hits: tuple[ChunkHit, ...]):
        super().__init__(hits)
        self.received: list[tuple[SearchFilters, int]] = []

    async def search(
        self, text: str, filters: SearchFilters, limit: int
    ) -> tuple[ChunkHit, ...]:
        self.received.append((filters, limit))
        return await super().search(text, filters, limit)


def any_chunk(chunk: ChunkHit) -> bool:
    return True


def test_keep_one_per_combination_keeps_best_ranked_chunk() -> None:
    hits = fuse((), (item_hit(1, "A1"), item_hit(2, "A2"), item_hit(3, "B1")))
    kept = keep_one_per_combination(hits, COMBINATIONS, any_chunk)
    assert [h.chunk.chunk_id for h in kept] == [1, 3]


def test_keep_one_per_combination_filters_before_choosing() -> None:
    # 순위가 높은 약이 조건에 맞지 않으면 같은 성분의 다음 약이 대신한다
    hits = fuse((), (item_hit(1, "A1"), item_hit(2, "A2"), item_hit(3, "B1")))
    kept = keep_one_per_combination(hits, COMBINATIONS, lambda c: c.item_seq != "A1")
    assert [h.chunk.chunk_id for h in kept] == [2, 3]


@pytest.mark.asyncio
async def test_combination_filter_searches_only_checkable_items() -> None:
    hits = (item_hit(1, "A1"), item_hit(2, "A2"), item_hit(3, "B1"))
    vector = RecordingVector(hits)
    target = HybridSearcher(FakeKeyword(hits), vector, COMBINATIONS)  # type: ignore[arg-type]
    result = await target.search(
        "두통",
        SearchFilters(etc_otc="OTC"),
        20,
        "SYMPTOM",
        combination_filter=any_chunk,
    )
    filters, limit = vector.received[0]
    assert set(filters.item_seqs) == set(COMBINATIONS)
    assert filters.etc_otc == "OTC"
    assert limit == COMBINATION_CANDIDATE_LIMIT
    assert [h.chunk.item_seq for h in result.hits] == ["A1", "B1"]


@pytest.mark.asyncio
async def test_combination_filter_without_checkable_items_finds_nothing() -> None:
    # 빈 item_seqs로 검색하면 모든 약이 나온다
    vector = FakeVector((hit(1, 0.9),))
    result = await searcher(FakeKeyword((hit(1),)), vector).search(
        "두통", SearchFilters(), 20, "SYMPTOM", combination_filter=any_chunk
    )
    assert (result.hits, result.has_evidence, vector.calls) == ((), False, 0)


@pytest.mark.asyncio
@pytest.mark.parametrize(("matched", "evidence"), [(True, True), (False, False)])
async def test_combination_evidence_follows_filter(
    matched: bool, evidence: bool
) -> None:
    # 원문으로 확인한 조건이 근거다. 유사도가 낮아도 맞으면 쓰고, 높아도 맞지 않으면 쓰지 않는다
    score = MIN_VECTOR_SCORE - 0.1 if matched else MIN_VECTOR_SCORE + 0.3
    target = HybridSearcher(
        FakeKeyword(),  # type: ignore[arg-type]
        FakeVector((item_hit(1, "B1", score),)),  # type: ignore[arg-type]
        COMBINATIONS,
    )
    result = await target.search(
        "피곤", SearchFilters(), 20, "SYMPTOM", combination_filter=lambda c: matched
    )
    assert result.has_evidence is evidence
    assert bool(result.hits) is evidence
