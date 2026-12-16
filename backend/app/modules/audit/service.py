"""Writing and reading the audit log.

Other modules call `record` inside their own transaction, before they
commit, so an entry exists exactly when the action happened.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.audit.domain import NOTE_MAX_LENGTH, AuditAction, AuditEntity
from app.modules.audit.models import AuditEntry


@dataclass(frozen=True)
class AuditEntryView:
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: uuid.UUID
    details: dict[str, Any]
    created_at: datetime


def record(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    action: AuditAction,
    entity_type: AuditEntity,
    entity_id: uuid.UUID,
    details: dict[str, Any] | None = None,
) -> None:
    """Add one entry (not committed: the caller's transaction owns it).

    `details` values must be JSON-safe; strings are cut to NOTE_MAX_LENGTH.
    """
    safe = {
        key: value[:NOTE_MAX_LENGTH] if isinstance(value, str) else value
        for key, value in (details or {}).items()
    }
    db.add(
        AuditEntry(
            actor_id=actor_id,
            action=action.value,
            entity_type=entity_type.value,
            entity_id=entity_id,
            details=safe,
        )
    )


def list_entries(
    db: Session,
    *,
    entity_type: AuditEntity | None,
    entity_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[AuditEntryView], int]:
    """Entries, newest first, optionally for one entity type, entity or actor."""
    conditions = []
    if entity_type is not None:
        conditions.append(AuditEntry.entity_type == entity_type.value)
    if entity_id is not None:
        conditions.append(AuditEntry.entity_id == entity_id)
    if actor_id is not None:
        conditions.append(AuditEntry.actor_id == actor_id)
    total = db.scalar(select(func.count()).select_from(AuditEntry).where(*conditions)) or 0
    rows = db.scalars(
        select(AuditEntry)
        .where(*conditions)
        .order_by(AuditEntry.created_at.desc(), AuditEntry.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        AuditEntryView(
            id=r.id,
            actor_id=r.actor_id,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            details=r.details,
            created_at=r.created_at,
        )
        for r in rows
    ], total
