"""사진 업로드 정책값. API마다 다른 값(용량·장수·해상도)을 넘겨받아 같은 처리를 쓴다."""

from dataclasses import dataclass
from typing import get_args

from app.clients.openai_client import ImageMediaType

# Spring DataSize "10MB"와 같은 기준이다 (1MB = 1024 × 1024바이트).
# 메인 서버에서 max-file-size: 10MB로 설정하면 같은 바이트 수가 된다.
MIB = 1024 * 1024

# 압축 폭탄과 과도한 메모리 사용을 막는 픽셀 수 상한. 잠정값이다.
# 12.5MP 사진 1건을 처리하는 데 약 100MB가 든다. 50MP면 48·50MP 촬영 원본까지 받는다.
# 최종값과 동시 처리 수 제한은 배포 서버 메모리를 확인한 뒤 정한다 (#49).
PROVISIONAL_MAX_PIXELS = 50_000_000

# multipart 부분(part) 하나의 헤더 한도. 파서에 그대로 넘기고, 요청 전체 한도 계산에도 쓴다.
# python-multipart 기본값과 같다.
MAX_PART_HEADER_COUNT = 8
MAX_PART_HEADER_SIZE = 4224
# 경계 줄("--" + 경계 문자열 최대 70자 + 줄바꿈)과 부분 사이 줄바꿈 여유
PART_FRAMING_BYTES = 128

# 다시 저장한 사진의 크기 상한 (약봉투). 잠정값이다.
# 원본 한도(10MiB)보다 조금 크게 둔다: 품질 95·4:4:4로 다시 저장하면 낮은 품질로 저장된 사진은
# 커질 수 있다 (평가 사진 68장은 원본 대비 최대 0.92배). OpenAI로는 base64로 보내 약 4/3배가 된다.
# 12MiB면 base64로 16MiB다. 최종값은 OpenAI 요청 크기 한도를 확인한 뒤 정한다 (#49).
PROVISIONAL_PRESCRIPTION_MAX_OUTPUT_BYTES = 12 * MIB

ALL_IMAGE_MEDIA_TYPES: frozenset[str] = frozenset(get_args(ImageMediaType))


def base64_size(byte_count: int) -> int:
    """base64로 바꿨을 때의 글자 수 (data URL 머리말 제외). 3바이트마다 4글자."""
    return 4 * ((byte_count + 2) // 3)


@dataclass(frozen=True, slots=True)
class ImagePolicy:
    """사진 업로드 정책.

    사진 크기 한도(max_file_bytes)는 파일 하나의 바이트 수다. multipart 경계·헤더 같은
    부가 정보는 세지 않으므로, 한도에 딱 맞는 사진도 부가 정보 때문에 거절되지 않는다.
    요청 전체 한도(max_request_bytes)는 이 값과 부가 정보 최대치를 더해 계산한다.

    다시 저장한 사진의 한도(max_output_bytes)는 원본 한도와 따로 둔다. 비워 두면 원본 한도와 같다.
    외부 AI로 보낼 때는 base64로 바뀌어 약 4/3배가 된다 (max_output_base64_bytes).
    """

    max_file_bytes: int
    max_files: int
    min_files: int = 1
    max_pixels: int = PROVISIONAL_MAX_PIXELS
    allowed_media_types: frozenset[str] = ALL_IMAGE_MEDIA_TYPES
    image_field: str = "image"
    # 사진이 아닌 글 칸(예: 상담의 payload). 약봉투 인식은 사진만 받는다.
    max_text_fields: int = 0
    max_text_field_bytes: int = 0
    max_output_bytes: int | None = None

    def __post_init__(self) -> None:
        if self.max_file_bytes <= 0 or self.max_files <= 0 or self.max_pixels <= 0:
            raise ValueError("사진 크기·장수·픽셀 한도는 0보다 커야 한다")
        if not 0 <= self.min_files <= self.max_files:
            raise ValueError("min_files는 0 이상 max_files 이하여야 한다")
        if not self.allowed_media_types <= ALL_IMAGE_MEDIA_TYPES:
            raise ValueError("허용 형식은 image/jpeg, image/png 중에서만 고른다")
        if self.max_output_bytes is not None and self.max_output_bytes <= 0:
            raise ValueError("다시 저장한 사진의 크기 한도는 0보다 커야 한다")

    @property
    def output_limit_bytes(self) -> int:
        """다시 저장한 사진의 크기 한도 (비워 두면 원본 한도와 같다)."""
        return (
            self.max_output_bytes
            if self.max_output_bytes is not None
            else self.max_file_bytes
        )

    @property
    def max_output_base64_bytes(self) -> int:
        """외부 AI로 보낼 때(base64)의 최대 글자 수."""
        return base64_size(self.output_limit_bytes)

    @property
    def max_request_bytes(self) -> int:
        """요청 본문 전체 한도 = 사진 + 글 칸 + 부분마다의 헤더·경계 최대치 + 마지막 경계."""
        parts = self.max_files + self.max_text_fields
        part_overhead = (
            MAX_PART_HEADER_COUNT * (MAX_PART_HEADER_SIZE + 2) + PART_FRAMING_BYTES
        )
        return (
            self.max_files * self.max_file_bytes
            + self.max_text_fields * self.max_text_field_bytes
            + parts * part_overhead
            + PART_FRAMING_BYTES
        )


# 약봉투 사진 (REG-01·REG-09, 정책정의서 9번): JPG·PNG, 장당 10MB, 한 번에 1장.
# 상담 요청(CHT-06) 전체의 정책(글 칸 등)은 확정 전이라 여기 정의하지 않는다.
PRESCRIPTION_IMAGE_POLICY = ImagePolicy(
    max_file_bytes=10 * MIB,
    max_files=1,
    max_output_bytes=PROVISIONAL_PRESCRIPTION_MAX_OUTPUT_BYTES,
)

# 약 상자 사진 (REG-08 입력): JPG·PNG, 10MB 이하, 1장. 다시 저장한 크기 한도는 약봉투와 같은 잠정값
BOX_IMAGE_POLICY = ImagePolicy(
    max_file_bytes=10 * MIB,
    max_files=1,
    max_output_bytes=PROVISIONAL_PRESCRIPTION_MAX_OUTPUT_BYTES,
)
