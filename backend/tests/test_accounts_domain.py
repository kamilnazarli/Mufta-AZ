"""Unit tests for account rules: session expiry and password policy."""

from datetime import UTC, datetime, timedelta

import pytest

from app.modules.accounts.domain import (
    PasswordProblem,
    check_password_policy,
    new_session_times,
    normalize_email,
    session_is_valid,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_new_session_expires_after_seven_days() -> None:
    times = new_session_times(NOW)

    assert times.created_at == NOW
    assert times.last_seen_at == NOW
    assert times.expires_at == NOW + timedelta(days=7)


def test_session_is_valid_while_active_and_unexpired() -> None:
    times = new_session_times(NOW)

    assert session_is_valid(times.last_seen_at, times.expires_at, NOW + timedelta(hours=23))


def test_session_expires_after_24_hours_idle() -> None:
    times = new_session_times(NOW)

    assert not session_is_valid(times.last_seen_at, times.expires_at, NOW + timedelta(hours=24))


def test_active_session_still_expires_at_seven_days() -> None:
    times = new_session_times(NOW)
    # Used one minute ago, so not idle, but past the absolute lifetime.
    later = NOW + timedelta(days=7)
    last_seen = later - timedelta(minutes=1)

    assert not session_is_valid(last_seen, times.expires_at, later)


def test_activity_extends_idle_window_until_absolute_expiry() -> None:
    times = new_session_times(NOW)
    last_seen = NOW + timedelta(days=3)

    assert session_is_valid(last_seen, times.expires_at, last_seen + timedelta(hours=23))


@pytest.mark.parametrize(
    ("password", "problem"),
    [
        ("short", PasswordProblem.TOO_SHORT),
        ("a" * 9, PasswordProblem.TOO_SHORT),
        ("a" * 129, PasswordProblem.TOO_LONG),
        ("1234567890", PasswordProblem.TOO_COMMON),
        ("Password123", PasswordProblem.TOO_COMMON),
        ("a" * 10, None),
        ("a" * 128, None),
        ("correct horse battery", None),
    ],
)
def test_password_policy(password: str, problem: PasswordProblem | None) -> None:
    assert check_password_policy(password) == problem


def test_normalize_email_trims_and_lowercases() -> None:
    assert normalize_email("  Kamal@Example.AZ ") == "kamal@example.az"
