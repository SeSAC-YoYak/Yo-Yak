import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from psycopg_pool import ConnectionPool

from app.core.db import get_db_pool
from app.core.security import InternalApiKey
from app.images import PRESCRIPTION_IMAGE_POLICY, receive_clean_images
from app.schemas.common import ApiResponse
from app.schemas.prescription import PrescriptionRecognitionData
from app.services.drug_matching_service import DrugMatchingService
from app.services.prescription_response import to_recognition_data, to_timings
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


def get_drug_matcher(
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
) -> DrugMatchingService:
    # DB가 없으면 사진을 읽기 전에 503으로 끝낸다 (OpenAI 호출 비용을 쓰지 않게)
    return DrugMatchingService(pool)


@router.post(
    "/recognize",
    summary="약봉투 사진 인식 (REG-09)",
    description=(
        "메인 서버(REG-01)가 부른다. multipart에는 image만 담는다 (다른 칸이 있으면 INVALID_INPUT). "
        "사진은 메모리에서만 다루고 저장하지 않는다. 못 읽은 값은 null이고 짐작해 채우지 않는다.\n\n"
        "약 이름은 의약품 DB와 대조한다 (drug_name_normalization.yaml match). "
        "MATCHED는 이름과 함량이 모두 맞는 약이 하나일 때만이다. CORRECTED는 가장 가까운 약을 채워 보내지만 "
        "사용자가 확인해야 한다. NOT_FOUND는 하나로 정하지 못했다는 뜻이고, 비슷한 약이 있으면 candidates에 최대 3개 담는다. "
        "candidates[].similarity는 함량을 뗀 이름끼리의 pg_trgm 유사도다.\n\n"
        "timings에는 MED-02로 저장할 수 있는 값만 담는다. 시간대가 없거나(식후 30분) 간격이 0·30·60분이 아닌 "
        "복용 시점이 있으면 그 약의 timings를 비운다. 간격 없는 '취침 전'은 0분으로 보낸다."
    ),
    response_model=ApiResponse[PrescriptionRecognitionData],
    openapi_extra=IMAGE_REQUEST_BODY,
)
async def recognize_prescription(
    request: Request,
    matcher: Annotated[DrugMatchingService, Depends(get_drug_matcher)],
) -> ApiResponse[PrescriptionRecognitionData]:
    upload = await receive_clean_images(request, PRESCRIPTION_IMAGE_POLICY)
    image = upload.images[0]
    extracted = await extract_prescription(image.data, image.media_type)
    matches = await asyncio.to_thread(matcher.match_all, extracted.medications)
    # 약 이름과 인식 결과는 남기지 않는다 (NFR-002)
    logger.info(
        "약봉투 인식 완료: medicationCount=%d, unsentTimingCount=%d",
        len(extracted.medications),
        sum(to_timings(item) is None for item in extracted.medications),
    )
    return ApiResponse.ok(to_recognition_data(extracted, matches), RECOGNIZED_MESSAGE)
