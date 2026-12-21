"""Photo checks and cleaning (DESIGN.md §9): no database or storage needed."""

import io

import pytest
from PIL import Image

from app.modules.media.domain import (
    GARAGE_PHOTO_SIZE,
    MAX_DIMENSION,
    PhotoRejected,
    process_photo,
)
from tests.photos import GPS_IFD, image_bytes


@pytest.mark.parametrize(
    ("fmt", "content_type"),
    [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")],
)
def test_accepts_jpeg_png_and_webp(fmt: str, content_type: str) -> None:
    photo = process_photo(image_bytes(fmt))
    assert photo.content_type == content_type
    assert (photo.width, photo.height) == (64, 48)
    with Image.open(io.BytesIO(photo.data)) as reopened:
        assert reopened.format == fmt


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_strips_exif_including_gps(fmt: str) -> None:
    raw = image_bytes(fmt, gps=True)
    with Image.open(io.BytesIO(raw)) as original:
        assert GPS_IFD in original.getexif()  # the test image really carries GPS
    photo = process_photo(raw)
    with Image.open(io.BytesIO(photo.data)) as cleaned:
        assert len(cleaned.getexif()) == 0
        assert "exif" not in cleaned.info


def test_turns_the_picture_upright_before_dropping_the_orientation_tag() -> None:
    # Orientation 6: the camera stored it sideways; viewers rotate it 90°.
    photo = process_photo(image_bytes("JPEG", (64, 48), orientation=6))
    assert (photo.width, photo.height) == (48, 64)


def test_caps_the_longer_side() -> None:
    photo = process_photo(image_bytes("PNG", (MAX_DIMENSION * 2, 100), mode="L"))
    assert photo.width == MAX_DIMENSION
    assert photo.height == 50


def test_drops_data_hidden_after_the_image() -> None:
    raw = image_bytes("JPEG") + b"<script>alert(1)</script>"
    assert b"<script>" not in process_photo(raw).data


@pytest.mark.parametrize(
    "raw",
    [
        b"just some text renamed to .jpg",
        b"",
        b"%PDF-1.7 not an image",
        image_bytes("JPEG")[:200],  # truncated
        image_bytes("GIF"),
        image_bytes("BMP"),
    ],
    ids=["text", "empty", "pdf", "truncated-jpeg", "gif", "bmp"],
)
def test_refuses_anything_else(raw: bytes) -> None:
    with pytest.raises(PhotoRejected):
        process_photo(raw)


def test_refuses_images_too_large_to_decode_safely() -> None:
    # A small file that would expand to 64 megapixels in memory.
    raw = image_bytes("PNG", (8000, 8000), mode="L")
    assert len(raw) < 1_000_000
    with pytest.raises(PhotoRejected):
        process_photo(raw)


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        ((4000, 3000), (1600, 1067)),  # 4:3 camera photo: cropped, then shrunk
        ((1080, 1920), (1080, 720)),  # portrait phone photo: a 3:2 band from the middle
        ((2400, 800), (1200, 800)),  # panorama: the sides are cut
        ((600, 400), (600, 400)),  # already 3:2 and small: left as it is, never enlarged
    ],
)
def test_garage_photos_get_one_shape(size: tuple[int, int], expected: tuple[int, int]) -> None:
    photo = process_photo(image_bytes("JPEG", size), fit=GARAGE_PHOTO_SIZE)
    assert (photo.width, photo.height) == expected
    with Image.open(io.BytesIO(photo.data)) as reopened:
        assert reopened.size == expected
