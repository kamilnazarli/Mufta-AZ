"""Persistence model for attachments. Other modules must not import this."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKey


class Attachment(UUIDPrimaryKey, Base):
    """One stored photo. `owner_type`/`owner_id` point at the record it belongs
    to (DESIGN.md §5); access is decided through that record (§9).

    `storage_key` is random and never derived from the file name. The
    content type comes from decoding the image, never from the client.
    """

    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint(
            "owner_type IN ('REPAIR_REQUEST', 'PROGRESS_UPDATE', 'ADDITIONAL_WORK', 'GARAGE')",
            name="owner_type_valid",
        ),
        CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'image/webp')", name="content_type_valid"
        ),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint("width > 0 AND height > 0", name="dimensions_positive"),
        Index("ix_attachments_owner", "owner_type", "owner_id"),
    )

    owner_type: Mapped[str] = mapped_column(String(30), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    storage_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(30), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
