"""사진 검증·회전 반영·메타데이터 제거 (#49). 합성 이미지만 쓴다."""

import io
import math
import struct

import numpy as np
import pytest
from PIL import ExifTags, Image, ImageDraw, ImageFile, ImageOps

from app.core.exceptions import AppException, ErrorCode
from app.images.policy import MIB, PRESCRIPTION_IMAGE_POLICY, ImagePolicy, base64_size
from app.images.sanitize import CleanImage, sanitize_image
from app.images.upload import UploadedImage
from tests.image_fixtures import (
    RED,
    SECRET_MARKERS,
    apng_bytes,
    fake_exif,
    jpeg_markers,
    jpeg_with_metadata,
    low_quality_noise_jpeg,
    mpo_bytes,
    photo_like_image,
    png_chunks,
    png_with_metadata,
    two_color_image,
)

POLICY = PRESCRIPTION_IMAGE_POLICY


def _sanitize(
    data: bytes, declared: str | None = "image/jpeg", policy: ImagePolicy = POLICY
):
    return sanitize_image(UploadedImage(data, declared), policy)


def _assert_invalid_image(
    data: bytes, declared: str | None = "image/jpeg", **kwargs
) -> None:
    with pytest.raises(AppException) as exc_info:
        _sanitize(data, declared, **kwargs)
    assert exc_info.value.error_code is ErrorCode.INVALID_IMAGE


def _assert_no_secrets(data: bytes) -> None:
    for marker in SECRET_MARKERS:
        assert marker not in data, marker


def _assert_clean_jpeg(clean: CleanImage) -> None:
    data = clean.data
    markers = jpeg_markers(data)
    # 남아도 되는 것은 JFIF(APP0)뿐이다. APP1~APP15(EXIF·XMP·ICC·IPTC·제조사)와 주석(COM) 없음
    assert not [m for m in markers if 0xE1 <= m <= 0xEF], [hex(m) for m in markers]
    assert 0xFE not in markers
    assert data.endswith(b"\xff\xd9")  # 파일 끝 뒤에 덧붙은 데이터 없음
    _assert_no_secrets(data)
    with Image.open(io.BytesIO(data)) as reopened:
        assert len(reopened.getexif()) == 0
        assert not {"exif", "icc_profile", "xmp", "comment", "photoshop"} & set(
            reopened.info
        )


def _psnr(a: Image.Image, b: Image.Image) -> float:
    left = np.asarray(a.convert("RGB"), dtype=np.float64)
    right = np.asarray(b.convert("RGB"), dtype=np.float64)
    mse = float(((left - right) ** 2).mean())
    return math.inf if mse == 0 else 10 * math.log10(255**2 / mse)


def _decode(clean: CleanImage) -> Image.Image:
    with Image.open(io.BytesIO(clean.data)) as image:
        image.load()
        return image.copy()


# ---------- 메타데이터 제거 ----------


def test_fixtures_really_contain_metadata() -> None:
    # 제거 테스트가 빈 검사가 되지 않도록, 입력에 메타데이터가 실제로 있는지 먼저 본다
    jpeg = jpeg_with_metadata()
    markers = jpeg_markers(jpeg)
    assert {0xE1, 0xE2, 0xE5, 0xED, 0xFE} <= set(markers)
    assert not jpeg.endswith(b"\xff\xd9")
    for marker in SECRET_MARKERS:
        assert marker in jpeg, marker

    png = png_with_metadata()
    assert {"tEXt", "iTXt", "zTXt", "eXIf", "iCCP"} <= set(png_chunks(png))


def test_jpeg_metadata_is_removed() -> None:
    clean = _sanitize(jpeg_with_metadata())

    assert clean.media_type == "image/jpeg"
    _assert_clean_jpeg(clean)


def test_png_text_exif_and_icc_chunks_are_removed() -> None:
    clean = _sanitize(png_with_metadata(), "image/png")

    assert clean.media_type == "image/png"
    chunks = png_chunks(clean.data)
    assert not {"tEXt", "iTXt", "zTXt", "eXIf", "iCCP", "tIME"} & set(chunks), chunks
    _assert_no_secrets(clean.data)


def test_png_pixels_are_unchanged() -> None:
    source = two_color_image()
    clean = _sanitize(png_with_metadata(source), "image/png")

    assert _psnr(source, _decode(clean)) == math.inf


# ---------- 회전 반영 ----------


@pytest.mark.parametrize(
    ("orientation", "red_at_top"),
    [(6, True), (8, False)],  # 6: 시계 방향 90도, 8: 반시계 방향 90도
)
def test_exif_orientation_is_applied_to_pixels(
    orientation: int, red_at_top: bool
) -> None:
    clean = _sanitize(
        jpeg_with_metadata(two_color_image((40, 20)), orientation=orientation)
    )
    decoded = _decode(clean)

    assert (clean.width, clean.height) == (20, 40) == decoded.size
    top = decoded.getpixel((10, 5))
    bottom = decoded.getpixel((10, 35))
    red, other = (top, bottom) if red_at_top else (bottom, top)
    assert red[0] > 150 and red[2] < 100
    assert other[2] > 150 and other[0] < 100
    _assert_clean_jpeg(clean)


def _stored_pixels(upright: np.ndarray, orientation: int) -> np.ndarray:
    """똑바로 본 그림이 upright일 때, 그 방향값으로 저장된 픽셀 (EXIF 정의대로 만든 정답)."""
    return {
        1: upright,
        2: upright[:, ::-1],  # 좌우 반전
        3: upright[::-1, ::-1],  # 180도
        4: upright[::-1, :],  # 상하 반전
        5: upright.swapaxes(0, 1),
        6: np.rot90(upright, 1),  # 시계 방향 90도로 돌려야 똑바로
        7: upright[::-1, ::-1].swapaxes(0, 1),
        8: np.rot90(upright, -1),  # 반시계 방향 90도로 돌려야 똑바로
    }[orientation]


@pytest.mark.parametrize("orientation", range(1, 9))
def test_every_orientation_becomes_upright(orientation: int) -> None:
    # 어느 방향으로 돌리거나 뒤집어도 서로 다른 그림. PNG라 픽셀이 정확히 같아야 한다
    upright = np.arange(6 * 4 * 3, dtype=np.uint8).reshape(4, 6, 3) * 3
    stored = Image.fromarray(np.ascontiguousarray(_stored_pixels(upright, orientation)))
    buffer = io.BytesIO()
    stored.save(buffer, "PNG", exif=fake_exif(orientation).tobytes())

    clean = _sanitize(buffer.getvalue(), "image/png")

    assert np.array_equal(np.asarray(_decode(clean)), upright)
    assert "eXIf" not in png_chunks(clean.data)


@pytest.mark.parametrize("orientation", [0, 9, 65535])
def test_undefined_orientation_is_left_as_is(orientation: int) -> None:
    source = two_color_image()
    clean = _sanitize(jpeg_with_metadata(source, orientation=orientation))

    assert (clean.width, clean.height) == source.size
    _assert_clean_jpeg(clean)


def _jpeg_with_broken_exif(orientation: int) -> bytes:
    """회전값은 정상이고 해상도 칸(XResolution)의 자료형만 숫자에서 글자로 바뀐 JPEG."""
    exif = fake_exif(orientation)
    exif[ExifTags.Base.XResolution] = (72, 1)
    buffer = io.BytesIO()
    two_color_image((40, 20)).save(buffer, "JPEG", quality=95, exif=exif.tobytes())
    data = buffer.getvalue()
    for order in ("<", ">"):
        entry = struct.pack(f"{order}HHI", ExifTags.Base.XResolution, 5, 1)
        broken = struct.pack(f"{order}HHI", ExifTags.Base.XResolution, 2, 1)
        data = data.replace(entry, broken)
    assert data != buffer.getvalue()
    return data


@pytest.mark.filterwarnings("ignore:Metadata Warning")
def test_broken_exif_does_not_escape_as_server_error() -> None:
    data = _jpeg_with_broken_exif(orientation=6)
    # 이 사진은 Pillow의 exif_transpose를 실제로 멈추게 한다 (#52 리뷰)
    with Image.open(io.BytesIO(data)) as image, pytest.raises(TypeError):
        ImageOps.exif_transpose(image)

    clean = _sanitize(data)

    assert (clean.width, clean.height) == (20, 40)  # 회전값은 읽을 수 있어 반영한다
    _assert_clean_jpeg(clean)


def test_unreadable_exif_keeps_photo(monkeypatch, caplog) -> None:
    def broken_getexif(self) -> None:
        raise struct.error("secret-value")

    data = jpeg_with_metadata(two_color_image((40, 20)), orientation=6)
    with monkeypatch.context() as patch:
        patch.setattr(Image.Image, "getexif", broken_getexif)
        clean = _sanitize(data)

    assert (clean.width, clean.height) == (40, 20)
    _assert_clean_jpeg(clean)
    assert "secret-value" not in caplog.text


def test_upright_photo_keeps_size() -> None:
    clean = _sanitize(jpeg_with_metadata(two_color_image((40, 20)), orientation=1))

    assert (clean.width, clean.height) == (40, 20)


# ---------- 화질 ----------


@pytest.mark.parametrize("orientation", [1, 6])
def test_reencoding_keeps_quality(orientation: int) -> None:
    source = photo_like_image()
    original = jpeg_with_metadata(source, orientation=orientation, quality=98)
    with Image.open(io.BytesIO(original)) as opened:
        expected = ImageOps.exif_transpose(opened)

    clean = _sanitize(original)

    # 40dB 이상이면 눈으로 구분하기 어렵다. 실제 평가 사진 29장 측정은 평균 49.5dB (#49)
    assert _psnr(expected, _decode(clean)) >= 40


# ---------- ICC 색 프로필 ----------


def test_icc_profile_is_converted_to_srgb_and_dropped() -> None:
    source = photo_like_image((64, 48))
    clean = _sanitize(png_with_metadata(source), "image/png")

    assert "iCCP" not in png_chunks(clean.data)
    # sRGB → sRGB 변환이라 색이 거의 그대로여야 한다
    diff = np.abs(
        np.asarray(source, dtype=np.int16)
        - np.asarray(_decode(clean).convert("RGB"), dtype=np.int16)
    )
    assert diff.max() <= 2


def test_broken_icc_profile_still_produces_clean_image(caplog) -> None:
    clean = _sanitize(png_with_metadata(icc_profile=b"not-a-real-profile"), "image/png")

    assert "iCCP" not in png_chunks(clean.data)
    assert "not-a-real-profile" not in caplog.text


# ---------- 색 모드 ----------


def test_cmyk_jpeg_becomes_rgb() -> None:
    buffer = io.BytesIO()
    Image.new("CMYK", (16, 16), (0, 255, 255, 0)).save(buffer, "JPEG")

    clean = _sanitize(buffer.getvalue())

    assert _decode(clean).mode == "RGB"


def test_grayscale_jpeg_stays_grayscale() -> None:
    buffer = io.BytesIO()
    Image.new("L", (16, 16), 128).save(buffer, "JPEG")

    assert _decode(_sanitize(buffer.getvalue())).mode == "L"


def _sixteen_bit_png(values: np.ndarray, **save_options) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(values.astype(np.uint16)).save(buffer, "PNG", **save_options)
    data = buffer.getvalue()
    assert data[24] == 16  # IHDR의 비트 깊이. 정말 16비트로 저장됐는지
    return data


def test_sixteen_bit_grayscale_is_scaled_not_clipped() -> None:
    values = np.array([[0, 1000, 30000, 65535]])

    decoded = _decode(_sanitize(_sixteen_bit_png(values), "image/png"))

    assert decoded.mode == "L"
    # 255에서 자르면 [0, 255, 255, 255]가 된다
    assert list(np.asarray(decoded)[0]) == [0, 4, 117, 255]


def test_sixteen_bit_grayscale_text_stays_readable() -> None:
    page = Image.new("L", (240, 60), 235)
    ImageDraw.Draw(page).text((10, 15), "Tylenol 500mg 3 x 5", fill=40, font_size=22)
    expected = np.asarray(page).astype(np.int32)

    data = _sixteen_bit_png(expected * 257, exif=fake_exif(1).tobytes())
    result = np.asarray(_decode(_sanitize(data, "image/png"))).astype(np.int32)

    # 8비트 원본과 같다. 글자와 배경의 밝기 차이도 그대로다
    assert np.array_equal(result, expected)
    assert result.max() - result.min() >= 190


def test_sixteen_bit_grayscale_orientation_is_applied() -> None:
    values = np.zeros((20, 40))
    values[:, :20] = 65535
    data = _sixteen_bit_png(values, exif=fake_exif(6).tobytes())

    result = np.asarray(_decode(_sanitize(data, "image/png")))

    assert result.shape == (40, 20)
    assert result[5, 10] == 255 and result[35, 10] == 0


def test_png_transparency_is_kept() -> None:
    source = Image.new("RGBA", (8, 8), (255, 0, 0, 0))
    source.putpixel((0, 0), (0, 0, 255, 255))
    buffer = io.BytesIO()
    source.save(buffer, "PNG")

    decoded = _decode(_sanitize(buffer.getvalue(), "image/png"))

    assert decoded.mode == "RGBA"
    assert decoded.getpixel((0, 0)) == (0, 0, 255, 255)
    assert decoded.getpixel((4, 4))[3] == 0


def test_palette_png_with_transparency_becomes_rgba() -> None:
    source = Image.new("P", (8, 8), 0)
    source.putpalette([255, 0, 0, 0, 0, 255] + [0] * 762)
    source.putpixel((1, 1), 1)
    buffer = io.BytesIO()
    source.save(buffer, "PNG", transparency=0)

    decoded = _decode(_sanitize(buffer.getvalue(), "image/png"))

    assert decoded.mode == "RGBA"
    assert decoded.getpixel((0, 0))[3] == 0
    assert decoded.getpixel((1, 1)) == (0, 0, 255, 255)


# ---------- 실제 이미지인지 ----------


def test_empty_file_is_invalid() -> None:
    _assert_invalid_image(b"")


def test_text_file_named_jpg_is_invalid() -> None:
    _assert_invalid_image(b"this is not an image", "image/jpeg")


def test_gif_is_invalid() -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buffer, "GIF")

    _assert_invalid_image(buffer.getvalue(), None)


def test_truncated_jpeg_is_invalid() -> None:
    data = jpeg_with_metadata(photo_like_image())

    _assert_invalid_image(data[: len(data) // 2])


def test_jpeg_signature_with_garbage_is_invalid() -> None:
    _assert_invalid_image(b"\xff\xd8\xff" + b"\x00" * 200)


def test_declared_type_must_match_content() -> None:
    _assert_invalid_image(jpeg_with_metadata(), "image/png")


def test_declared_other_image_type_is_invalid() -> None:
    _assert_invalid_image(jpeg_with_metadata(), "image/gif")


@pytest.mark.parametrize("declared", [None, "application/octet-stream"])
def test_unspecified_declared_type_uses_content(declared: str | None) -> None:
    assert _sanitize(jpeg_with_metadata(), declared).media_type == "image/jpeg"


@pytest.mark.parametrize("alias", ["image/jpg", "image/pjpeg"])
def test_jpeg_aliases_are_accepted_but_content_is_still_checked(alias: str) -> None:
    clean = _sanitize(jpeg_with_metadata(), alias)
    assert clean.media_type == "image/jpeg"
    _assert_clean_jpeg(clean)

    _assert_invalid_image(b"this is not an image", alias)
    _assert_invalid_image(png_with_metadata(), alias)
    png_only = ImagePolicy(
        max_file_bytes=MIB, max_files=1, allowed_media_types=frozenset({"image/png"})
    )
    _assert_invalid_image(jpeg_with_metadata(), alias, policy=png_only)


def test_type_not_allowed_by_policy_is_invalid() -> None:
    jpeg_only = ImagePolicy(
        max_file_bytes=MIB, max_files=1, allowed_media_types=frozenset({"image/jpeg"})
    )

    _assert_invalid_image(png_with_metadata(), "image/png", policy=jpeg_only)


def test_too_many_pixels_is_rejected_before_decoding(monkeypatch) -> None:
    def fail_load(self):
        raise AssertionError("픽셀을 풀기 전에 거절해야 한다")

    monkeypatch.setattr(ImageFile.ImageFile, "load", fail_load)
    small = ImagePolicy(max_file_bytes=MIB, max_files=1, max_pixels=40 * 20 - 1)

    _assert_invalid_image(jpeg_with_metadata(two_color_image((40, 20))), policy=small)


def test_pixel_limit_is_inclusive() -> None:
    exact = ImagePolicy(max_file_bytes=MIB, max_files=1, max_pixels=40 * 20)

    assert (
        _sanitize(jpeg_with_metadata(two_color_image((40, 20))), policy=exact).width
        == 40
    )


def test_red_marker_color_constant_matches_fixture() -> None:
    # 회전 테스트가 기대하는 색이 합성 이미지와 같은지 (테스트 자체 확인)
    assert two_color_image().getpixel((0, 0)) == RED


# ---------- 애니메이션·다중 프레임 ----------


def test_fixture_apng_and_mpo_really_have_two_frames() -> None:
    for data in (apng_bytes(), mpo_bytes()):
        with Image.open(io.BytesIO(data)) as image:
            assert image.n_frames == 2
    assert b"acTL" in apng_bytes()


@pytest.mark.parametrize("declared", ["image/png", None, "application/octet-stream"])
def test_animated_png_is_invalid(declared: str | None) -> None:
    _assert_invalid_image(apng_bytes(), declared)


def test_animated_png_named_as_jpeg_is_invalid() -> None:
    # 확장자·신고 형식이 아니라 내용으로 판단한다
    _assert_invalid_image(apng_bytes(), "image/jpeg")


@pytest.mark.parametrize("declared", ["image/jpeg", None])
def test_multi_picture_jpeg_is_invalid(declared: str | None) -> None:
    # MPO(주 이미지 + 보조 이미지)도 프레임 2개로 읽혀 거절된다. 휴대폰 HDR 사진 처리는 협의 사항 (#49)
    _assert_invalid_image(mpo_bytes(), declared)


def test_single_frame_png_saved_with_save_all_is_accepted() -> None:
    buffer = io.BytesIO()
    two_color_image().save(buffer, "PNG", save_all=True, append_images=[])

    assert _sanitize(buffer.getvalue(), "image/png").media_type == "image/png"


# ---------- 다시 저장한 사진의 크기 한도 ----------


def test_base64_size() -> None:
    assert [base64_size(n) for n in (0, 1, 2, 3, 4, 6)] == [0, 4, 4, 4, 8, 8]


def test_prescription_output_limit_and_base64_size() -> None:
    assert POLICY.output_limit_bytes == 12 * MIB
    assert POLICY.max_output_base64_bytes == 16 * MIB


def test_output_limit_defaults_to_file_limit() -> None:
    policy = ImagePolicy(max_file_bytes=MIB, max_files=1)

    assert policy.output_limit_bytes == MIB


def test_output_limit_must_be_positive() -> None:
    with pytest.raises(ValueError):
        ImagePolicy(max_file_bytes=MIB, max_files=1, max_output_bytes=0)


def test_reencoding_can_grow_low_quality_jpeg() -> None:
    original = low_quality_noise_jpeg()

    clean = _sanitize(original)

    assert len(clean.data) > 2 * len(original)


def test_output_over_limit_is_invalid_even_if_input_is_within_limit() -> None:
    original = low_quality_noise_jpeg()
    output_size = len(_sanitize(original).data)
    tight = ImagePolicy(
        max_file_bytes=MIB, max_files=1, max_output_bytes=output_size - 1
    )

    assert len(original) <= tight.max_file_bytes
    _assert_invalid_image(original, policy=tight)


def test_output_exactly_at_limit_is_accepted() -> None:
    original = low_quality_noise_jpeg()
    output_size = len(_sanitize(original).data)
    exact = ImagePolicy(max_file_bytes=MIB, max_files=1, max_output_bytes=output_size)

    assert len(_sanitize(original, policy=exact).data) == output_size
