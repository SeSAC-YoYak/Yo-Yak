"""SAF-02 약 서랍 경고 요약: 지금 먹는 약끼리의 병용금기와 같은 성분 겹침 (#165)

판정은 SAF-01과 같은 함수를 쓴다. 음주 주의는 근거 데이터(drug_caution)가 없어 아직 확인하지 않고
uncheckedChecks로 알린다. 결과는 저장하지 않는다.
"""

import asyncio
import logging
from collections import Counter
from collections.abc import Iterable
from itertools import product

from neo4j import AsyncDriver

from app.retrieval.dur_graph import (
    Contraindication,
    ItemContraindication,
    find_contraindications_by_items,
    find_duplicates,
)
from app.retrieval.safety_data import SafetyDataReader, SafetyItem
from app.schemas.drawer_warnings import (
    AlcoholCautionSummary,
    ContraindicationPair,
    ContraindicationSummary,
    DrawerMedication,
    DrawerWarningsData,
    DrawerWarningsRequest,
    DrawerWarningType,
    DuplicateGroup,
    DuplicateIngredientSummary,
    MedicationName,
    MedicationWarningTypes,
    UncheckedMedication,
)
from app.schemas.safety_check import UncheckedReason
from app.services.personal_caution import DUR_SOURCE
from app.services.safety_check_service import (
    find_unchecked,
    is_mix_satisfied,
    to_graph_item,
    to_reason_text,
)

logger = logging.getLogger(__name__)


class DrawerWarningsService:
    def __init__(self, reader: SafetyDataReader, driver: AsyncDriver) -> None:
        self._reader = reader
        self._driver = driver

    async def summarize(self, request: DrawerWarningsRequest) -> DrawerWarningsData:
        medications = request.medications
        item_seqs = list(dict.fromkeys(m.item_seq for m in medications))
        items, graph = await asyncio.gather(
            asyncio.to_thread(self._reader.load_items, item_seqs),
            find_contraindications_by_items(self._driver, item_seqs),
        )
        unchecked = find_unchecked(item_seqs, items, graph)
        for seq, item in items.items():
            # 약 서랍에는 '이 약은 확인하지 못했다'는 안내 칸이 없어 SAF-01과 달리 여기에 넣는다 (SAF-02 예외 상황)
            if not item.dur_ingredients:
                unchecked.setdefault(seq, UncheckedReason.NO_INGREDIENT_DATA)

        # 확인하지 못한 약이라도 찾은 경고는 SAF-01처럼 보여준다
        groups = find_duplicate_groups(medications, items)
        pairs = await self._find_pairs(medications, graph.contraindications, items)
        unchecked_by_seq = {
            seq: find_unchecked_checks(
                None if seq in unchecked else items[seq], len(medications)
            )
            for seq in item_seqs
        }
        data = DrawerWarningsData(
            duplicate_ingredient=DuplicateIngredientSummary(
                count=len(groups), groups=groups
            ),
            alcohol_caution=AlcoholCautionSummary(count=0, medications=[]),
            contraindication=ContraindicationSummary(count=len(pairs), pairs=pairs),
            by_medication=to_warning_types(
                medications, groups, pairs, unchecked_by_seq
            ),
            unchecked_items=[
                UncheckedMedication(
                    medication_id=m.medication_id,
                    item_seq=m.item_seq,
                    reason=unchecked[m.item_seq],
                )
                for m in medications
                if m.item_seq in unchecked
            ],
            unchecked_checks=[
                t
                for t in DrawerWarningType
                if any(t in checks for checks in unchecked_by_seq.values())
            ],
        )
        # 품목기준코드와 경고 종류는 남기지 않고 개수만 남긴다 (코드 컨벤션 8번)
        logger.info(
            "약 서랍 경고 요약 완료: medicationCount=%d, warningCount=%d, uncheckedCount=%d",
            len(medications),
            len(groups) + len(pairs),
            len(data.unchecked_items),
        )
        return data

    async def _find_pairs(
        self,
        medications: list[DrawerMedication],
        found: Iterable[ItemContraindication],
        items: dict[str, SafetyItem],
    ) -> list[ContraindicationPair]:
        """약 두 개가 한 쌍이다. 규칙이나 성분 쌍이 여러 개여도 하나로 묶고 사유를 모은다."""
        order = list(dict.fromkeys(m.item_seq for m in medications))
        rules: dict[tuple[str, str], list[Contraindication]] = {}
        for c in found:
            if is_mix_satisfied(c, items):
                a, b = sorted((c.item_seq, c.related_item_seq), key=order.index)
                rules.setdefault((a, b), []).append(c.rule)
        remarks = await asyncio.to_thread(
            self._reader.load_remarks,
            sorted({r.rule_id for of_pair in rules.values() for r in of_pair}),
        )
        return [
            ContraindicationPair(
                medication_id_a=a.medication_id,
                item_name_a=items[a.item_seq].item_name,
                medication_id_b=b.medication_id,
                item_name_b=items[b.item_seq].item_name,
                reason=to_reason_text(rules[seqs], remarks),
                source_name=DUR_SOURCE,
            )
            for seqs in sorted(
                rules, key=lambda s: (order.index(s[0]), order.index(s[1]))
            )
            for a, b in product(
                [m for m in medications if m.item_seq == seqs[0]],
                [m for m in medications if m.item_seq == seqs[1]],
            )
        ]


def find_duplicate_groups(
    medications: list[DrawerMedication], items: dict[str, SafetyItem]
) -> list[DuplicateGroup]:
    """겹치는 성분마다 그 성분이 든 약을 모은다. 성분은 D코드로, 이어지지 않은 성분은 M코드로 본다."""
    graph_items = {seq: to_graph_item(item) for seq, item in items.items()}
    seqs_by_code: dict[str, set[str]] = {}
    for pair in find_duplicates(graph_items.values()):
        for code in (*pair.ingredient_codes, *pair.mtral_codes):
            seqs_by_code.setdefault(code, set()).update(
                (pair.item_seq, pair.related_item_seq)
            )
    # 같은 제품을 두 번 등록했으면 모든 성분이 겹친다 (12/24 결정, SAF-01과 같음)
    counts = Counter(m.item_seq for m in medications)
    for seq, item in graph_items.items():
        if counts[seq] > 1:
            for code in item.ingredient_codes | item.unlinked_mtral_codes:
                seqs_by_code.setdefault(code, set()).add(seq)

    groups = []
    for codes in _merge_codes(seqs_by_code, items):
        seqs = set().union(*(seqs_by_code[code] for code in codes))
        # 가장 많은 약에 든 성분 이름을 쓴다. 같으면 SAF-01처럼 코드가 앞선 것
        code = min(codes, key=lambda c: (-len(seqs_by_code[c]), c))
        groups.append(
            DuplicateGroup(
                ingredient_name=_find_name(code, items),
                medications=[
                    MedicationName(
                        medication_id=m.medication_id,
                        item_name=items[m.item_seq].item_name,
                    )
                    for m in medications
                    if m.item_seq in seqs
                ],
            )
        )
    order = {m.medication_id: n for n, m in enumerate(medications)}
    return sorted(
        groups,
        key=lambda g: (order[g.medications[0].medication_id], g.ingredient_name),
    )


def _merge_codes(codes: Iterable[str], items: dict[str, SafetyItem]) -> list[set[str]]:
    """주성분 하나가 여러 D코드와 이어지면(올메사르탄메독소밀 등) 한 성분으로 센다."""
    merged = [{code} for code in codes]
    for item in items.values():
        for ingredient in item.ingredients:
            linked = {d.code for d in ingredient.dur_ingredients}
            same = [group for group in merged if group & linked]
            if len(same) > 1:
                merged = [group for group in merged if not group & linked]
                merged.append(set().union(*same))
    return merged


def _find_name(code: str, items: dict[str, SafetyItem]) -> str:
    for item in items.values():
        if code in item.dur_ingredients:
            return item.dur_ingredients[code].name
        for ingredient in item.ingredients:
            if ingredient.mtral_code == code:
                return ingredient.name
    return code


def to_warning_types(
    medications: list[DrawerMedication],
    groups: list[DuplicateGroup],
    pairs: list[ContraindicationPair],
    unchecked_by_seq: dict[str, list[DrawerWarningType]],
) -> list[MedicationWarningTypes]:
    ids = {
        DrawerWarningType.DUPLICATE_INGREDIENT: {
            m.medication_id for group in groups for m in group.medications
        },
        DrawerWarningType.CONTRAINDICATION: {
            i for pair in pairs for i in (pair.medication_id_a, pair.medication_id_b)
        },
    }
    return [
        MedicationWarningTypes(
            medication_id=m.medication_id,
            warning_types=[
                t for t in DrawerWarningType if m.medication_id in ids.get(t, ())
            ],
            unchecked_checks=unchecked_by_seq[m.item_seq],
        )
        for m in medications
    ]


def find_unchecked_checks(
    item: SafetyItem | None, medication_count: int
) -> list[DrawerWarningType]:
    """약 하나에서 모두 확인하지는 못한 항목.

    None은 uncheckedItems에 든 약이다. 성분을 확인하지 못한 것은 거기서 알리므로 넣지 않는다.
    """
    unchecked = {DrawerWarningType.ALCOHOL}
    if item is not None and item.unlinked_names:
        unchecked.add(DrawerWarningType.CONTRAINDICATION)
        # 같은 성분이라도 한쪽 M코드가 DUR과 이어지지 않으면 겹침을 찾지 못한다 (리나글립틴 등)
        if medication_count > 1:
            unchecked.add(DrawerWarningType.DUPLICATE_INGREDIENT)
    return [t for t in DrawerWarningType if t in unchecked]
