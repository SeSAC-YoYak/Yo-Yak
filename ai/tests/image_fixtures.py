"""사진 테스트용 합성 이미지. 실제 사진은 쓰지 않는다 (개인정보·저장소 크기).

메타데이터 값은 모두 가짜이고, 제거 확인용으로 "secret" 표식을 넣는다.
"""

import io
import struct

from PIL import ExifTags, Image, ImageCms, PngImagePlugin

SECRET_MARKERS = (
    b"secret",
    b"TestMake",
    b"TestModel",
    b"TestSoftware",
    b"Photoshop 3.0",
    b"ns.adobe.com/xap",
    b"ICC_PROFILE",
    b"Exif\x00\x00",
)

RED = (220, 20, 20)
BLUE = (20, 20, 220)


def two_color_image(size: tuple[int, int] = (40, 20)) -> Image.Image:
    """왼쪽 절반 빨강, 오른쪽 절반 파랑. 회전 방향 확인용."""
    image = Image.new("RGB", size, BLUE)
    image.paste(RED, (0, 0, size[0] // 2, size[1]))
    return image


def photo_like_image(size: tuple[int, int] = (256, 192), seed: int = 7) -> Image.Image:
    """그라데이션 + 잡음. 다시 저장할 때 화질 비교용."""
    import numpy as np

    rng = np.random.default_rng(seed)
    width, height = size
    x = np.linspace(0, 255, width)[None, :, None]
    y = np.linspace(0, 255, height)[:, None, None]
    base = np.concatenate([x + 0 * y, y + 0 * x, (x + y) / 2], axis=2)
    noisy = base + rng.normal(0, 12, (height, width, 3))
    return Image.fromarray(np.clip(noisy, 0, 255).astype("uint8"), "RGB")


def fake_exif(orientation: int = 1) -> Image.Exif:
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = orientation
    exif[ExifTags.Base.Make] = "TestMake"
    exif[ExifTags.Base.Model] = "TestModel"
    exif[ExifTags.Base.Software] = "TestSoftware"
    exif[ExifTags.Base.DateTime] = "2026:12:18 10:00:00"
    exif[ExifTags.Base.ImageDescription] = "secret-description"
    return exif


def srgb_icc() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def _segment(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(payload) + 2) + payload


def jpeg_with_metadata(
    image: Image.Image | None = None,
    orientation: int = 1,
    icc_profile: bytes | None = None,
    quality: int = 95,
) -> bytes:
    """EXIF·ICC·주석·XMP·IPTC·제조사 전용 구역·파일 끝 덧붙은 데이터를 모두 넣은 JPEG."""
    image = image or two_color_image()
    buffer = io.BytesIO()
    image.save(
        buffer,
        "JPEG",
        quality=quality,
        exif=fake_exif(orientation).tobytes(),
        icc_profile=icc_profile if icc_profile is not None else srgb_icc(),
        comment=b"secret-comment",
    )
    data = buffer.getvalue()
    extra = (
        _segment(
            0xE1, b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta>secret-xmp</x:xmpmeta>"
        )
        + _segment(0xED, b"Photoshop 3.0\x008BIM secret-iptc")
        + _segment(0xE5, b"VENDOR\x00secret-vendor")
    )
    return data[:2] + extra + data[2:] + b"TRAILER-secret-after-eoi"


def png_with_metadata(
    image: Image.Image | None = None, icc_profile: bytes | None = None
) -> bytes:
    """tEXt·iTXt·zTXt·eXIf·iCCP를 넣은 PNG."""
    image = image or two_color_image()
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "secret-author")
    info.add_itxt("Comment", "secret-itxt")
    info.add_text("Description", "secret-ztxt", zip=True)
    buffer = io.BytesIO()
    image.save(
        buffer,
        "PNG",
        pnginfo=info,
        exif=fake_exif().tobytes(),
        icc_profile=icc_profile if icc_profile is not None else srgb_icc(),
    )
    return buffer.getvalue()


def jpeg_markers(data: bytes) -> list[int]:
    """압축 데이터(SOS) 앞까지의 JPEG 구역 표시 목록."""
    assert data[:2] == b"\xff\xd8"
    markers: list[int] = []
    index = 2
    while index + 4 <= len(data) and data[index] == 0xFF:
        marker = data[index + 1]
        markers.append(marker)
        if marker == 0xDA:
            break
        (length,) = struct.unpack(">H", data[index + 2 : index + 4])
        index += 2 + length
    return markers


def png_chunks(data: bytes) -> list[str]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    chunks: list[str] = []
    index = 8
    while index + 8 <= len(data):
        (length,) = struct.unpack(">I", data[index : index + 4])
        chunks.append(data[index + 4 : index + 8].decode("ascii"))
        index += 12 + length
    return chunks


def apng_bytes() -> bytes:
    """프레임 2개짜리 움직이는 PNG (acTL 포함)."""
    first = two_color_image((32, 24))
    second = Image.new("RGB", (32, 24), BLUE)
    buffer = io.BytesIO()
    first.save(buffer, "PNG", save_all=True, append_images=[second])
    return buffer.getvalue()


def mpo_bytes() -> bytes:
    """주 이미지 + 보조 이미지가 든 JPEG (MPF). 휴대폰 HDR 게인맵 사진이 이 구조를 쓴다."""
    primary = two_color_image((32, 24))
    auxiliary = Image.new("RGB", (16, 12), BLUE)
    buffer = io.BytesIO()
    primary.save(buffer, "MPO", save_all=True, append_images=[auxiliary])
    return buffer.getvalue()


def low_quality_noise_jpeg(size: tuple[int, int] = (400, 300), seed: int = 1) -> bytes:
    """잡음을 낮은 품질(10)로 저장한 JPEG. 품질 95·4:4:4로 다시 저장하면 크게 커진다."""
    import numpy as np

    rng = np.random.default_rng(seed)
    noise = rng.integers(0, 256, (size[1], size[0], 3), dtype=np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(noise, "RGB").save(buffer, "JPEG", quality=10)
    return buffer.getvalue()
