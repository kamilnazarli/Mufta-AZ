"""API tests for repair requests and quotations against the PostgreSQL test database."""

import threading
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.session import get_sessionmaker
from app.modules.repair_requests.models import Quotation
from tests.market import API, HERE, Market, error, market

__all__ = ["market"]


def _created(market: Market, **overrides: Any) -> dict[str, Any]:
    response = market.new_request(**overrides)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# --- Eligible garages ----------------------------------------------------------------


def test_eligible_garages_follow_the_matching_rules(market: Market) -> None:
    response = market.customer.get(
        "/repair-requests/eligible-garages",
        params={"category_id": str(market.categories["BRAKES"]), "lat": HERE[0], "lon": HERE[1]},
    )
    assert response.status_code == 200
    ids = [g["garage"]["id"] for g in response.json()]
    # Verified, offers brakes, within radius; pending, far, tyres-only and demo are excluded.
    assert set(ids) == {str(market.garage_a), str(market.garage_b)}
    distances = [g["distance_km"] for g in response.json()]
    assert distances == sorted(distances)


def test_eligible_garages_refuse_locations_outside_azerbaijan(market: Market) -> None:
    response = market.customer.get(
        "/repair-requests/eligible-garages",
        params={"category_id": str(market.categories["BRAKES"]), "lat": 41.7, "lon": 44.8},
    )
    assert response.status_code == 200  # Tbilisi is inside the box (a sanity check only)
    response = market.customer.get(
        "/repair-requests/eligible-garages",
        params={"category_id": str(market.categories["BRAKES"]), "lat": 55.75, "lon": 37.6},
    )
    assert response.status_code == 422
    assert error(response) == "location_outside_azerbaijan"


# --- Creating requests --------------------------------------------------------------------


def test_customer_creates_a_request(market: Market) -> None:
    body = _created(market)
    assert body["status"] == "OPEN"
    assert body["address_details"] == "Füzuli küç. 10, mənzil 5"
    assert "recipients" not in body  # no picking: a live board (2026-12-21)
    assert body["vehicle"]["plate_number"] == "10-AB-123"
    assert body["category"]["code"] == "BRAKES"
    assert body["live_quote_count"] == 0
    assert "customer_id" not in body


def _feed(staff: Any, garage_id: uuid.UUID) -> set[str]:
    return {r["id"] for r in staff.get(f"/garage/{garage_id}/repair-requests").json()["items"]}


def test_a_request_reaches_every_matching_garage(market: Market) -> None:
    """Owner decision 2026-12-21: no picking; every garage that offers the service and
    serves the location sees the request and is notified. Pending, far, tyres-only and
    demo garages do not match."""
    brakes = _created(market)["id"]
    engine = _created(market, service_category_id=str(market.categories["ENGINE"]))["id"]

    assert _feed(market.staff_a, market.garage_a) == {brakes, engine}
    assert _feed(market.staff_b, market.garage_b) == {brakes}  # B does no engine work
    notified_b = market.staff_b.get("/notifications").json()["items"]
    assert [n["payload"]["request_id"] for n in notified_b] == [brakes]
    path = f"/garage/{market.garage_b}/repair-requests/{engine}"
    assert market.staff_b.get(path).status_code == 404
    assert market.quote(market.staff_b, market.garage_b, engine).status_code == 404


def test_the_board_is_live(market: Market) -> None:
    """A garage that starts offering the service later sees the open request; once the
    request is booked, only garages that quoted on it keep it."""
    engine = _created(market, service_category_id=str(market.categories["ENGINE"]))["id"]
    services = {
        "services": [{"category_code": "BRAKES"}, {"category_code": "ENGINE"}],
        "service_radius_km": 15,
    }
    response = market.staff_b.put(f"/garage/{market.garage_b}/services", services)
    assert response.status_code == 200, response.text
    assert _feed(market.staff_b, market.garage_b) == {engine}

    quote = market.quote(market.staff_a, market.garage_a, engine).json()
    accepted = market.customer.post(
        f"/repair-requests/{engine}/quotations/{quote['id']}/accept", {}
    )
    assert accepted.status_code == 201, accepted.text
    assert _feed(market.staff_a, market.garage_a) == {engine}
    assert _feed(market.staff_b, market.garage_b) == set()


def test_request_input_is_validated(market: Market) -> None:
    other_car = market.other_customer.post(
        "/vehicles", {"make": "Lada", "model": "Niva", "year": 2010}
    ).json()["id"]
    cases = [
        ({"vehicle_id": other_car}, "invalid_vehicle"),
        ({"vehicle_id": str(uuid.uuid4())}, "invalid_vehicle"),
        ({"service_category_id": str(uuid.uuid4())}, "invalid_category"),
        ({"latitude": 55.75, "longitude": 37.6}, "location_outside_azerbaijan"),
        ({"garage_ids": [str(uuid.uuid4())]}, "validation_error"),  # no picking any more
        ({"symptoms": "short"}, "validation_error"),
        ({"total": "10"}, "validation_error"),
        ({"status": "BOOKED"}, "validation_error"),
    ]
    for overrides, code in cases:
        response = market.new_request(**overrides)
        assert response.status_code == 422, (overrides, response.text)
        assert error(response) == code, overrides


def test_only_customers_create_requests(market: Market) -> None:
    response = market.staff_a.post("/repair-requests", {})
    assert response.status_code == 403
    anonymous = TestClient(market.customer.client.app)
    assert anonymous.post(f"{API}/repair-requests", json={}).status_code == 401


def test_create_needs_csrf(market: Market) -> None:
    response = market.customer.client.post(f"{API}/repair-requests", json={})
    assert response.status_code == 403
    assert error(response) == "csrf_failed"


def test_customers_see_only_their_own_requests(market: Market) -> None:
    request_id = _created(market)["id"]
    listing = market.customer.get("/repair-requests").json()
    assert [r["id"] for r in listing["items"]] == [request_id]
    assert market.other_customer.get("/repair-requests").json()["total"] == 0
    assert market.other_customer.get(f"/repair-requests/{request_id}").status_code == 404
    assert market.other_customer.post(f"/repair-requests/{request_id}/cancel").status_code == 404
    assert market.other_customer.get(f"/repair-requests/{request_id}/quotations").status_code == 404


def test_status_filter(market: Market) -> None:
    first = _created(market)["id"]
    _created(market)
    market.customer.post(f"/repair-requests/{first}/cancel")
    cancelled = market.customer.get("/repair-requests", params={"status": "CANCELLED"}).json()
    assert [r["id"] for r in cancelled["items"]] == [first]


# --- Garage feed ------------------------------------------------------------------------


def test_garage_sees_matching_requests_without_the_exact_address(market: Market) -> None:
    request_id = _created(market, service_category_id=str(market.categories["ENGINE"]))["id"]
    feed = market.staff_a.get(f"/garage/{market.garage_a}/repair-requests").json()
    assert [r["id"] for r in feed["items"]] == [request_id]
    item = feed["items"][0]
    assert "address_details" not in item
    assert "latitude" not in item
    assert item["approximate_latitude"] == round(HERE[0], 2)
    assert item["vehicle"]["plate_number"] is None
    assert item["customer_name"] == "Aysel T."
    assert item["my_quotation"] is None

    # Garage B does no engine work: nothing in its feed, and the request is "not found".
    assert market.staff_b.get(f"/garage/{market.garage_b}/repair-requests").json()["total"] == 0
    path = f"/garage/{market.garage_b}/repair-requests/{request_id}"
    assert market.staff_b.get(path).status_code == 404


def test_garage_routes_need_membership(market: Market) -> None:
    request_id = _created(market)["id"]
    # Staff of B acting as garage A: the garage does not exist for them.
    response = market.staff_b.get(f"/garage/{market.garage_a}/repair-requests")
    assert response.status_code == 404
    response = market.quote(market.staff_b, market.garage_a, request_id)
    assert response.status_code == 404
    # Customers cannot use garage routes at all.
    assert market.customer.get(f"/garage/{market.garage_a}/repair-requests").status_code == 403


# --- Quotations ---------------------------------------------------------------------------


def test_garage_submits_an_itemized_quote_with_server_totals(market: Market) -> None:
    request_id = _created(market)["id"]
    response = market.quote(market.staff_a, market.garage_a, request_id)
    assert response.status_code == 201, response.text
    quote = response.json()
    # 1.5 × 30 = 45.00 labor; 2 × 45.25 = 90.50 parts; 0 diagnostic.
    assert quote["labor_total"] == {"amount": "45.00", "currency": "AZN"}
    assert quote["parts_total"]["amount"] == "90.50"
    assert quote["diagnostic_total"]["amount"] == "0.00"
    assert quote["total"]["amount"] == "135.50"
    assert [i["line_total"]["amount"] for i in quote["items"]] == ["45.00", "90.50", "0.00"]
    assert quote["status"] == "SUBMITTED"
    assert quote["price_type"] == "ESTIMATE"

    feed = market.staff_a.get(f"/garage/{market.garage_a}/repair-requests").json()
    assert feed["items"][0]["my_quotation"]["id"] == quote["id"]
    assert market.customer.get(f"/repair-requests/{request_id}").json()["live_quote_count"] == 1


def test_client_totals_are_rejected(market: Market) -> None:
    request_id = _created(market)["id"]
    response = market.quote(market.staff_a, market.garage_a, request_id, total="1.00")
    assert response.status_code == 422


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"kind": "LABOR", "description": "x", "quantity": "0", "unit_price": "10"}],
        [{"kind": "LABOR", "description": "x", "quantity": "1", "unit_price": "-1"}],
        [{"kind": "LABOR", "description": "x", "quantity": "1", "unit_price": "1.005"}],
        [{"kind": "LABOR", "description": "x", "quantity": "1", "unit_price": "1e3"}],
        [{"kind": "TIP", "description": "x", "quantity": "1", "unit_price": "1"}],
        [{"kind": "LABOR", "description": "", "quantity": "1", "unit_price": "1"}],
    ],
)
def test_quote_items_are_validated(market: Market, items: list[Any]) -> None:
    request_id = _created(market)["id"]
    response = market.quote(market.staff_a, market.garage_a, request_id, items=items)
    assert response.status_code == 422, response.text


def test_zero_total_quote_is_rejected(market: Market) -> None:
    request_id = _created(market)["id"]
    items = [
        {"kind": "DIAGNOSTIC", "description": "Free check", "quantity": "1", "unit_price": "0"}
    ]
    response = market.quote(market.staff_a, market.garage_a, request_id, items=items)
    assert response.status_code == 422
    assert error(response) == "total_not_positive"


def test_appointment_options_must_be_in_the_future(market: Market) -> None:
    request_id = _created(market)["id"]
    response = market.quote(
        market.staff_a, market.garage_a, request_id, appointment_options=["2020-01-01T10:00:00Z"]
    )
    assert response.status_code == 422
    assert error(response) == "invalid_appointment"
    naive = market.quote(
        market.staff_a, market.garage_a, request_id, appointment_options=["2030-01-01T10:00:00"]
    )
    assert naive.status_code == 422


def test_one_live_quote_per_garage(market: Market) -> None:
    request_id = _created(market)["id"]
    first = market.quote(market.staff_a, market.garage_a, request_id)
    assert first.status_code == 201
    again = market.quote(market.staff_a, market.garage_a, request_id)
    assert again.status_code == 409
    assert error(again) == "quotation_exists"

    # Withdraw, then a new offer is allowed. Withdrawing twice is fine.
    path = f"/garage/{market.garage_a}/quotations/{first.json()['id']}/withdraw"
    assert market.staff_a.post(path).json()["status"] == "WITHDRAWN"
    assert market.staff_a.post(path).status_code == 200
    assert market.quote(market.staff_a, market.garage_a, request_id).status_code == 201


def test_concurrent_duplicate_quotes_create_only_one(market: Market) -> None:
    request_id = _created(market)["id"]
    results: list[int] = []

    def submit() -> None:
        results.append(market.quote(market.staff_a, market.garage_a, request_id).status_code)

    threads = [threading.Thread(target=submit) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409, 409, 409]
    with get_sessionmaker()() as db:
        count = db.scalar(select(func.count()).select_from(Quotation))
    assert count == 1


def test_garage_that_lost_eligibility_cannot_quote(market: Market) -> None:
    request_id = _created(market)["id"]
    with get_sessionmaker()() as db:
        from app.modules.garages.models import Garage

        garage = db.get(Garage, market.garage_a)
        assert garage is not None
        garage.is_accepting_requests = False
        db.commit()
    # Off the board: the request is no longer there for the garage.
    response = market.quote(market.staff_a, market.garage_a, request_id)
    assert response.status_code == 404


def test_cancelled_request_takes_no_quotes(market: Market) -> None:
    request_id = _created(market)["id"]
    quote_id = market.quote(market.staff_a, market.garage_a, request_id).json()["id"]
    cancelled = market.customer.post(f"/repair-requests/{request_id}/cancel")
    assert cancelled.json()["status"] == "CANCELLED"
    assert market.customer.post(f"/repair-requests/{request_id}/cancel").status_code == 200

    # Garage A quoted, so it still sees the request; garage B never did, so it is gone.
    response = market.quote(market.staff_a, market.garage_a, request_id)
    assert response.status_code == 409
    assert error(response) == "request_not_open"
    assert market.quote(market.staff_b, market.garage_b, request_id).status_code == 404
    quotes = market.customer.get(f"/repair-requests/{request_id}/quotations").json()
    assert [(q["id"], q["status"]) for q in quotes] == [(quote_id, "NOT_SELECTED")]
    withdraw = market.staff_a.post(f"/garage/{market.garage_a}/quotations/{quote_id}/withdraw")
    assert withdraw.status_code == 409


def test_customer_compares_quotes(market: Market) -> None:
    request_id = _created(market)["id"]
    cheap = market.quote(
        market.staff_b,
        market.garage_b,
        request_id,
        estimated_duration_hours=8,
        items=[{"kind": "LABOR", "description": "All", "quantity": "1", "unit_price": "50"}],
    ).json()
    dear = market.quote(market.staff_a, market.garage_a, request_id).json()

    by_price = market.customer.get(f"/repair-requests/{request_id}/quotations").json()
    assert [q["id"] for q in by_price] == [cheap["id"], dear["id"]]
    by_duration = market.customer.get(
        f"/repair-requests/{request_id}/quotations", params={"sort": "duration"}
    ).json()
    assert [q["id"] for q in by_duration] == [dear["id"], cheap["id"]]
    assert all(q["distance_km"] is not None for q in by_price)
    assert by_price[0]["garage"]["name"] == "Garage B"

    # A withdrawn quote disappears from the comparison.
    market.staff_b.post(f"/garage/{market.garage_b}/quotations/{cheap['id']}/withdraw")
    remaining = market.customer.get(f"/repair-requests/{request_id}/quotations").json()
    assert [q["id"] for q in remaining] == [dear["id"]]


def test_garage_lists_its_quotes(market: Market) -> None:
    request_id = _created(market)["id"]
    quote_id = market.quote(market.staff_a, market.garage_a, request_id).json()["id"]
    listing = market.staff_a.get(f"/garage/{market.garage_a}/quotations").json()
    assert [q["id"] for q in listing["items"]] == [quote_id]
    assert listing["items"][0]["request_title"] == "Brakes squeal"
    assert market.staff_b.get(f"/garage/{market.garage_b}/quotations").json()["total"] == 0
    withdraw = market.staff_b.post(f"/garage/{market.garage_b}/quotations/{quote_id}/withdraw")
    assert withdraw.status_code == 404


# --- Editing a request (owner decision 2026-12-15) ---------------------------


def test_customer_edits_the_text_before_any_offer(market: Market) -> None:
    request = market.new_request().json()
    path = f"/repair-requests/{request['id']}"

    response = market.customer.patch(
        path, {"title": "Brakes squeal loudly", "address_details": None}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "Brakes squeal loudly"
    assert body["address_details"] is None
    assert body["symptoms"] == request["symptoms"]  # untouched
    # Garages see the new text.
    seen = market.staff_a.get(f"/garage/{market.garage_a}/repair-requests/{request['id']}")
    assert seen.json()["title"] == "Brakes squeal loudly"


def test_request_is_fixed_once_an_offer_was_sent_even_if_withdrawn(market: Market) -> None:
    request_id = market.new_request().json()["id"]
    quote = market.quote(market.staff_a, market.garage_a, request_id).json()
    market.staff_a.post(f"/garage/{market.garage_a}/quotations/{quote['id']}/withdraw")

    response = market.customer.patch(f"/repair-requests/{request_id}", {"title": "New title"})

    assert response.status_code == 409
    assert error(response) == "request_has_offers"


def test_only_open_requests_and_only_the_owner_can_edit(market: Market) -> None:
    request_id = market.new_request().json()["id"]
    path = f"/repair-requests/{request_id}"
    assert market.other_customer.patch(path, {"title": "Mine now"}).status_code == 404
    assert market.staff_a.patch(path, {"title": "Mine now"}).status_code == 403

    market.customer.post(f"{path}/cancel")
    closed = market.customer.patch(path, {"title": "Too late"})
    assert closed.status_code == 409
    assert error(closed) == "invalid_state_transition"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": None},
        {"title": "ab"},
        {"symptoms": "too short"},
        {"district": "Yasamal"},
        {"garage_ids": []},
        {"vehicle_id": str(uuid.uuid4())},
    ],
)
def test_edit_input_is_validated(market: Market, body: dict[str, Any]) -> None:
    request_id = market.new_request().json()["id"]
    response = market.customer.patch(f"/repair-requests/{request_id}", body)
    assert response.status_code == 422, body
