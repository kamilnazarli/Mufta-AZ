"""Account use cases. This is the module's public interface for other modules.

Each function owns its transaction. Errors are AppErrors with stable codes.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.accounts import repository
from app.modules.accounts.domain import (
    Language,
    Role,
    check_password_policy,
    new_session_times,
    normalize_email,
    public_display_name,
    session_is_valid,
    session_needs_touch,
)
from app.modules.accounts.models import User, UserSession
from app.modules.accounts.security import (
    burn_password_check,
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    token_matches,
    verify_password,
)


@dataclass(frozen=True)
class CurrentUser:
    """The authenticated caller, as other modules see it (no ORM objects)."""

    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    preferred_language: Language
    created_at: datetime
    session_id: uuid.UUID


@dataclass(frozen=True)
class IssuedSession:
    """Raw tokens for the cookies. Only their hashes are stored."""

    token: str
    csrf_token: str
    expires_at: datetime


@dataclass(frozen=True)
class LoginResult:
    user: CurrentUser
    session: IssuedSession


def register_customer(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    phone: str | None,
    preferred_language: Language,
    now: datetime,
) -> LoginResult:
    """Create a customer account and log it in (owner decision, 2026-12-10)."""
    user = _create_user(
        db,
        email=email,
        password=password,
        full_name=full_name,
        phone=phone,
        preferred_language=preferred_language,
        role=Role.CUSTOMER,
    )
    issued, session = _start_session(db, user, now)
    db.commit()
    return LoginResult(user=_current_user(user, session), session=issued)


def login(
    db: Session,
    *,
    email: str,
    password: str,
    previous_token: str | None,
    now: datetime,
) -> LoginResult:
    """Check credentials and start a new session, ending the previous one."""
    user = repository.get_user_by_email(db, normalize_email(email))
    if user is None:
        burn_password_check(password)
        raise _invalid_credentials()
    if not verify_password(user.password_hash, password):
        raise _invalid_credentials()
    # Only revealed to someone who knows the correct password.
    if not user.is_active:
        raise AppError(403, "account_disabled", "This account has been disabled.")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    if previous_token:
        repository.delete_session_by_token_hash(db, hash_token(previous_token))

    issued, session = _start_session(db, user, now)
    db.commit()
    return LoginResult(user=_current_user(user, session), session=issued)


def logout(db: Session, *, token: str | None, csrf_token: str | None, now: datetime) -> None:
    """End the session. Safe to repeat: logging out twice is not an error.

    A live session is only ended with its CSRF token, so another site cannot
    log the user out.
    """
    if not token:
        return
    found = repository.get_session_with_user(db, hash_token(token))
    if found is None:
        return
    session, _user = found
    if session_is_valid(session.last_seen_at, session.expires_at, now):
        _check_csrf(session, csrf_token)
    repository.delete_session(db, session.id)
    db.commit()


def authenticate(
    db: Session,
    *,
    token: str | None,
    now: datetime,
    require_csrf: bool = False,
    csrf_token: str | None = None,
) -> CurrentUser | None:
    """Resolve a session cookie to the current user, enforcing expiry.

    Returns None when there is no valid session. Expired sessions and sessions
    of deactivated users are deleted. With require_csrf (state-changing
    requests), the CSRF token must match the session's, else 403 csrf_failed.
    """
    if not token:
        return None
    found = repository.get_session_with_user(db, hash_token(token))
    if found is None:
        return None
    session, user = found

    if not user.is_active or not session_is_valid(session.last_seen_at, session.expires_at, now):
        repository.delete_session(db, session.id)
        db.commit()
        return None

    if require_csrf:
        _check_csrf(session, csrf_token)
    if session_needs_touch(session.last_seen_at, now):
        repository.touch_session(db, session, now)
        db.commit()
    return _current_user(user, session)


@dataclass(frozen=True)
class ProfileChanges:
    """Requested changes. Only the fields named in `fields` are applied."""

    full_name: str | None = None
    phone: str | None = None
    preferred_language: Language | None = None
    fields: frozenset[str] = frozenset()


def update_profile(db: Session, *, user: CurrentUser, changes: ProfileChanges) -> CurrentUser:
    """Update the caller's own profile. Email and role cannot be changed here."""
    record = repository.get_user_by_id(db, user.id)
    if record is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    if "full_name" in changes.fields and changes.full_name is not None:
        record.full_name = changes.full_name
    if "phone" in changes.fields:
        record.phone = changes.phone  # None clears the phone number
    if "preferred_language" in changes.fields and changes.preferred_language is not None:
        record.preferred_language = changes.preferred_language.value
    db.commit()
    return replace(
        user,
        full_name=record.full_name,
        phone=record.phone,
        preferred_language=Language(record.preferred_language),
    )


def change_password(
    db: Session, *, user: CurrentUser, current_password: str, new_password: str
) -> None:
    """Change the caller's password and log out all their other sessions.

    The current session stays logged in.
    """
    record = repository.get_user_by_id(db, user.id)
    if record is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    if not verify_password(record.password_hash, current_password):
        raise AppError(422, "current_password_incorrect", "The current password is incorrect.")
    _check_password(new_password)
    if new_password == current_password:
        raise AppError(422, "password_unchanged", "The new password must be different.")

    record.password_hash = hash_password(new_password)
    repository.delete_other_sessions(db, user_id=user.id, keep_session_id=user.session_id)
    db.commit()


def set_password(db: Session, *, email: str, new_password: str) -> None:
    """Set a user's password and log out all their sessions.

    Only the command-line tool calls this: an operator's recovery for a
    forgotten password. Self-service reset by email waits for the email
    provider decision (DESIGN.md D-4).
    """
    record = repository.get_user_by_email(db, normalize_email(email))
    if record is None:
        raise AppError(404, "not_found", "No account uses this email.")
    _check_password(new_password)
    record.password_hash = hash_password(new_password)
    repository.delete_all_sessions(db, user_id=record.id)
    db.commit()


def create_admin(db: Session, *, email: str, password: str, full_name: str) -> uuid.UUID:
    """Create an administrator. Only the command-line tool calls this;
    admins cannot register through the API (owner decision, 2026-12-10)."""
    user = _create_user(
        db,
        email=email,
        password=password,
        full_name=full_name,
        phone=None,
        preferred_language=Language.AZ,
        role=Role.ADMIN,
    )
    db.commit()
    return user.id


def create_garage_staff(
    db: Session, *, email: str, password: str, full_name: str, phone: str | None = None
) -> uuid.UUID:
    """Create a garage-staff user inside the caller's transaction (not committed).

    Only the garages module calls this, so the user, the garage and the
    membership are created together or not at all. Garage staff cannot
    register through the API (owner decision, 2026-12-10).
    """
    user = _create_user(
        db,
        email=email,
        password=password,
        full_name=full_name,
        phone=phone,
        preferred_language=Language.AZ,
        role=Role.GARAGE_STAFF,
    )
    return user.id


def public_names(db: Session, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Public display names ("Aysel M.") for other modules' public content."""
    return {
        user_id: public_display_name(full_name)
        for user_id, full_name in repository.get_full_names(db, user_ids).items()
    }


def _check_password(password: str) -> None:
    problem = check_password_policy(password)
    if problem is not None:
        raise AppError(422, problem.value, "The password does not meet the requirements.")


def _create_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    phone: str | None,
    preferred_language: Language,
    role: Role,
) -> User:
    """Validate and insert a user (not committed)."""
    _check_password(password)
    email = normalize_email(email)
    if repository.get_user_by_email(db, email) is not None:
        raise _email_taken()

    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        phone=phone,
        role=role.value,
        preferred_language=preferred_language.value,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        # Two registrations for the same email raced; the constraint decides.
        db.rollback()
        if "uq_users_email" in str(exc.orig):
            raise _email_taken() from exc
        raise
    return user


def _start_session(db: Session, user: User, now: datetime) -> tuple[IssuedSession, UserSession]:
    token, csrf_token = new_token(), new_token()
    times = new_session_times(now)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token_hash=hash_token(csrf_token),
        created_at=times.created_at,
        last_seen_at=times.last_seen_at,
        expires_at=times.expires_at,
    )
    db.add(session)
    db.flush()
    return IssuedSession(token=token, csrf_token=csrf_token, expires_at=times.expires_at), session


def _current_user(user: User, session: UserSession) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=Role(user.role),
        preferred_language=Language(user.preferred_language),
        created_at=user.created_at,
        session_id=session.id,
    )


def _check_csrf(session: UserSession, csrf_token: str | None) -> None:
    if not csrf_token or not token_matches(csrf_token, session.csrf_token_hash):
        raise AppError(403, "csrf_failed", "Missing or invalid CSRF token.")


def _invalid_credentials() -> AppError:
    # Same error for unknown email and wrong password.
    return AppError(401, "invalid_credentials", "Email or password is incorrect.")


def _email_taken() -> AppError:
    return AppError(409, "email_taken", "An account with this email already exists.")
