"""Engine and per-request session.

Sync SQLAlchemy: FastAPI runs sync routes in a thread pool, which keeps
transactions and row locking simple. Services own commit/rollback.
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": settings.database_connect_timeout},
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    # Register every module's tables so cross-module foreign keys resolve,
    # whichever entry point (API or command-line tool) opened the session.
    import app.db.models  # noqa: F401, PLC0415

    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    with get_sessionmaker()() as session:
        yield session
