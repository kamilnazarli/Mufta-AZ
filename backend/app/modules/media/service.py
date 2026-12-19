"""Attachment records and stored files, for the modules that own them.

The owning module checks access and state, holds its own row lock and owns
the transaction: functions here never commit.
"""

import logging
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.media.domain import OwnerType, ProcessedPhoto
from app.modules.media.models import Attachment
from app.modules.media.storage import Storage, StorageError

logger = logging.getLogger("app.media")


@dataclass(frozen=True)
class PhotoView:
    id: uuid.UUID
    content_type: str
    size_bytes: int
    width: int
    height: int
    created_at: datetime

    @property
    def url(self) -> str:
        """The API address that checks access and redirects to the file."""
        return f"/api/v1/attachments/{self.id}"


@dataclass(frozen=True)
class StoredFile:
    """What the download route needs: where the file is and what owns it."""

    id: uuid.UUID
    owner_type: OwnerType
    owner_id: uuid.UUID
    storage_key: str
    content_type: str


def photos_of(
    db: Session, owner_type: OwnerType, owner_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[PhotoView]]:
    """Photos per owner, oldest first. Owners without photos are absent."""
    ids = list(set(owner_ids))
    result: dict[uuid.UUID, list[PhotoView]] = defaultdict(list)
    if not ids:
        return result
    rows = db.scalars(
        select(Attachment)
        .where(Attachment.owner_type == owner_type.value, Attachment.owner_id.in_(ids))
        .order_by(Attachment.created_at, Attachment.id)
    )
    for row in rows:
        result[row.owner_id].append(_view(row))
    return result


def count_photos(db: Session, owner_type: OwnerType, owner_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Attachment)
            .where(Attachment.owner_type == owner_type.value, Attachment.owner_id == owner_id)
        )
        or 0
    )


def store_photo(
    db: Session,
    storage: Storage,
    *,
    owner_type: OwnerType,
    owner_id: uuid.UUID,
    uploaded_by: uuid.UUID,
    photo: ProcessedPhoto,
) -> tuple[PhotoView, str]:
    """Upload the file and add its row (not committed). Returns the view and
    the storage key, so the caller can remove the file if its commit fails.
    Raises StorageError when storage is unavailable (nothing is added then).
    """
    key = f"media/{uuid.uuid4()}"
    storage.put(key, photo.data, photo.content_type)
    row = Attachment(
        owner_type=owner_type.value,
        owner_id=owner_id,
        uploaded_by=uploaded_by,
        storage_key=key,
        content_type=photo.content_type,
        size_bytes=len(photo.data),
        width=photo.width,
        height=photo.height,
    )
    db.add(row)
    db.flush()
    db.refresh(row)
    return _view(row), key


def remove_photo(
    db: Session, *, owner_type: OwnerType, owner_id: uuid.UUID, attachment_id: uuid.UUID
) -> str | None:
    """Delete the row (not committed). Returns its storage key, or None if the
    owner has no such photo. Remove the file with `discard_file` after commit."""
    key = db.scalar(
        delete(Attachment)
        .where(
            Attachment.id == attachment_id,
            Attachment.owner_type == owner_type.value,
            Attachment.owner_id == owner_id,
        )
        .returning(Attachment.storage_key)
    )
    return key


def discard_file(storage: Storage, key: str) -> None:
    """Best-effort removal of a file whose row is gone (or was never saved).
    A failure leaves an unreferenced file behind, which is logged, not raised."""
    try:
        storage.delete(key)
    except StorageError:
        logger.warning("could not delete stored file %s; it is no longer referenced", key)


def storage_unavailable() -> AppError:
    """The error an owning module raises when saving a photo hit StorageError."""
    return AppError(
        503, "storage_unavailable", "Photos cannot be saved right now. Please try again later."
    )


def get_file(db: Session, attachment_id: uuid.UUID) -> StoredFile | None:
    row = db.get(Attachment, attachment_id)
    if row is None:
        return None
    return StoredFile(
        id=row.id,
        owner_type=OwnerType(row.owner_type),
        owner_id=row.owner_id,
        storage_key=row.storage_key,
        content_type=row.content_type,
    )


def _view(row: Attachment) -> PhotoView:
    return PhotoView(
        id=row.id,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        width=row.width,
        height=row.height,
        created_at=row.created_at,
    )
