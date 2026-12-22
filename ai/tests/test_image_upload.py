"""multipart 사진 수신 (#49). 테스트용 라우터에 실제 multipart 요청을 보낸다.

디스크 임시 파일 감시: tempfile의 임시 파일 생성 함수와 SpooledTemporaryFile.rollover
(메모리 → 디스크 전환)를 기록한다. 대조 실험으로 FastAPI 기본 UploadFile이 1MB가 넘는
사진에서 실제로 디스크로 넘어가는 것을 같은 감시로 잡아, 감시가 동작함을 확인한다.
"""

import asyncio
import base64
import io
import tempfile
from collections.abc import Iterator
from typing import Annotated

import pytest
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.testclient import TestClient
from PIL import Image

from app.core.exceptions import AppException, ErrorCode, register_exception_handlers
from app.images import receive_clean_images
from app.images.policy import MIB, PRESCRIPTION_IMAGE_POLICY, ImagePolicy
from app.images.upload import _PartCollector, read_multipart_images
from tests.image_fixtures import (
    SECRET_MARKERS,
    apng_bytes,
    jpeg_markers,
    jpeg_with_metadata,
    photo_like_image,
)

POLICY = PRESCRIPTION_IMAGE_POLICY
TEN_MB = 10 * MIB
BOUNDARY = "yoyakTestBoundary"


class DiskWatch:
    def __init__(self) -> None:
        self.events: list[str] = []


@pytest.fixture
def disk_watch(monkeypatch, tmp_path) -> Iterator[DiskWatch]:
    """임시 파일 생성과 메모리 → 디스크 전환을 기록한다 (원래 동작은 그대로 한다)."""
    watch = DiskWatch()
    spool_dir = tmp_path / "spool"
    spool_dir.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(spool_dir))

    for name in ("TemporaryFile", "NamedTemporaryFile", "mkstemp", "mkdtemp"):
        original = getattr(tempfile, name)

        def recording(*args, _original=original, _name=name, **kwargs):
            watch.events.append(_name)
            return _original(*args, **kwargs)

        monkeypatch.setattr(tempfile, name, recording)

    original_rollover = tempfile.SpooledTemporaryFile.rollover

    def recording_rollover(self):
        watch.events.append("rollover")
        return original_rollover(self)

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", recording_rollover)
    yield watch


def _build_app(policy: ImagePolicy = POLICY) -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/test/receive")
    async def receive(request: Request) -> dict:
        received = await read_multipart_images(request, policy)
        return {
            "sizes": [len(image.data) for image in received.images],
            "declared": [image.declared_media_type for image in received.images],
            "fields": received.fields,
        }

    @app.post("/test/clean")
    async def clean(request: Request) -> dict:
        result = await receive_clean_images(request, policy)
        return {
            "images": [
                {
                    "mediaType": image.media_type,
                    "width": image.width,
                    "height": image.height,
                    "data": base64.b64encode(image.data).decode(),
                }
                for image in result.images
            ]
        }

    # 대조 실험용: FastAPI 기본 방식 (사진 API에서는 쓰지 않는다)
    @app.post("/test/default-upload")
    async def default_upload(image: Annotated[UploadFile, File()]) -> dict:
        size = len(await image.read())
        await image.close()
        return {"size": size}

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(_build_app())


def _request(headers: list[tuple[bytes, bytes]], receive) -> Request:
    return Request(
        {"type": "http", "method": "POST", "path": "/", "headers": headers}, receive
    )


def _multipart(*parts: str) -> bytes:
    """글 칸만 있는 multipart 본문 (httpx는 파일이 없으면 urlencoded로 보낸다)."""
    body = "".join(
        f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
        for name, value in (part.split("=", 1) for part in parts)
    )
    return (body + f"--{BOUNDARY}--\r\n").encode()


MULTIPART_HEADERS = {"content-type": f"multipart/form-data; boundary={BOUNDARY}"}


def _error_code(response) -> str | None:
    return response.json().get("errorCode")


def _big_jpeg() -> bytes:
    """1MB가 넘는 실제 JPEG (메타데이터 포함). 잡음이 많아 압축이 잘 안 된다."""
    data = jpeg_with_metadata(photo_like_image((1400, 1100)), orientation=6, quality=98)
    assert len(data) > MIB
    return data


def _without_filename(
    *images: bytes, name: str = "image", media_type: str = "application/octet-stream"
) -> bytes:
    """filename이 없는 사진 (Spring ByteArrayResource가 이렇게 보낼 수 있다)."""
    parts = [
        f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{name}"\r\n'
        f"Content-Type: {media_type}\r\n\r\n".encode()
        + data
        + b"\r\n"
        for data in images
    ]
    return b"".join(parts) + f"--{BOUNDARY}--\r\n".encode()


# ---------- 크기 한도 ----------


def test_ten_mb_constant_matches_spring_datasize() -> None:
    # Spring DataSize "10MB" = 10 × 1024 × 1024
    assert POLICY.max_file_bytes == 10_485_760


def test_request_limit_leaves_room_for_multipart_overhead() -> None:
    assert POLICY.max_request_bytes > POLICY.max_file_bytes
    assert POLICY.max_request_bytes - POLICY.max_file_bytes < 64 * 1024


def test_image_of_exactly_ten_mb_is_accepted(client, disk_watch) -> None:
    payload = b"\x00" * TEN_MB  # 내용 검증은 sanitize 단계라 여기서는 크기만 본다

    response = client.post(
        "/test/receive",
        files={
            "image": ("a-very-long-file-name-" * 10 + ".jpg", payload, "image/jpeg")
        },
    )

    assert response.status_code == 200
    assert response.json()["sizes"] == [TEN_MB]
    assert disk_watch.events == []


def test_image_one_byte_over_ten_mb_is_invalid_image(client, disk_watch) -> None:
    response = client.post(
        "/test/receive",
        files={"image": ("a.jpg", b"\x00" * (TEN_MB + 1), "image/jpeg")},
    )

    assert response.status_code == 400
    assert _error_code(response) == "INVALID_IMAGE"
    assert disk_watch.events == []


def test_too_large_content_length_is_rejected_without_reading_body() -> None:
    async def receive_must_not_be_called():
        raise AssertionError("본문을 읽기 전에 거절해야 한다")

    request = _request(
        [
            (b"content-type", f"multipart/form-data; boundary={BOUNDARY}".encode()),
            (b"content-length", str(POLICY.max_request_bytes + 1).encode()),
        ],
        receive_must_not_be_called,
    )

    with pytest.raises(AppException) as exc_info:
        asyncio.run(read_multipart_images(request, POLICY))
    assert exc_info.value.error_code is ErrorCode.INVALID_IMAGE


def test_streamed_body_without_length_stops_at_limit() -> None:
    """Content-Length 없이 계속 보내도 한도를 넘는 순간 더 받지 않는다."""
    head = (
        f"--{BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="image"; filename="a.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode()
    chunk = b"\x00" * MIB
    total_chunks = 30
    received: list[int] = []

    async def receive() -> dict:
        index = len(received)
        received.append(index)
        body = head if index == 0 else chunk
        return {"type": "http.request", "body": body, "more_body": index < total_chunks}

    request = _request(
        [(b"content-type", f"multipart/form-data; boundary={BOUNDARY}".encode())],
        receive,
    )

    with pytest.raises(AppException) as exc_info:
        asyncio.run(read_multipart_images(request, POLICY))

    assert exc_info.value.error_code is ErrorCode.INVALID_IMAGE
    # 30MB를 다 받지 않고 한도(10MB 남짓)를 넘는 조각에서 멈춘다
    assert len(received) == 12


# ---------- 장수·칸 ----------


def test_two_images_is_invalid_image(client) -> None:
    response = client.post(
        "/test/receive",
        files=[
            ("image", ("a.jpg", b"1", "image/jpeg")),
            ("image", ("b.jpg", b"2", "image/jpeg")),
        ],
    )

    assert _error_code(response) == "INVALID_IMAGE"


def test_missing_image_is_invalid_input(client) -> None:
    response = client.post(
        "/test/receive",
        content=f"--{BOUNDARY}--\r\n".encode(),
        headers={"content-type": f"multipart/form-data; boundary={BOUNDARY}"},
    )

    assert _error_code(response) == "INVALID_INPUT"


def test_unknown_file_field_is_invalid_input(client) -> None:
    response = client.post(
        "/test/receive", files={"photo": ("a.jpg", b"1", "image/jpeg")}
    )

    assert _error_code(response) == "INVALID_INPUT"


def test_text_field_not_allowed_by_policy_is_invalid_input(client) -> None:
    response = client.post(
        "/test/receive",
        data={"payload": "{}"},
        files={"image": ("a.jpg", b"1", "image/jpeg")},
    )

    assert _error_code(response) == "INVALID_INPUT"


def test_text_fields_are_read_when_policy_allows() -> None:
    with_payload = ImagePolicy(
        max_file_bytes=MIB,
        max_files=1,
        min_files=0,
        max_text_fields=1,
        max_text_field_bytes=64,
    )
    client = TestClient(_build_app(with_payload))

    ok = client.post(
        "/test/receive",
        content=_multipart('payload={"a": 1}'),
        headers=MULTIPART_HEADERS,
    )
    too_long = client.post(
        "/test/receive",
        content=_multipart("payload=" + "x" * 65),
        headers=MULTIPART_HEADERS,
    )

    assert ok.json()["fields"] == {"payload": '{"a": 1}'}
    assert ok.json()["sizes"] == []
    assert _error_code(too_long) == "INVALID_INPUT"


def test_declared_part_type_is_passed_on(client) -> None:
    response = client.post(
        "/test/receive", files={"image": ("a.png", b"1", "Image/PNG")}
    )

    assert response.json()["declared"] == ["image/png"]


# ---------- 형식 오류 ----------


def test_json_body_is_invalid_input(client) -> None:
    response = client.post("/test/receive", json={"image": "x"})

    assert _error_code(response) == "INVALID_INPUT"


def test_broken_multipart_is_invalid_input(client) -> None:
    response = client.post(
        "/test/receive",
        content=(
            f"--{BOUNDARY}\r\n"
            'Content-Disposition: form-data; name="image"; filename="a.jpg"\r\n\r\n'
            "no closing boundary"
        ).encode(),
        headers={"content-type": f"multipart/form-data; boundary={BOUNDARY}"},
    )

    assert _error_code(response) == "INVALID_INPUT"


def test_too_long_boundary_is_invalid_input(client) -> None:
    response = client.post(
        "/test/receive",
        content=b"x",
        headers={"content-type": "multipart/form-data; boundary=" + "b" * 71},
    )

    assert _error_code(response) == "INVALID_INPUT"


def test_collector_discard_releases_buffers() -> None:
    collector = _PartCollector(POLICY)
    collector.on_part_begin()
    collector.on_header_field(b"Content-Disposition", 0, 19)
    value = b'form-data; name="image"; filename="a.jpg"'
    collector.on_header_value(value, 0, len(value))
    collector.on_header_end()
    collector.on_headers_finished()
    collector.on_part_data(b"abc", 0, 3)

    collector.discard()

    assert collector.images == []
    assert collector.fields == {}
    assert len(collector._buffer) == 0


# ---------- 끝까지: 수신 → 검증 → 회전 → 메타데이터 제거 ----------


def test_clean_endpoint_never_touches_disk_for_large_photo(client, disk_watch) -> None:
    original = _big_jpeg()

    response = client.post(
        "/test/clean", files={"image": ("photo.jpg", original, "image/jpeg")}
    )

    assert response.status_code == 200
    assert disk_watch.events == []
    image = response.json()["images"][0]
    data = base64.b64decode(image["data"])
    assert image["mediaType"] == "image/jpeg"
    assert (image["width"], image["height"]) == (1100, 1400)  # 회전 6 반영
    assert not [m for m in jpeg_markers(data) if 0xE1 <= m <= 0xEF]
    for marker in SECRET_MARKERS:
        assert marker not in data
    with Image.open(io.BytesIO(data)) as reopened:
        assert len(reopened.getexif()) == 0


def test_clean_endpoint_rejects_fake_image(client, disk_watch) -> None:
    response = client.post(
        "/test/clean", files={"image": ("a.jpg", b"not an image", "image/jpeg")}
    )

    assert response.status_code == 400
    assert _error_code(response) == "INVALID_IMAGE"
    assert disk_watch.events == []


def test_control_default_upload_file_spills_to_disk(client, disk_watch) -> None:
    """대조 실험: FastAPI 기본 UploadFile은 1MB가 넘는 사진을 디스크로 옮긴다.

    이 테스트가 실패하면(디스크 전환을 못 잡으면) 위의 '디스크를 쓰지 않음' 검사도 믿을 수 없다.
    """
    response = client.post(
        "/test/default-upload",
        files={"image": ("photo.jpg", _big_jpeg(), "image/jpeg")},
    )

    assert response.status_code == 200
    assert "rollover" in disk_watch.events


def test_clean_endpoint_rejects_animated_png(client, disk_watch) -> None:
    response = client.post(
        "/test/clean", files={"image": ("photo.png", apng_bytes(), "image/png")}
    )

    assert response.status_code == 400
    assert _error_code(response) == "INVALID_IMAGE"
    assert disk_watch.events == []


# ---------- 파일명이 없는 사진. 검사와 메모리 처리가 파일명이 있을 때와 같아야 한다 ----------


def _post_without_filename(client: TestClient, path: str, *images: bytes, **options):
    body = _without_filename(*images, **options)
    return client.post(path, content=body, headers=MULTIPART_HEADERS)


def test_image_without_filename_is_cleaned_in_memory(client, disk_watch) -> None:
    response = _post_without_filename(client, "/test/clean", _big_jpeg())

    assert response.status_code == 200
    image = response.json()["images"][0]
    assert (image["width"], image["height"]) == (1100, 1400)  # 회전 6 반영
    data = base64.b64decode(image["data"])
    for marker in SECRET_MARKERS:
        assert marker not in data
    assert disk_watch.events == []


def test_image_without_filename_has_the_same_size_limit(client, disk_watch) -> None:
    ok = _post_without_filename(client, "/test/receive", b"\x00" * TEN_MB)
    too_big = _post_without_filename(client, "/test/receive", b"\x00" * (TEN_MB + 1))

    assert ok.json()["sizes"] == [TEN_MB]
    assert ok.json()["fields"] == {}
    assert _error_code(too_big) == "INVALID_IMAGE"
    assert disk_watch.events == []


def test_two_images_without_filename_is_invalid_image(client) -> None:
    response = _post_without_filename(client, "/test/receive", b"1", b"2")

    assert _error_code(response) == "INVALID_IMAGE"


@pytest.mark.parametrize("media_type", ["application/octet-stream", "image/jpeg"])
def test_fake_image_without_filename_is_invalid_image(client, media_type: str) -> None:
    response = _post_without_filename(
        client, "/test/clean", b"not an image", media_type=media_type
    )

    assert _error_code(response) == "INVALID_IMAGE"


def test_other_field_without_filename_is_still_text(client) -> None:
    # 사진 칸이 아니면 파일로 보지 않는다. 약봉투 정책은 글 칸을 받지 않는다
    response = _post_without_filename(client, "/test/receive", b"1", name="photo")

    assert _error_code(response) == "INVALID_INPUT"


@pytest.mark.parametrize("alias", ["image/jpg", "image/pjpeg"])
def test_jpeg_alias_goes_through_the_same_steps(client, disk_watch, alias: str) -> None:
    response = client.post(
        "/test/clean", files={"image": ("a.jpg", _big_jpeg(), alias)}
    )

    assert response.status_code == 200
    assert response.json()["images"][0]["mediaType"] == "image/jpeg"
    assert disk_watch.events == []
