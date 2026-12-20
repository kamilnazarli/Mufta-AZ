"""API tests for register, login, logout and me, against the PostgreSQL test DB."""

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text, update

from app.db.session import get_engine
from app.modules.accounts.models import User, UserSession
from tests.conftest import FakeEmailSender
from tests.signup import sign_up

PASSWORD = "correct horse battery"


def _register(client: TestClient, **overrides: Any) -> Any:
    body = {"email": "kamal@example.az", "password": PASSWORD, "full_name": "Kamal Aliyev"}
    body.update(overrides)
    return client.post("/api/v1/auth/register", json=body)


def _sign_up(client: TestClient) -> Any:
    return sign_up(client, email="kamal@example.az", password=PASSWORD)


def _set_cookie_headers(response: Any) -> list[str]:
    return [v for k, v in response.headers.multi_items() if k.lower() == "set-cookie"]


@pytest.fixture
def engine(api_client: TestClient) -> Iterator[Engine]:
    yield get_engine()


def _session_count(engine: Engine) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text("SELECT count(*) FROM sessions")).scalar_one())


# --- Register -------------------------------------------------------------


def test_register_creates_unconfirmed_customer_without_logging_in(
    api_client: TestClient, engine: Engine, outbox: FakeEmailSender
) -> None:
    """Owner decision 2026-12-21: no account access before the email is confirmed."""
    response = _register(api_client, email="  Kamal@Example.AZ ", phone="+994501234567")

    assert response.status_code == 204
    assert _set_cookie_headers(response) == []
    assert _session_count(engine) == 0
    assert api_client.get("/api/v1/auth/me").status_code == 401
    columns = (User.email, User.role, User.preferred_language, User.phone, User.email_verified_at)
    with engine.connect() as connection:
        user = tuple(connection.execute(select(*columns)).one())
    assert user == ("kamal@example.az", "CUSTOMER", "az", "+994501234567", None)
    assert [e.kind for e in outbox.sent] == ["EMAIL_VERIFICATION"]


def test_login_waits_for_the_confirmed_email(
    api_client: TestClient, engine: Engine, outbox: FakeEmailSender
) -> None:
    _register(api_client)

    def login(password: str = PASSWORD) -> Any:
        body = {"email": "kamal@example.az", "password": password}
        return api_client.post("/api/v1/auth/login", json=body)

    refused = login()
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "email_not_verified"
    assert _set_cookie_headers(refused) == []
    # Only someone who knows the password learns that the account waits for confirmation.
    assert login("wrong password!").json()["error"]["code"] == "invalid_credentials"

    match = re.search(r"#token=([A-Za-z0-9_-]+)", outbox.sent[0].text)
    assert match is not None
    confirm = {"token": match.group(1)}
    assert (
        api_client.post("/api/v1/auth/email-verification/confirm", json=confirm).status_code == 204
    )

    response = login()
    assert response.status_code == 200
    body = response.json()
    assert (body["email"], body["role"], body["email_verified"]) == (
        "kamal@example.az",
        "CUSTOMER",
        True,
    )
    assert "password" not in response.text
    assert "argon2" not in response.text
    cookies = _set_cookie_headers(response)
    session_cookie = next(c for c in cookies if c.startswith("mufta_session="))
    csrf_cookie = next(c for c in cookies if c.startswith("mufta_csrf="))
    assert "HttpOnly" in session_cookie
    assert "HttpOnly" not in csrf_cookie
    for cookie in (session_cookie, csrf_cookie):
        assert "SameSite=lax" in cookie
        assert "Max-Age=604800" in cookie  # 7 days
    assert _session_count(engine) == 1
    assert api_client.get("/api/v1/auth/me").json()["email"] == "kamal@example.az"


def test_register_rejects_duplicate_email_case_insensitively(api_client: TestClient) -> None:
    _register(api_client)
    api_client.cookies.clear()

    response = _register(api_client, email="KAMAL@example.az")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    ("password", "code"),
    [("short", "password_too_short"), ("Password123", "password_too_common")],
)
def test_register_enforces_password_policy(
    api_client: TestClient, password: str, code: str
) -> None:
    response = _register(api_client, password=password)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_register_cannot_choose_a_role(api_client: TestClient, engine: Engine) -> None:
    response = _register(api_client, role="ADMIN")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    with engine.connect() as connection:
        assert connection.execute(select(User)).first() is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"email": "a b@example.az"},
        {"full_name": "   "},
        {"phone": "0501234567"},
        {"preferred_language": "ru"},
        {"password": "x" * 129},
    ],
)
def test_register_rejects_malformed_input(api_client: TestClient, overrides: Any) -> None:
    response = _register(api_client, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- Login ----------------------------------------------------------------


def test_login_starts_new_session_and_ends_previous(api_client: TestClient, engine: Engine) -> None:
    _sign_up(api_client)
    first_token = api_client.cookies.get("mufta_session")

    response = api_client.post(
        "/api/v1/auth/login", json={"email": "KAMAL@example.az", "password": PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["email"] == "kamal@example.az"
    new_token = api_client.cookies.get("mufta_session")
    assert new_token and new_token != first_token
    assert _session_count(engine) == 1  # the previous session was deleted


def test_wrong_password_and_unknown_email_get_the_same_error(api_client: TestClient) -> None:
    _sign_up(api_client)
    api_client.cookies.clear()

    wrong_password = api_client.post(
        "/api/v1/auth/login", json={"email": "kamal@example.az", "password": "wrong password!"}
    )
    unknown_email = api_client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.az", "password": PASSWORD}
    )

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"
        assert "mufta_session" not in response.headers.get("set-cookie", "")
    wrong = wrong_password.json()["error"]
    unknown = unknown_email.json()["error"]
    assert wrong["message"] == unknown["message"]


def test_disabled_account_cannot_log_in(api_client: TestClient, engine: Engine) -> None:
    _sign_up(api_client)
    api_client.cookies.clear()
    with engine.begin() as connection:
        connection.execute(update(User).values(is_active=False))

    right = api_client.post(
        "/api/v1/auth/login", json={"email": "kamal@example.az", "password": PASSWORD}
    )
    wrong = api_client.post(
        "/api/v1/auth/login", json={"email": "kamal@example.az", "password": "wrong password!"}
    )

    assert right.status_code == 403
    assert right.json()["error"]["code"] == "account_disabled"
    # Without the right password, a disabled account looks like any failed login.
    assert wrong.status_code == 401


def test_login_rejects_malformed_body(api_client: TestClient) -> None:
    response = api_client.post("/api/v1/auth/login", json={"email": "kamal@example.az"})

    assert response.status_code == 422


# --- Me and session expiry --------------------------------------------------


def test_me_requires_a_session(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_me_rejects_an_unknown_token(api_client: TestClient) -> None:
    api_client.cookies.set("mufta_session", "made-up-token")

    assert api_client.get("/api/v1/auth/me").status_code == 401


def test_idle_session_expires_after_24_hours(api_client: TestClient, engine: Engine) -> None:
    _sign_up(api_client)
    with engine.begin() as connection:
        connection.execute(
            update(UserSession).values(last_seen_at=datetime.now(UTC) - timedelta(hours=24))
        )

    assert api_client.get("/api/v1/auth/me").status_code == 401
    assert _session_count(engine) == 0  # expired sessions are deleted


def test_session_expires_after_seven_days_even_when_active(
    api_client: TestClient, engine: Engine
) -> None:
    _sign_up(api_client)
    now = datetime.now(UTC)
    with engine.begin() as connection:
        connection.execute(
            update(UserSession).values(
                created_at=now - timedelta(days=7, minutes=1),
                expires_at=now - timedelta(minutes=1),
                last_seen_at=now - timedelta(minutes=1),
            )
        )

    assert api_client.get("/api/v1/auth/me").status_code == 401
    assert _session_count(engine) == 0


def test_activity_is_recorded(api_client: TestClient, engine: Engine) -> None:
    _sign_up(api_client)
    stale = datetime.now(UTC) - timedelta(hours=1)
    with engine.begin() as connection:
        connection.execute(update(UserSession).values(last_seen_at=stale))

    assert api_client.get("/api/v1/auth/me").status_code == 200

    with engine.connect() as connection:
        last_seen = connection.execute(text("SELECT last_seen_at FROM sessions")).scalar_one()
    assert last_seen > stale + timedelta(minutes=59)


def test_deactivated_user_loses_existing_session(api_client: TestClient, engine: Engine) -> None:
    _sign_up(api_client)
    with engine.begin() as connection:
        connection.execute(update(User).values(is_active=False))

    assert api_client.get("/api/v1/auth/me").status_code == 401
    assert _session_count(engine) == 0


# --- Logout ---------------------------------------------------------------


def test_logout_ends_the_session(api_client: TestClient, engine: Engine) -> None:
    _sign_up(api_client)
    token = api_client.cookies.get("mufta_session")

    response = api_client.post(
        "/api/v1/auth/logout", headers={"X-CSRF-Token": api_client.cookies["mufta_csrf"]}
    )

    assert response.status_code == 204
    assert any('mufta_session=""' in c for c in _set_cookie_headers(response))
    assert _session_count(engine) == 0
    # The old token no longer works, even if a client kept it.
    api_client.cookies.set("mufta_session", token or "")
    assert api_client.get("/api/v1/auth/me").status_code == 401


def test_logout_without_session_is_harmless(api_client: TestClient) -> None:
    assert api_client.post("/api/v1/auth/logout").status_code == 204
