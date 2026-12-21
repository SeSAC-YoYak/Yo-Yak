"""약봉투 인식(REG-09) 스키마.

- Extracted*: OpenAI가 사진에서 읽은 값. 서버 안에서만 쓴다
- Prescription*: 메인 서버에 돌려주는 응답. 의약품 DB 대조 결과가 들어간다

두 쪽 모두 환자 이름·병원명 칸을 두지 않는다 (정책정의서 2번, NFR-002).
"""

from datetime import date
from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.chat import SlotType, TimingType
from app.schemas.common import CamelModel

# ---------------------------------------------------------------- 추출 (내부)
# Structured Outputs strict 모드라 모든 칸을 필수로 두고, 못 읽은 값은 null로 받는다.
# 값의 범위는 여기서 막지 않는다. 한 칸이 이상해도 응답 전체를 버리지 않고 서비스에서 그 칸만 비운다.


class ExtractedTiming(BaseModel):
    """약봉투에 적힌 복용 시점 하나. 적힌 부분만 채운다."""

    slot_type: SlotType | None = Field(description="적힌 시간대. 없으면 null")
    timing_type: TimingType | None = Field(
        description="적힌 식후·식전·취침 전 구분. 없으면 null"
    )
    offset_minutes: int | None = Field(
        description="적힌 간격(분). 숫자나 '직후', '직전'이 없으면 null"
    )


class ExtractedMedication(BaseModel):
    recognized_name: str | None = Field(
        description="약봉투에 적힌 약 이름 그대로. 못 읽으면 null"
    )
    strength: str | None = Field(
        description="약 이름과 떨어져 따로 적힌 함량 그대로. 없으면 null"
    )
    dose_amount: float | None = Field(description="1회 투약량의 숫자. 없으면 null")
    dose_unit: str | None = Field(description="1회 투약량의 단위. 없으면 null")
    daily_frequency: int | None = Field(description="하루 투약 횟수. 없으면 null")
    total_days: int | None = Field(description="투약 일수. 없으면 null")
    timings: list[ExtractedTiming] = Field(description="적힌 복용 시점. 없으면 빈 배열")
    usage_text: str | None = Field(
        description="이 약의 복용법 문구 원문. 식간·필요시 같은 말도 그대로. 없으면 null"
    )


class ExtractedPrescription(BaseModel):
    dispensed_date: str | None = Field(
        description="조제일자 YYYY-MM-DD. 없거나 못 읽으면 null"
    )
    medications: list[ExtractedMedication]


# ---------------------------------------------------------------- 응답 (REG-09)
# 2026-12-11 명세 그대로다. recognizedName의 null 허용과 일부만 적힌 복용 시점을
# 나타내는 방법은 팀 협의 후 확정한다.


class NameStatus(str, Enum):
    MATCHED = "MATCHED"  # DB에서 그대로 찾음
    CORRECTED = "CORRECTED"  # 이름을 고쳐서 찾음. 사용자 확인 필요
    NOT_FOUND = "NOT_FOUND"  # 제품을 정하지 못함


class DrugCandidate(CamelModel):
    item_seq: str
    item_name: str
    similarity: float


class PrescriptionTiming(CamelModel):
    timing_type: TimingType
    slot_type: SlotType
    offset_minutes: int


class PrescriptionMedication(CamelModel):
    temp_id: str
    recognized_name: str | None
    name_status: NameStatus
    item_seq: str | None
    item_name: str | None
    candidates: list[DrugCandidate]
    dose_amount: float | None
    dose_unit: str | None
    daily_frequency: int | None
    total_days: int | None
    timings: list[PrescriptionTiming]


class PrescriptionRecognitionData(CamelModel):
    dispensed_date: date | None
    medications: list[PrescriptionMedication]
