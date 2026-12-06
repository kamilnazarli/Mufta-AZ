from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import create_app


def test_liveness_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


class _BrokenSession:
    def execute(self, *_args: object) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection to 10.0.0.5 refused"))


def test_readiness_returns_503_envelope_when_database_unavailable() -> None:
    app = create_app()

    def broken_db() -> Iterator[_BrokenSession]:
        yield _BrokenSession()

    app.dependency_overrides[get_db] = broken_db

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_ready"
    # Driver messages and hosts never leak into the response.
    assert "10.0.0.5" not in response.text
    assert "refused" not in response.text
