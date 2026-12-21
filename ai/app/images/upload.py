"""multipart 사진 수신. 요청 본문을 디스크에 쓰지 않고 메모리에서만 읽는다 (NFR-002).

Starlette의 request.form()·UploadFile은 1MB가 넘는 파일을 디스크 임시 파일로 옮긴다
(MultiPartParser.spool_max_size). 그래서 쓰지 않고 python-multipart의 스트리밍 파서로
요청 본문을 받는 대로 읽는다. 요청 전체 크기와 사진 크기를 받는 도중에 세어,
한도를 넘으면 나머지를 읽지 않고 바로 거절한다.

사진·파일명·글 칸 내용은 로그와 예외 메시지에 넣지 않는다 (코드 컨벤션 8번).
"""

from collections.abc import Callable
from dataclasses import dataclass

from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.requests import Request

from app.core.exceptions import AppException, ErrorCode
from app.images.policy import MAX_PART_HEADER_COUNT, MAX_PART_HEADER_SIZE, ImagePolicy

# RFC 2046: multipart 경계 문자열은 1~70자
MAX_BOUNDARY_LENGTH = 70


@dataclass(frozen=True, slots=True)
class UploadedImage:
    """검증 전 사진. declared_media_type은 multipart 부분의 Content-Type (없으면 None)."""

    data: bytes
    declared_media_type: str | None


@dataclass(frozen=True, slots=True)
class ReceivedUpload:
    images: tuple[UploadedImage, ...]
    fields: dict[str, str]


def _invalid_input() -> AppException:
    return AppException(ErrorCode.INVALID_INPUT)


def _invalid_image() -> AppException:
    return AppException(ErrorCode.INVALID_IMAGE)


def _boundary(content_type: str | None) -> bytes:
    if not content_type:
        raise _invalid_input()
    media_type, params = parse_options_header(content_type)
    boundary = params.get(b"boundary")
    if media_type != b"multipart/form-data" or not boundary:
        raise _invalid_input()
    if len(boundary) > MAX_BOUNDARY_LENGTH:
        raise _invalid_input()
    return boundary


class _PartCollector:
    """파서 콜백으로 부분(part)을 모은다. 한도를 넘으면 콜백 안에서 바로 예외를 낸다."""

    def __init__(self, policy: ImagePolicy) -> None:
        self.policy = policy
        self.images: list[UploadedImage] = []
        self.fields: dict[str, str] = {}
        self.ended = False
        self._reset_part()

    def _reset_part(self) -> None:
        self._header_field = bytearray()
        self._header_value = bytearray()
        self._headers: dict[bytes, bytes] = {}
        self._buffer = bytearray()
        self._name = ""
        self._is_file = False
        self._media_type: str | None = None

    def callbacks(self) -> dict[str, Callable[..., None]]:
        return {
            "on_part_begin": self.on_part_begin,
            "on_header_field": self.on_header_field,
            "on_header_value": self.on_header_value,
            "on_header_end": self.on_header_end,
            "on_headers_finished": self.on_headers_finished,
            "on_part_data": self.on_part_data,
            "on_part_end": self.on_part_end,
            "on_end": self.on_end,
        }

    def on_part_begin(self) -> None:
        self._reset_part()

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._header_field += data[start:end]

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._header_value += data[start:end]

    def on_header_end(self) -> None:
        self._headers[bytes(self._header_field).strip().lower()] = bytes(
            self._header_value
        )
        self._header_field = bytearray()
        self._header_value = bytearray()

    def on_headers_finished(self) -> None:
        disposition = self._headers.get(b"content-disposition")
        if disposition is None:
            raise _invalid_input()
        disposition_type, params = parse_options_header(disposition)
        raw_name = params.get(b"name")
        if disposition_type != b"form-data" or raw_name is None:
            raise _invalid_input()
        self._name = raw_name.decode("utf-8")
        # 사진 칸은 파일명이 없어도 파일로 본다. 메인 서버가 파일명 없이 넘길 수 있다
        # (예: Spring ByteArrayResource). 크기·장수·형식 검사는 파일명이 있을 때와 같다
        self._is_file = b"filename" in params or self._name == self.policy.image_field

        if self._is_file:
            if self._name != self.policy.image_field:
                raise _invalid_input()
            if len(self.images) >= self.policy.max_files:
                # 정해진 장수보다 많이 올림 (REG-01: 2장 이상이면 INVALID_IMAGE)
                raise _invalid_image()
            media_type, _ = parse_options_header(
                self._headers.get(b"content-type", b"")
            )
            self._media_type = media_type.decode("latin-1").lower() or None
        elif (
            len(self.fields) >= self.policy.max_text_fields or self._name in self.fields
        ):
            raise _invalid_input()

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        self._buffer += data[start:end]
        if self._is_file:
            if len(self._buffer) > self.policy.max_file_bytes:
                raise _invalid_image()
        elif len(self._buffer) > self.policy.max_text_field_bytes:
            raise _invalid_input()

    def on_part_end(self) -> None:
        if self._is_file:
            self.images.append(UploadedImage(bytes(self._buffer), self._media_type))
        else:
            self.fields[self._name] = self._buffer.decode("utf-8")
        self._buffer = bytearray()

    def on_end(self) -> None:
        self.ended = True

    def discard(self) -> None:
        """실패한 요청에서 받은 데이터를 바로 놓는다."""
        self.images.clear()
        self.fields.clear()
        self._reset_part()


async def read_multipart_images(
    request: Request, policy: ImagePolicy
) -> ReceivedUpload:
    """multipart 요청에서 사진과 글 칸을 메모리로만 읽는다.

    - 사진 크기·장수·요청 전체 크기 초과: INVALID_IMAGE (REG-01·REG-09)
    - multipart 형식이 아님, 사진 칸 없음, 정해지지 않은 칸: INVALID_INPUT
    사진 내용(실제 이미지인지)은 여기서 보지 않는다. sanitize_image가 본다.
    """
    boundary = _boundary(request.headers.get("content-type"))

    declared_length = request.headers.get("content-length")
    if declared_length is not None:
        try:
            length = int(declared_length)
        except ValueError:
            raise _invalid_input() from None
        if length > policy.max_request_bytes:
            # 본문을 읽기 전에 거절한다
            raise _invalid_image()

    collector = _PartCollector(policy)
    parser = MultipartParser(
        boundary,
        collector.callbacks(),
        max_header_count=MAX_PART_HEADER_COUNT,
        max_header_size=MAX_PART_HEADER_SIZE,
    )
    received = 0
    try:
        async for chunk in request.stream():
            received += len(chunk)
            if received > policy.max_request_bytes:
                # Content-Length가 없거나 실제 본문이 더 긴 경우. 나머지는 읽지 않는다.
                raise _invalid_image()
            parser.write(chunk)
        parser.finalize()
        if not collector.ended or len(collector.images) < policy.min_files:
            raise _invalid_input()
    except AppException:
        collector.discard()
        raise
    except ValueError:
        # 깨진 multipart(경계·헤더 오류, MultipartParseError), UTF-8이 아닌 칸 이름·글
        # (UnicodeDecodeError) 등. 둘 다 ValueError 하위 예외다.
        # 원래 예외 메시지에는 요청 내용이 섞일 수 있어 넘기지 않는다.
        collector.discard()
        raise _invalid_input() from None

    return ReceivedUpload(images=tuple(collector.images), fields=dict(collector.fields))
