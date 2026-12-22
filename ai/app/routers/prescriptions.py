import logging

from fastapi import APIRouter, Request

from app.core.security import InternalApiKey
from app.images import PRESCRIPTION_IMAGE_POLICY, receive_clean_images
from app.schemas.common import ApiResponse
from app.schemas.prescription import PrescriptionRecognitionData
from app.services.prescription_response import (
    MATCHING_STATE,
    to_recognition_data,
    to_timings,
)
from app.services.recognition_service import extract_prescription

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/ai/v1/prescriptions", tags=["약봉투"], dependencies=[InternalApiKey]
)

RECOGNIZED_MESSAGE = "약 정보를 읽었어요."

# 사진을 디스크에 쓰지 않으려고 UploadFile 대신 Request로 받는다. 그래서 요청 형식을 직접 적는다
IMAGE_REQUEST_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["image"],
                    "properties": {
                        "image": {
                            "type": "string",
                            "format": "binary",
                            "description": "약 표 부분만 잘라 가린 사진. JPG·PNG, 10MB 이하, 1장",
                        }
                    },
                }
            }
        },
    }
}


@router.post(
    "/recognize",
    summary="약봉투 사진 인식 (REG-09)",
    description=(
        "메인 서버(REG-01)가 부른다. multipart에는 image만 담는다 (다른 칸이 있으면 INVALID_INPUT). "
        "사진은 메모리에서만 다루고 저장하지 않는다. 못 읽은 값은 null이고 짐작해 채우지 않는다.\n\n"
        "**[임시]** 의약품 DB 대조가 아직 연결되지 않아 모든 약이 nameStatus NOT_FOUND, 빈 candidates로 온다. "
        "DB에 없는 약이라는 뜻이 아니다.\n\n"
        "timings에는 MED-02로 저장할 수 있는 값만 담는다. 시간대가 없거나(식후 30분) 간격이 0·30·60분이 아닌 "
        "복용 시점이 있으면 그 약의 timings를 비운다. 간격 없는 '취침 전'은 0분으로 보낸다."
    ),
    response_model=ApiResponse[PrescriptionRecognitionData],
    openapi_extra=IMAGE_REQUEST_BODY,
)
async def recognize_prescription(
    request: Request,
) -> ApiResponse[PrescriptionRecognitionData]:
    upload = await receive_clean_images(request, PRESCRIPTION_IMAGE_POLICY)
    image = upload.images[0]
    extracted = await extract_prescription(image.data, image.media_type)
    # 약 이름과 인식 결과는 남기지 않는다 (NFR-002)
    logger.info(
        "약봉투 인식 완료: medicationCount=%d, matching=%s, unsentTimingCount=%d",
        len(extracted.medications),
        MATCHING_STATE,
        sum(to_timings(item) is None for item in extracted.medications),
    )
    return ApiResponse.ok(to_recognition_data(extracted), RECOGNIZED_MESSAGE)
