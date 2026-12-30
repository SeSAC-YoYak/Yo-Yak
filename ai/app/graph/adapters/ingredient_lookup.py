"""DRG-01 성분 조회(DrugInfoService)를 상담 그래프의 IngredientFinder로 감싼다.

상담은 같은 서버 안이라 /ai/v1/drugs/{itemSeq}를 HTTP로 부르지 않고 서비스를 바로 부른다
"""

import asyncio
from collections.abc import Callable, Iterable

from app.core.exceptions import AppException, ErrorCode
from app.graph.adapters.base import IngredientAmount
from app.schemas.drug_info import DrugField, DrugIngredientAmount
from app.services.drug_info_service import DrugInfoService

INGREDIENTS_ONLY = frozenset({DrugField.INGREDIENTS})


class ServiceIngredientFinder:
    """DB 실패는 DependencyUnavailableError로 올라가고, 상담은 503으로 끝난다.

    서비스는 조회할 때 만든다. 미리 만들면 DB가 없을 때 성분이 필요 없는 119 안내까지 503이 된다.
    """

    def __init__(self, create_service: Callable[[], DrugInfoService]) -> None:
        self._create_service = create_service

    async def find(self, item_seqs: list[str]) -> dict[str, list[IngredientAmount]]:
        if not item_seqs:
            return {}
        service = self._create_service()
        # 증상 문의는 20개까지 온다. 하나씩 기다리면 약 0.4초, 함께 부르면 약 0.16초 (12/30 로컬 DB)
        found = await asyncio.gather(*(_load(service, s) for s in item_seqs))
        by_seq = {s: rows for s, rows in zip(item_seqs, found, strict=True) if rows}
        codes = to_group_codes(i.dur_codes for rows in by_seq.values() for i in rows)
        return {
            item_seq: [_to_amount(row, codes) for row in rows]
            for item_seq, rows in by_seq.items()
        }


async def _load(service: DrugInfoService, item_seq: str) -> list[DrugIngredientAmount]:
    """DB에 없는 약은 성분 정보가 없는 약처럼 빈 리스트. 그 밖의 오류는 그대로 올린다"""
    try:
        data = await service.get_info(item_seq, INGREDIENTS_ONLY)
    except AppException as exc:
        if exc.error_code != ErrorCode.DRUG_NOT_FOUND:
            raise
        return []
    return data.ingredients or []


def to_group_codes(dur_codes: Iterable[Iterable[str]]) -> dict[str, str]:
    """D코드 → 같은 성분끼리 함께 쓸 대표 D코드.

    D코드가 하나라도 겹치면 같은 성분이다 (DRG-01 12/29). D코드가 두 개인 성분이 있어
    첫 번째만 쓰면 {올메사르탄메독소밀, 올메사르탄}과 {올메사르탄}이 묶이지 않는다
    """
    groups: list[set[str]] = []
    for codes in dur_codes:
        merged = set(codes)
        rest = []
        for group in groups:
            if group & merged:
                merged |= group
            else:
                rest.append(group)
        groups = [*rest, merged]
    return {code: min(group) for group in groups for code in group}


def _to_amount(
    row: DrugIngredientAmount, group_codes: dict[str, str]
) -> IngredientAmount:
    return IngredientAmount(
        # D코드가 이어지지 않은 성분은 M코드가 같을 때만 묶인다
        ingredient_code=(
            group_codes[row.dur_codes[0]] if row.dur_codes else row.mtral_code
        ),
        ingredient_name=row.ingredient_name,
        active_amount=row.active_amount,
        salt_amount=row.salt_amount,
        unit=row.unit,
        per_amount=row.per_amount,
        per_unit=row.per_unit,
    )
