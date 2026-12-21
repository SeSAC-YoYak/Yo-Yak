"""약봉투 추출 결과를 REG-09 응답으로 바꾼다. 추출 결과(Extracted*)는 고치지 않는다.

[임시] 의약품 DB 대조가 아직 연결되지 않았다 (#37 4단계, 매칭 기준 협의 중).
모든 약을 NOT_FOUND·후보 없음으로 보내는데, 'DB에서 찾아봤지만 없었다'는 뜻이 아니다.
대조를 연결하면 UNMATCHED를 쓰는 곳을 대조 결과로 바꾸고 이 설명과 MATCHING_STATE를 지운다.
"""

from datetime import date
from typing import Any

from app.schemas.prescription import (
    ExtractedMedication,
    ExtractedPrescription,
    ExtractedTiming,
    NameStatus,
    PrescriptionMedication,
    PrescriptionRecognitionData,
    PrescriptionTiming,
)

# 로그에 남겨 실제 검색 실패와 구분한다
MATCHING_STATE = "NOT_CONNECTED"
UNMATCHED: dict[str, Any] = {
    "name_status": NameStatus.NOT_FOUND,
    "item_seq": None,
    "item_name": None,
    "candidates": [],
}


def _is_complete(timing: ExtractedTiming) -> bool:
    return None not in (timing.timing_type, timing.slot_type, timing.offset_minutes)


def has_unsent_timing(medication: ExtractedMedication) -> bool:
    """약봉투에 적혀 있지만 응답에 담지 못하는 복용 시점이 있는가.

    응답의 복용 시점은 세 칸(구분·시간대·간격)이 모두 있어야 한다. '식후 30분'(시간대 없음)이나
    '취침 전'(간격 없음)은 담을 수 없고, 빈칸을 짐작해 채우지 않는다. 식간·필요시처럼 원문에만 있는
    복용법은 여기서 세지 않는다. 둘 다 추출 결과(timings, usage_text)에 남아 있다.
    """
    return not all(map(_is_complete, medication.timings))


def _to_timings(medication: ExtractedMedication) -> list[PrescriptionTiming]:
    # 일부만 보내면 그게 전부인 것처럼 보인다 ('아침 식후 30분, 취침 전' → 아침만). 하나라도 못 담으면 비운다
    if has_unsent_timing(medication):
        return []
    return [
        PrescriptionTiming.model_validate(timing.model_dump())
        for timing in medication.timings
    ]


def to_recognition_data(
    extracted: ExtractedPrescription,
) -> PrescriptionRecognitionData:
    return PrescriptionRecognitionData(
        dispensed_date=(
            date.fromisoformat(extracted.dispensed_date)
            if extracted.dispensed_date
            else None
        ),
        medications=[
            PrescriptionMedication(
                temp_id=f"temp-{number}",
                recognized_name=medication.recognized_name,
                dose_amount=medication.dose_amount,
                dose_unit=medication.dose_unit,
                daily_frequency=medication.daily_frequency,
                total_days=medication.total_days,
                timings=_to_timings(medication),
                **UNMATCHED,
            )
            for number, medication in enumerate(extracted.medications, start=1)
        ],
    )
