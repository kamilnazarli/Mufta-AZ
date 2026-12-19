"""API tests for progress and extra-work photos (DESIGN.md §9, D-20 part b) against the
PostgreSQL test database, with an in-memory stand-in for S3."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.market import API, Actor, Market, error, market
from tests.photos import MemoryStorage, image_bytes, storage
from tests.test_bookings_api import EXTRA, _garage, _in_repair, _status

__all__ = ["market", "storage"]


def _base(market: Market, booking_id: str) -> str:
    return f"/garage/{market.garage_a}/bookings/{booking_id}"


def _upload(actor: Actor, path: str, raw: bytes | None = None, **kwargs: Any) -> Any:
    files = {"file": ("photo.jpg", image_bytes() if raw is None else raw, "image/jpeg")}
    return actor.client.post(
        f"{API}{path}/photos", files=files, headers=kwargs.pop("headers", actor.csrf()), **kwargs
    )


def _progress(market: Market) -> tuple[str, str]:
    """A booking in repair with one progress update: (booking_id, owner path)."""
    booking_id = _in_repair(market)["id"]
    posted = _garage(market, booking_id, "progress", {"message": "Old pads removed."})
    assert posted.status_code == 201, posted.text
    update_id = posted.json()["progress"][-1]["id"]
    return booking_id, f"{_base(market, booking_id)}/progress/{update_id}"


def _proposal(market: Market) -> tuple[str, str, str]:
    """A booking in repair with a pending proposal: (booking_id, proposal_id, owner path)."""
    booking_id = _in_repair(market)["id"]
    proposed = _garage(market, booking_id, "additional-work", EXTRA)
    assert proposed.status_code == 201, proposed.text
    proposal_id = proposed.json()["proposals"][-1]["id"]
    return booking_id, proposal_id, f"{_base(market, booking_id)}/additional-work/{proposal_id}"


def _open(actor: Actor, url: str) -> Any:
    return actor.client.get(url, follow_redirects=False)


# --- Progress photos ------------------------------------------------------------------


def test_garage_adds_progress_photos_the_customer_sees(
    market: Market, storage: MemoryStorage
) -> None:
    booking_id, path = _progress(market)
    response = _upload(market.staff_a, path, image_bytes(gps=True))
    assert response.status_code == 201, response.text
    photo = response.json()
    assert photo["url"] == f"{API}/attachments/{photo['id']}"
    assert len(storage.files) == 1

    seen = market.customer.get(f"/bookings/{booking_id}").json()
    assert [p["id"] for p in seen["progress"][-1]["photos"]] == [photo["id"]]
    garage_view = market.staff_a.get(_base(market, booking_id)).json()
    assert [p["id"] for p in garage_view["progress"][-1]["photos"]] == [photo["id"]]


def test_progress_photos_are_fixed_once_completed(market: Market, storage: MemoryStorage) -> None:
    booking_id, path = _progress(market)
    photo_id = _upload(market.staff_a, path).json()["id"]
    # Still changeable while waiting for the customer's confirmation.
    assert _status(market, booking_id, "AWAITING_CONFIRMATION").status_code == 200
    assert _upload(market.staff_a, path).status_code == 201
    done = market.customer.post(f"/bookings/{booking_id}/confirm-completion")
    assert done.json()["status"] == "COMPLETED"

    response = _upload(market.staff_a, path)
    assert response.status_code == 409
    assert error(response) == "booking_closed"
    response = market.staff_a.delete(f"{path}/photos/{photo_id}")
    assert response.status_code == 409
    assert len(storage.files) == 2


def test_garage_removes_a_progress_photo(market: Market, storage: MemoryStorage) -> None:
    booking_id, path = _progress(market)
    photo_id = _upload(market.staff_a, path).json()["id"]
    assert market.staff_a.delete(f"{path}/photos/{photo_id}").status_code == 204
    assert storage.files == {}
    seen = market.customer.get(f"/bookings/{booking_id}").json()
    assert seen["progress"][-1]["photos"] == []
    assert market.staff_a.delete(f"{path}/photos/{photo_id}").status_code == 404


def test_progress_photo_count_is_limited(
    market: Market, storage: MemoryStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_PHOTOS_PER_REQUEST", "1")
    get_settings.cache_clear()
    _, path = _progress(market)
    assert _upload(market.staff_a, path).status_code == 201
    response = _upload(market.staff_a, path)
    assert response.status_code == 422
    assert error(response) == "too_many_photos"
    get_settings.cache_clear()


def test_only_the_booked_garage_adds_photos(market: Market, storage: MemoryStorage) -> None:
    booking_id, path = _progress(market)
    update_id = path.rsplit("/", 1)[1]
    # Garage B is not a member of garage A, nor booked on this repair.
    assert _upload(market.staff_b, path).status_code == 404
    other_path = f"/garage/{market.garage_b}/bookings/{booking_id}/progress/{update_id}"
    assert _upload(market.staff_b, other_path).status_code == 404
    # Customers and admins cannot upload on the garage's behalf.
    assert _upload(market.customer, path).status_code == 403
    assert _upload(market.admin, path).status_code == 403
    # An update id from another booking is not found.
    _, second_path = _progress(market)
    wrong = f"{_base(market, booking_id)}/progress/{second_path.rsplit('/', 1)[1]}"
    assert _upload(market.staff_a, wrong).status_code == 404
    # CSRF and login are required.
    assert _upload(market.staff_a, path, headers={}).status_code == 403
    anonymous = TestClient(market.customer.client.app, raise_server_exceptions=False)
    files = {"file": ("photo.jpg", image_bytes(), "image/jpeg")}
    assert anonymous.post(f"{API}{path}/photos", files=files).status_code == 401
    assert storage.files == {}


def test_booking_photo_uploads_are_validated(market: Market, storage: MemoryStorage) -> None:
    _, path = _progress(market)
    response = _upload(market.staff_a, path, b"MZ\x90\x00 not a photo")
    assert response.status_code == 415
    assert error(response) == "unsupported_photo"
    storage.fail = True
    response = _upload(market.staff_a, path)
    assert response.status_code == 503
    assert error(response) == "storage_unavailable"
    storage.fail = False
    assert storage.files == {}


# --- Extra-work photos -----------------------------------------------------------------


def test_proposal_photos_while_pending_then_fixed(market: Market, storage: MemoryStorage) -> None:
    booking_id, proposal_id, path = _proposal(market)
    photo_id = _upload(market.staff_a, path).json()["id"]
    second = _upload(market.staff_a, path).json()["id"]
    assert market.staff_a.delete(f"{path}/photos/{second}").status_code == 204

    seen = market.customer.get(f"/bookings/{booking_id}").json()
    assert [p["id"] for p in seen["proposals"][-1]["photos"]] == [photo_id]

    decided = market.customer.post(
        f"/bookings/{booking_id}/additional-work/{proposal_id}/approve", {}
    )
    assert decided.status_code == 200, decided.text
    response = _upload(market.staff_a, path)
    assert response.status_code == 409
    assert error(response) == "proposal_already_decided"
    assert market.staff_a.delete(f"{path}/photos/{photo_id}").status_code == 409
    assert len(storage.files) == 1


def test_withdrawn_proposal_takes_no_photos(market: Market, storage: MemoryStorage) -> None:
    booking_id, proposal_id, path = _proposal(market)
    withdrawn = _garage(market, booking_id, f"additional-work/{proposal_id}/withdraw")
    assert withdrawn.status_code == 200
    assert _upload(market.staff_a, path).status_code == 409


# --- Who can open the photos ---------------------------------------------------------------


def test_customer_booked_garage_and_admins_open_booking_photos(
    market: Market, storage: MemoryStorage
) -> None:
    _, progress_path = _progress(market)
    progress_photo = _upload(market.staff_a, progress_path).json()
    _, _, proposal_path = _proposal(market)
    proposal_photo = _upload(market.staff_a, proposal_path).json()

    for photo in (progress_photo, proposal_photo):
        for actor in (market.customer, market.staff_a, market.admin):
            response = _open(actor, photo["url"])
            assert response.status_code == 302, actor.email
            assert response.headers["location"].startswith("https://storage.test/media/")
        # Garage B quoted on the request but was not booked; the other customer is unrelated.
        for actor in (market.staff_b, market.other_customer):
            assert _open(actor, photo["url"]).status_code == 404, actor.email
