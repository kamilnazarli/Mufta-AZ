"""Integration tests: database constraints on users and sessions (PostgreSQL)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.accounts.domain import Role, new_session_times
from app.modules.accounts.models import User, UserSession
from app.modules.accounts.security import hash_password, hash_token, new_token


def _user(**overrides: object) -> User:
    values: dict[str, object] = {
        "email": f"user-{uuid.uuid4().hex[:8]}@example.az",
        "password_hash": hash_password("correct horse battery"),
        "full_name": "Test User",
        "role": Role.CUSTOMER.value,
    }
    values.update(overrides)
    return User(**values)


def _session_for(user: User, now: datetime) -> UserSession:
    times = new_session_times(now)
    return UserSession(
        user_id=user.id,
        token_hash=hash_token(new_token()),
        csrf_token_hash=hash_token(new_token()),
        created_at=times.created_at,
        last_seen_at=times.last_seen_at,
        expires_at=times.expires_at,
    )


def test_user_defaults(db_session: Session) -> None:
    user = _user()
    db_session.add(user)
    db_session.flush()
    db_session.refresh(user)

    assert user.preferred_language == "az"
    assert user.is_active is True
    assert user.created_at is not None
    assert user.updated_at is not None


def test_duplicate_email_is_rejected(db_session: Session) -> None:
    db_session.add(_user(email="same@example.az"))
    db_session.flush()

    db_session.add(_user(email="same@example.az"))
    with pytest.raises(IntegrityError, match="uq_users_email"):
        db_session.flush()


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("email", "Mixed@Example.az", "ck_users_email_lowercase"),
        ("role", "SUPERUSER", "ck_users_role_valid"),
        ("preferred_language", "ru", "ck_users_preferred_language_valid"),
    ],
)
def test_user_check_constraints(
    db_session: Session, field: str, value: str, constraint: str
) -> None:
    db_session.add(_user(**{field: value}))

    with pytest.raises(IntegrityError, match=constraint):
        db_session.flush()


def test_session_must_expire_after_creation(db_session: Session) -> None:
    user = _user()
    db_session.add(user)
    db_session.flush()
    now = datetime.now(UTC)
    session = _session_for(user, now)
    session.expires_at = now - timedelta(seconds=1)
    db_session.add(session)

    with pytest.raises(IntegrityError, match="ck_sessions_expires_after_created"):
        db_session.flush()


def test_duplicate_session_token_hash_is_rejected(db_session: Session) -> None:
    user = _user()
    db_session.add(user)
    db_session.flush()
    first = _session_for(user, datetime.now(UTC))
    second = _session_for(user, datetime.now(UTC))
    second.token_hash = first.token_hash
    db_session.add_all([first, second])

    with pytest.raises(IntegrityError, match="uq_sessions_token_hash"):
        db_session.flush()


def test_deleting_user_deletes_their_sessions(db_session: Session) -> None:
    user = _user()
    db_session.add(user)
    db_session.flush()
    db_session.add(_session_for(user, datetime.now(UTC)))
    db_session.flush()

    db_session.delete(user)
    db_session.flush()
    db_session.expire_all()

    remaining = db_session.scalars(select(UserSession).where(UserSession.user_id == user.id)).all()
    assert remaining == []
