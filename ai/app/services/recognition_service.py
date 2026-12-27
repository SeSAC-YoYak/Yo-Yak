"""약봉투 사진에서 약 정보를 추출한다 (REG-09).

사진 → OpenAI 추출 → 이상한 값 비우기 → 마스킹까지 한다. 의약품 DB 대조는 하지 않는다.
사진은 메모리로만 받고 저장하지 않는다. 사진·약 이름·추출 결과는 로그에 남기지 않는다 (NFR-002).
"""

import logging
import re
from datetime import date
from functools import cache
from pathlib import Path

from app.clients.masking import PiiType, mask_text
from app.clients.openai_client import ImageMediaType, parse_structured
from app.core.exceptions import AppException, ErrorCode
from app.schemas.prescription import (
    ExtractedMedication,
    ExtractedPrescription,
    ExtractedTiming,
)

logger = logging.getLogger(__name__)

PROMPT_PATH = (
    Path(__file__).resolve().parents[1] / "prompts" / "recognize_prescription.md"
)

# OpenAI 호출 제한 시간(초). 12/23 실제 약봉투 사진 18장 측정에서 한 번 호출에 7.6~18.2초가 걸려
# 15초로는 절반이 시간 초과였다 (#98). 메인 서버(REG-01)가 AI 서버를 기다리는 시간은 이보다 길게 잡는다
RECOGNITION_TIMEOUT_SECONDS = 20.0

# 가린 표시와 그 뒤의 호칭. '홍길동님' → '[이름]님'처럼 약 정보가 남지 않은 칸을 찾는 데 쓴다
MASKED_ONLY = re.compile(
    rf"(?:{'|'.join(re.escape(pii_type.value) for pii_type in PiiType)})\s*(?:님|씨)?"
)


@cache
def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _clean_text(text: str | None) -> str | None:
    """마스킹한다. 빈 글자이거나 가린 표시만 남으면 읽지 못한 것으로 본다."""
    if text is None:
        return None
    masked = mask_text(text).strip()
    rest = MASKED_ONLY.sub("", masked)
    return masked if any(char.isalnum() for char in rest) else None


def _clean_date(text: str | None) -> str | None:
    try:
        return date.fromisoformat(text.strip()).isoformat() if text else None
    except ValueError:
        return None


def _positive[N: (int, float)](value: N | None) -> N | None:
    return value if value is not None and value > 0 else None


def _clean_timings(timings: list[ExtractedTiming]) -> list[ExtractedTiming]:
    cleaned: list[ExtractedTiming] = []
    for timing in timings:
        offset = timing.offset_minutes
        if offset is not None and offset < 0:
            timing = timing.model_copy(update={"offset_minutes": None})
        is_empty = all(value is None for value in timing.model_dump().values())
        if not is_empty and timing not in cleaned:
            cleaned.append(timing)
    return cleaned


def _clean_medication(medication: ExtractedMedication) -> ExtractedMedication:
    return ExtractedMedication(
        recognized_name=_clean_text(medication.recognized_name),
        strength=_clean_text(medication.strength),
        dose_amount=_positive(medication.dose_amount),
        dose_unit=_clean_text(medication.dose_unit),
        daily_frequency=_positive(medication.daily_frequency),
        total_days=_positive(medication.total_days),
        timings=_clean_timings(medication.timings),
        usage_text=_clean_text(medication.usage_text),
    )


async def extract_prescription(
    image: bytes, media_type: ImageMediaType
) -> ExtractedPrescription:
    """약봉투에 적힌 정보만 약마다 돌려준다. 못 읽은 칸은 None이고, 추론해서 채우지 않는다.

    이름을 못 읽은 약도 다른 정보가 있으면 남긴다.
    이름을 하나도 못 읽으면 RECOGNITION_FAILED, OpenAI 실패·시간 초과는 AI_UNAVAILABLE.
    사진 형식과 크기는 부르는 쪽에서 먼저 확인한다.
    """
    extracted = await parse_structured(
        instructions=_load_prompt(),
        schema=ExtractedPrescription,
        image=image,
        image_media_type=media_type,
        timeout=RECOGNITION_TIMEOUT_SECONDS,
    )

    medications = [_clean_medication(item) for item in extracted.medications]
    medications = [item for item in medications if any(item.model_dump().values())]
    unnamed_count = sum(item.recognized_name is None for item in medications)
    logger.info(
        "약봉투 추출: medicationCount=%d, unnamedCount=%d",
        len(medications),
        unnamed_count,
    )
    if unnamed_count == len(medications):
        raise AppException(ErrorCode.RECOGNITION_FAILED)

    return ExtractedPrescription(
        dispensed_date=_clean_date(extracted.dispensed_date), medications=medications
    )
