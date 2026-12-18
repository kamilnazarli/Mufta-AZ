"""Queries for accounts. Repositories never commit; services own transactions."""

import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modules.accounts.models import AccountToken, User, UserSession


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalars(select(User).where(User.email == email)).one_or_none()


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def get_full_names(db: Session, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    ids = set(user_ids)
    if not ids:
        return {}
    rows = db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))
    return {user_id: full_name for user_id, full_name in rows}


def delete_other_sessions(db: Session, *, user_id: uuid.UUID, keep_session_id: uuid.UUID) -> None:
    db.execute(
        delete(UserSession).where(UserSession.user_id == user_id, UserSession.id != keep_session_id)
    )


def delete_all_sessions(db: Session, *, user_id: uuid.UUID) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))


def get_session_with_user(db: Session, token_hash: bytes) -> tuple[UserSession, User] | None:
    row = db.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.token_hash == token_hash)
    ).one_or_none()
    return None if row is None else (row[0], row[1])


def delete_session_by_token_hash(db: Session, token_hash: bytes) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == token_hash))


def delete_session(db: Session, session_id: uuid.UUID) -> None:
    db.execute(delete(UserSession).where(UserSession.id == session_id))


def touch_session(db: Session, session: UserSession, now: datetime) -> None:
    session.last_seen_at = now


def delete_tokens(db: Session, *, user_id: uuid.UUID, purpose: str) -> None:
    db.execute(
        delete(AccountToken).where(AccountToken.user_id == user_id, AccountToken.purpose == purpose)
    )


def get_token_with_user_for_update(
    db: Session, token_hash: bytes
) -> tuple[AccountToken, User] | None:
    """The token and its user, both locked, so two uses of one token cannot race."""
    row = db.execute(
        select(AccountToken, User)
        .join(User, User.id == AccountToken.user_id)
        .where(AccountToken.token_hash == token_hash)
        .with_for_update()
    ).one_or_none()
    return None if row is None else (row[0], row[1])
