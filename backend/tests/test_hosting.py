"""What the hosted version needs (DESIGN.md §14): the web client served by the API,
security headers, the visitor's address behind a proxy, and provider settings."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core.config import Settings, get_settings
from app.modules.accounts.rate_limits import AccountLimiters


@pytest.fixture
def web(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    (tmp_path / "index.html").write_text("<html>web client</html>")
    (tmp_path / "app.js").write_text("run()")
    monkeypatch.setattr(main, "WEB_CLIENT_DIR", tmp_path)
    return TestClient(main.create_app())


def test_web_client_is_served_without_hiding_the_api(web: TestClient) -> None:
    for path in ("/", "/garages/apex-auto", "/admin/garages"):
        page = web.get(path, headers={"Accept": "text/html"})
        assert page.status_code == 200, path
        assert "web client" in page.text
    assert web.get("/app.js").text == "run()"
    assert web.get("/api/v1/health").json() == {"status": "ok"}
    assert web.get("/missing.js").status_code == 404


def test_unknown_api_paths_stay_errors(web: TestClient) -> None:
    assert web.get("/api/v1/nothing").status_code == 404
    assert web.post("/api/v1/nothing").status_code in (404, 405)


def test_security_headers(web: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    page = web.get("/", headers={"Accept": "text/html"})
    assert page.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert "strict-transport-security" not in page.headers  # plain HTTP locally
    assert "content-security-policy" not in web.get("/api/docs").headers
    monkeypatch.setenv("ENVIRONMENT", "staging")
    get_settings.cache_clear()
    assert "strict-transport-security" in web.get("/").headers
    get_settings.cache_clear()


@pytest.mark.parametrize("trusted", [True, False])
def test_login_limit_counts_each_visitor_behind_a_proxy(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, trusted: bool
) -> None:
    if trusted:
        monkeypatch.setenv("CLIENT_IP_HEADER", "CF-Connecting-IP")
        get_settings.cache_clear()
    limit = AccountLimiters().login_ip.limit

    def attempt(ip: str, n: int) -> int:
        body = {"email": f"nobody{n}@example.az", "password": "wrong-password"}
        headers = {"CF-Connecting-IP": ip}
        return api_client.post("/api/v1/auth/login", json=body, headers=headers).status_code

    for n in range(limit):
        assert attempt("203.0.113.1", n) == 401
    assert attempt("203.0.113.1", limit) == 429
    # Without the setting the header is a visitor's own claim, and is ignored.
    assert attempt("203.0.113.2", limit + 1) == (401 if trusted else 429)
    get_settings.cache_clear()


def test_provider_database_addresses_use_psycopg() -> None:
    def url(value: str) -> str:
        return Settings(_env_file=None, database_url=value).database_url

    assert url("postgresql://u:p@h/db?sslmode=require") == (
        "postgresql+psycopg://u:p@h/db?sslmode=require"
    )
    assert url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert url("postgresql+psycopg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_empty_settings_count_as_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("S3_ENDPOINT_URL", "")
    settings = Settings(_env_file=None, database_url="postgresql://unused")
    assert settings.openai_api_key is None
    assert settings.s3_endpoint_url is None
