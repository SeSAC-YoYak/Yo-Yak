"""약 단위 그래프 조회(app/retrieval/dur_graph.py, #51, #102). 실제 Neo4j 없이 가짜 드라이버로 돈다.

품목기준코드는 가상 값이고, 성분 코드·규칙은 실제 데이터 값이다.
- D000109 피오글리타존: 염산피오글리타존(M092005)과 피오글리타존염산염(M235069)이 같은 D코드로 이어진다
- 규칙 4704: 이트라코나졸(D000762) → 심바스타틴(D000027), 조건 없음
"""

import asyncio
from typing import Any

import pytest
from neo4j import Query, RoutingControl
from neo4j.exceptions import ServiceUnavailable

from app.core.exceptions import DependencyUnavailableError
from app.retrieval.dur_graph import (
    FIND_ITEM_CONTRAINDICATIONS_QUERY,
    ITEM_INGREDIENTS_QUERY,
    QUERY_TIMEOUT_SECONDS,
    WARM_UP_ITEM_COUNTS,
    DuplicateIngredient,
    IngredientLink,
    ItemIngredients,
    ItemPermitStatus,
    UncheckedItem,
    find_contraindications_by_items,
    find_duplicate_ingredients,
    find_duplicates,
    warm_up_graph,
)


def make_item(
    item_seq: str,
    mtral_codes: list[str],
    ingredients: list[dict[str, Any]] | None = None,
    item_name: str | None = None,
    permit_status: str | None = "정상",
) -> dict[str, Any]:
    """ITEM_INGREDIENTS_QUERY 결과 한 행."""
    return {
        "itemSeq": item_seq,
        "itemName": item_name or f"약{item_seq[-1]}",
        "permitStatus": permit_status,
        "mtralCodes": mtral_codes,
        "ingredients": ingredients or [],
    }


PIOGLITAZONE_A = make_item(
    "900000001",
    ["M092005"],
    [{"code": "D000109", "name": "피오글리타존", "mtralCodes": ["M092005"]}],
)
# 복합제: 피오글리타존(다른 염 M코드) + DUR 성분과 이어지지 않는 M코드
PIOGLITAZONE_B = make_item(
    "900000002",
    ["M235069", "M999001"],
    [{"code": "D000109", "name": "피오글리타존", "mtralCodes": ["M235069"]}],
)
# DUR 성분과 이어지지 않는 M코드만 있는 약 둘
UNLINKED_A = make_item("900000003", ["M999001"])
UNLINKED_B = make_item("900000004", ["M999001", "M999002"])
NO_INGREDIENT = make_item("900000005", [])

ITRACONAZOLE = make_item(
    "900000006",
    ["M000762"],
    [{"code": "D000762", "name": "이트라코나졸", "mtralCodes": ["M000762"]}],
)
SIMVASTATIN = make_item(
    "900000007",
    ["M000027"],
    [{"code": "D000027", "name": "심바스타틴", "mtralCodes": ["M000027"]}],
)
RULE_4704_ROW = {
    "itemSeq": "900000006",
    "itemName": "약6",
    "relatedItemSeq": "900000007",
    "relatedItemName": "약7",
    "ruleId": 4704,
    "ingredientCode": "D000762",
    "ingredientName": "이트라코나졸",
    "partnerCode": "D000027",
    "partnerName": "심바스타틴",
    "selfMix": [],
    "partnerMix": [],
    "prohibitContent": "횡문근융해증",
}


class FakeDriver:
    """쿼리 문장마다 정해 둔 결과를 돌려준다. items는 그래프에 있는 약 행이다."""

    def __init__(
        self,
        items: list[dict[str, Any]] | None = None,
        rules: list[dict[str, Any]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.items = items or []
        self.rules = rules or []
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def execute_query(
        self, query: Query, parameters: dict, **kwargs: Any
    ) -> tuple:
        self.calls.append({"query": query, "parameters": parameters, **kwargs})
        if self.error is not None:
            raise self.error
        if query.text == ITEM_INGREDIENTS_QUERY:
            wanted = set(parameters["itemSeqs"])
            return [row for row in self.items if row["itemSeq"] in wanted], None, []
        if query.text == FIND_ITEM_CONTRAINDICATIONS_QUERY:
            return self.rules, None, []
        raise AssertionError(f"예상하지 못한 쿼리: {query.text}")

    @property
    def queries(self) -> list[str]:
        return [call["query"].text for call in self.calls]


def to_items(*rows: dict[str, Any]) -> list[ItemIngredients]:
    return [
        ItemIngredients(
            item_seq=row["itemSeq"],
            item_name=row["itemName"],
            mtral_codes=tuple(row["mtralCodes"]),
            ingredients=tuple(
                IngredientLink(link["code"], link["name"], tuple(link["mtralCodes"]))
                for link in row["ingredients"]
            ),
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# 같은 성분 중복 판정 (순수 함수)
# ---------------------------------------------------------------------------
def test_duplicate_by_dur_code_even_when_salt_differs() -> None:
    # M코드는 겹치지 않지만 같은 D코드 → 같은 성분 (12/22 로컬 실측: 액타존정 · 듀글로우정)
    (dup,) = find_duplicates(to_items(PIOGLITAZONE_A, PIOGLITAZONE_B))
    assert dup == DuplicateIngredient(
        item_seq="900000001",
        item_name="약1",
        related_item_seq="900000002",
        related_item_name="약2",
        ingredient_codes=("D000109",),
        ingredient_names=("피오글리타존",),
        mtral_codes=(),
    )


def test_duplicate_by_mtral_code_when_no_dur_code() -> None:
    (dup,) = find_duplicates(to_items(UNLINKED_A, UNLINKED_B))
    assert dup.ingredient_codes == ()
    assert dup.mtral_codes == ("M999001",)


def test_linked_and_unlinked_overlap_reported_together() -> None:
    # B는 D코드 성분과 D코드 없는 M코드를 함께 갖고, C는 D코드 없는 M코드만 갖는다
    dups = find_duplicates(to_items(PIOGLITAZONE_B, UNLINKED_A))
    assert [(d.item_seq, d.related_item_seq, d.mtral_codes) for d in dups] == [
        ("900000002", "900000003", ("M999001",))
    ]


def test_no_duplicate_when_nothing_shared() -> None:
    assert find_duplicates(to_items(ITRACONAZOLE, SIMVASTATIN)) == ()


def test_mtral_code_linked_to_dur_code_is_not_counted_twice() -> None:
    # 같은 M코드를 가진 두 약: D코드 비교에서 잡히고 M코드 쪽에는 나오지 않는다
    twin = make_item(
        "900000009",
        ["M092005"],
        [{"code": "D000109", "name": "피오글리타존", "mtralCodes": ["M092005"]}],
    )
    (dup,) = find_duplicates(to_items(PIOGLITAZONE_A, twin))
    assert (dup.ingredient_codes, dup.mtral_codes) == (("D000109",), ())


def test_pairs_are_ordered_by_item_seq() -> None:
    dups = find_duplicates(to_items(PIOGLITAZONE_B, PIOGLITAZONE_A))
    assert [(d.item_seq, d.related_item_seq) for d in dups] == [
        ("900000001", "900000002")
    ]


# ---------------------------------------------------------------------------
# find_duplicate_ingredients
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_duplicate_lookup_reports_unchecked_items() -> None:
    driver = FakeDriver([PIOGLITAZONE_A, PIOGLITAZONE_B, NO_INGREDIENT])
    result = await find_duplicate_ingredients(
        driver,  # type: ignore[arg-type]
        ["900000001", "900000002", "900000005", "999999999"],
    )
    assert [(d.item_seq, d.related_item_seq) for d in result.duplicates] == [
        ("900000001", "900000002")
    ]
    assert result.unchecked == (
        UncheckedItem("900000005", "NO_INGREDIENT_DATA"),
        UncheckedItem("999999999", "DRUG_NOT_FOUND"),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("seqs", [[], ["900000001"], ["900000001", "900000001"]])
async def test_duplicate_lookup_skips_fewer_than_two_items(seqs: list[str]) -> None:
    driver = FakeDriver([PIOGLITAZONE_A])
    result = await find_duplicate_ingredients(driver, seqs)  # type: ignore[arg-type]
    assert result.duplicates == () and result.unchecked == ()
    assert driver.calls == []


# ---------------------------------------------------------------------------
# find_contraindications_by_items
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_item_contraindication_keeps_items_and_rule_direction() -> None:
    driver = FakeDriver([ITRACONAZOLE, SIMVASTATIN], [RULE_4704_ROW])
    result = await find_contraindications_by_items(
        driver,  # type: ignore[arg-type]
        ["900000007", "900000006"],
    )
    (found,) = result.contraindications
    assert (found.item_seq, found.related_item_seq) == ("900000006", "900000007")
    assert (found.rule.ingredient_code, found.rule.partner_code) == (
        "D000762",
        "D000027",
    )
    assert found.rule.prohibit_content == "횡문근융해증"
    assert result.unchecked == ()


@pytest.mark.asyncio
async def test_item_contraindication_sends_only_checked_items() -> None:
    driver = FakeDriver([ITRACONAZOLE, SIMVASTATIN, NO_INGREDIENT], [RULE_4704_ROW])
    result = await find_contraindications_by_items(
        driver,  # type: ignore[arg-type]
        ["900000006", "900000007", "900000005", "999999999"],
    )
    assert driver.queries == [ITEM_INGREDIENTS_QUERY, FIND_ITEM_CONTRAINDICATIONS_QUERY]
    assert driver.calls[1]["parameters"] == {"itemSeqs": ["900000006", "900000007"]}
    assert [u.reason for u in result.unchecked] == [
        "NO_INGREDIENT_DATA",
        "DRUG_NOT_FOUND",
    ]
    for call in driver.calls:
        assert call["routing_"] == RoutingControl.READ
        assert call["query"].timeout == QUERY_TIMEOUT_SECONDS


@pytest.mark.asyncio
async def test_item_contraindication_skips_rule_query_when_one_item_left() -> None:
    driver = FakeDriver([ITRACONAZOLE], [RULE_4704_ROW])
    result = await find_contraindications_by_items(
        driver,  # type: ignore[arg-type]
        ["900000006", "999999999"],
    )
    assert driver.queries == [ITEM_INGREDIENTS_QUERY]
    assert result.contraindications == ()
    assert result.unchecked == (UncheckedItem("999999999", "DRUG_NOT_FOUND"),)


def test_item_contraindication_query_excludes_same_item() -> None:
    # 같은 약 안의 성분끼리는 경고하지 않는다 (12/22)
    assert "da <> db" in FIND_ITEM_CONTRAINDICATIONS_QUERY


@pytest.mark.asyncio
async def test_item_lookup_failure_is_dependency_unavailable(caplog) -> None:
    driver = FakeDriver(error=ServiceUnavailable("down"))
    with pytest.raises(DependencyUnavailableError) as raised:
        await find_contraindications_by_items(
            driver,  # type: ignore[arg-type]
            ["900000006", "900000007"],
        )
    assert raised.value.dependency == "neo4j"
    assert "900000006" not in caplog.text  # 품목기준코드는 로그에 남기지 않는다


@pytest.mark.asyncio
async def test_unchecked_log_has_counts_only(caplog) -> None:
    caplog.set_level("INFO")
    driver = FakeDriver([PIOGLITAZONE_A])
    await find_duplicate_ingredients(
        driver,  # type: ignore[arg-type]
        ["900000001", "999999999"],
    )
    assert "uncheckedCount=1" in caplog.text
    assert "999999999" not in caplog.text


# ---------------------------------------------------------------------------
# 허가가 끝난 약 (#102)
# ---------------------------------------------------------------------------
WITHDRAWN_ITRACONAZOLE = ITRACONAZOLE | {"permitStatus": "취하"}


@pytest.mark.asyncio
async def test_withdrawn_item_is_checked_and_reports_permit_status() -> None:
    driver = FakeDriver([SIMVASTATIN, WITHDRAWN_ITRACONAZOLE], [RULE_4704_ROW])
    result = await find_contraindications_by_items(
        driver,  # type: ignore[arg-type]
        ["900000006", "900000007"],
    )
    assert len(result.contraindications) == 1
    assert result.unchecked == ()
    assert result.permit_statuses == (
        ItemPermitStatus("900000006", "취하"),
        ItemPermitStatus("900000007", "정상"),
    )


@pytest.mark.asyncio
async def test_permit_status_kept_when_only_one_item_is_checked() -> None:
    # 성분 행이 없는 약도 허가 상태는 알려 준다. DB에 없는 약은 허가 상태도 없다
    expired = NO_INGREDIENT | {"permitStatus": "유효기간만료"}
    driver = FakeDriver([expired, WITHDRAWN_ITRACONAZOLE])
    result = await find_contraindications_by_items(
        driver,  # type: ignore[arg-type]
        ["900000005", "900000006", "999999999"],
    )
    assert result.unchecked == (
        UncheckedItem("900000005", "NO_INGREDIENT_DATA"),
        UncheckedItem("999999999", "DRUG_NOT_FOUND"),
    )
    assert result.permit_statuses == (
        ItemPermitStatus("900000005", "유효기간만료"),
        ItemPermitStatus("900000006", "취하"),
    )


@pytest.mark.asyncio
async def test_duplicate_lookup_reports_permit_status() -> None:
    withdrawn = PIOGLITAZONE_A | {"permitStatus": "취하"}
    driver = FakeDriver([withdrawn, PIOGLITAZONE_B])
    result = await find_duplicate_ingredients(
        driver,  # type: ignore[arg-type]
        ["900000001", "900000002"],
    )
    assert len(result.duplicates) == 1
    assert result.permit_statuses == (
        ItemPermitStatus("900000001", "취하"),
        ItemPermitStatus("900000002", "정상"),
    )


# --- 서버 시작 때 미리 조회 (#86) ---
def test_warm_up_runs_item_queries_and_retries_until_neo4j_is_ready() -> None:
    class LateDriver(FakeDriver):
        async def execute_query(
            self, query: Query, parameters: dict, **kwargs: Any
        ) -> tuple:
            self.error = None if self.calls else ServiceUnavailable("secret")
            return await super().execute_query(query, parameters, **kwargs)

    driver = LateDriver()
    asyncio.run(warm_up_graph(driver, retry_seconds=0))  # type: ignore[arg-type]
    assert driver.queries == [
        ITEM_INGREDIENTS_QUERY,  # 연결 실패
        *[ITEM_INGREDIENTS_QUERY] * 2,
        *[FIND_ITEM_CONTRAINDICATIONS_QUERY] * 2,
    ]
    counts = [len(c["parameters"]["itemSeqs"]) for c in driver.calls[1:]]
    assert counts == [*WARM_UP_ITEM_COUNTS] * 2
    assert all(c["query"].timeout > QUERY_TIMEOUT_SECONDS for c in driver.calls)
