"""Persistence models for messaging. Other modules must not import these."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKey
from app.modules.messaging.domain import Side

_SIDES = ", ".join(f"'{s.value}'" for s in Side)


class Conversation(UUIDPrimaryKey, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("(garage_id IS NULL) <> (other_user_id IS NULL)", name="one_counterpart"),
        # Two users are stored in id order, so each pair has one conversation (and no self-chat).
        CheckConstraint("other_user_id IS NULL OR user_id < other_user_id", name="users_ordered"),
        CheckConstraint(f"blocked_by IS NULL OR blocked_by IN ({_SIDES})", name="blocked_by_valid"),
        CheckConstraint("(blocked_by IS NULL) = (blocked_at IS NULL)", name="blocked_together"),
        Index(
            "uq_conversations_user_garage",
            "user_id",
            "garage_id",
            unique=True,
            postgresql_where=text("garage_id IS NOT NULL"),
        ),
        Index(
            "uq_conversations_user_pair",
            "user_id",
            "other_user_id",
            unique=True,
            postgresql_where=text("other_user_id IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    garage_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=True, index=True
    )
    other_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When each side last opened the conversation (the garage side is shared by its staff).
    user_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    other_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    blocked_by: Mapped[str | None] = mapped_column(String(10))
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(UUIDPrimaryKey, Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(f"sender_side IN ({_SIDES})", name="sender_side_valid"),
        CheckConstraint("body <> ''", name="body_not_empty"),
        Index("ix_messages_conversation_id_created_at", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    sender_side: Mapped[str] = mapped_column(String(10), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
