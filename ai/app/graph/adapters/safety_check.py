"""SAF-01 등록 전 안전 확인(SafetyCheckService)을 상담 그래프의 SafetyChecker로 감싼다.

상담은 같은 서버 안이라 /ai/v1/safety-check를 HTTP로 부르지 않고 서비스를 바로 부른다
"""

from collections import Counter
from collections.abc import Callable

from app.graph.adapters.base import SafetyCheckOutcome
from app.graph.state import Evidence
from app.schemas.chat import Profile, Source
from app.schemas.safety_check import (
    SafetyCheckData,
    SafetyCheckRequest,
    SafetyCheckResult,
    SafetyCheckType,
    SafetyWarning,
)
from app.services.safety_check_service import SafetyCheckService

# CHT-06 sources 예시: DUR 성분정보 출처의 section
SOURCE_SECTION = "성분"


class ServiceSafetyChecker:
    """DB·Neo4j 실패는 DependencyUnavailableError로 올라가고, 상담은 503으로 끝난다.

    서비스는 확인할 때 만든다. 미리 만들면 DB·Neo4j가 없을 때 안전 확인이 필요 없는
    119 안내까지 503이 된다.
    """

    def __init__(self, create_service: Callable[[], SafetyCheckService]) -> None:
        self._create_service = create_service

    async def check(
        self,
        profile: Profile,
        current_item_seqs: list[str],
        candidate_item_seqs: list[str],
        checks: list[str],
    ) -> SafetyCheckOutcome:
        data = await self._create_service().check(
            SafetyCheckRequest(
                profile=profile,
                current_item_seqs=current_item_seqs,
                candidate_item_seqs=candidate_item_seqs,
                checks=[SafetyCheckType(check) for check in checks],
            )
        )
        return to_outcome(data)


def to_outcome(data: SafetyCheckData) -> SafetyCheckOutcome:
    return SafetyCheckOutcome(
        evidence=tuple(e for result in data.results for e in to_evidence(result)),
        warnings=tuple(
            {
                "itemSeq": result.item_seq,
                "itemName": result.item_name,
                **warning.model_dump(by_alias=True, mode="json"),
            }
            for result in data.results
            for warning in result.warnings
        ),
        checked_item_seqs=tuple(r.item_seq for r in data.results if r.checked),
        notices=tuple(
            {
                "itemSeq": result.item_seq,
                **notice.model_dump(by_alias=True, mode="json"),
            }
            for result in data.results
            for notice in result.notices
        ),
        unchecked_checks=tuple(check.value for check in data.unchecked_checks),
        unchecked_items=tuple(data.unchecked_items),
    )


def to_evidence(result: SafetyCheckResult) -> list[Evidence]:
    counts: Counter[str] = Counter()
    evidence = []
    for warning in result.warnings:
        # 상대 약이 없는 경고(알레르기, 나이 등)는 '-'
        related = warning.related_item_seq or "-"
        key = f"SAF:{warning.warning_type.value}:{result.item_seq}:{related}"
        evidence.append(
            Evidence(
                evidence_id=f"{key}:{counts[key]}",
                text=to_text(result.item_name, warning),
                source=Source(
                    item_seq=result.item_seq,
                    item_name=result.item_name,
                    source_name=warning.evidence.source_name,
                    section=SOURCE_SECTION,
                ),
            )
        )
        counts[key] += 1
    return evidence


def to_text(item_name: str | None, warning: SafetyWarning) -> str:
    """병용금기 문구에는 약·성분 이름이 없고 evidence.text는 사유뿐이라, 하나만 쓰면
    답변이 무엇에 대한 경고인지 말할 근거가 없다. 그래서 함께 적는다
    """
    drugs = list(dict.fromkeys(filter(None, (item_name, warning.related_item_name))))
    lines = [warning.message]
    if drugs:
        lines.append(f"약: {', '.join(drugs)}")
    if warning.ingredient_names:
        lines.append(f"성분: {', '.join(warning.ingredient_names)}")
    if warning.evidence.text:
        lines.append(f"근거 내용: {warning.evidence.text}")
    return "\n".join(lines)
