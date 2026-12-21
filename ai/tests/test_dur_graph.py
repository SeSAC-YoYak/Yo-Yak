"""병용금기 그래프 조회(app/retrieval/dur_graph.py). 실제 Neo4j 없이 가짜 드라이버로 돈다.

예시 규칙은 실제 데이터 값이다.
- 4704: 이트라코나졸(D000762) → 심바스타틴(D000027), 조건 없음, 횡문근융해증
- 4710: 에르고타민(D000747) → 수마트립탄(D000650), 에르고타민이 D001266과 함께 든 복합제일 때
"""

from typing import Any

import pytest
from neo4j import Query, RoutingControl
from neo4j.exceptions import ServiceUnavailable, SessionExpired

from app.core.exceptions import DependencyUnavailableError
from app.retrieval.dur_graph import (
    QUERY_TIMEOUT_SECONDS,
    Contraindication,
    find_contraindications,
)

RULE_4704 = {
    "ruleId": 4704,
    "ingredientCode": "D000762",
    "ingredientName": "이트라코나졸",
    "partnerCode": "D000027",
    "partnerName": "심바스타틴",
    "selfMix": [],
    "partnerMix": [],
    "prohibitContent": "횡문근융해증",
}
RULE_4710 = {
    "ruleId": 4710,
    "ingredientCode": "D000747",
    "ingredientName": "에르고타민",
    "partnerCode": "D000650",
    "partnerName": "수마트립탄",
    "selfMix": ["D001266"],
    "partnerMix": [],
    "prohibitContent": "혈압상승 및 맥각독성(말초혈관수축증가) 위험",
}


class FakeDriver:
    """execute_query 호출을 기록하고 정해 둔 결과(dict 목록)나 예외를 돌려준다."""

    def __init__(
        self, records: list[dict] | None = None, error: Exception | None = None
    ) -> None:
        self.records = records or []
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def execute_query(
        self, query: Query, parameters: dict, **kwargs: Any
    ) -> tuple:
        self.calls.append({"query": query, "parameters": parameters, **kwargs})
        if self.error is not None:
            raise self.error
        return self.records, None, list(self.records[0]) if self.records else []


@pytest.mark.asyncio
async def test_finds_rule_with_original_direction() -> None:
    driver = FakeDriver([RULE_4704])
    result = await find_contraindications(driver, ["D000027", "D000762"])  # type: ignore[arg-type]
    assert result == (
        Contraindication(
            rule_id=4704,
            ingredient_code="D000762",
            ingredient_name="이트라코나졸",
            partner_code="D000027",
            partner_name="심바스타틴",
            self_mix=(),
            partner_mix=(),
            prohibit_content="횡문근융해증",
        ),
    )
    assert not result[0].is_conditional


@pytest.mark.asyncio
async def test_keeps_mix_condition() -> None:
    driver = FakeDriver([RULE_4710])
    (rule,) = await find_contraindications(driver, ["D000747", "D000650"])  # type: ignore[arg-type]
    assert rule.self_mix == ("D001266",)
    assert rule.partner_mix == ()
    assert rule.is_conditional


@pytest.mark.asyncio
async def test_missing_mix_and_reason_are_treated_as_empty() -> None:
    record = {**RULE_4704, "selfMix": None, "partnerMix": None, "prohibitContent": None}
    (rule,) = await find_contraindications(FakeDriver([record]), ["D000762", "D000027"])  # type: ignore[arg-type]
    assert (rule.self_mix, rule.partner_mix, rule.prohibit_content) == ((), (), None)


@pytest.mark.asyncio
async def test_sends_unique_codes_as_read_query_with_timeout() -> None:
    driver = FakeDriver([])
    await find_contraindications(driver, ["D000762", "D000027", "D000762"])  # type: ignore[arg-type]
    (call,) = driver.calls
    assert call["parameters"] == {"codes": ["D000027", "D000762"]}
    assert call["routing_"] == RoutingControl.READ
    assert call["query"].timeout == QUERY_TIMEOUT_SECONDS


@pytest.mark.asyncio
@pytest.mark.parametrize("codes", [[], ["D000762"], ["D000762", "D000762"]])
async def test_less_than_two_codes_skips_query(codes: list[str]) -> None:
    driver = FakeDriver([RULE_4704])
    assert await find_contraindications(driver, codes) == ()  # type: ignore[arg-type]
    assert driver.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [ServiceUnavailable("down"), SessionExpired("gone"), OSError("refused")]
)
async def test_neo4j_failure_is_dependency_unavailable(
    error: Exception, caplog
) -> None:
    driver = FakeDriver(error=error)
    with pytest.raises(DependencyUnavailableError) as raised:
        await find_contraindications(driver, ["D000762", "D000027"])  # type: ignore[arg-type]
    assert raised.value.dependency == "neo4j"
    assert "D000762" not in caplog.text  # 성분 코드는 로그에 남기지 않는다
