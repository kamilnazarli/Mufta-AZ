"""Integration tests against a real PostgreSQL test database (TEST_DATABASE_URL)."""

from pathlib import Path

from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def test_readiness_ok_with_database(database_url: str, client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_migrations_upgrade_and_downgrade_round_trip(database_url: str) -> None:
    config = Config(str(ALEMBIC_INI))

    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
