"""Persistence model for the audit log. Other modules must not import this."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKey


class AuditEntry(UUIDPrimaryKey, Base):
    """One admin or operator action. Rows are never updated or deleted: a
    database trigger (migration 7c1f0a9e2b3d) refuses UPDATE and DELETE.

    `actor_id` is NULL for the command-line tools, which run without a login.
    `details` holds ids, statuses and the admin's note; never passwords,
    tokens or personal data the action did not need.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint("action ~ '^[a-z_]+\\.[a-z_]+$'", name="action_format"),
        CheckConstraint("entity_type ~ '^[a-z_]+$'", name="entity_type_format"),
        Index("ix_audit_log_created_at", text("created_at DESC")),
        Index("ix_audit_log_entity", "entity_type", "entity_id"),
    )

    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
