"""API tests for CSRF, Origin checks, role checks and login/register rate limits."""

from collections.abc import Iterator
from typing import Annotated, Any

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text, update

from app.db.session import get_engine
from app.main import create_app
from app.modules.accounts.dependencies import CurrentUserDep, require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.models import User
from app.modules.accounts.service import CurrentUser
from tests.signup import confirm_email, sign_up

PASSWORD = "correct horse battery"
EVIL = {"Origin": "https://evil.example"}


def _register(
    client: TestClient,
    email: str = "kamal@example.az",
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> Any:
    extra.setdefault("password", PASSWORD)
    return sign_up(client, email=email, headers=headers, **extra)


def _login(client: TestClient, email: str, password: str = PASSWORD, **kw: Any) -> Any:
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}, **kw)


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["mufta_csrf"]}


def _set_role(email: str, role: Role) -> None:
    with get_engine().begin() as connection:
        connection.execute(update(User).where(User.email == email).values(role=role.value))


def _session_count() -> int:
    with get_engine().connect() as connection:
        return int(connection.execute(text("SELECT count(*) FROM sessions")).scalar_one())


@pytest.fixture
def client(api_client: TestClient) -> Iterator[TestClient]:
    """An app with extra routes that exercise the shared dependencies.

    Depends on api_client for the migrated test database and cleanup.
    """
    app = create_app()

    @app.get("/test/admin-only")
    def admin_only(user: Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]) -> str:
        return user.role.value

    @app.post("/test/customer-action")
    def customer_action(
        user: Annotated[CurrentUser, Depends(require_role(Role.CUSTOMER))],
    ) -> str:
        return "done"

    @app.post("/test/any-user-action")
    def any_user_action(user: CurrentUserDep) -> str:
        return "done"

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


# --- CSRF token -----------------------------------------------------------


def test_state_changing_request_needs_csrf_token(client: TestClient) -> None:
    _register(client)

    missing = client.post("/test/any-user-action")
    wrong = client.post("/test/any-user-action", headers={"X-CSRF-Token": "guess"})
    right = client.post("/test/any-user-action", headers=_csrf(client))

    for response in (missing, wrong):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "csrf_failed"
    assert right.status_code == 200


def test_csrf_token_from_another_session_is_rejected(client: TestClient) -> None:
    _register(client, "first@example.az")
    other_token = client.cookies["mufta_csrf"]
    client.cookies.clear()
    _register(client, "second@example.az")

    response = client.post("/test/any-user-action", headers={"X-CSRF-Token": other_token})

    assert response.status_code == 403


def test_reads_do_not_need_csrf_token(client: TestClient) -> None:
    _register(client)

    assert client.get("/api/v1/auth/me").status_code == 200


def test_logout_needs_csrf_token(client: TestClient) -> None:
    _register(client)

    refused = client.post("/api/v1/auth/logout")
    assert refused.status_code == 403
    assert _session_count() == 1  # still logged in

    assert client.post("/api/v1/auth/logout", headers=_csrf(client)).status_code == 204
    assert _session_count() == 0


def test_unauthenticated_beats_csrf(client: TestClient) -> None:
    response = client.post("/test/any-user-action")

    assert response.status_code == 401


# --- Origin check ---------------------------------------------------------


def test_cross_site_login_and_register_are_refused(client: TestClient) -> None:
    register = _register(client, headers=EVIL)
    login = _login(client, "kamal@example.az", headers=EVIL)

    for response in (register, login):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "csrf_failed"
        assert response.json()["error"]["request_id"]


def test_allowed_and_same_origin_requests_pass(client: TestClient) -> None:
    frontend = _register(client, headers={"Origin": "http://localhost:5173"})
    client.cookies.clear()
    same_origin = _login(client, "kamal@example.az", headers={"Origin": "http://testserver"})

    assert frontend.status_code == 200  # signed up, confirmed and logged in
    assert same_origin.status_code == 200


def test_cross_site_reads_are_not_blocked(client: TestClient) -> None:
    assert client.get("/api/v1/health", headers=EVIL).status_code == 200


# --- Roles ----------------------------------------------------------------


def test_role_check(client: TestClient) -> None:
    assert client.get("/test/admin-only").status_code == 401

    _register(client)
    customer = client.get("/test/admin-only")
    assert customer.status_code == 403
    assert customer.json()["error"]["code"] == "forbidden"

    _set_role("kamal@example.az", Role.ADMIN)
    assert client.get("/test/admin-only").json() == "ADMIN"


def test_roles_are_not_hierarchical(client: TestClient) -> None:
    _register(client)
    assert client.post("/test/customer-action", headers=_csrf(client)).status_code == 200

    for role in (Role.ADMIN, Role.GARAGE_STAFF):
        _set_role("kamal@example.az", role)
        response = client.post("/test/customer-action", headers=_csrf(client))
        assert response.status_code == 403


# --- Rate limits ----------------------------------------------------------


def test_failed_logins_lock_the_account_temporarily(client: TestClient) -> None:
    _register(client)
    client.cookies.clear()

    for _ in range(10):
        assert _login(client, "kamal@example.az", "wrong password!").status_code == 401

    blocked = _login(client, "kamal@example.az")  # even the right password
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["Retry-After"]) > 0
    # Other accounts are not affected.
    assert _login(client, "other@example.az", "wrong password!").status_code == 401


def test_successful_login_clears_failure_count(client: TestClient) -> None:
    # Registered and confirmed without logging in: every login below counts.
    body = {"email": "kamal@example.az", "password": PASSWORD, "full_name": "Kamal Aliyev"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 204
    confirm_email("kamal@example.az")

    for _ in range(9):
        _login(client, "kamal@example.az", "wrong password!")
    assert _login(client, "kamal@example.az").status_code == 200
    for _ in range(9):
        _login(client, "kamal@example.az", "wrong password!")

    assert _login(client, "kamal@example.az").status_code == 200


def test_login_attempts_per_ip_are_limited(client: TestClient) -> None:
    for i in range(20):
        assert _login(client, f"user{i}@example.az").status_code == 401

    assert _login(client, "another@example.az").status_code == 429


def test_registrations_per_ip_are_limited(client: TestClient) -> None:
    for i in range(10):
        # Weak passwords fail fast but still count as attempts.
        response = _register(client, f"user{i}@example.az", password="short")
        assert response.status_code == 422

    assert _register(client, "late@example.az").status_code == 429
