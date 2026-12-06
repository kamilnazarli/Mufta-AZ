from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError
from app.main import create_app


@pytest.fixture
def error_client() -> Iterator[TestClient]:
    app = create_app()

    @app.get("/test/app-error")
    def raise_app_error() -> None:
        raise AppError(409, "already_accepted", "Already accepted.")

    @app.get("/test/crash")
    def crash() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/test/validate")
    def validate(count: int) -> dict[str, int]:
        return {"count": count}

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_app_error_keeps_status_and_code(error_client: TestClient) -> None:
    response = error_client.get("/test/app-error")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_accepted"


def test_unexpected_error_hides_internal_details(error_client: TestClient) -> None:
    response = error_client.get("/test/crash")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret internal detail" not in response.text


def test_validation_error_lists_fields_without_echoing_input(error_client: TestClient) -> None:
    response = error_client.get("/test/validate", params={"count": "not-a-number"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["query", "count"]
    assert "not-a-number" not in response.text


def test_valid_incoming_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "abc-123"})

    assert response.headers["X-Request-ID"] == "abc-123"


def test_malformed_incoming_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "<script>"})

    assert response.headers["X-Request-ID"] != "<script>"
