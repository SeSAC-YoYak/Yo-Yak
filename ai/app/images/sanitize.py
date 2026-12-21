"""사진 검증과 전처리: 실제 JPG·PNG인지 확인하고, 회전을 반영한 뒤 메타데이터를 지운다.

움직이는 PNG(APNG)나 여러 장이 든 JPEG(MPO)처럼 프레임이 2개 이상인 사진은 거절한다.
정지 사진만 인식하므로 첫 프레임만 골라 쓰지 않는다. 판정은 확장자가 아니라 파일 내용으로 한다.

메타데이터 제거는 특정 형식(EXIF 등)을 골라 지우지 않고 **픽셀만 새 이미지로 옮겨
다시 저장**한다. EXIF·XMP·IPTC·ICC·제조사 전용 구역·파일 끝 덧붙은 데이터·PNG 텍스트가
한 번에 빠진다. 사진에 직접 인쇄된 개인정보(환자명·병원명 등)는 이 처리로 가려지지 않는다.

ICC 색 프로필이 있으면 sRGB로 변환한 뒤 지운다. 그냥 지우면 넓은 색 영역(Display P3 등)으로
찍은 사진의 색이 달라 보일 수 있다.

Pillow 처리는 CPU를 쓰므로 비동기 코드에서는 asyncio.to_thread로 부른다.
"""

import io
import logging
from dataclasses import dataclass

from PIL import ExifTags, Image, ImageCms

from app.clients.openai_client import ImageMediaType
from app.core.exceptions import AppException, ErrorCode
from app.images.policy import ImagePolicy
from app.images.upload import UploadedImage

logger = logging.getLogger(__name__)

# 파일 앞부분 바이트로 실제 형식을 본다. 확장자·신고한 형식은 믿지 않는다.
JPEG_SIGNATURE = b"\xff\xd8\xff"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# JPEG 다시 저장 설정. 회전이 필요한 평가 사진 29장에서 PSNR 평균 49.5dB(최소 47.5),
# 용량은 원본의 약 0.87배였다 (#49). subsampling=0은 색 정보 압축 없음(4:4:4).
JPEG_QUALITY = 95
JPEG_SUBSAMPLING = 0

# 신고한 형식이 이 값이면 내용으로만 판단한다 (메인 서버가 형식을 붙이지 않고 넘기는 경우)
UNSPECIFIED_MEDIA_TYPES = frozenset({None, "application/octet-stream"})
# JPEG의 다른 이름. 내용 검사는 image/jpeg와 똑같이 한다
JPEG_ALIASES = frozenset({"image/jpg", "image/pjpeg"})

_PILLOW_FORMATS: dict[str, ImageMediaType] = {"JPEG": "image/jpeg", "PNG": "image/png"}
_GRAYSCALE_MODES = frozenset({"1", "L", "I", "I;16", "I;16B", "I;16L", "F"})
# 16비트 흑백 PNG. Pillow가 L로 바꿀 때 값을 줄이지 않고 255에서 자르므로 먼저 줄인다
_SIXTEEN_BIT_MODES = frozenset({"I", "I;16", "I;16B", "I;16L"})
_ALPHA_MODES = frozenset({"RGBA", "LA", "PA", "RGBa", "La"})


@dataclass(frozen=True, slots=True)
class CleanImage:
    """검증·회전·메타데이터 제거를 마친 사진. OpenAI 공통 모듈에 그대로 넘긴다."""

    data: bytes
    media_type: ImageMediaType
    width: int
    height: int


# EXIF Orientation 값 → 똑바로 세우는 변환. 1(그대로)과 정해지지 않은 값은 변환하지 않는다
_ORIENTATION_TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def _invalid_image() -> AppException:
    return AppException(ErrorCode.INVALID_IMAGE)


def _detect_media_type(data: bytes) -> ImageMediaType | None:
    if data.startswith(JPEG_SIGNATURE):
        return "image/jpeg"
    if data.startswith(PNG_SIGNATURE):
        return "image/png"
    return None


def _frame_count(image: Image.Image) -> int:
    """파일 내용으로 읽은 프레임 수. APNG는 acTL, MPO는 MPF 정보에서 나온다."""
    return int(getattr(image, "n_frames", 1) or 1)


def _check_declared(
    declared: str | None, detected: ImageMediaType, policy: ImagePolicy
) -> None:
    if detected not in policy.allowed_media_types:
        raise _invalid_image()
    if declared in UNSPECIFIED_MEDIA_TYPES:
        return
    if declared in JPEG_ALIASES:
        declared = "image/jpeg"
    # 다른 형식이라고 신고했거나, 신고한 형식과 실제 내용이 다르면 거절한다
    if declared != detected:
        raise _invalid_image()


def _to_srgb(image: Image.Image, icc_profile: bytes) -> Image.Image:
    """ICC 프로필 기준 색을 sRGB로 바꾼다. 변환할 수 없으면 원래 이미지를 그대로 쓴다."""
    if image.mode not in ("RGB", "RGBA", "CMYK"):
        return image
    output_mode = "RGBA" if image.mode == "RGBA" else "RGB"
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(icc_profile))
        target = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
        converted = ImageCms.profileToProfile(
            image, source, target, outputMode=output_mode
        )
    except (ImageCms.PyCMSError, OSError, ValueError, TypeError):
        # 깨진 프로필 등. 프로필 내용은 로그에 남기지 않는다.
        logger.warning("ICC 프로필을 sRGB로 바꾸지 못해 프로필 없이 저장합니다")
        return image
    return converted if converted is not None else image


def _apply_orientation(image: Image.Image) -> Image.Image:
    """EXIF의 회전값만 읽어 픽셀에 반영한 새 이미지를 돌려준다.

    ImageOps.exif_transpose는 회전값을 지운 EXIF를 다시 쓰는데, 다른 칸이 깨져 있으면
    거기서 TypeError·struct.error 등을 낸다. EXIF는 어차피 버리므로 다시 쓰지 않는다.
    회전값조차 읽을 수 없으면 사진은 정상일 수 있어 그대로 쓴다.
    """
    try:
        orientation = image.getexif().get(ExifTags.Base.Orientation)
    except Exception as exc:  # noqa: BLE001 - 깨진 EXIF가 내는 예외 종류가 정해져 있지 않다
        logger.warning("사진 회전값을 읽지 못함: type=%s", type(exc).__name__)
        orientation = None
    method = (
        _ORIENTATION_TRANSPOSE.get(orientation)
        if isinstance(orientation, int)
        else None
    )
    return image.copy() if method is None else image.transpose(method)


def _reduce_to_eight_bits(image: Image.Image) -> Image.Image:
    """16비트 흑백(0~65535)을 8비트(0~255)로 고르게 줄인다."""
    # I(32비트 정수)로 옮긴 뒤 줄인다. 0.5는 반올림
    return image.convert("I").point(lambda value: value * (1 / 257) + 0.5).convert("L")


def _output_mode(
    image: Image.Image, media_type: ImageMediaType, has_transparency: bool
) -> str:
    if media_type == "image/png" and (image.mode in _ALPHA_MODES or has_transparency):
        return "RGBA"
    if image.mode in _GRAYSCALE_MODES:
        return "L"
    return "RGB"


def _pixels_only(image: Image.Image, mode: str) -> Image.Image:
    """메타데이터 없이 픽셀만 담은 새 이미지를 만든다 (info·EXIF를 물려받지 않는다)."""
    converted = image if image.mode == mode else image.convert(mode)
    try:
        return Image.frombytes(mode, converted.size, converted.tobytes())
    finally:
        if converted is not image:
            converted.close()


def _encode(image: Image.Image, media_type: ImageMediaType) -> bytes:
    buffer = io.BytesIO()
    if media_type == "image/jpeg":
        image.save(
            buffer, format="JPEG", quality=JPEG_QUALITY, subsampling=JPEG_SUBSAMPLING
        )
    else:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


def sanitize_image(upload: UploadedImage, policy: ImagePolicy) -> CleanImage:
    """사진을 검증하고 회전 반영·메타데이터 제거 후 다시 저장한다.

    실패하면 INVALID_IMAGE. 형식은 바꾸지 않는다 (JPG는 JPG, PNG는 PNG).
    """
    data = upload.data
    detected = _detect_media_type(data)
    if detected is None:
        raise _invalid_image()
    _check_declared(upload.declared_media_type, detected, policy)

    try:
        with Image.open(
            io.BytesIO(data), formats=[detected.split("/")[1].upper()]
        ) as source:
            if _frame_count(source) > 1 or getattr(source, "is_animated", False):
                # 애니메이션·다중 프레임 (APNG, MPO 등)
                raise _invalid_image()
            if _PILLOW_FORMATS.get(source.format or "") != detected:
                raise _invalid_image()
            width, height = source.size
            if width <= 0 or height <= 0 or width * height > policy.max_pixels:
                # 픽셀을 풀기(load) 전에 크기만 보고 거절한다
                raise _invalid_image()
            source.load()

            icc_profile = source.info.get("icc_profile")
            has_transparency = (
                "transparency" in source.info and source.mode not in _SIXTEEN_BIT_MODES
            )
            stages: list[Image.Image] = []
            try:
                image = _apply_orientation(source)
                stages.append(image)
                if image.mode in _SIXTEEN_BIT_MODES:
                    image = _reduce_to_eight_bits(image)
                    stages.append(image)
                if icc_profile:
                    image = _to_srgb(image, icc_profile)
                    stages.append(image)
                clean = _pixels_only(
                    image, _output_mode(image, detected, has_transparency)
                )
                stages.append(clean)
                encoded = _encode(clean, detected)
                size = clean.size
            finally:
                for stage in stages:
                    if stage is not source:
                        stage.close()
    except AppException:
        raise
    except (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError):
        # 깨지거나 잘린 파일, 지원하지 않는 내부 형식 등
        raise _invalid_image() from None

    if len(encoded) > policy.output_limit_bytes:
        # 다시 저장했더니 정책 한도를 넘음 (낮은 품질로 저장된 사진은 커질 수 있다)
        raise _invalid_image()
    return CleanImage(data=encoded, media_type=detected, width=size[0], height=size[1])
