"""Admin service categories: list, add, rename, reorder, hide and show (DESIGN.md §17 item 4)."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.market import API, Market, error, market

__all__ = ["market"]

BASE = "/admin/service-categories"


def _public_codes(client: TestClient) -> list[str]:
    return [c["code"] for c in client.get(f"{API}/service-categories").json()]


def _audit(market: Market, category_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = market.admin.get(
        "/admin/audit-log", params={"entity_id": category_id}
    ).json()["items"]
    return items


def _by_code(market: Market, code: str) -> dict[str, Any]:
    category: dict[str, Any] = next(c for c in market.admin.get(BASE).json() if c["code"] == code)
    return category


# --- Access ----------------------------------------------------------------------------


def test_only_admins_manage_categories(market: Market) -> None:
    brakes = str(market.categories["BRAKES"])
    anonymous = TestClient(market.admin.client.app)
    assert anonymous.get(f"{API}{BASE}").status_code == 401
    for actor in (market.customer, market.staff_a):
        assert actor.get(BASE).status_code == 403
        new = {"code": "GLASS", "name_en": "Glass", "name_az": "Şüşə"}
        assert actor.post(BASE, new).status_code == 403
        assert actor.patch(f"{BASE}/{brakes}", {"name_en": "X"}).status_code == 403
        assert actor.post(f"{BASE}/{brakes}/hide").status_code == 403
    no_csrf = market.admin.client.post(f"{API}{BASE}/{brakes}/hide")
    assert error(no_csrf) == "csrf_failed"
    assert "BRAKES" in _public_codes(market.customer.client)


# --- Listing ---------------------------------------------------------------------------


def test_admin_lists_every_category_with_usage(market: Market) -> None:
    listed = market.admin.get(BASE).json()
    codes = [c["code"] for c in listed]
    assert codes == _public_codes(market.customer.client)  # same order, all shown
    brakes = _by_code(market, "BRAKES")
    # garage-a, -b, -pending, -far and -demo offer brakes (market fixture).
    assert brakes["garage_count"] == 5
    assert brakes["open_request_count"] == 0
    assert brakes["is_active"] is True

    assert market.new_request().status_code == 201
    assert _by_code(market, "BRAKES")["open_request_count"] == 1


# --- Adding ----------------------------------------------------------------------------


def test_admin_adds_a_category_that_is_shown_at_once(market: Market) -> None:
    created = market.admin.post(BASE, {"code": " glass ", "name_en": "Glass", "name_az": "Şüşə"})

    assert created.status_code == 201, created.text
    body = created.json()
    assert body["code"] == "GLASS"  # trimmed and upper-cased
    assert body["is_active"] is True
    assert body["garage_count"] == 0
    assert _public_codes(market.customer.client)[-1] == "GLASS"  # added last
    entries = _audit(market, body["id"])
    assert [(e["action"], e["details"]) for e in entries] == [
        ("service_category.created", {"code": "GLASS", "name": "Glass"})
    ]

    again = market.admin.post(BASE, {"code": "GLASS", "name_en": "Glass 2", "name_az": "Şüşə 2"})
    assert again.status_code == 409
    assert error(again) == "category_code_taken"

    # Equal positions are ordered by code: BATTERY comes before DIAGNOSTICS (both 0).
    first = market.admin.post(
        BASE, {"code": "BATTERY", "name_en": "Battery", "name_az": "Akkumulyator", "position": 0}
    )
    assert first.status_code == 201
    assert _public_codes(market.customer.client)[:2] == ["BATTERY", "DIAGNOSTICS"]


@pytest.mark.parametrize(
    "body",
    [
        {"code": "", "name_en": "Glass", "name_az": "Şüşə"},
        {"code": "GLASS-1", "name_en": "Glass", "name_az": "Şüşə"},
        {"code": "1GLASS", "name_en": "Glass", "name_az": "Şüşə"},
        {"code": "G" * 41, "name_en": "Glass", "name_az": "Şüşə"},
        {"code": "GLASS", "name_en": "", "name_az": "Şüşə"},
        {"code": "GLASS", "name_en": "Glass", "name_az": "x" * 81},
        {"code": "GLASS", "name_en": "Glass"},
        {"code": "GLASS", "name_en": "Glass", "name_az": "Şüşə", "position": -1},
        {"code": "GLASS", "name_en": "Glass", "name_az": "Şüşə", "position": 1001},
        {"code": "GLASS", "name_en": "Glass", "name_az": "Şüşə", "is_active": False},
    ],
)
def test_add_category_rejects_malformed_input(market: Market, body: dict[str, Any]) -> None:
    response = market.admin.post(BASE, body)
    assert response.status_code == 422, response.text
    assert error(response) == "validation_error"
    assert "GLASS" not in [c["code"] for c in market.admin.get(BASE).json()]


# --- Renaming and moving ---------------------------------------------------------------


def test_admin_renames_and_moves_a_category(market: Market) -> None:
    tyres = str(market.categories["TYRES"])
    diagnostics = str(market.categories["DIAGNOSTICS"])
    assert market.admin.patch(f"{BASE}/{diagnostics}", {"position": 50}).status_code == 200
    changed = market.admin.patch(
        f"{BASE}/{tyres}", {"name_en": "Tyres & wheels", "name_az": "Təkər və disk", "position": 0}
    )

    assert changed.status_code == 200, changed.text
    assert changed.json()["code"] == "TYRES"
    assert changed.json()["name_en"] == "Tyres & wheels"
    public = market.customer.client.get(f"{API}/service-categories").json()
    assert public[0] == {
        "id": tyres,
        "code": "TYRES",
        "name_en": "Tyres & wheels",
        "name_az": "Təkər və disk",
    }

    # Sending the same values again changes nothing and is not audited.
    assert market.admin.patch(f"{BASE}/{tyres}", {"position": 0}).status_code == 200
    entries = _audit(market, tyres)
    assert len(entries) == 1
    assert entries[0]["action"] == "service_category.updated"
    assert entries[0]["details"]["name_en"] == ["Tyres", "Tyres & wheels"]

    assert market.admin.patch(f"{BASE}/{tyres}", {"code": "WHEELS"}).status_code == 422
    assert market.admin.patch(f"{BASE}/{tyres}", {"name_en": " "}).status_code == 422
    assert market.admin.patch(f"{BASE}/{uuid.uuid4()}", {"name_en": "X"}).status_code == 404
    assert market.admin.patch(f"{BASE}/not-a-uuid", {"name_en": "X"}).status_code == 422


# --- Hiding and showing ----------------------------------------------------------------


def test_hiding_a_category_removes_it_from_new_requests_but_keeps_history(
    market: Market,
) -> None:
    tyres = str(market.categories["TYRES"])
    post = market.customer.post(
        "/community/posts",
        {"title": "Winter tyres?", "body": "When should I change them?", "category_id": tyres},
    )
    assert post.status_code == 201, post.text

    hidden = market.admin.post(f"{BASE}/{tyres}/hide")
    assert hidden.status_code == 200, hidden.text
    assert hidden.json()["is_active"] is False
    assert market.admin.post(f"{BASE}/{tyres}/hide").status_code == 200  # repeat is safe

    assert "TYRES" not in _public_codes(market.customer.client)
    # Not offered to new requests or posts...
    refused = market.new_request(service_category_id=tyres)
    assert error(refused) == "invalid_category"
    new_post = market.customer.post(
        "/community/posts", {"title": "Again", "body": "Tyres question", "category_id": tyres}
    )
    assert new_post.status_code == 422
    # ...but the existing post still shows it.
    shown = market.customer.get(f"/community/posts/{post.json()['id']}").json()
    assert shown["category"]["code"] == "TYRES"

    back = market.admin.post(f"{BASE}/{tyres}/show")
    assert back.json()["is_active"] is True
    assert "TYRES" in _public_codes(market.customer.client)
    assert [e["action"] for e in _audit(market, tyres)] == [
        "service_category.shown",
        "service_category.hidden",
    ]


def test_a_category_with_open_requests_cannot_be_hidden(market: Market) -> None:
    brakes = str(market.categories["BRAKES"])
    request_id = market.new_request().json()["id"]

    refused = market.admin.post(f"{BASE}/{brakes}/hide")
    assert refused.status_code == 409
    assert error(refused) == "category_has_open_requests"
    assert _by_code(market, "BRAKES")["is_active"] is True
    assert _audit(market, brakes) == []

    # Once the request is cancelled, the category can be hidden.
    assert market.customer.post(f"/repair-requests/{request_id}/cancel").status_code == 200
    assert market.admin.post(f"{BASE}/{brakes}/hide").status_code == 200


def test_hide_and_show_unknown_categories(market: Market) -> None:
    for action in ("hide", "show"):
        assert market.admin.post(f"{BASE}/{uuid.uuid4()}/{action}").status_code == 404
        assert market.admin.post(f"{BASE}/not-a-uuid/{action}").status_code == 422
