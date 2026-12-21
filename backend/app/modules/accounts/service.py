"""Account use cases. This is the module's public interface for other modules.

Each function owns its transaction. Errors are AppErrors with stable codes.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.email import OutgoingEmail
from app.core.errors import AppError
from app.modules.accounts import emails, repository
from app.modules.accounts.domain import (
    TOKEN_LIFETIMES,
    Language,
    Role,
    TokenPurpose,
    check_password_policy,
    new_session_times,
    normalize_email,
    public_display_name,
    session_is_valid,
    session_needs_touch,
    token_is_usable,
)
from app.modules.accounts.models import AccountToken, User, UserSession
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
    email_verified: bool = False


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
) -> uuid.UUID:
    """Create a customer account. It can log in only after confirming its email
    (owner decision, 2026-12-21): send it `request_email_verification`."""
    user = _create_user(
        db,
        email=email,
        password=password,
        full_name=full_name,
        phone=phone,
        preferred_language=preferred_language,
        role=Role.CUSTOMER,
    )
    db.commit()
    return user.id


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
    if user.email_verified_at is None:
        raise AppError(
            403, "email_not_verified", "Please confirm your email first with the link we sent you."
        )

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

    Only the command-line tool calls this: an operator's recovery when the
    user cannot use the emailed reset link.
    """
    record = repository.get_user_by_email(db, normalize_email(email))
    if record is None:
        raise AppError(404, "not_found", "No account uses this email.")
    _check_password(new_password)
    record.password_hash = hash_password(new_password)
    repository.delete_all_sessions(db, user_id=record.id)
    db.commit()


# --- Password reset and email verification (owner approval 2026-12-18) -------------


def request_password_reset(
    db: Session, *, email: str, frontend_base_url: str, now: datetime
) -> OutgoingEmail | None:
    """Issue a reset token and return the email to send, or None.

    None for an unknown or disabled account: the caller answers the same in
    every case, so the response does not reveal whether the account exists.
    """
    user = repository.get_user_by_email(db, normalize_email(email))
    if user is None or not user.is_active:
        return None
    token = _issue_token(db, user, TokenPurpose.PASSWORD_RESET, now)
    db.commit()
    return _compose(user, TokenPurpose.PASSWORD_RESET, token, frontend_base_url)


def reset_password(db: Session, *, token: str, new_password: str, now: datetime) -> None:
    """Set a new password with an emailed token and log out every session.

    Opening the link proves the user reads that inbox, so the email also
    counts as verified. The user is not logged in: they log in with the new
    password.
    """
    _check_password(new_password)
    record, user = _use_token(db, token, TokenPurpose.PASSWORD_RESET, now)
    user.password_hash = hash_password(new_password)
    if user.email_verified_at is None and record.email == user.email:
        user.email_verified_at = now
    repository.delete_all_sessions(db, user_id=user.id)
    db.commit()


def request_email_verification(
    db: Session, *, user_id: uuid.UUID, frontend_base_url: str, now: datetime
) -> OutgoingEmail:
    """Issue a verification token for the user's current email."""
    user = repository.get_user_by_id(db, user_id)
    if user is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    if user.email_verified_at is not None:
        raise AppError(409, "email_already_verified", "Your email is already verified.")
    token = _issue_token(db, user, TokenPurpose.EMAIL_VERIFICATION, now)
    db.commit()
    return _compose(user, TokenPurpose.EMAIL_VERIFICATION, token, frontend_base_url)


def resend_email_verification(
    db: Session, *, email: str, frontend_base_url: str, now: datetime
) -> OutgoingEmail | None:
    """A new confirmation link for someone who cannot log in yet, or None.

    None for an unknown, disabled or already confirmed account: the caller
    answers the same in every case, so the response reveals nothing.
    """
    user = repository.get_user_by_email(db, normalize_email(email))
    if user is None or not user.is_active or user.email_verified_at is not None:
        return None
    token = _issue_token(db, user, TokenPurpose.EMAIL_VERIFICATION, now)
    db.commit()
    return _compose(user, TokenPurpose.EMAIL_VERIFICATION, token, frontend_base_url)


def confirm_email_manually(db: Session, *, email: str, now: datetime) -> None:
    """Operator command: mark an account's email confirmed, e.g. when the
    confirmation email never arrives."""
    user = repository.get_user_by_email(db, normalize_email(email))
    if user is None:
        raise AppError(404, "user_not_found", "No account has that email.")
    if user.email_verified_at is None:
        user.email_verified_at = now
    db.commit()


def verify_email(db: Session, *, token: str, now: datetime) -> None:
    """Mark the email verified with an emailed token. Needs no login, since the
    link may be opened on another device.

    Safe to repeat: opening the same link again after it verified the address
    succeeds and changes nothing (until a newer link replaces it).
    """
    found = repository.get_token_with_user_for_update(db, hash_token(token))
    if found is not None:
        earlier, owner = found
        if (
            earlier.purpose == TokenPurpose.EMAIL_VERIFICATION.value
            and earlier.used_at is not None
            and owner.email_verified_at is not None
            and earlier.email == owner.email
        ):
            db.rollback()
            return
    record, user = _use_token(db, token, TokenPurpose.EMAIL_VERIFICATION, now)
    if record.email != user.email:
        # The address changed after the link was sent.
        db.rollback()
        raise _token_invalid()
    if user.email_verified_at is None:
        user.email_verified_at = now
    db.commit()


def _issue_token(db: Session, user: User, purpose: TokenPurpose, now: datetime) -> str:
    """A new token; the user's older tokens of this purpose stop working."""
    repository.delete_tokens(db, user_id=user.id, purpose=purpose.value)
    token = new_token()
    db.add(
        AccountToken(
            user_id=user.id,
            purpose=purpose.value,
            token_hash=hash_token(token),
            email=user.email,
            created_at=now,
            expires_at=now + TOKEN_LIFETIMES[purpose],
        )
    )
    db.flush()
    return token


def _use_token(
    db: Session, token: str, purpose: TokenPurpose, now: datetime
) -> tuple[AccountToken, User]:
    """Find, check and spend a token (not committed). One error for every
    failure, so the response does not say why the token failed."""
    found = repository.get_token_with_user_for_update(db, hash_token(token))
    if found is None:
        raise _token_invalid()
    record, user = found
    if (
        record.purpose != purpose.value
        or not token_is_usable(record.expires_at, record.used_at, now)
        or not user.is_active
    ):
        db.rollback()
        raise _token_invalid()
    record.used_at = now
    return record, user


def _compose(
    user: User, purpose: TokenPurpose, token: str, frontend_base_url: str
) -> OutgoingEmail:
    return emails.compose(
        purpose=purpose,
        language=Language(user.preferred_language),
        to=user.email,
        name=user.full_name,
        token=token,
        frontend_base_url=frontend_base_url,
    )


def _token_invalid() -> AppError:
    return AppError(
        422, "token_invalid", "This link is invalid or has expired. Please request a new one."
    )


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
        email_verified=True,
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
        email_verified=True,
    )
    return user.id


def active_admin_ids(db: Session) -> list[uuid.UUID]:
    """Every active admin account, for notifications only admins receive."""
    return list(
        db.scalars(select(User.id).where(User.role == Role.ADMIN.value, User.is_active.is_(True)))
    )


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
    email_verified: bool = False,
) -> User:
    """Validate and insert a user (not committed).

    Accounts an admin creates (admins, garage staff) start verified: an admin
    typed the address (owner decision, 2026-12-18). Customers start unverified.
    """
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
        email_verified_at=func.now() if email_verified else None,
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
        email_verified=user.email_verified_at is not None,
    )


def _check_csrf(session: UserSession, csrf_token: str | None) -> None:
    if not csrf_token or not token_matches(csrf_token, session.csrf_token_hash):
        raise AppError(403, "csrf_failed", "Missing or invalid CSRF token.")


def _invalid_credentials() -> AppError:
    # Same error for unknown email and wrong password.
    return AppError(401, "invalid_credentials", "Email or password is incorrect.")


def _email_taken() -> AppError:
    return AppError(409, "email_taken", "An account with this email already exists.")
