"""Photo rules without I/O: what is accepted and how it is cleaned (DESIGN.md §9).

Every upload is decoded with Pillow, so the type comes from the image data,
never from the file name or the client's MIME type. The image is then
re-encoded: that drops EXIF metadata (including GPS location) and anything
hidden after the image data, and caps the size.
"""

import io
import threading
import warnings
from dataclasses import dataclass
from enum import StrEnum

from PIL import Image, ImageOps, UnidentifiedImageError

# Longest side after processing.
MAX_DIMENSION = 2560
# Garage photos all get one shape and size (owner decision, 2026-12-21): centre-cropped
# to 3:2 and at most 1600×1067. Smaller photos are cropped, never enlarged.
GARAGE_PHOTO_SIZE = (1600, 1067)
# Decoded size limit: refuses "decompression bombs" (a small file that
# expands to a huge image in memory). 50 megapixels covers phone cameras.
MAX_PIXELS = 50_000_000

_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class OwnerType(StrEnum):
    REPAIR_REQUEST = "REPAIR_REQUEST"
    PROGRESS_UPDATE = "PROGRESS_UPDATE"
    ADDITIONAL_WORK = "ADDITIONAL_WORK"
    GARAGE = "GARAGE"


class PhotoRejected(Exception):
    """The upload is not a usable JPEG, PNG or WebP image."""


@dataclass(frozen=True)
class ProcessedPhoto:
    data: bytes
    content_type: str
    width: int
    height: int


# One photo at a time: several huge ones together can use up a small server's memory.
_one_at_a_time = threading.Lock()


def process_photo(raw: bytes, *, fit: tuple[int, int] | None = None) -> ProcessedPhoto:
    """Check that `raw` is a JPEG, PNG or WebP image and return a clean copy.

    With `fit`, the photo is centre-cropped to that shape and shrunk to at most
    that size (never enlarged). Raises PhotoRejected for anything else, for
    corrupt files and for images too large to decode safely.
    """
    with _one_at_a_time:
        return _process(raw, fit)


def _fit(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    ratio = size[0] / size[1]
    width = min(size[0], image.width, round(image.height * ratio))
    return ImageOps.fit(image, (width, max(1, round(width / ratio))), Image.Resampling.LANCZOS)


def _process(raw: bytes, fit: tuple[int, int] | None) -> ProcessedPhoto:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as opened:
                image_format = opened.format
                if image_format not in _FORMATS:
                    raise PhotoRejected("Only JPEG, PNG and WebP photos are accepted.")
                if opened.width * opened.height > MAX_PIXELS:
                    raise PhotoRejected("The photo is too large to process.")
                # Save memory (a full-size photo is ~200 MB): read JPEGs at a reduced size
                # where possible, and shrink before anything copies the image.
                opened.draft(None, (MAX_DIMENSION, MAX_DIMENSION))
                opened.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
                opened.load()
                # Turn the picture upright before the orientation tag is dropped.
                image = ImageOps.exif_transpose(opened)
    except PhotoRejected:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        ValueError,
        SyntaxError,
    ) as exc:
        raise PhotoRejected("The file is not a readable JPEG, PNG or WebP photo.") from exc

    if fit is not None:
        image = _fit(image, fit)
    out = io.BytesIO()
    if image_format == "JPEG":
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        image.save(out, format="JPEG", quality=85, optimize=True)
    elif image_format == "PNG":
        image.save(out, format="PNG", optimize=True)
    else:
        image.save(out, format="WEBP", quality=85)
    return ProcessedPhoto(
        data=out.getvalue(),
        content_type=_FORMATS[image_format],
        width=image.width,
        height=image.height,
    )
