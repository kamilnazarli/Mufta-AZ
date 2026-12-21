"""API tests for garage photos (DESIGN.md §9): the owner uploads them, everyone sees
them while the garage is listed, and admins can remove any."""

import io
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from tests.market import API, Actor, Market, error, market
from tests.photos import MemoryStorage, image_bytes, storage
from tests.test_garage_workspace_profile import _audit, _path, _public, _staff_member

__all__ = ["market", "storage"]


def _upload(actor: Actor, path: str, raw: bytes | None = None, **kwargs: Any) -> Any:
    files = {"file": ("shop.jpg", image_bytes() if raw is None else raw, "image/jpeg")}
    return actor.client.post(
        f"{API}{path}", files=files, headers=kwargs.pop("headers", actor.csrf())
    )


def _added(market: Market) -> dict[str, Any]:
    response = _upload(market.staff_a, _path(market, "photos"))
    assert response.status_code == 201, response.text
    photo: dict[str, Any] = response.json()
    return photo


def _visitor(market: Market) -> TestClient:
    return TestClient(market.admin.client.app)


def _open(client: TestClient, photo: dict[str, Any]) -> int:
    return client.get(photo["url"], follow_redirects=False).status_code


def test_owner_adds_photos_and_everyone_sees_them(market: Market, storage: MemoryStorage) -> None:
    first = _added(market)
    second = _added(market)

    public = _public(market)
    assert public["photos"] == [
        {"url": first["url"], "alt": "Garage A"},
        {"url": second["url"], "alt": "Garage A"},
    ]
    assert public["cover_photo"]["url"] == first["url"]
    cards = _visitor(market).get(f"{API}/garages").json()["items"]
    covers = {c["slug"]: c["cover_photo"] for c in cards}
    assert covers["garage-a"]["url"] == first["url"]
    assert covers["garage-b"] is None
    own = market.staff_a.get(_path(market)).json()
    assert [p["id"] for p in own["photos"]] == [first["id"], second["id"]]

    opened = _visitor(market).get(first["url"], follow_redirects=False)
    assert opened.status_code == 302
    assert opened.headers["location"].startswith("https://storage.test/")
    assert _audit(market, market.garage_a)[0]["action"] == "garage.photo_added"


def test_only_the_owner_changes_photos(market: Market, storage: MemoryStorage) -> None:
    photo = _added(market)
    path = _path(market, "photos")
    staff = _staff_member(market)
    try:
        assert error(_upload(staff, path)) == "owner_only"
        assert error(staff.delete(f"{path}/{photo['id']}")) == "owner_only"
        assert len(staff.get(_path(market)).json()["photos"]) == 1
    finally:
        staff.client.close()
    assert _upload(market.staff_b, path).status_code == 404
    assert market.staff_b.delete(f"{path}/{photo['id']}").status_code == 404
    # A photo of garage A cannot be removed through garage B.
    other = _path(market, "photos", garage_id=market.garage_b)
    assert market.staff_b.delete(f"{other}/{photo['id']}").status_code == 404
    for actor in (market.customer, market.admin):
        assert _upload(actor, path).status_code == 403
    assert error(_upload(market.staff_a, path, headers={})) == "csrf_failed"
    files = {"file": ("shop.jpg", image_bytes(), "image/jpeg")}
    assert _visitor(market).post(f"{API}{path}", files=files).status_code == 401
    assert len(storage.files) == 1


def test_owner_removes_a_photo(market: Market, storage: MemoryStorage) -> None:
    photo = _added(market)
    path = f"{_path(market, 'photos')}/{photo['id']}"
    assert market.staff_a.delete(path).status_code == 204
    assert storage.files == {}
    assert _public(market)["cover_photo"] is None
    assert market.staff_a.delete(path).status_code == 404
    assert _audit(market, market.garage_a)[0]["action"] == "garage.photo_removed"


def test_photos_are_private_while_the_garage_is_not_listed(
    market: Market, storage: MemoryStorage
) -> None:
    photo = _added(market)
    assert _open(_visitor(market), photo) == 302
    suspended = market.admin.post(
        f"/admin/garages/{market.garage_a}/suspend", {"reason": "Fake licence"}
    )
    assert suspended.status_code == 200, suspended.text
    assert _open(_visitor(market), photo) == 401
    # A visitor cannot tell an unlisted photo from one that does not exist.
    assert _open(_visitor(market), {"url": f"{API}/attachments/{uuid.uuid4()}"}) == 401
    assert _open(market.customer.client, photo) == 404
    assert _open(market.staff_a.client, photo) == 302
    assert _open(market.admin.client, photo) == 302


def test_admin_removes_any_photo_with_a_reason(market: Market, storage: MemoryStorage) -> None:
    photo = _added(market)
    garage = f"/admin/garages/{market.garage_a}"
    assert [p["id"] for p in market.admin.get(garage).json()["photos"]] == [photo["id"]]
    path = f"{garage}/photos/{photo['id']}/remove"
    body = {"reason": "Not this garage"}
    assert market.staff_a.post(path, body).status_code == 403
    assert market.admin.post(path, {"reason": " "}).status_code == 422
    wrong = f"/admin/garages/{market.garage_b}/photos/{photo['id']}/remove"
    assert market.admin.post(wrong, body).status_code == 404
    assert len(storage.files) == 1

    removed = market.admin.post(path, body)
    assert removed.status_code == 200, removed.text
    assert removed.json()["photos"] == []
    assert storage.files == {}
    assert market.admin.post(path, body).status_code == 404
    entry = _audit(market, market.garage_a)[0]
    assert entry["action"] == "garage.photo_removed"
    assert entry["details"]["reason"] == "Not this garage"


def test_uploads_are_checked(
    market: Market, storage: MemoryStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _path(market, "photos")
    assert error(_upload(market.staff_a, path, b"not a photo")) == "unsupported_photo"
    storage.fail = True
    assert error(_upload(market.staff_a, path)) == "storage_unavailable"
    storage.fail = False
    assert _public(market)["photos"] == []

    monkeypatch.setenv("MAX_PHOTOS_PER_REQUEST", "1")
    get_settings.cache_clear()
    _added(market)
    assert error(_upload(market.staff_a, path)) == "too_many_photos"
    get_settings.cache_clear()


def test_garage_photos_are_stored_as_3_by_2(market: Market, storage: MemoryStorage) -> None:
    response = _upload(market.staff_a, _path(market, "photos"), image_bytes("JPEG", (900, 1200)))
    assert response.status_code == 201, response.text
    [(data, _)] = storage.files.values()
    with Image.open(io.BytesIO(data)) as stored:
        assert stored.size == (900, 600)
