"""사진 수신·검증·전처리 공통 모듈 (#49). 약봉투 인식(REG-09)과 약 상자 사진(REG-08)이 함께 쓴다.

라우터에서는 receive_clean_images(request, 정책)만 부르면 된다.
UploadFile·request.form()은 1MB가 넘는 파일을 디스크에 쓰므로 사진 API에서 쓰지 않는다.
"""

import asyncio
from dataclasses import dataclass

from starlette.requests import Request

from app.images.policy import PRESCRIPTION_IMAGE_POLICY, ImagePolicy
from app.images.sanitize import CleanImage, sanitize_image
from app.images.upload import read_multipart_images

__all__ = [
    "PRESCRIPTION_IMAGE_POLICY",
    "CleanImage",
    "CleanUpload",
    "ImagePolicy",
    "receive_clean_images",
]


@dataclass(frozen=True, slots=True)
class CleanUpload:
    images: tuple[CleanImage, ...]
    fields: dict[str, str]


async def receive_clean_images(request: Request, policy: ImagePolicy) -> CleanUpload:
    """multipart 요청을 메모리로만 받아 사진마다 검증·회전 반영·메타데이터 제거를 한다."""
    received = await read_multipart_images(request, policy)
    fields = received.fields
    images: list[CleanImage] = []
    try:
        for upload in received.images:
            images.append(await asyncio.to_thread(sanitize_image, upload, policy))
    finally:
        # 원본 사진 바이트는 성공·실패와 관계없이 여기서 놓는다
        del received
    return CleanUpload(images=tuple(images), fields=fields)
