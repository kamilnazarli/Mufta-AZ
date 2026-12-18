import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_settings
from app.db.session import get_engine, get_sessionmaker
from app.main import create_app

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

# Tables emptied after each API test, children before parents.
_DATA_TABLES = (
    "attachments",
    "audit_log",
    "notifications",
    "messages",
    "conversations",
    "community_reports",
    "community_likes",
    "community_comments",
    "community_posts",
    "booking_disputes",
    "additional_work_items",
    "additional_work_proposals",
    "progress_updates",
    "booking_status_events",
    "bookings",
    "quotation_items",
    "quotations",
    "repair_request_recipients",
    "repair_requests",
    "saved_garages",
    "garage_questions",
    "garage_reviews",
    "garage_memberships",
    "garage_photos",
    "garage_services",
    "garage_working_hours",
    "garages",
    "vehicles",
    "sessions",
    "users",
)


def _clear_db_caches() -> None:
    if get_engine.cache_info().currsize:
        get_engine().dispose()
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def database_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Point the app at the PostgreSQL test database (never SQLite, never production)."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set: integration test needs a PostgreSQL test DB")
    monkeypatch.setenv("DATABASE_URL", url)
    _clear_db_caches()
    yield url
    _clear_db_caches()


@pytest.fixture
def api_client(database_url: str) -> Iterator[TestClient]:
    """An app client on the migrated test database. Tables are emptied afterwards."""
    command.upgrade(Config(str(ALEMBIC_INI)), "head")
    with get_engine().connect() as connection:
        categories = connection.execute(
            text("SELECT id, code, name_en, name_az, position, is_active FROM service_categories")
        )
        snapshot = [dict(row._mapping) for row in categories]
    try:
        with TestClient(create_app(), raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        with get_engine().begin() as connection:
            connection.execute(text(f"TRUNCATE {', '.join(_DATA_TABLES)}"))
            # service_categories is reference data from the migration: kept, but
            # put back as it was, since admin tests add, rename and hide categories.
            connection.execute(
                text("DELETE FROM service_categories WHERE NOT (id = ANY(:ids))"),
                {"ids": [row["id"] for row in snapshot]},
            )
            for row in snapshot:
                connection.execute(
                    text(
                        "UPDATE service_categories SET code = :code, name_en = :name_en, "
                        "name_az = :name_az, position = :position, is_active = :is_active "
                        "WHERE id = :id"
                    ),
                    row,
                )


@pytest.fixture
def db_session(database_url: str) -> Iterator[Session]:
    """A session on the migrated test database; everything it writes is rolled back."""
    command.upgrade(Config(str(ALEMBIC_INI)), "head")
    with get_engine().connect() as connection:
        transaction = connection.begin()
        # Savepoints let a test hit a constraint error and keep using the session.
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
