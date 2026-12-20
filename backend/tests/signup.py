"""Signing up a customer in API tests.

Since the owner decision of 2026-12-21 a new account can log in only after
its email is confirmed. Tests that just need a logged-in customer use
`sign_up`, which registers, confirms the email as the emailed link would,
and logs in.
"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, update

from app.db.session import get_engine
from app.modules.accounts.domain import normalize_email
from app.modules.accounts.models import User

API = "/api/v1/auth"


def confirm_email(email: str) -> None:
    with get_engine().begin() as connection:
        connection.execute(
            update(User)
            .where(User.email == normalize_email(email))
            .values(email_verified_at=func.now())
        )


def sign_up(
    client: TestClient,
    *,
    email: str,
    password: str,
    full_name: str = "Kamal Aliyev",
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> Any:
    """Register, confirm and log in. Returns the login response (200 and the user),
    or the registration response when registering failed."""
    body = {"email": email, "password": password, "full_name": full_name, **extra}
    registered = client.post(f"{API}/register", json=body, headers=headers)
    if registered.status_code != 204:
        return registered
    confirm_email(email)
    return client.post(f"{API}/login", json={"email": email, "password": password}, headers=headers)
