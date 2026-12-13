"""API tests for profile updates and password changes, plus the create-admin CLI."""

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import get_engine
from app.modules.accounts import cli

PASSWORD = "correct horse battery"
NEW_PASSWORD = "a brand new passphrase"


def _register(client: TestClient, email: str = "kamal@example.az") -> Any:
    body = {"email": email, "password": PASSWORD, "full_name": "Kamal Aliyev"}
    return client.post("/api/v1/auth/register", json=body)


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["mufta_csrf"]}


def _patch_me(client: TestClient, body: dict[str, Any]) -> Any:
    return client.patch("/api/v1/users/me", json=body, headers=_csrf(client))


def _change_password(client: TestClient, current: str, new: str) -> Any:
    return client.post(
        "/api/v1/auth/change-password",
        json={"current_password": current, "new_password": new},
        headers=_csrf(client),
    )


def _login(client: TestClient, password: str) -> Any:
    return client.post(
        "/api/v1/auth/login", json={"email": "kamal@example.az", "password": password}
    )


def _session_count() -> int:
    with get_engine().connect() as connection:
        return int(connection.execute(text("SELECT count(*) FROM sessions")).scalar_one())


# --- Profile --------------------------------------------------------------


def test_update_profile(api_client: TestClient) -> None:
    _register(api_client)

    response = _patch_me(
        api_client,
        {"full_name": "  Kamal Əliyev ", "phone": "+994501234567", "preferred_language": "en"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Kamal Əliyev"
    assert body["phone"] == "+994501234567"
    assert body["preferred_language"] == "en"
    assert api_client.get("/api/v1/auth/me").json() == body


def test_partial_update_changes_only_sent_fields(api_client: TestClient) -> None:
    _register(api_client)
    _patch_me(api_client, {"phone": "+994501234567"})

    response = _patch_me(api_client, {"preferred_language": "en"})

    assert response.json()["phone"] == "+994501234567"
    assert response.json()["full_name"] == "Kamal Aliyev"


def test_phone_can_be_cleared(api_client: TestClient) -> None:
    _register(api_client)
    _patch_me(api_client, {"phone": "+994501234567"})

    assert _patch_me(api_client, {"phone": None}).json()["phone"] is None


def test_empty_update_changes_nothing(api_client: TestClient) -> None:
    before = _register(api_client).json()

    assert _patch_me(api_client, {}).json() == before


@pytest.mark.parametrize(
    "body",
    [
        {"full_name": None},
        {"preferred_language": None},
        {"full_name": ""},
        {"phone": "12345"},
        {"email": "new@example.az"},  # email cannot be changed yet
        {"role": "ADMIN"},  # nobody can change their own role
    ],
)
def test_invalid_profile_updates_are_rejected(api_client: TestClient, body: Any) -> None:
    _register(api_client)

    response = _patch_me(api_client, body)

    assert response.status_code == 422
    assert api_client.get("/api/v1/auth/me").json()["role"] == "CUSTOMER"


def test_profile_update_needs_login_and_csrf(api_client: TestClient) -> None:
    assert api_client.patch("/api/v1/users/me", json={}).status_code == 401

    _register(api_client)
    response = api_client.patch("/api/v1/users/me", json={"full_name": "Hacker"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


# --- Change password ------------------------------------------------------


def test_change_password_replaces_password(api_client: TestClient) -> None:
    _register(api_client)

    assert _change_password(api_client, PASSWORD, NEW_PASSWORD).status_code == 204

    api_client.cookies.clear()
    assert _login(api_client, PASSWORD).status_code == 401
    assert _login(api_client, NEW_PASSWORD).status_code == 200


def test_change_password_logs_out_other_sessions_only(api_client: TestClient) -> None:
    _register(api_client)
    other_device = dict(api_client.cookies)
    api_client.cookies.clear()
    _login(api_client, PASSWORD)
    assert _session_count() == 2

    assert _change_password(api_client, PASSWORD, NEW_PASSWORD).status_code == 204

    assert _session_count() == 1
    assert api_client.get("/api/v1/auth/me").status_code == 200  # this device stays in
    api_client.cookies.clear()
    api_client.cookies.update(other_device)
    assert api_client.get("/api/v1/auth/me").status_code == 401  # the other is logged out


@pytest.mark.parametrize(
    ("current", "new", "code"),
    [
        ("wrong password!", NEW_PASSWORD, "current_password_incorrect"),
        (PASSWORD, "short", "password_too_short"),
        (PASSWORD, "password123", "password_too_common"),
        (PASSWORD, PASSWORD, "password_unchanged"),
    ],
)
def test_change_password_rejections(
    api_client: TestClient, current: str, new: str, code: str
) -> None:
    _register(api_client)

    response = _change_password(api_client, current, new)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    api_client.cookies.clear()
    assert _login(api_client, PASSWORD).status_code == 200  # password unchanged


def test_change_password_needs_csrf(api_client: TestClient) -> None:
    _register(api_client)

    response = api_client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 403


def test_guessing_current_password_is_rate_limited(api_client: TestClient) -> None:
    _register(api_client)

    for _ in range(10):
        assert _change_password(api_client, "wrong password!", NEW_PASSWORD).status_code == 422

    assert _change_password(api_client, PASSWORD, NEW_PASSWORD).status_code == 429


# --- create-admin CLI -----------------------------------------------------


def _run_cli(monkeypatch: pytest.MonkeyPatch, *args: str, stdin: str = "") -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    return cli.main(["create-admin", *args])


def test_cli_creates_admin_who_can_log_in(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run_cli(
        monkeypatch,
        "--email",
        "Admin@Mufta.az",
        "--full-name",
        "Platform Admin",
        "--password-stdin",
        stdin=PASSWORD + "\n",
    )

    assert code == 0
    output = capsys.readouterr().out
    assert "admin@mufta.az" in output
    assert PASSWORD not in output
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "admin@mufta.az", "password": PASSWORD}
    )
    assert response.json()["role"] == "ADMIN"


def test_cli_prompts_twice_and_rejects_mismatch(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter([PASSWORD, "something else entirely"])
    monkeypatch.setattr("getpass.getpass", lambda _prompt: next(answers))

    code = cli.main(["create-admin", "--email", "admin@mufta.az", "--full-name", "Admin"])

    assert code == 1
    assert _login_status(api_client, "admin@mufta.az") == 401


@pytest.mark.parametrize(
    ("email", "password"),
    [("not-an-email", PASSWORD), ("admin@mufta.az", "short")],
)
def test_cli_rejects_bad_input(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, email: str, password: str
) -> None:
    code = _run_cli(
        monkeypatch,
        "--email",
        email,
        "--full-name",
        "Admin",
        "--password-stdin",
        stdin=password + "\n",
    )

    assert code == 1


def test_cli_rejects_existing_email(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _register(api_client)

    code = _run_cli(
        monkeypatch,
        "--email",
        "kamal@example.az",
        "--full-name",
        "Admin",
        "--password-stdin",
        stdin=PASSWORD + "\n",
    )

    assert code == 1
    assert "email_taken" in capsys.readouterr().err
    assert api_client.get("/api/v1/auth/me").json()["role"] == "CUSTOMER"


def _login_status(client: TestClient, email: str) -> int:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return int(response.status_code)


# --- set-password CLI -------------------------------------------------------


def _set_password(monkeypatch: pytest.MonkeyPatch, email: str, password: str) -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{password}\n"))
    return cli.main(["set-password", "--email", email, "--password-stdin"])


def test_cli_set_password_replaces_it_and_logs_out_everywhere(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _register(api_client)
    assert api_client.get("/api/v1/auth/me").status_code == 200

    code = _set_password(monkeypatch, "KAMAL@example.az", NEW_PASSWORD)

    assert code == 0
    assert NEW_PASSWORD not in capsys.readouterr().out
    # The existing session is gone, the old password no longer works, the new one does.
    assert api_client.get("/api/v1/auth/me").status_code == 401
    assert _login_status(api_client, "kamal@example.az") == 401
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "kamal@example.az", "password": NEW_PASSWORD}
    )
    assert response.status_code == 200


def test_cli_set_password_rejects_unknown_email_and_weak_password(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _set_password(monkeypatch, "nobody@example.az", NEW_PASSWORD) == 1
    _register(api_client)
    assert _set_password(monkeypatch, "kamal@example.az", "short") == 1
    assert _login_status(api_client, "kamal@example.az") == 200
