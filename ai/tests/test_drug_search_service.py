"""REG-10 의약품 이름 검색 (services/drug_search_service.py).

순수 함수와 단계 순서는 DB 없이, 실제 SQL은 통합 테스트로 확인한다.
통합 테스트: SEARCH_TEST_DATABASE_URL에 drug 전체가 적재된 DB 주소를 넣으면 실행된다 (읽기만 한다).
"""

import asyncio
import logging
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from app.core.exceptions import DependencyUnavailableError
from app.schemas.drug_search import DrugSearchType
from app.services.common_words import is_common_word
from app.services.drug_search_service import (
    EXPORT_ONLY_PATTERN,
    PRESCRIPTION_NAME_SQL,
    SEARCH_SQL,
    TYPO_SQL,
    DrugSearchService,
    _like_pattern,
    jamo_similarity,
    pick_similar_brands,
    strip_strength,
)

OTC, ALL = DrugSearchType.OTC, DrugSearchType.ALL
TYLENOL = "타이레놀정500밀리그람(아세트아미노펜)"


def drug_row(
    item_name: str, demotion: int = 0, item_seq: str = "200000004"
) -> tuple[Any, ...]:
    # 성분은 같은 이름이 염 형태만 달라 두 번 들어올 수 있다
    ingredients = ["성분", "성분"]
    return (item_seq, item_name, "제약사", "OTC", 0.33333334, ingredients, demotion)


class FakePool:
    """이름(name 파라미터)별로 정해 둔 행을 돌려주고 부른 순서를 남긴다."""

    def __init__(
        self,
        by_name: dict[str, list[tuple[Any, ...]]] | None = None,
        typo_names: tuple[str, ...] = (),
        error: Exception | None = None,
        prescription_names: tuple[str, ...] = (),
    ) -> None:
        self.by_name = by_name or {}
        self.typo_names = typo_names
        self.prescription_names = prescription_names
        self.error = error
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def connection(self) -> nullcontext["FakePool"]:
        if self.error:
            raise self.error
        return nullcontext(self)

    def execute(self, sql: str, params: dict[str, Any]) -> "FakePool":
        if sql == PRESCRIPTION_NAME_SQL:
            self.calls.append(("ETC", params))
            prefixes = (params["name_prefix"][:-1], params["stripped_prefix"][:-1])
            self.rows = [
                (1,) for name in self.prescription_names if name.startswith(prefixes)
            ][:1]
            return self
        is_typo = sql == TYPO_SQL
        self.calls.append(("TYPO" if is_typo else params["name"], params))
        self.rows = (
            [(name,) for name in self.typo_names]
            if is_typo
            else self.by_name.get(params["name"], [])
        )
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


def search(pool: Any, query: str, search_type: DrugSearchType = OTC, limit: int = 10):
    return DrugSearchService(pool).search_sync(query, search_type, limit)


# --- 순수 함수 ---


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("코자정50mg", "코자정"),
        ("리피토정10.5mg", "리피토정"),
        ("코자정", None),  # 함량 없음
        ("가500mg", None),  # 남은 이름이 너무 짧음
        ("니트로글리세린0.6mg설하정", None),  # 끝이 아닌 함량은 떼지 않는다
    ],
)
def test_strip_strength(name: str, expected: str | None) -> None:
    assert strip_strength(name) == expected


def test_jamo_similarity() -> None:
    assert jamo_similarity("타이레놀", "타이레놀") == 1.0
    assert jamo_similarity("타이래놀", "타이레놀") == pytest.approx(8 / 9)
    assert jamo_similarity("", "타이레놀") == 0.0


def test_like_pattern_escapes_wildcards() -> None:
    assert _like_pattern("5%_포도당\\") == "%5\\%\\_포도당\\\\%"


@pytest.mark.parametrize(
    ("query", "names", "expected"),
    [
        ("타이래놀", ["타이리콜정", TYLENOL], ["타이레놀"]),
        ("타이래놀정 500mg", ["타이리콜정", TYLENOL], ["타이레놀"]),
        ("조인업찹부제", ["조인업첩부제"], ["조인업"]),  # 제형에 난 오타
        # 점수가 같거나 거의 같으면 하나로 정하지 않는다
        ("알파쿠", ["알파카정", "알파코정", "베타정"], ["알파카", "알파코"]),
        ("판투에이내복", ["판토-에이내복액"], ["판토에이"]),  # 하이픈
        ("오늘날씨", ["오스칼디정"], []),  # 비슷하지 않으면 엉뚱한 약을 내지 않는다
        ("스멕타현탁액", ["슈멕톤현탁액"], []),  # 제형만 같은 다른 약
        ("타이래놀", [], []),
        # 제품군 이름이 붙은 약은 브랜드 앞부분과 비교한다
        ("콜대웜", ["콜대원콜드시럽", "콜대원코프시럽"], ["콜대원"]),
        ("사라돈", ["사리돈에이정"], ["사리돈"]),
        (
            "큐아코",
            ["큐아크린정", "큐어코정"],
            ["큐어코", "큐아크"],
        ),  # 점수가 같으면 전체가 앞
        ("정하철", ["정우성분정"], []),  # 앞부분은 자모 하나 차이까지만
        ("벤츠", ["벤트락스정"], []),  # 두 글자는 앞부분과 비교하지 않는다
    ],
)
def test_pick_similar_brands(query: str, names: list[str], expected: list[str]) -> None:
    assert pick_similar_brands(query, names) == expected


# --- 단계 순서 ---


def test_direct_match_is_not_corrected() -> None:
    pool = FakePool({"타이레놀": [drug_row(TYLENOL)]})
    data = search(pool, "타이레놀", ALL, 5)
    assert (data.is_corrected, data.corrected_query) == (False, None)
    assert data.results[0].item_name == TYLENOL
    assert data.results[0].similarity == 0.3333
    assert data.results[0].ingredient_names == ["성분"]
    assert [name for name, _ in pool.calls] == ["타이레놀"]
    assert (pool.calls[0][1]["type"], pool.calls[0][1]["limit"]) == ("ALL", 5)


def test_strength_is_removed_when_product_name_has_none() -> None:
    pool = FakePool({"코자정": [drug_row("코자정(로사르탄칼륨)")]})
    data = search(pool, "코자정 50밀리그램", ALL)
    # 이름은 맞게 넣었으므로 보정이 아니다. 화면에 "비슷한 이름으로 찾았어요"가 나오면 안 된다
    assert (data.is_corrected, data.corrected_query) == (False, None)
    assert len(data.results) == 1
    assert [name for name, _ in pool.calls] == ["코자정50mg", "코자정"]
    # 순서를 정하는 유사도는 처음 검색어로 잰다 (50mg에 가까운 약이 앞으로)
    assert pool.calls[1][1]["original"] == "코자정50mg"


def test_typo_is_corrected_within_the_same_type() -> None:
    pool = FakePool({"타이레놀": [drug_row(TYLENOL)]}, typo_names=(TYLENOL,))
    data = search(pool, "타이래놀", OTC)
    assert (data.query, data.corrected_query) == ("타이래놀", "타이레놀")
    assert data.is_corrected is True
    # 일반의약품만 찾을 때는 보정 전에 전문의약품 이름인지 본다 (#63)
    assert [name for name, _ in pool.calls] == ["타이래놀", "ETC", "TYPO", "타이레놀"]
    assert {p["type"] for name, p in pool.calls if name != "ETC"} == {"OTC"}


def test_typo_with_strength_is_still_corrected() -> None:
    pool = FakePool({"타이레놀": [drug_row(TYLENOL)]}, typo_names=(TYLENOL,))
    data = search(pool, "타이래놀 500mg")
    assert (data.is_corrected, data.corrected_query) == (True, "타이레놀")
    names = [name for name, _ in pool.calls]
    assert names == ["타이래놀500mg", "타이래놀", "ETC", "TYPO", "타이레놀"]


@pytest.mark.parametrize("query", ["무코스타정", "무코스타", "무코스타정100mg"])
def test_prescription_drug_name_is_not_corrected_in_otc_search(query: str) -> None:
    # 전문의약품 이름을 맞게 넣었는데 비슷한 일반의약품('메코스파')으로 안내하면 안 된다 (#63)
    pool = FakePool(
        {"메코스파": [drug_row("메코스파정")]},
        typo_names=("메코스파정",),
        prescription_names=("무코스타정", "무코스타정100mg"),
    )
    data = search(pool, query, OTC)
    assert (data.is_corrected, data.corrected_query, data.results) == (False, None, [])
    assert "TYPO" not in [name for name, _ in pool.calls]


def test_prescription_name_check_is_only_for_otc_search() -> None:
    # 전체 검색(약봉투 확인)에서는 전문의약품도 결과에 나오므로 이 확인을 하지 않는다
    pool = FakePool({"무코스타정": [drug_row("무코스타정(레바미피드)")]})
    assert len(search(pool, "무코스타정", ALL).results) == 1
    assert "ETC" not in [name for name, _ in pool.calls]


def test_prescription_name_check_escapes_like_wildcards() -> None:
    pool = FakePool()
    search(pool, "5%포도당", OTC)
    params = next(p for name, p in pool.calls if name == "ETC")
    assert params["name_prefix"] == "5\\%포도당%"


def test_similar_brands_are_all_shown_in_turn() -> None:
    def rows(brand: str) -> list[tuple[Any, ...]]:
        return [
            (f"{brand}{n}", f"{brand}정{n}", None, "OTC", 0.1, [], 0) for n in range(3)
        ]

    pool = FakePool(
        {"알파카": rows("알파카"), "알파코": rows("알파코")},
        typo_names=("알파카정", "알파코정"),
    )
    data = search(pool, "알파쿠", limit=4)
    assert data.corrected_query == "알파카"
    names = [r.item_name for r in data.results]
    assert names == ["알파카정0", "알파코정0", "알파카정1", "알파코정1"]


def test_demoted_brand_goes_last_and_is_not_the_corrected_query() -> None:
    # '택센'은 맥센(취하된 수출용)과 탁센에 똑같이 가깝다
    pool = FakePool(
        {
            "맥센": [drug_row("맥센정(수출용)", 3, "1")],
            "탁센": [
                drug_row("탁센연질캡슐", 0, "2"),
                drug_row("탁센정(수출용)", 1, "3"),
            ],
        },
        typo_names=("맥센정(수출용)", "탁센연질캡슐"),
    )
    data = search(pool, "택센")
    assert data.corrected_query == "탁센"
    names = [r.item_name for r in data.results]
    assert names == ["탁센연질캡슐", "탁센정(수출용)", "맥센정(수출용)"]
    # 개수를 줄여도 국내 정상 약이 남는다
    assert [r.item_seq for r in search(pool, "택센", limit=1).results] == ["2"]


def test_only_demoted_drugs_are_still_returned() -> None:
    pool = FakePool(
        {"맥센": [drug_row("맥센정(수출용)", 3)]}, typo_names=("맥센정(수출용)",)
    )
    data = search(pool, "맥샌")
    assert (data.corrected_query, len(data.results)) == ("맥센", 1)


def test_nul_never_reaches_the_db() -> None:
    pool = FakePool({"타이레놀": [drug_row(TYLENOL)]})
    assert len(search(pool, "타이\0레놀").results) == 1
    assert search(pool, "\0").results == []
    assert [name for name, _ in pool.calls] == ["타이레놀"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("두통", True),
        ("진통제", True),
        ("다이어트", True),
        ("머리 아파", True),  # 증상표의 표현. 띄어쓰기는 보지 않는다
        ("머리아파", True),
        ("타이래놀", False),
        ("택센", False),  # 두 글자 약 이름의 오타
        ("두통 타이래놀", False),  # 전체가 한 낱말이 아니면 막지 않는다
    ],
)
def test_is_common_word(text: str, expected: bool) -> None:
    assert is_common_word(text) is expected


def test_common_word_is_not_corrected() -> None:
    pool = FakePool({"무통": [drug_row("무통환")]}, typo_names=("무통환",))
    data = search(pool, "두통")
    assert (data.is_corrected, data.corrected_query, data.results) == (False, None, [])
    assert [name for name, _ in pool.calls] == ["두통"]


def test_drug_named_like_a_common_word_is_still_found() -> None:
    assert is_common_word("안정")
    data = search(FakePool({"안정": [drug_row("안정액(천왕보심단)")]}), "안정")
    assert data.is_corrected is False
    assert len(data.results) == 1


def test_search_does_not_load_kiwi() -> None:
    # 형태소 분석기는 메모리를 많이 쓰고 준비에 몇 초 걸린다. 약 이름 검색은 기다리지 않는다
    code = (
        "import sys; from app.services.drug_search_service import DrugSearchService; "
        "from app.services.common_words import is_common_word; is_common_word('두통'); "
        "print('kiwipiepy' in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "False"


def test_nothing_similar_returns_empty() -> None:
    data = search(FakePool(typo_names=("오스칼디정",)), "오늘날씨")
    assert (data.is_corrected, data.corrected_query, data.results) == (False, None, [])


def test_query_that_normalizes_to_nothing_does_not_match_everything() -> None:
    pool = FakePool()
    assert search(pool, "(500mg)").results == []
    assert pool.calls == []


def test_db_failure_becomes_dependency_error_without_query_in_log(caplog) -> None:
    pool = FakePool(error=psycopg.OperationalError("password=secret"))
    with pytest.raises(DependencyUnavailableError):
        search(pool, "타이레놀")
    assert "OperationalError" in caplog.text
    assert "타이레놀" not in caplog.text and "secret" not in caplog.text


def test_success_log_has_no_drug_name(caplog) -> None:
    pool = FakePool({"타이레놀": [drug_row(TYLENOL)]})
    with caplog.at_level(logging.INFO, logger="app"):
        asyncio.run(DrugSearchService(pool).search("타이레놀", OTC, 10))  # type: ignore[arg-type]
    assert "results=1" in caplog.text
    assert "타이레놀" not in caplog.text


# 품목명은 모두 실제 허가 품목이다
@pytest.mark.parametrize(
    ("item_name", "is_export_only"),
    [
        ("무코스타정100mg(레바미피드)(수출용)", True),
        ("로카민시럽(수출용)(수출명:Kalomin syrup)", True),
        ("카코나정(케토코나졸)[수출명 : 케토코나졸정](수출용)", True),
        ("진맥톤연질캡슐(은행엽건조엑스, 수출용)(수출명:파메진맥톤연질캡슐)", True),
        ("원비디(동남아수출용)", True),
        ("하이퀸정(히드록시클로로퀸황산염)(수출\r\n용)", True),
        ("게보린정(수출명:돌로린정)", False),
        ("세니탈정(아세클로페낙)(수출명:하나세니탈정)", False),
        ("스로펜정(이부프로펜) 수출명:Korus Ibuprofen Tab.", False),
        ("케토톱플라스타(케토프로펜)(싱가폴수출명 : Ketotop Pain Relief)", False),
        ("제놀골드플라스타(케토프로펜)(수출, 군납명:케넨서플라스타)", False),
        (TYLENOL, False),
    ],
)
def test_domestic_drug_with_export_name_is_not_export_only(
    item_name: str, is_export_only: bool
) -> None:
    assert bool(re.search(EXPORT_ONLY_PATTERN, item_name)) is is_export_only
    assert f"(d.item_name ~ '{EXPORT_ONLY_PATTERN}')::int AS demotion" in SEARCH_SQL


# --- 통합 테스트 (실제 DB) ---

TEST_DB = os.environ.get("SEARCH_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_DB, reason="SEARCH_TEST_DATABASE_URL 없음")


@pytest.fixture(scope="module")
def db_pool() -> Iterator[ConnectionPool]:
    with ConnectionPool(TEST_DB or "", min_size=1, max_size=1) as pool:
        yield pool


@needs_db
@pytest.mark.parametrize(
    ("query", "search_type", "corrected", "first"),
    [
        ("노바스크 정 5 mg", ALL, None, "노바스크정5밀리그람"),
        ("코푸시럽에스", OTC, None, "코푸시럽에스"),
        ("타이래놀정 500mg", OTC, "타이레놀", "타이레놀정500밀리그람"),
        ("코자정50mg", ALL, None, "코자정(로사르탄칼륨)"),
        ("타이레놀 500mg", OTC, None, "타이레놀정500밀리그람"),
        ("타이래놀 500mg", OTC, "타이레놀", "타이레놀정500밀리그람"),
        (
            "명문니트로글리세린설하정0.6mg",
            ALL,
            "명문니트로글리세린",
            "명문니트로글리세린",
        ),
    ],
)
def test_real_db_finds_expected_drug_first(
    db_pool: ConnectionPool,
    query: str,
    search_type: DrugSearchType,
    corrected: str | None,
    first: str,
) -> None:
    data = search(db_pool, query, search_type)
    assert data.corrected_query == corrected
    assert data.results[0].item_name.startswith(first)


@needs_db
@pytest.mark.parametrize(
    "query", ["무코스타정", "무코스타정100mg", "노바스크정", "리피토"]
)
def test_real_db_prescription_name_is_not_corrected_in_otc_search(
    db_pool: ConnectionPool, query: str
) -> None:
    data = search(db_pool, query, OTC)
    assert (data.is_corrected, data.results) == (False, [])
    assert search(db_pool, query, ALL).results  # 전체 검색에서는 그 약이 나온다


@needs_db
@pytest.mark.parametrize(
    ("query", "corrected"), [("타이래놀", "타이레놀"), ("게보랜", "게보린")]
)
def test_real_db_otc_typo_is_still_corrected(
    db_pool: ConnectionPool, query: str, corrected: str
) -> None:
    assert search(db_pool, query, OTC).corrected_query == corrected


@needs_db
def test_real_db_type_filter_applies_to_every_step(db_pool: ConnectionPool) -> None:
    # 무코스타정은 전문의약품이다
    assert search(db_pool, "무코스타정", ALL).results[0].etc_otc == "ETC"
    for query in ("무코스타정", "무코스타정999mg", "무꼬스타정"):
        assert all(r.etc_otc == "OTC" for r in search(db_pool, query, OTC, 20).results)


@needs_db
def test_real_db_does_not_push_back_domestic_drug_with_export_name(
    db_pool: ConnectionPool,
) -> None:
    names = [r.item_name for r in search(db_pool, "게보린", ALL).results]
    assert names[0] == "게보린정(수출명:돌로린정)"
    # 같은 '이름으로 시작' 순위 안에서 수출용은 국내 약보다 뒤에 온다
    assert names.index("게보린에스정(수출용)") > names.index(
        "게보린브이정(아세트아미노펜)"
    )

    # 이름이 같으면 국내용이 먼저다 (성분이 서로 다른 약)
    names = [r.item_name for r in search(db_pool, "판피린큐액", ALL).results]
    assert names[:2] == ["판피린큐액", "판피린큐액(수출용)"]


@needs_db
def test_real_db_export_only_pattern_covers_every_spelling(
    db_pool: ConnectionPool,
) -> None:
    with db_pool.connection() as conn:
        rows = conn.execute(
            "SELECT item_name, item_name ~ %s FROM drug WHERE item_name ~ '수\\s*출'",
            (EXPORT_ONLY_PATTERN,),
        ).fetchall()
    assert rows
    for name, is_export_only in rows:
        compact = "".join(name.split())
        assert is_export_only is ("수출용" in compact), name
        if not is_export_only:  # 남은 표기는 모두 다른 이름을 함께 적은 국내 품목이다
            assert "수출명" in compact or "군납명" in compact, name


def test_typo_query_matches_the_schema_index() -> None:
    # 식이 조금만 달라도 PostgreSQL이 인덱스를 쓰지 않는다. 안쪽 정렬에 다른 칸이 붙어도 마찬가지다
    schema = (Path(__file__).parents[2] / "data/schema/schema.sql").read_text("utf-8")
    assert "USING gist (normalize(item_name_norm, NFD) gist_trgm_ops)" in schema
    assert "normalize(d.item_name_norm, NFD) <-> " in TYPO_SQL
    assert "ORDER BY distance\n    LIMIT" in TYPO_SQL


@needs_db
@pytest.mark.parametrize(
    ("query", "corrected", "last"),
    [("택센", "탁센", "맥센정(수출용)"), ("팜피린", "판피린", None)],
)
def test_real_db_typo_correction_keeps_demoted_drugs_last(
    db_pool: ConnectionPool, query: str, corrected: str, last: str | None
) -> None:
    data = search(db_pool, query, OTC, 20)
    assert data.corrected_query == corrected
    assert data.results[0].item_name.startswith(corrected)
    with db_pool.connection() as conn:
        status = dict(
            conn.execute(
                "SELECT item_seq, permit_status FROM drug WHERE item_seq = ANY(%s)",
                ([r.item_seq for r in data.results],),
            ).fetchall()
        )
    demotions = [
        (status[r.item_seq] != "정상", "수출용" in r.item_name) for r in data.results
    ]
    assert demotions == sorted(demotions)
    assert demotions[0] == (False, False)
    if last:
        assert data.results[-1].item_name == last


@needs_db
@pytest.mark.parametrize(
    ("query", "brand"),
    [
        ("콜대웜", "콜대원"),
        ("사라돈", "사리돈"),
        ("화이투밴", "화이투벤"),
        ("임팩타먼", "임팩타민"),
        ("큐아코", "큐어코"),  # 앞부분 비교가 원래 찾던 약을 밀어내지 않는다
        ("벤포엘", "벤포벨"),
    ],
)
def test_real_db_corrects_product_family_name(
    db_pool: ConnectionPool, query: str, brand: str
) -> None:
    data = search(db_pool, query, OTC)
    assert data.corrected_query == brand
    assert data.results[0].item_name.startswith(brand)


@needs_db
def test_real_db_puts_export_and_ended_drugs_last(db_pool: ConnectionPool) -> None:
    names = [r.item_name for r in search(db_pool, "무코스타정", ALL).results]
    assert "수출용" not in names[0]
    assert "수출용" in names[-1]  # 빼지는 않는다

    results = search(db_pool, "가스모틴", ALL, 20).results
    with db_pool.connection() as conn:
        status = dict(
            conn.execute(
                "SELECT item_seq, permit_status FROM drug WHERE item_seq = ANY(%s)",
                ([r.item_seq for r in results],),
            ).fetchall()
        )
    ended = [status[r.item_seq] != "정상" for r in results]
    assert ended == sorted(ended)


@needs_db
def test_real_db_percent_is_literal(db_pool: ConnectionPool) -> None:
    results = search(db_pool, "5%포도당", ALL).results
    assert results and all("5%포도당" in r.item_name for r in results)


@needs_db
def test_real_db_similar_brands_are_all_offered(db_pool: ConnectionPool) -> None:
    names = [r.item_name for r in search(db_pool, "알파쿠", ALL).results]
    for brand in ("알파카", "알파키", "알파코"):
        assert any(name.startswith(brand) for name in names)


@needs_db
@pytest.mark.parametrize("word", ["두통", "감기", "변비", "진통제", "허리통증", "가방"])
def test_real_db_common_words_are_not_corrected(
    db_pool: ConnectionPool, word: str
) -> None:
    data = search(db_pool, word, ALL)
    assert (data.is_corrected, data.results) == (False, [])


@needs_db
@pytest.mark.parametrize("name", ["안정", "무통"])
def test_real_db_drugs_named_like_common_words_are_found(
    db_pool: ConnectionPool, name: str
) -> None:
    assert is_common_word(name)
    data = search(db_pool, name, ALL)
    assert data.is_corrected is False
    assert data.results[0].item_name.startswith(name)


@needs_db
def test_real_db_two_letter_typo_still_offers_the_drug(db_pool: ConnectionPool) -> None:
    # 맥센과 탁센이 같은 점수라 correctedQuery에는 하나만 들어가지만 목록에는 둘 다 나온다
    data = search(db_pool, "택센", OTC)
    assert data.is_corrected is True
    names = [r.item_name for r in data.results]
    for brand in ("맥센", "탁센"):
        assert any(name.startswith(brand) for name in names)
