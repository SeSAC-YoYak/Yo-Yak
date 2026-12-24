"""약봉투 추출 결과와 의약품 DB 대조 결과를 REG-09 응답으로 바꾼다. 추출 결과(Extracted*)는 고치지 않는다."""

from datetime import date

from app.schemas.chat import SlotType, TimingType
from app.schemas.prescription import (
    ExtractedMedication,
    ExtractedPrescription,
    ExtractedTiming,
    PrescriptionMedication,
    PrescriptionRecognitionData,
    PrescriptionTiming,
)
from app.services.drug_matching_service import DrugMatch

# schema.sql medication_schedule의 CHECK와 같다 (MED-01·MED-02도 이 값만 받는다)
ALLOWED_OFFSET_MINUTES = (0, 30, 60)


def _to_timing(timing: ExtractedTiming) -> PrescriptionTiming | None:
    """저장할 수 있는 복용 시점이면 응답 형식으로, 아니면 None. 다른 값으로 고쳐 맞추지 않는다."""
    offset = timing.offset_minutes
    if offset is None and timing.timing_type is TimingType.BEDTIME:
        # '취침 전'은 간격 없이도 완전한 복용 시점이다 (정책정의서 3번). 간격 0은 DB 기본값과 같다
        offset = 0
    if timing.timing_type is None or timing.slot_type is None:
        return None
    if offset not in ALLOWED_OFFSET_MINUTES:
        return None
    is_bedtime_timing = timing.timing_type is TimingType.BEDTIME
    is_bedtime_slot = timing.slot_type is SlotType.BEDTIME
    if is_bedtime_timing != is_bedtime_slot:
        return None
    return PrescriptionTiming(
        timing_type=timing.timing_type,
        slot_type=timing.slot_type,
        offset_minutes=offset,
    )


def to_timings(medication: ExtractedMedication) -> list[PrescriptionTiming] | None:
    """응답에 담을 복용 시점. 약봉투에 적힌 것 중 하나라도 담을 수 없으면 None.

    메인 서버가 그대로 저장할 수 있는 값만 보낸다 (schema.sql medication_schedule 제약).
    '식후 30분'(시간대 없음), '아침 식후 10분'(0·30·60분이 아님), 같은 시간대가 두 번 나오는 것은 담을 수 없다.
    일부만 보내면 그게 전부인 것처럼 보이므로 ('아침 식후 30분, 저녁 식후 10분' → 아침만) 모두 비운다.
    적힌 값과 식간·필요시 같은 원문은 추출 결과(timings, usage_text)에 그대로 남아 있다.
    """
    converted: list[PrescriptionTiming] = []
    for timing in medication.timings:
        item = _to_timing(timing)
        if item is None:
            return None
        if item not in converted:
            converted.append(item)
    slots = {item.slot_type for item in converted}
    return converted if len(slots) == len(converted) else None


def to_recognition_data(
    extracted: ExtractedPrescription, matches: list[DrugMatch]
) -> PrescriptionRecognitionData:
    """matches는 extracted.medications와 같은 순서의 DB 대조 결과다."""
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
                timings=to_timings(medication) or [],
                name_status=match.name_status,
                item_seq=match.item_seq,
                item_name=match.item_name,
                candidates=list(match.candidates),
            )
            for number, (medication, match) in enumerate(
                zip(extracted.medications, matches, strict=True), start=1
            )
        ],
    )
