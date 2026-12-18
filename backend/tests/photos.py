"""Helpers for photo tests: an in-memory storage and small generated images."""

import io
from dataclasses import dataclass, field

from PIL import Image

from app.modules.media.storage import StorageError


@dataclass
class MemoryStorage:
    """Stands in for S3 in API tests. `fail` makes every call raise StorageError."""

    files: dict[str, tuple[bytes, str]] = field(default_factory=dict)
    fail: bool = False

    def put(self, key: str, data: bytes, content_type: str) -> None:
        if self.fail:
            raise StorageError("down")
        self.files[key] = (data, content_type)

    def delete(self, key: str) -> None:
        if self.fail:
            raise StorageError("down")
        self.files.pop(key, None)

    def download_url(self, key: str, content_type: str) -> str:
        if self.fail:
            raise StorageError("down")
        return f"https://storage.test/{key}?signed=1"


GPS_IFD = 0x8825


def image_bytes(
    fmt: str = "JPEG",
    size: tuple[int, int] = (64, 48),
    *,
    gps: bool = False,
    orientation: int | None = None,
    mode: str = "RGB",
) -> bytes:
    image = Image.new(mode, size, "red" if mode == "RGB" else 0)
    exif = Image.Exif()
    if gps:
        exif[GPS_IFD] = {1: "N", 2: (40.0, 23.0, 21.0), 3: "E", 4: (49.0, 50.0, 50.0)}
    if orientation is not None:
        exif[0x0112] = orientation
    out = io.BytesIO()
    if fmt in ("JPEG", "WEBP", "PNG") and (gps or orientation is not None):
        image.save(out, format=fmt, exif=exif)
    else:
        image.save(out, format=fmt)
    return out.getvalue()
