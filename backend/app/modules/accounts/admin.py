"""Admin use cases for user accounts: list users, disable and enable them.

Called only by the admin API (`/admin/users`). Each function is one
transaction and writes an audit entry for every change it makes.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.accounts import repository
from app.modules.accounts.domain import Language, Role
from app.modules.accounts.models import User, UserSession
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity


@dataclass(frozen=True)
class AdminUserView:
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    preferred_language: Language
    is_active: bool
    created_at: datetime
    last_seen_at: datetime | None  # latest activity of a session that still exists


def list_users(
    db: Session,
    *,
    q: str | None,
    role: Role | None,
    active: bool | None,
    limit: int,
    offset: int,
) -> tuple[list[AdminUserView], int]:
    """Users, newest first. `q` matches part of the email or the full name."""
    conditions = []
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        conditions.append(
            or_(User.email.ilike(pattern, escape="\\"), User.full_name.ilike(pattern, escape="\\"))
        )
    if role is not None:
        conditions.append(User.role == role.value)
    if active is not None:
        conditions.append(User.is_active.is_(active))
    total = db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    users = db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    seen = _last_seen(db, [u.id for u in users])
    return [_view(u, seen.get(u.id)) for u in users], total


def get_user(db: Session, *, user_id: uuid.UUID) -> AdminUserView:
    user = repository.get_user_by_id(db, user_id)
    if user is None:
        raise _not_found()
    return _view(user, _last_seen(db, [user.id]).get(user.id))


def set_active(
    db: Session,
    *,
    admin_id: uuid.UUID,
    user_id: uuid.UUID,
    active: bool,
    reason: str | None,
) -> AdminUserView:
    """Disable (with a reason) or enable an account. Safe to repeat.

    Disabling ends every session of the user at once, so re-enabling later
    does not bring old logins back. Admin accounts (the caller's own
    included) cannot be disabled here: that stays a command-line task.
    """
    user = db.scalars(select(User).where(User.id == user_id).with_for_update()).one_or_none()
    if user is None:
        db.rollback()
        raise _not_found()
    if Role(user.role) is Role.ADMIN:
        db.rollback()
        raise AppError(409, "cannot_change_admin", "Admin accounts cannot be disabled here.")
    if user.is_active != active:
        user.is_active = active
        if not active:
            repository.delete_all_sessions(db, user_id=user.id)
        audit.record(
            db,
            actor_id=admin_id,
            action=AuditAction.USER_ENABLED if active else AuditAction.USER_DISABLED,
            entity_type=AuditEntity.USER,
            entity_id=user.id,
            details={"reason": reason} if reason else {},
        )
    db.commit()
    return get_user(db, user_id=user_id)


def full_names(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Full names for admin screens (never for public pages: use public_names)."""
    return repository.get_full_names(db, user_ids)


def _last_seen(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, datetime]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(UserSession.user_id, func.max(UserSession.last_seen_at))
        .where(UserSession.user_id.in_(user_ids))
        .group_by(UserSession.user_id)
    )
    return {user_id: seen for user_id, seen in rows}


def _view(user: User, last_seen_at: datetime | None) -> AdminUserView:
    return AdminUserView(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=Role(user.role),
        preferred_language=Language(user.preferred_language),
        is_active=user.is_active,
        created_at=user.created_at,
        last_seen_at=last_seen_at,
    )


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _not_found() -> AppError:
    return AppError(404, "not_found", "User not found.")
