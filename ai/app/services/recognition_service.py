"""사진에서 약 정보를 읽는다.

- 약봉투 (REG-09, extract_prescription): 사진 → OpenAI 추출 → 이상한 값 비우기 → 마스킹.
  의약품 DB 대조는 라우터가 따로 부른다.
- 약 상자 (REG-08, BoxRecognitionService.recognize_box): 사진 검증·메타데이터 제거 → OpenAI로 제품명
  읽기 → 마스킹 → 약봉투와 같은 이름 대조(DrugMatchingService). 상담(CHT-06)이 부른다.

사진은 메모리로만 받고 저장하지 않는다. 사진·약 이름·추출 결과는 로그에 남기지 않는다 (NFR-002).
"""

import asyncio
import logging
import re
from datetime import date
from functools import cache
from pathlib import Path

from app.clients.masking import PiiType, mask_text
from app.clients.openai_client import ImageMediaType, parse_structured
from app.core.exceptions import AppException, ErrorCode
from app.images.policy import BOX_IMAGE_POLICY
from app.images.sanitize import sanitize_image
from app.images.upload import UploadedImage
from app.schemas.box_recognition import BoxRecognitionResult, ExtractedBox
from app.schemas.prescription import (
    ExtractedMedication,
    ExtractedPrescription,
    ExtractedTiming,
    NameStatus,
)
from app.services.drug_matching_service import DrugMatchingService

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
PROMPT_PATH = PROMPTS_DIR / "recognize_prescription.md"
BOX_PROMPT_PATH = PROMPTS_DIR / "recognize_box.md"

# OpenAI 호출 제한 시간(초). 12/23 실제 약봉투 사진 18장 측정에서 한 번 호출에 7.6~18.2초가 걸려
# 15초로는 절반이 시간 초과였다 (#98). 메인 서버(REG-01)가 AI 서버를 기다리는 시간은 이보다 길게 잡는다
RECOGNITION_TIMEOUT_SECONDS = 20.0

# 약 상자 OpenAI 호출 제한 시간(초). 잠정값이다. 사진이 있는 상담 메시지는 20초까지 기다리므로(12/9, NFR-007)
# DB 대조와 답변 만들 시간을 남긴다. 제품명만 읽어 약봉투보다 짧다고 보지만 실제 사진으로는 아직 재지 않았다
BOX_RECOGNITION_TIMEOUT_SECONDS = 15.0

# 가린 표시와 그 뒤의 호칭. '홍길동님' → '[이름]님'처럼 약 정보가 남지 않은 칸을 찾는 데 쓴다
MASKED_ONLY = re.compile(
    rf"(?:{'|'.join(re.escape(pii_type.value) for pii_type in PiiType)})\s*(?:님|씨)?"
)


@cache
def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


@cache
def _load_box_prompt() -> str:
    return BOX_PROMPT_PATH.read_text(encoding="utf-8")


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


class BoxRecognitionService:
    """약 상자 사진 인식 (REG-08). 상담 그래프(CHT-06)가 사진 메시지를 받았을 때 부른다.

    결과는 "○○ 맞나요?" 확인에만 쓴다. 등록은 사용자가 확인한 뒤 요약 카드로 한다.
    """

    def __init__(self, matcher: DrugMatchingService) -> None:
        self._matcher = matcher

    async def recognize_box(
        self, image: bytes, content_type: str | None
    ) -> BoxRecognitionResult:
        """제품명을 읽고 의약품 DB와 대조한다.

        - 사진 형식·크기·픽셀 오류는 INVALID_IMAGE. OpenAI를 부르기 전에 끝낸다.
        - 제품명을 못 읽으면 예외 없이 recognizedName null·NOT_FOUND (상담이 RECOGNITION_FAILED 문구로 안내).
        - OpenAI·DB 실패·시간 초과는 DependencyUnavailableError → AI_UNAVAILABLE.
        """
        if not image or len(image) > BOX_IMAGE_POLICY.max_file_bytes:
            raise AppException(ErrorCode.INVALID_IMAGE)
        # 회전 반영·메타데이터(EXIF 위치 등) 제거 후 다시 저장한 사진만 OpenAI로 보낸다 (#49)
        clean = await asyncio.to_thread(
            sanitize_image, UploadedImage(image, content_type), BOX_IMAGE_POLICY
        )
        extracted = await parse_structured(
            instructions=_load_box_prompt(),
            schema=ExtractedBox,
            image=clean.data,
            image_media_type=clean.media_type,
            timeout=BOX_RECOGNITION_TIMEOUT_SECONDS,
        )
        del clean

        name = _clean_text(extracted.recognized_name)
        if name is None:
            logger.info("약 상자 인식: nameRead=false")
            return BoxRecognitionResult(
                recognized_name=None,
                name_status=NameStatus.NOT_FOUND,
                item_seq=None,
                item_name=None,
                etc_otc=None,
                candidates=[],
            )

        medication = ExtractedMedication(
            recognized_name=name,
            strength=_clean_text(extracted.strength),
            dose_amount=None,
            dose_unit=None,
            daily_frequency=None,
            total_days=None,
            timings=[],
            usage_text=None,
        )
        [match] = await asyncio.to_thread(self._matcher.match_all, [medication])
        etc_otc = (
            await asyncio.to_thread(self._matcher.etc_otc_of, match.item_seq)
            if match.item_seq
            else None
        )
        logger.info(
            "약 상자 인식: nameRead=true, nameStatus=%s, candidateCount=%d",
            match.name_status.value,
            len(match.candidates),
        )
        return BoxRecognitionResult(
            recognized_name=name,
            name_status=match.name_status,
            item_seq=match.item_seq,
            item_name=match.item_name,
            etc_otc=etc_otc,
            candidates=list(match.candidates),
        )
