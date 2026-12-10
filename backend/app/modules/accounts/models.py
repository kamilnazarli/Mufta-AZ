"""Persistence models for accounts. Other modules must not import these."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import Timestamps, UUIDPrimaryKey
from app.modules.accounts.domain import Language, Role


def _in(column: str, values: type[Role] | type[Language]) -> str:
    allowed = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IN ({allowed})"


class User(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (
        # Emails are normalised to lowercase before saving, so a plain unique
        # constraint is case-insensitive in practice; the check enforces that.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(_in("role", Role), name="role_valid"),
        CheckConstraint(_in("preferred_language", Language), name="preferred_language_valid"),
    )

    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    preferred_language: Mapped[str] = mapped_column(
        String(2), nullable=False, server_default=Language.AZ.value
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class UserSession(UUIDPrimaryKey, Base):
    """A login session. Only SHA-256 hashes of the cookie tokens are stored.

    Validity is decided by app.modules.accounts.domain.session_is_valid:
    absolute expiry (expires_at) and idle expiry (last_seen_at).
    """

    __tablename__ = "sessions"
    __table_args__ = (CheckConstraint("expires_at > created_at", name="expires_after_created"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False, unique=True)
    csrf_token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
