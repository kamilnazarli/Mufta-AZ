"""Account business rules. Pure Python: no I/O, no framework imports.

Decisions confirmed by the project owner on 2026-12-10:
- Login is email + password (DESIGN.md D-11).
- Sessions last at most 7 days and expire after 24 hours without activity.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class Role(StrEnum):
    CUSTOMER = "CUSTOMER"
    GARAGE_STAFF = "GARAGE_STAFF"
    ADMIN = "ADMIN"


class Language(StrEnum):
    AZ = "az"
    EN = "en"


# --- Sessions -------------------------------------------------------------

SESSION_MAX_LIFETIME = timedelta(days=7)
SESSION_IDLE_TIMEOUT = timedelta(hours=24)


@dataclass(frozen=True)
class SessionTimes:
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


def new_session_times(now: datetime) -> SessionTimes:
    return SessionTimes(created_at=now, last_seen_at=now, expires_at=now + SESSION_MAX_LIFETIME)


def session_is_valid(last_seen_at: datetime, expires_at: datetime, now: datetime) -> bool:
    """A session is valid until its absolute expiry and while it stays active."""
    return now < expires_at and now < last_seen_at + SESSION_IDLE_TIMEOUT


# Activity is recorded at most this often, to avoid a database write on every
# request. The idle timeout can then end a session up to this much early,
# never late.
SESSION_TOUCH_INTERVAL = timedelta(minutes=5)


def session_needs_touch(last_seen_at: datetime, now: datetime) -> bool:
    return now - last_seen_at >= SESSION_TOUCH_INTERVAL


# --- Email tokens (password reset, email verification) ----------------------
# Owner approval 2026-12-18 (DESIGN.md §11).


class TokenPurpose(StrEnum):
    PASSWORD_RESET = "PASSWORD_RESET"  # noqa: S105 - a label, not a password
    EMAIL_VERIFICATION = "EMAIL_VERIFICATION"


TOKEN_LIFETIMES = {
    TokenPurpose.PASSWORD_RESET: timedelta(hours=1),
    TokenPurpose.EMAIL_VERIFICATION: timedelta(hours=24),
}


def token_is_usable(expires_at: datetime, used_at: datetime | None, now: datetime) -> bool:
    return used_at is None and now < expires_at


# --- Passwords ------------------------------------------------------------

PASSWORD_MIN_LENGTH = 10
# Upper bound keeps hashing cost bounded against oversized inputs.
PASSWORD_MAX_LENGTH = 128

# Small list of very common passwords that satisfy the length rule.
# Compared case-insensitively.
_COMMON_PASSWORDS = frozenset(
    {
        "1234567890",
        "12345678910",
        "123456789012",
        "0987654321",
        "1111111111",
        "0000000000",
        "1q2w3e4r5t",
        "1qaz2wsx3edc",
        "qwertyuiop",
        "qwerty1234",
        "qwerty12345",
        "asdfghjkl1",
        "password12",
        "password123",
        "password1234",
        "passw0rd123",
        "iloveyou12",
        "letmein123",
        "welcome123",
        "admin12345",
        "administrator",
        "mufta12345",
        "muftaaz123",
        "baku123456",
        "azerbaijan",
        "azerbaycan",
        "azerbaijan1",
        "azerbaycan1",
    }
)


class PasswordProblem(StrEnum):
    TOO_SHORT = "password_too_short"
    TOO_LONG = "password_too_long"
    TOO_COMMON = "password_too_common"


def check_password_policy(password: str) -> PasswordProblem | None:
    """Return the first rule the password breaks, or None if it is acceptable."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return PasswordProblem.TOO_SHORT
    if len(password) > PASSWORD_MAX_LENGTH:
        return PasswordProblem.TOO_LONG
    if password.lower() in _COMMON_PASSWORDS:
        return PasswordProblem.TOO_COMMON
    return None


def normalize_email(email: str) -> str:
    return email.strip().lower()


def public_display_name(full_name: str) -> str:
    """How a user is named in public content: first name and last initial.

    "Aysel Məmmədova" -> "Aysel M."; a single name is shown as is. The full
    name, email and phone are never shown publicly.
    """
    parts = full_name.split()
    if not parts:
        return "Mufta user"
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[-1][0].upper()}."
