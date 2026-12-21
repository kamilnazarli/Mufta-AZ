"""Receiving one photo upload over HTTP, shared by every photo route (DESIGN.md §9).

The owning module's route calls `receive_photo`, then hands the cleaned photo
to its own service, which checks access and state and stores it.
"""

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.modules.media.domain import PhotoRejected, ProcessedPhoto, process_photo

# Room for the multipart framing around the file itself.
MULTIPART_OVERHEAD_BYTES = 64 * 1024

UPLOAD_DESCRIPTION = (
    "`multipart/form-data` with one file in the `file` field: JPEG, PNG or WebP. "
    "The type is checked from the image itself. The photo is re-encoded, which removes "
    "its metadata (including GPS location), and its longer side is capped at 2560 px."
)


async def receive_photo(
    request: Request, limiter: RateLimiter, key: str, *, fit: tuple[int, int] | None = None
) -> ProcessedPhoto:
    """Read the `file` field of a `multipart/form-data` upload and return a
    cleaned copy (cropped to `fit`, if given; see `process_photo`). Counts
    against `limiter` under `key` once the photo is valid.

    Raises AppError 411, 413, 415, 422 (`photo_missing`) or 429.
    """
    limit = get_settings().max_upload_bytes
    # Refuse oversized uploads before reading the body.
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise AppError(411, "length_required", "The upload must state its size.")
    if int(length) > limit + MULTIPART_OVERHEAD_BYTES:
        raise _too_large(limit)
    wait = limiter.retry_after(key)
    if wait is not None:
        raise AppError(
            429,
            "rate_limited",
            "You have uploaded many photos recently. Please try again later.",
            headers={"Retry-After": str(wait)},
        )
    async with request.form(max_files=1, max_fields=0) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise AppError(422, "photo_missing", "Choose a photo to upload.")
        raw = await upload.read(limit + 1)
    if len(raw) > limit:
        raise _too_large(limit)
    try:
        photo = await run_in_threadpool(process_photo, raw, fit=fit)
    except PhotoRejected as exc:
        raise AppError(415, "unsupported_photo", str(exc)) from None
    limiter.record(key)
    return photo


def _too_large(limit: int) -> AppError:
    megabytes = limit // (1024 * 1024)
    return AppError(413, "photo_too_large", f"A photo can be at most {megabytes} MB.")
