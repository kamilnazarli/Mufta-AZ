"""API tests for password reset and email verification (DESIGN.md §11).

Emails go to the in-memory FakeEmailSender from conftest; nothing is sent.
"""

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update

from app.core.config import Settings
from app.core.email import (
    ConsoleEmailSender,
    EmailNotConfiguredError,
    OutgoingEmail,
    SmtpEmailSender,
    deliver,
)
from app.db.session import get_engine
from app.modules.accounts import service
from app.modules.accounts.domain import Role
from app.modules.accounts.models import AccountToken, User
from tests.conftest import FakeEmailSender
from tests.signup import confirm_email, sign_up

PASSWORD = "correct horse battery"
NEW_PASSWORD = "a brand new passphrase"
EMAIL = "kamal@example.az"
API = "/api/v1/auth"


def _register(client: TestClient, email: str = EMAIL, **extra: Any) -> Any:
    body = {"email": email, "password": PASSWORD, "full_name": "Kamal Aliyev", **extra}
    return client.post(f"{API}/register", json=body)


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["mufta_csrf"]}


def _token(email: OutgoingEmail) -> str:
    match = re.search(r"#token=([A-Za-z0-9_-]+)", email.text)
    assert match is not None, "no link in the email"
    return match.group(1)


def _request_reset(client: TestClient, email: str = EMAIL) -> Any:
    return client.post(f"{API}/password-reset/request", json={"email": email})


def _confirm_reset(client: TestClient, token: str, password: str = NEW_PASSWORD) -> Any:
    return client.post(
        f"{API}/password-reset/confirm", json={"token": token, "new_password": password}
    )


def _verify(client: TestClient, token: str) -> Any:
    return client.post(f"{API}/email-verification/confirm", json={"token": token})


def _login(client: TestClient, password: str, email: str = EMAIL) -> Any:
    return client.post(f"{API}/login", json={"email": email, "password": password})


def _verified_at(email: str = EMAIL) -> datetime | None:
    with get_engine().connect() as connection:
        value: datetime | None = connection.execute(
            select(User.email_verified_at).where(User.email == email)
        ).scalar_one()
        return value


def _expire_tokens() -> None:
    with get_engine().begin() as connection:
        connection.execute(
            update(AccountToken).values(
                created_at=datetime.now(UTC) - timedelta(days=2),
                expires_at=datetime.now(UTC) - timedelta(seconds=1),
            )
        )


def _session_count() -> int:
    with get_engine().connect() as connection:
        return int(connection.execute(text("SELECT count(*) FROM sessions")).scalar_one())


def _reset_email(outbox: FakeEmailSender) -> OutgoingEmail:
    emails = [e for e in outbox.sent if e.kind == "PASSWORD_RESET"]
    assert emails, "no reset email sent"
    return emails[-1]


# --- Registration sends a verification email --------------------------------------


def test_register_sends_verification_email_in_users_language(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    response = _register(api_client, preferred_language="en")

    assert response.status_code == 204
    assert len(outbox.sent) == 1
    email = outbox.sent[0]
    assert email.to == EMAIL
    assert email.kind == "EMAIL_VERIFICATION"
    assert email.subject == "Confirm your email for Mufta.az"
    assert "http://localhost:5173/verify-email#token=" in email.text


def test_verification_email_defaults_to_azerbaijani(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    assert outbox.sent[0].subject == "Mufta.az üçün e-poçtunuzu təsdiqləyin"


def test_only_the_token_hash_is_stored(api_client: TestClient, outbox: FakeEmailSender) -> None:
    _register(api_client)
    token = _token(outbox.sent[0])
    with get_engine().connect() as connection:
        dump = str(connection.execute(text("SELECT * FROM account_tokens")).all())
    assert token not in dump


# --- Email verification -----------------------------------------------------------


def test_verify_email_marks_user_verified(api_client: TestClient, outbox: FakeEmailSender) -> None:
    _register(api_client)
    token = _token(outbox.sent[0])
    api_client.cookies.clear()  # the link may be opened on another device

    assert _verify(api_client, token).status_code == 204
    assert _verified_at() is not None

    _login(api_client, PASSWORD)
    assert api_client.get(f"{API}/me").json()["email_verified"] is True


def test_verify_email_is_safe_to_repeat(api_client: TestClient, outbox: FakeEmailSender) -> None:
    _register(api_client)
    token = _token(outbox.sent[0])
    assert _verify(api_client, token).status_code == 204
    first = _verified_at()

    assert _verify(api_client, token).status_code == 204
    assert _verified_at() == first


def test_expired_verification_token_is_refused(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    _expire_tokens()

    response = _verify(api_client, _token(outbox.sent[0]))
    assert response.json()["error"]["code"] == "token_invalid"
    assert _verified_at() is None


@pytest.mark.parametrize("token", ["not-a-real-token", " "])
def test_unknown_or_blank_token_is_refused(api_client: TestClient, token: str) -> None:
    assert _verify(api_client, token).status_code == 422


def _resend(client: TestClient, email: str = EMAIL) -> Any:
    return client.post(f"{API}/email-verification/resend", json={"email": email})


def _logged_in_unconfirmed(client: TestClient) -> None:
    """Someone logged in before confirmation became required (2026-12-21)."""
    sign_up(client, email=EMAIL, password=PASSWORD)
    with get_engine().begin() as connection:
        connection.execute(update(User).values(email_verified_at=None))


def test_new_link_without_login_replaces_the_old_one(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    first = _token(outbox.sent[0])

    assert _resend(api_client, "  KAMAL@example.az ").status_code == 204
    second = _token(outbox.sent[1])

    assert _verify(api_client, first).json()["error"]["code"] == "token_invalid"
    assert _verify(api_client, second).status_code == 204
    assert _login(api_client, PASSWORD).status_code == 200


def test_new_link_answer_reveals_nothing(api_client: TestClient, outbox: FakeEmailSender) -> None:
    sign_up(api_client, email="done@example.az", password=PASSWORD)  # already confirmed
    sent = len(outbox.sent)

    for email in ("done@example.az", "nobody@example.az"):
        assert _resend(api_client, email).status_code == 204
    assert len(outbox.sent) == sent
    assert _resend(api_client, "not-an-email").status_code == 422


def test_new_links_are_rate_limited(api_client: TestClient, outbox: FakeEmailSender) -> None:
    _register(api_client)  # registration's email counts as the first of three
    for _ in range(3):
        assert _resend(api_client).status_code == 204
    # Over the per-address limit the answer stays the same, but nothing is sent.
    assert len(outbox.sent) == 3

    for i in range(7):  # 3 requests above + 7 = the 10 allowed from one IP address
        assert _resend(api_client, f"other{i}@example.az").status_code == 204
    response = _resend(api_client, "late@example.az")
    assert response.status_code == 429
    assert "Retry-After" in response.headers


def test_logged_in_unconfirmed_user_can_ask_for_a_new_link(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _logged_in_unconfirmed(api_client)
    assert api_client.post(f"{API}/email-verification/send").json()["error"]["code"] == (
        "csrf_failed"
    )

    response = api_client.post(f"{API}/email-verification/send", headers=_csrf(api_client))
    assert response.status_code == 204
    assert _verify(api_client, _token(outbox.sent[-1])).status_code == 204

    again = api_client.post(f"{API}/email-verification/send", headers=_csrf(api_client))
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "email_already_verified"


def test_sending_a_new_link_needs_login(api_client: TestClient) -> None:
    assert api_client.post(f"{API}/email-verification/send").status_code == 401


def test_verification_token_cannot_reset_password(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    response = _confirm_reset(api_client, _token(outbox.sent[0]))
    assert response.json()["error"]["code"] == "token_invalid"


def test_verification_token_for_an_old_address_is_refused(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    with get_engine().begin() as connection:
        connection.execute(update(User).values(email="other@example.az"))

    response = _verify(api_client, _token(outbox.sent[0]))
    assert response.json()["error"]["code"] == "token_invalid"
    assert _verified_at("other@example.az") is None


# --- Password reset ---------------------------------------------------------------


def test_password_reset_flow(api_client: TestClient, outbox: FakeEmailSender) -> None:
    _register(api_client)
    api_client.cookies.clear()

    assert _request_reset(api_client, "  KAMAL@example.az ").status_code == 204
    email = _reset_email(outbox)
    assert email.to == EMAIL
    assert "http://localhost:5173/reset-password#token=" in email.text

    assert _confirm_reset(api_client, _token(email)).status_code == 204
    assert _login(api_client, PASSWORD).status_code == 401
    assert _login(api_client, NEW_PASSWORD).status_code == 200


def test_password_reset_ends_every_session(api_client: TestClient, outbox: FakeEmailSender) -> None:
    sign_up(api_client, email=EMAIL, password=PASSWORD)
    assert _session_count() == 1
    _request_reset(api_client)

    _confirm_reset(api_client, _token(_reset_email(outbox)))

    assert _session_count() == 0
    assert api_client.get(f"{API}/me").status_code == 401


def test_password_reset_also_verifies_email(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    _request_reset(api_client)
    _confirm_reset(api_client, _token(_reset_email(outbox)))
    assert _verified_at() is not None


def test_unknown_and_disabled_accounts_get_the_same_answer_and_no_email(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    _register(api_client, email="disabled@example.az")
    with get_engine().begin() as connection:
        connection.execute(
            update(User).where(User.email == "disabled@example.az").values(is_active=False)
        )
    outbox.sent.clear()

    unknown = _request_reset(api_client, "nobody@example.az")
    disabled = _request_reset(api_client, "disabled@example.az")
    known = _request_reset(api_client)

    for response in (unknown, disabled, known):
        assert response.status_code == 204
        assert response.content == b""
    assert [e.to for e in outbox.sent] == [EMAIL]


def test_reset_token_works_once(api_client: TestClient, outbox: FakeEmailSender) -> None:
    _register(api_client)
    _request_reset(api_client)
    token = _token(_reset_email(outbox))
    _confirm_reset(api_client, token)

    response = _confirm_reset(api_client, token, password="yet another passphrase")
    assert response.json()["error"]["code"] == "token_invalid"


def test_new_reset_request_invalidates_older_link(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    _request_reset(api_client)
    first = _token(_reset_email(outbox))
    _request_reset(api_client)
    second = _token(_reset_email(outbox))

    assert _confirm_reset(api_client, first).json()["error"]["code"] == "token_invalid"
    assert _confirm_reset(api_client, second).status_code == 204


def test_expired_reset_token_is_refused(api_client: TestClient, outbox: FakeEmailSender) -> None:
    _register(api_client)
    _request_reset(api_client)
    _expire_tokens()

    response = _confirm_reset(api_client, _token(_reset_email(outbox)))
    assert response.json()["error"]["code"] == "token_invalid"
    confirm_email(EMAIL)
    assert _login(api_client, PASSWORD).status_code == 200  # the password did not change


def test_reset_refused_for_account_disabled_after_the_email(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    _request_reset(api_client)
    with get_engine().begin() as connection:
        connection.execute(update(User).values(is_active=False))

    response = _confirm_reset(api_client, _token(_reset_email(outbox)))
    assert response.json()["error"]["code"] == "token_invalid"


def test_reset_enforces_password_policy_and_keeps_token(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    _request_reset(api_client)
    token = _token(_reset_email(outbox))

    response = _confirm_reset(api_client, token, password="short")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "password_too_short"
    assert _confirm_reset(api_client, token).status_code == 204


def test_reset_rejects_unknown_fields(api_client: TestClient) -> None:
    response = api_client.post(
        f"{API}/password-reset/request", json={"email": EMAIL, "role": "ADMIN"}
    )
    assert response.status_code == 422


def test_reset_emails_per_address_are_limited_silently(
    api_client: TestClient, outbox: FakeEmailSender
) -> None:
    _register(api_client)
    outbox.sent.clear()
    responses = [_request_reset(api_client) for _ in range(5)]

    assert all(r.status_code == 204 for r in responses)
    assert len(outbox.sent) == 3


def test_reset_requests_per_ip_are_limited(api_client: TestClient) -> None:
    for i in range(10):
        assert _request_reset(api_client, f"user{i}@example.az").status_code == 204
    response = _request_reset(api_client, "user10@example.az")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"


def test_token_attempts_per_ip_are_limited(api_client: TestClient) -> None:
    for _ in range(20):
        assert _verify(api_client, "guess").status_code == 422
    assert _verify(api_client, "guess").status_code == 429
    assert _confirm_reset(api_client, "guess").status_code == 429


def test_reset_request_needs_allowed_origin(api_client: TestClient) -> None:
    response = api_client.post(
        f"{API}/password-reset/request",
        json={"email": EMAIL},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


# --- Accounts created by admins start verified -----------------------------------


def test_admin_created_accounts_start_verified(api_client: TestClient) -> None:
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as db:
        service.create_admin(db, email="admin@example.az", password=PASSWORD, full_name="Admin")
    assert _verified_at("admin@example.az") is not None

    _login(api_client, PASSWORD, email="admin@example.az")
    body = api_client.get(f"{API}/me").json()
    assert body["role"] == Role.ADMIN
    assert body["email_verified"] is True


# --- Senders ----------------------------------------------------------------------


def _settings(**values: Any) -> Settings:
    # _env_file=None: a developer's own .env (with real SMTP settings) must not leak in.
    return Settings(_env_file=None, database_url="postgresql+psycopg://unused", **values)


def test_console_sender_is_refused_outside_local_and_ci() -> None:
    ConsoleEmailSender(_settings(environment="ci"))
    with pytest.raises(EmailNotConfiguredError):
        ConsoleEmailSender(_settings(environment="production"))


def test_smtp_sender_needs_host_and_from_address() -> None:
    with pytest.raises(EmailNotConfiguredError):
        SmtpEmailSender(_settings(email_backend="smtp"))
    SmtpEmailSender(_settings(smtp_host="smtp.example.az", email_from="no-reply@example.az"))


def test_failed_send_is_logged_without_address_or_token(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Alembic's logging setup (run by other tests) disables existing loggers.
    monkeypatch.setattr(logging.getLogger("app.email"), "disabled", False)

    class Broken:
        def send(self, email: OutgoingEmail) -> None:
            raise OSError("connection refused")

    email = OutgoingEmail(
        to="secret@example.az", subject="s", text="#token=SECRET", kind="PASSWORD_RESET"
    )
    with caplog.at_level(logging.ERROR):
        deliver(Broken(), email)

    assert "PASSWORD_RESET" in caplog.text
    assert "secret@example.az" not in caplog.text
    assert "SECRET" not in caplog.text
