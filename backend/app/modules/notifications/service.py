"""Notifications: other modules call `notify` inside their own transaction; the
API lists them and marks them read."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.notifications.domain import NotificationKind
from app.modules.notifications.models import Notification


@dataclass(frozen=True)
class NotificationView:
    id: uuid.UUID
    kind: NotificationKind
    payload: dict[str, Any]
    read: bool
    created_at: datetime


def notify(
    db: Session,
    user_ids: Iterable[uuid.UUID],
    kind: NotificationKind,
    payload: dict[str, Any],
    *,
    skip: uuid.UUID | None = None,
) -> None:
    """Add one notification per user (not committed: the caller's transaction
    owns it). `skip` leaves out the user who caused the event."""
    for user_id in dict.fromkeys(user_ids):  # each user once, in order
        if user_id != skip:
            db.add(Notification(user_id=user_id, kind=kind.value, payload=payload))


def list_notifications(
    db: Session, *, user_id: uuid.UUID, unread_only: bool, limit: int, offset: int
) -> tuple[list[NotificationView], int]:
    condition = Notification.user_id == user_id
    if unread_only:
        condition = condition & Notification.read_at.is_(None)
    total = db.scalar(select(func.count()).select_from(Notification).where(condition)) or 0
    rows = db.scalars(
        select(Notification)
        .where(condition)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_view(n) for n in rows], total


def unread_count(db: Session, *, user_id: uuid.UUID) -> int:
    statement = select(func.count()).where(
        Notification.user_id == user_id, Notification.read_at.is_(None)
    )
    return db.scalar(statement) or 0


def mark_read(
    db: Session, *, user_id: uuid.UUID, notification_id: uuid.UUID | None, now: datetime
) -> None:
    """Mark one notification (or, with None, all of them) read. Safe to repeat;
    another user's notification id is simply not found."""
    statement = (
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=now)
    )
    if notification_id is not None:
        statement = statement.where(Notification.id == notification_id)
    db.execute(statement)
    db.commit()


def mark_messages_read(
    db: Session, *, user_ids: Iterable[uuid.UUID], conversation_id: uuid.UUID, now: datetime
) -> None:
    """Mark these users' new-message notifications for one conversation read
    (not committed: the caller's transaction owns it)."""
    db.execute(
        update(Notification)
        .where(
            Notification.user_id.in_(list(user_ids)),
            Notification.read_at.is_(None),
            Notification.kind == NotificationKind.MESSAGE_RECEIVED.value,
            Notification.payload["conversation_id"].astext == str(conversation_id),
        )
        .values(read_at=now)
    )


def _view(n: Notification) -> NotificationView:
    return NotificationView(
        id=n.id,
        kind=NotificationKind(n.kind),
        payload=n.payload,
        read=n.read_at is not None,
        created_at=n.created_at,
    )
