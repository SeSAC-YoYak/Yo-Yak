"""SAF-01 등록 전 안전 확인: 병용금기, 같은 성분 중복, 약 알레르기 (#86), 연령·노인·임부 주의 (#149)

등록하려는 약(후보)을 지금 먹는 약, 함께 보낸 다른 후보, 건강 정보와 대조한다.
결과는 참고 정보이고 저장하지 않는다. 지금 먹는 약끼리의 경고는 SAF-02가 맡는다.
"""

import asyncio
import logging
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime
from zoneinfo import ZoneInfo

from neo4j import AsyncDriver

from app.retrieval.dur_graph import (
    Contraindication,
    IngredientLink,
    ItemContraindication,
    ItemContraindicationResult,
    ItemIngredients,
    find_contraindications_by_items,
    find_duplicates,
)
from app.retrieval.safety_data import RuleRemark, SafetyDataReader, SafetyItem
from app.schemas.chat import DrugAllergy, Profile
from app.schemas.safety_check import (
    EvidenceSourceType,
    NoticeType,
    SafetyCheckData,
    SafetyCheckRequest,
    SafetyCheckResult,
    SafetyCheckType,
    SafetyNotice,
    SafetyWarning,
    UncheckedItem,
    UncheckedReason,
    WarningEvidence,
    WarningType,
)
from app.services.dur_mix import to_linked_codes
from app.services.personal_caution import (
    DUR_SOURCE,
    find_cautions,
    find_needed_checks,
    is_elderly,
)

logger = logging.getLogger(__name__)

KST = ZoneInfo("Asia/Seoul")

PERMIT_SOURCE = "식약처 의약품 제품 허가정보"

# allergy_chips.csv: 페니실린계(J01C)는 교차 반응이 있는 세팔로스포린계(J01D)도 주의한다 (12/11 결정)
CROSS_REACTIVE_ATC = {"J01C": ("J01D",)}


PERMIT_ENDED_MESSAGE = "지금은 허가가 끝난 약이에요. 약사에게 확인하세요."
# 성분이 하나도 DUR과 이어지지 않은 약. '일부 성분'이라고 하면 나머지는 확인한 것처럼 읽힌다
UNLINKED_MESSAGE = (
    "이 약은 함께 먹으면 안 되는 약이 있는지 확인하지 못했어요. 약사에게 확인하세요."
)
# SAF-01 noticeType 표: 이름이 4개 이상이면 3개만 쓰고 '외 N개'
MAX_NOTICE_NAMES = 3

Warnings = dict[str, list[SafetyWarning]]


class SafetyCheckService:
    def __init__(self, reader: SafetyDataReader, driver: AsyncDriver) -> None:
        self._reader = reader
        self._driver = driver

    async def check(self, request: SafetyCheckRequest) -> SafetyCheckData:
        checks = request.requested_checks
        candidates = list(dict.fromkeys(request.candidate_item_seqs))
        item_seqs = list(dict.fromkeys([*candidates, *request.current_item_seqs]))

        items, contraindications = await asyncio.gather(
            asyncio.to_thread(self._reader.load_items, item_seqs),
            self._find_contraindications(item_seqs, checks),
        )
        unchecked = find_unchecked(item_seqs, items, contraindications)
        # 확인하지 못한 약은 uncheckedItems로, 후보는 자기 안내로 알리므로 뺀다
        partial_current = [
            items[seq]
            for seq in item_seqs
            if seq not in candidates
            and seq not in unchecked
            and items[seq].unlinked_names
        ]

        warnings: Warnings = {seq: [] for seq in candidates}
        if SafetyCheckType.CONTRAINDICATION in checks:
            await self._add_contraindications(
                warnings, contraindications.contraindications, items
            )
        if SafetyCheckType.DUPLICATE_INGREDIENT in checks:
            add_duplicates(warnings, items, request)
        if SafetyCheckType.ALLERGY in checks:
            await self._add_allergies(warnings, items, request.profile.drug_allergies)
        await self._add_cautions(warnings, items, request.profile, checks)

        data = SafetyCheckData(
            has_warning=any(warnings.values()),
            results=[
                SafetyCheckResult(
                    item_seq=seq,
                    item_name=items[seq].item_name if seq in items else None,
                    checked=seq not in unchecked,
                    warnings=warnings[seq],
                    notices=find_notices(
                        items.get(seq), seq in unchecked, partial_current
                    ),
                )
                for seq in candidates
            ],
            unchecked_items=[
                UncheckedItem(item_seq=seq, reason=reason)
                for seq, reason in unchecked.items()
            ],
            unchecked_checks=find_unchecked_checks(
                checks,
                request.profile,
                [items[seq] for seq in candidates if seq in items],
            ),
        )
        # 건강 정보와 이어질 수 있는 경고 종류·품목기준코드는 남기지 않고 개수만 남긴다 (코드 컨벤션 8번)
        logger.info(
            "안전 확인 완료: candidateCount=%d, currentCount=%d, warningCount=%d, "
            "uncheckedCount=%d",
            len(candidates),
            len(request.current_item_seqs),
            sum(map(len, warnings.values())),
            len(unchecked),
        )
        return data

    async def _find_contraindications(
        self, item_seqs: list[str], checks: frozenset[SafetyCheckType]
    ) -> ItemContraindicationResult:
        if SafetyCheckType.CONTRAINDICATION not in checks:
            return ItemContraindicationResult()
        return await find_contraindications_by_items(self._driver, item_seqs)

    async def _add_contraindications(
        self,
        warnings: Warnings,
        found: Iterable[ItemContraindication],
        items: dict[str, SafetyItem],
    ) -> None:
        """규칙은 한 방향으로만 나오므로 두 약 가운데 후보인 쪽마다 경고를 붙인다."""
        applied = [
            c
            for c in found
            if (c.item_seq in warnings or c.related_item_seq in warnings)
            and is_mix_satisfied(c, items)
        ]
        remarks = await asyncio.to_thread(
            self._reader.load_remarks, sorted({c.rule.rule_id for c in applied})
        )
        grouped: dict[tuple[str, str, frozenset[str]], list[Contraindication]] = {}
        for c in applied:
            pair = frozenset({c.rule.ingredient_code, c.rule.partner_code})
            for seq, related in (
                (c.item_seq, c.related_item_seq),
                (c.related_item_seq, c.item_seq),
            ):
                if seq in warnings:
                    grouped.setdefault((seq, related, pair), []).append(c.rule)
        for (seq, related, _), rules in grouped.items():
            warnings[seq].append(to_contraindication(items[related], rules, remarks))

    async def _add_allergies(
        self,
        warnings: Warnings,
        items: dict[str, SafetyItem],
        allergies: list[DrugAllergy],
    ) -> None:
        codes = sorted({a.ingredient_code for a in allergies if a.ingredient_code})
        series = await asyncio.to_thread(self._reader.load_series, codes)
        for seq, found in warnings.items():
            if seq not in items:
                continue
            ingredient_warnings, class_warnings = [], []
            for allergy in allergies:
                warning = find_allergy(items[seq], allergy, series)
                if warning is None:
                    continue
                if warning.warning_type is WarningType.ALLERGY_INGREDIENT:
                    ingredient_warnings.append(warning)
                else:
                    class_warnings.append(warning)
            found += ingredient_warnings + class_warnings

    async def _add_cautions(
        self,
        warnings: Warnings,
        items: dict[str, SafetyItem],
        profile: Profile,
        checks: frozenset[SafetyCheckType],
    ) -> None:
        today = datetime.now(KST).date()
        needed = find_needed_checks(checks, profile, today)
        if not needed:
            return
        found = [items[seq] for seq in warnings if seq in items]
        codes = sorted({code for item in found for code in item.dur_ingredients})
        rules = await asyncio.to_thread(self._reader.load_cautions, codes)
        for item in found:
            warnings[item.item_seq] += find_cautions(
                item, rules, needed, profile.birth_date, today
            )


def find_unchecked(
    item_seqs: list[str],
    items: dict[str, SafetyItem],
    graph: ItemContraindicationResult,
) -> dict[str, UncheckedReason]:
    """확인하지 못한 약. 하나라도 있으면 메인 서버가 등록을 막는다 (REG-07).

    지금 먹는 약도 넣는다. 그 약과의 병용금기를 확인하지 못했기 때문이다.
    성분 정보가 없는 약과 보류한 성분이 든 약만 막는다. DUR 성분과 이어지지 않은 약은 등록을
    허용하고 notices로 안내한다 (12/28 결정).
    """
    # 그래프 적재가 DB보다 늦으면 DB에는 있는 약이 그래프에 없다. '금기 없음'으로 넘기지 않는다
    missing_in_graph = {item.item_seq for item in graph.unchecked}
    unchecked: dict[str, UncheckedReason] = {}
    for seq in item_seqs:
        item = items.get(seq)
        if item is None:
            unchecked[seq] = UncheckedReason.DRUG_NOT_FOUND
        elif (
            not item.ingredients
            or item.has_pending_ingredient
            or seq in missing_in_graph
        ):
            unchecked[seq] = UncheckedReason.NO_INGREDIENT_DATA
    return unchecked


def find_unchecked_checks(
    checks: frozenset[SafetyCheckType],
    profile: Profile,
    candidates: list[SafetyItem],
    today: date | None = None,
) -> list[SafetyCheckType]:
    """요청했고 이 사용자에게 필요한데 확인하지 못한 항목. 해당 없는 항목(임신 아님 등)은 넣지 않는다."""
    # 항생제·조영제 알레르기는 제품 ATC로만 본다. ATC가 없는 약은 확인하지 못한 것이다
    is_atc_missing = any(not item.atc_code for item in candidates)
    # 소염진통제 알레르기와 연령·노인·임부 주의는 DUR 성분으로 본다. 이어지지 않은 성분은 확인하지 못한 것이다
    is_dur_missing = any(item.unlinked_names for item in candidates)
    age = profile.age_on(today or datetime.now(KST).date())
    needed = {
        SafetyCheckType.ALLERGY: any(
            (not a.ingredient_code and not a.atc_code)
            or (bool(a.atc_code) and is_atc_missing)
            or (bool(a.ingredient_code) and is_dur_missing)
            for a in profile.drug_allergies
        ),
        SafetyCheckType.DISEASE: bool(profile.disease_codes),
        SafetyCheckType.AGE: age is None or is_dur_missing,
        SafetyCheckType.ELDERLY: age is None or (is_elderly(age) and is_dur_missing),
        SafetyCheckType.PREGNANCY: bool(profile.is_pregnant) and is_dur_missing,
        SafetyCheckType.LACTATION: bool(profile.is_lactating),
    }
    return [c for c in SafetyCheckType if c in checks and needed.get(c, False)]


def find_notices(
    item: SafetyItem | None,
    is_unchecked: bool,
    partial_current: list[SafetyItem],
) -> list[SafetyNotice]:
    if item is None:
        return []
    notices = []
    names = item.unlinked_names
    # 확인하지 못한 약은 uncheckedItems로 따로 안내한다
    if names and not is_unchecked:
        notices.append(
            SafetyNotice(
                notice_type=NoticeType.PARTIALLY_CHECKED,
                message=to_partial_message(names, bool(item.dur_ingredients)),
                ingredient_names=names,
            )
        )
    if item.is_permit_ended:
        notices.append(
            SafetyNotice(
                notice_type=NoticeType.PERMIT_ENDED, message=PERMIT_ENDED_MESSAGE
            )
        )
    # 이 약의 성분이 하나도 이어지지 않았으면 위의 '이 약은 ~' 안내가 모든 약에 대한 것이라 겹친다
    if partial_current and item.dur_ingredients and not is_unchecked:
        names = shorten_names([current.item_name for current in partial_current])
        notices.append(
            SafetyNotice(
                notice_type=NoticeType.CURRENT_DRUG_PARTIALLY_CHECKED,
                message=(
                    f"지금 드시는 약({names})과 함께 먹으면 안 되는지 "
                    "모두 확인하지는 못했어요. 약사에게 확인하세요."
                ),
            )
        )
    return notices


def shorten_names(names: list[str]) -> str:
    shown = ", ".join(names[:MAX_NOTICE_NAMES])
    if len(names) > MAX_NOTICE_NAMES:
        shown += f" 외 {len(names) - MAX_NOTICE_NAMES}개"
    return shown


def to_partial_message(names: list[str], has_checked_ingredient: bool) -> str:
    if not has_checked_ingredient:
        return UNLINKED_MESSAGE
    return (
        f"일부 성분({shorten_names(names)})은 함께 먹으면 안 되는 약이 있는지 "
        "확인하지 못했어요. 약사에게 확인하세요."
    )


def is_mix_satisfied(found: ItemContraindication, items: dict[str, SafetyItem]) -> bool:
    """복합제 조건이 붙은 규칙은 약에 그 성분들이 모두 함께 들어 있을 때만 병용금기다."""
    if found.item_seq not in items or found.related_item_seq not in items:
        return False
    rule = found.rule
    codes = items[found.item_seq].dur_ingredients.keys()
    partner_codes = items[found.related_item_seq].dur_ingredients.keys()
    return (
        to_linked_codes(rule.self_mix) <= codes
        and to_linked_codes(rule.partner_mix) <= partner_codes
    )


def to_reason_text(
    rules: list[Contraindication], remarks: list[RuleRemark]
) -> str | None:
    """규칙들의 금기 사유와 비고를 겹치지 않게 모은다. 사유가 하나도 없으면 None."""
    reasons = []
    for rule in rules:
        # 비고("48시간 이내 병용금기" 등)는 판정에 쓰지 않고 사유 뒤에 그대로 보여준다.
        # dur_rule은 다시 적재하면 id가 바뀌므로 성분과 사유까지 같은 행만 쓴다
        notes = [
            r.remark
            for r in remarks
            if (r.ingredient_code, r.partner_code, r.prohibit_content)
            == (rule.ingredient_code, rule.partner_code, rule.prohibit_content)
        ]
        reasons.append(" / ".join(filter(None, [rule.prohibit_content, *notes])))
    return "\n".join(dict.fromkeys(filter(None, reasons))) or None


def to_contraindication(
    related: SafetyItem, rules: list[Contraindication], remarks: list[RuleRemark]
) -> SafetyWarning:
    """같은 두 약의 같은 성분 쌍이면 규칙이 여러 개여도 경고는 하나로 묶고 사유를 모은다."""
    first = rules[0]
    return SafetyWarning(
        warning_type=WarningType.CONTRAINDICATION,
        title="함께 먹으면 안 되는 약이에요",
        message="함께 먹으면 안 되는 성분 조합이 있어요. 약사에게 꼭 확인하세요.",
        related_item_seq=related.item_seq,
        related_item_name=related.item_name,
        ingredient_names=[
            first.ingredient_name or first.ingredient_code,
            first.partner_name or first.partner_code,
        ],
        evidence=WarningEvidence(
            source_type=EvidenceSourceType.DUR_INGREDIENT,
            source_name=DUR_SOURCE,
            text=to_reason_text(rules, remarks),
        ),
    )


def add_duplicates(
    warnings: Warnings, items: dict[str, SafetyItem], request: SafetyCheckRequest
) -> None:
    current = set(request.current_item_seqs)
    counts = Counter(request.candidate_item_seqs)
    for seq, found in warnings.items():
        # 같은 제품을 또 등록하면 모든 성분이 겹친다 (12/24 결정)
        if (
            seq in items
            and items[seq].ingredients
            and (seq in current or counts[seq] > 1)
        ):
            item = items[seq]
            found.append(
                to_duplicate(
                    item, item, {i.mtral_code for i in item.ingredients}, seq in current
                )
            )
    for pair in find_duplicates(to_graph_item(item) for item in items.values()):
        a, b = items[pair.item_seq], items[pair.related_item_seq]
        for item, related in ((a, b), (b, a)):
            if item.item_seq not in warnings:
                continue
            shared = {
                i.mtral_code
                for i in item.ingredients
                if i.mtral_code in pair.mtral_codes
                or any(d.code in pair.ingredient_codes for d in i.dur_ingredients)
            }
            warnings[item.item_seq].append(
                to_duplicate(item, related, shared, related.item_seq in current)
            )


def to_duplicate(
    item: SafetyItem, related: SafetyItem, mtral_codes: set[str], is_current: bool
) -> SafetyWarning:
    shared = [i for i in item.ingredients if i.mtral_code in mtral_codes]
    # 약마다 염 이름이 달라('염산피오글리타존'/'피오글리타존염산염') DUR 성분명을 먼저 쓴다
    names = list(
        dict.fromkeys(
            i.dur_ingredients[0].name if i.dur_ingredients else i.name for i in shared
        )
    )
    related_label = "지금 드시는 약" if is_current else "함께 등록하는 약"
    return SafetyWarning(
        warning_type=WarningType.DUPLICATE_INGREDIENT,
        title="같은 성분이 있어요",
        message=(
            f"{related_label}({related.item_name})과 같은 성분({', '.join(names)})이 "
            "들어 있어요. 약사에게 확인하세요."
        ),
        related_item_seq=related.item_seq,
        related_item_name=related.item_name,
        ingredient_names=names,
        evidence=WarningEvidence(
            source_type=EvidenceSourceType.PERMIT_INGREDIENT,
            source_name=PERMIT_SOURCE,
            text=", ".join(i.amount_text for i in shared),
        ),
    )


def to_graph_item(item: SafetyItem) -> ItemIngredients:
    """같은 성분 비교(find_duplicates)를 그래프 조회와 같은 규칙으로 하려고 형태를 맞춘다."""
    return ItemIngredients(
        item_seq=item.item_seq,
        item_name=item.item_name,
        mtral_codes=tuple(i.mtral_code for i in item.ingredients),
        ingredients=tuple(
            IngredientLink(
                code=code,
                name=dur.name,
                mtral_codes=tuple(
                    i.mtral_code
                    for i in item.ingredients
                    if any(d.code == code for d in i.dur_ingredients)
                ),
            )
            for code, dur in item.dur_ingredients.items()
        ),
    )


def find_allergy(
    item: SafetyItem, allergy: DrugAllergy, series: dict[str, str]
) -> SafetyWarning | None:
    """알레르기 하나에 경고는 하나. 같은 성분이면 계열 경고를 따로 붙이지 않는다."""
    durs = item.dur_ingredients
    if allergy.ingredient_code and allergy.ingredient_code in durs:
        name = durs[allergy.ingredient_code].name
        return SafetyWarning(
            warning_type=WarningType.ALLERGY_INGREDIENT,
            title="알레르기 성분이 있어요",
            message=(
                f"알레르기로 등록한 성분({name})이 들어 있어요. 약사에게 꼭 확인하세요."
            ),
            ingredient_names=[name],
            evidence=WarningEvidence(
                source_type=EvidenceSourceType.PERMIT_INGREDIENT,
                source_name=PERMIT_SOURCE,
                text=", ".join(
                    i.amount_text
                    for i in item.ingredients
                    if any(d.code == allergy.ingredient_code for d in i.dur_ingredients)
                ),
            ),
        )
    # 소염진통제: ATC 대신 성분의 DUR 계열명으로 본다 (allergy_chips.csv)
    series_name = series.get(allergy.ingredient_code or "")
    names = [
        d.name for d in durs.values() if series_name and d.series_name == series_name
    ]
    if names:
        return _to_class_warning(
            names,
            EvidenceSourceType.DUR_INGREDIENT,
            DUR_SOURCE,
            f"{', '.join(names)}: {series_name}",
        )
    # 항생제·조영제: 제품 ATC 앞자리로 본다
    if allergy.atc_code and item.atc_code:
        prefix = allergy.atc_code.upper()
        if item.atc_code.upper().startswith(
            (prefix, *CROSS_REACTIVE_ATC.get(prefix, ()))
        ):
            return _to_class_warning(
                [i.name for i in item.ingredients],
                EvidenceSourceType.PERMIT_INGREDIENT,
                PERMIT_SOURCE,
                f"ATC 코드 {item.atc_code}",
            )
    return None


def _to_class_warning(
    names: list[str], source_type: EvidenceSourceType, source_name: str, text: str
) -> SafetyWarning:
    return SafetyWarning(
        warning_type=WarningType.ALLERGY_CLASS,
        title="알레르기 약과 같은 계열이에요",
        message="주의가 필요해요, 약사에게 꼭 확인하세요.",
        ingredient_names=names,
        evidence=WarningEvidence(
            source_type=source_type, source_name=source_name, text=text
        ),
    )
