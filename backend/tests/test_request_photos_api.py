"""API tests for repair request photos (DESIGN.md §9, D-20) against the PostgreSQL
test database, with an in-memory stand-in for S3."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.modules.media.models import Attachment
from app.modules.media.storage import get_storage
from tests.market import API, Actor, Market, error, market
from tests.photos import MemoryStorage, image_bytes

__all__ = ["market"]


@pytest.fixture
def storage(market: Market, api_client: TestClient) -> Iterator[MemoryStorage]:
    fake = MemoryStorage()
    app: Any = api_client.app
    app.dependency_overrides[get_storage] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_storage, None)


def _upload(actor: Actor, request_id: str, raw: bytes | None = None, **kwargs: Any) -> Any:
    files = {"file": ("photo.jpg", image_bytes() if raw is None else raw, "image/jpeg")}
    return actor.client.post(
        f"{API}/repair-requests/{request_id}/photos",
        files=files,
        headers=kwargs.pop("headers", actor.csrf()),
        **kwargs,
    )


def _request(market: Market, garages: list[Any] | None = None) -> str:
    ids = [str(g) for g in (garages or [market.garage_a, market.garage_b])]
    response = market.new_request(garage_ids=ids)
    assert response.status_code == 201, response.text
    request_id: str = response.json()["id"]
    return request_id


def _open(actor: Actor, url: str) -> Any:
    return actor.client.get(url, follow_redirects=False)


def _rows() -> int:
    with get_sessionmaker()() as db:
        return db.scalar(select(func.count()).select_from(Attachment)) or 0


# --- Adding and removing ------------------------------------------------------------


def test_customer_adds_a_photo(market: Market, storage: MemoryStorage) -> None:
    request_id = _request(market)
    response = _upload(market.customer, request_id, image_bytes(gps=True))
    assert response.status_code == 201, response.text
    photo = response.json()
    assert photo["content_type"] == "image/jpeg"
    assert (photo["width"], photo["height"]) == (64, 48)
    assert photo["url"] == f"{API}/attachments/{photo['id']}"
    # Stored under a random key, cleaned of metadata.
    [(key, (data, content_type))] = storage.files.items()
    assert key.startswith("media/") and "photo" not in key
    assert content_type == "image/jpeg"
    assert len(data) == photo["size_bytes"]

    detail = market.customer.get(f"/repair-requests/{request_id}").json()
    assert [p["id"] for p in detail["photos"]] == [photo["id"]]
    listing = market.customer.get("/repair-requests").json()
    assert [p["id"] for p in listing["items"][0]["photos"]] == [photo["id"]]


def test_customer_removes_a_photo(market: Market, storage: MemoryStorage) -> None:
    request_id = _request(market)
    photo_id = _upload(market.customer, request_id).json()["id"]
    response = market.customer.delete(f"/repair-requests/{request_id}/photos/{photo_id}")
    assert response.status_code == 204
    assert storage.files == {}
    assert market.customer.get(f"/repair-requests/{request_id}").json()["photos"] == []
    again = market.customer.delete(f"/repair-requests/{request_id}/photos/{photo_id}")
    assert again.status_code == 404


def test_photos_are_fixed_once_a_garage_sends_an_offer(
    market: Market, storage: MemoryStorage
) -> None:
    request_id = _request(market)
    photo_id = _upload(market.customer, request_id).json()["id"]
    assert market.quote(market.staff_a, market.garage_a, request_id).status_code == 201
    response = _upload(market.customer, request_id)
    assert response.status_code == 409
    assert error(response) == "request_has_offers"
    response = market.customer.delete(f"/repair-requests/{request_id}/photos/{photo_id}")
    assert response.status_code == 409
    assert len(storage.files) == 1


def test_cancelled_request_takes_no_photos(market: Market, storage: MemoryStorage) -> None:
    request_id = _request(market)
    assert market.customer.post(f"/repair-requests/{request_id}/cancel").status_code == 200
    response = _upload(market.customer, request_id)
    assert response.status_code == 409
    assert error(response) == "invalid_state_transition"
    assert storage.files == {}


def test_photo_count_is_limited(
    market: Market, storage: MemoryStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_PHOTOS_PER_REQUEST", "2")
    get_settings.cache_clear()
    request_id = _request(market)
    assert _upload(market.customer, request_id).status_code == 201
    assert _upload(market.customer, request_id).status_code == 201
    response = _upload(market.customer, request_id)
    assert response.status_code == 422
    assert error(response) == "too_many_photos"
    assert len(storage.files) == 2
    get_settings.cache_clear()


def test_only_the_requests_customer_changes_its_photos(
    market: Market, storage: MemoryStorage
) -> None:
    request_id = _request(market)
    response = _upload(market.other_customer, request_id)
    assert response.status_code == 404
    response = _upload(market.staff_a, request_id)
    assert response.status_code == 403
    photo_id = _upload(market.customer, request_id).json()["id"]
    other = market.other_customer.delete(f"/repair-requests/{request_id}/photos/{photo_id}")
    assert other.status_code == 404
    assert len(storage.files) == 1


def test_upload_needs_login_and_csrf(market: Market, storage: MemoryStorage) -> None:
    request_id = _request(market)
    assert _upload(market.customer, request_id, headers={}).status_code == 403
    anonymous = TestClient(market.customer.client.app, raise_server_exceptions=False)
    files = {"file": ("photo.jpg", image_bytes(), "image/jpeg")}
    response = anonymous.post(f"{API}/repair-requests/{request_id}/photos", files=files)
    assert response.status_code == 401
    assert storage.files == {}


# --- Malformed uploads ---------------------------------------------------------------


def test_refuses_files_that_are_not_photos(market: Market, storage: MemoryStorage) -> None:
    request_id = _request(market)
    for raw in (b"MZ\x90\x00 an executable named photo.jpg", image_bytes("GIF")):
        response = _upload(market.customer, request_id, raw)
        assert response.status_code == 415
        assert error(response) == "unsupported_photo"
    assert storage.files == {}
    assert _rows() == 0


def test_refuses_photos_over_the_size_limit(
    market: Market, storage: MemoryStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "2048")
    get_settings.cache_clear()
    request_id = _request(market)
    # Within the multipart allowance, but the file itself is too big.
    response = _upload(market.customer, request_id, image_bytes() + b"\0" * 4096)
    assert response.status_code == 413
    assert error(response) == "photo_too_large"
    # Far too big: refused from Content-Length, before reading the body.
    response = _upload(market.customer, request_id, b"\0" * 200_000)
    assert response.status_code == 413
    assert storage.files == {}
    get_settings.cache_clear()


def test_upload_needs_a_file(market: Market, storage: MemoryStorage) -> None:
    request_id = _request(market)
    response = market.customer.client.post(
        f"{API}/repair-requests/{request_id}/photos",
        files={"other": ("x.jpg", image_bytes(), "image/jpeg")},
        headers=market.customer.csrf(),
    )
    assert response.status_code == 422
    assert error(response) == "photo_missing"


def test_storage_outage_saves_nothing(market: Market, storage: MemoryStorage) -> None:
    request_id = _request(market)
    storage.fail = True
    response = _upload(market.customer, request_id)
    assert response.status_code == 503
    assert error(response) == "storage_unavailable"
    assert _rows() == 0


# --- Who can see the photos ------------------------------------------------------------


def test_customer_recipient_garages_and_admins_open_photos(
    market: Market, storage: MemoryStorage
) -> None:
    request_id = _request(market, [market.garage_a])
    photo = _upload(market.customer, request_id).json()

    for actor in (market.customer, market.staff_a, market.admin):
        response = _open(actor, photo["url"])
        assert response.status_code == 302, actor.email
        assert response.headers["location"].startswith("https://storage.test/media/")
        assert response.headers["cache-control"] == "no-store"
    # Not sent to garage B; another customer has nothing to do with it.
    for actor in (market.staff_b, market.other_customer):
        response = _open(actor, photo["url"])
        assert response.status_code == 404, actor.email
    anonymous = TestClient(market.customer.client.app, raise_server_exceptions=False)
    assert anonymous.get(photo["url"], follow_redirects=False).status_code == 401
    assert _open(market.customer, f"{API}/attachments/{market.garage_a}").status_code == 404

    garage_view = market.staff_a.get(f"/garage/{market.garage_a}/repair-requests/{request_id}")
    assert [p["id"] for p in garage_view.json()["photos"]] == [photo["id"]]


def test_after_booking_only_the_booked_garage_keeps_access(
    market: Market, storage: MemoryStorage
) -> None:
    request_id = _request(market)
    photo = _upload(market.customer, request_id).json()
    quote_a = market.quote(market.staff_a, market.garage_a, request_id).json()
    assert market.quote(market.staff_b, market.garage_b, request_id).status_code == 201
    accepted = market.customer.post(
        f"/repair-requests/{request_id}/quotations/{quote_a['id']}/accept", {}
    )
    assert accepted.status_code == 201, accepted.text

    assert _open(market.staff_a, photo["url"]).status_code == 302
    assert _open(market.staff_b, photo["url"]).status_code == 404
    seen_by_a = market.staff_a.get(f"/garage/{market.garage_a}/repair-requests/{request_id}")
    seen_by_b = market.staff_b.get(f"/garage/{market.garage_b}/repair-requests/{request_id}")
    assert len(seen_by_a.json()["photos"]) == 1
    assert seen_by_b.json()["photos"] == []
    feed_b = market.staff_b.get(f"/garage/{market.garage_b}/repair-requests").json()
    assert all(item["photos"] == [] for item in feed_b["items"])
    # The customer still sees them.
    assert _open(market.customer, photo["url"]).status_code == 302
