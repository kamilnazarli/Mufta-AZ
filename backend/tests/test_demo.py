"""The local demo content goes through the real use cases and can be repeated."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.modules.demo import cli, service
from app.modules.demo.data import POSTS
from tests.market import HERE, Market, market  # noqa: F401
from tests.photos import MemoryStorage, image_bytes


def _seed(market: Market, photo_dir: Path, storage: MemoryStorage) -> tuple[bool, int]:  # noqa: F811
    now = datetime.now(UTC)
    with get_sessionmaker()() as db:
        booking_id = service.seed_repair(
            db,
            customer_id=market.customer.user_id,
            garage_id=market.garage_a,
            latitude=HERE[0],
            longitude=HERE[1],
            storage=storage,
            photo_dir=photo_dir,
            now=now,
            auto_days=3,
        )
        posts = service.seed_community(db, garage_id=market.garage_a, now=now)
    return booking_id is not None, posts


def test_seeds_once_with_a_finished_repair_and_posts(
    market: Market,  # noqa: F811
    tmp_path: Path,
) -> None:
    for name in ("repair-bay.jpg", "alloy-wheel.jpg"):
        (tmp_path / name).write_bytes(image_bytes())
    storage = MemoryStorage()
    assert _seed(market, tmp_path, storage) == (True, len(POSTS))
    assert _seed(market, tmp_path, storage) == (False, 0)

    [booking] = market.customer.get("/bookings").json()["items"]
    assert booking["status"] == "COMPLETED"
    assert booking["review"]["rating"] == 5
    assert [p["status"] for p in booking["proposals"]] == ["APPROVED"]
    assert len(booking["progress"]) == 2
    assert len(storage.files) == 2
    # The steps happened in the past, in order, not all at this moment.
    times = [datetime.fromisoformat(e["created_at"]) for e in booking["events"]]
    assert times == sorted(times)
    assert times[0] < times[-1] < datetime.now(UTC)

    posts = market.customer.get("/community/posts?limit=50").json()
    assert posts["total"] == len(POSTS)
    assert [p["title"] for p in posts["items"]] == [p.title for p in POSTS]  # newest first


def test_refused_outside_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://nobody@localhost:1/none")
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        args = ["seed", "--customer-email", "a@example.com", "--garage-slug", "a"]
        assert cli.main(args) == 1
    finally:
        get_settings.cache_clear()
