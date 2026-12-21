"""Garage self-management: the owner edits the garage's own profile (DESIGN.md §17 item 3).

Owner decision 2026-12-16: the OWNER edits description, public contacts, working
hours, services with starting prices and radius, and pauses new requests. Name and
location stay with the admin; STAFF members only read.
"""

import uuid
from typing import Any

from fastapi.testclient import TestClient

from app.db.session import get_sessionmaker
from app.modules.accounts.domain import Role
from app.modules.garages.models import GarageMembership
from tests.market import API, Actor, Market, _login, _user, error, market

__all__ = ["market"]


def _path(market: Market, suffix: str = "profile", garage_id: uuid.UUID | None = None) -> str:
    return f"/garage/{garage_id or market.garage_a}/{suffix}"


def _staff_member(market: Market) -> Actor:
    """A STAFF (not owner) member of garage A."""
    with get_sessionmaker()() as db:
        user = _user(db, "mechanic-a@example.az", Role.GARAGE_STAFF)
        db.add(GarageMembership(user_id=user.id, garage_id=market.garage_a, role="STAFF"))
        db.commit()
        user_id = user.id
    return _login(market.admin.client.app, "mechanic-a@example.az", user_id)


def _audit(market: Market, garage_id: uuid.UUID) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = market.admin.get(
        "/admin/audit-log", params={"entity_id": str(garage_id)}
    ).json()["items"]
    return items


def _public(market: Market, slug: str = "garage-a") -> dict[str, Any]:
    profile: dict[str, Any] = market.customer.get(f"/garages/{slug}").json()
    return profile


# --- Access ----------------------------------------------------------------------------


def test_profile_is_read_by_members_and_edited_by_the_owner(market: Market) -> None:
    own = market.staff_a.get(_path(market))
    assert own.status_code == 200, own.text
    body = own.json()
    assert body["name"] == "Garage A"
    assert body["my_role"] == "OWNER" and body["can_edit"] is True
    assert body["is_accepting_requests"] is True
    assert [s["category"]["code"] for s in body["services"]] == ["ENGINE", "BRAKES"]

    staff = _staff_member(market)
    try:
        seen = staff.get(_path(market)).json()
        assert seen["my_role"] == "STAFF" and seen["can_edit"] is False
        for response in (
            staff.patch(_path(market), {"description": "Hacked"}),
            staff.put(_path(market, "working-hours"), {"working_hours": []}),
            staff.put(_path(market, "services"), {"services": [], "service_radius_km": 5}),
        ):
            assert response.status_code == 403
            assert error(response) == "owner_only"
    finally:
        staff.client.close()
    assert _public(market)["description"] is None


def test_other_users_cannot_see_or_edit_the_profile(market: Market) -> None:
    # Owner of another garage: 404, as if it did not exist.
    assert market.staff_b.get(_path(market)).status_code == 404
    assert market.staff_b.patch(_path(market), {"description": "X"}).status_code == 404
    # Customers and admins are not garage staff.
    for actor in (market.customer, market.admin):
        assert actor.get(_path(market)).status_code == 403
        assert actor.patch(_path(market), {"description": "X"}).status_code == 403
    assert TestClient(market.admin.client.app).get(f"{API}{_path(market)}").status_code == 401
    assert market.staff_a.get(_path(market, garage_id=uuid.uuid4())).status_code == 404
    no_csrf = market.staff_a.client.patch(f"{API}{_path(market)}", json={"description": "X"})
    assert error(no_csrf) == "csrf_failed"


# --- Description and contacts ------------------------------------------------------------


def test_owner_edits_description_and_contacts(market: Market) -> None:
    response = market.staff_a.patch(
        _path(market),
        {
            "description": "  Brakes and engines since 2005.  ",
            "phone": "+994501234567",
            "website": "https://garage-a.az",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["description"] == "Brakes and engines since 2005."
    assert body["phone"] == "+994501234567"
    assert body["email"] == "garage-a@example.az"  # not sent: unchanged
    public = _public(market)
    assert public["description"] == "Brakes and engines since 2005."
    assert "website" not in public  # only admins and the garage see contacts

    # null clears a field.
    cleared = market.staff_a.patch(_path(market), {"website": None, "email": None}).json()
    assert cleared["website"] is None and cleared["email"] is None

    entries = [
        e for e in _audit(market, market.garage_a) if e["action"] == "garage.profile_updated"
    ]
    assert len(entries) == 2
    latest, first = entries
    assert first["actor_id"] == str(market.staff_a.user_id)
    assert first["details"]["changes"] == {
        "description": "changed",
        "phone": ["+994000000000", "+994501234567"],
        "website": [None, "https://garage-a.az"],
    }
    assert latest["details"]["changes"]["email"] == ["garage-a@example.az", None]


def test_repeating_the_same_profile_writes_nothing(market: Market) -> None:
    same = {"phone": "+994000000000", "email": "garage-a@example.az"}
    assert market.staff_a.patch(_path(market), same).status_code == 200
    assert market.staff_a.patch(_path(market), {}).status_code == 200
    assert _audit(market, market.garage_a) == []


def test_profile_input_is_validated(market: Market) -> None:
    for body in (
        {"phone": "0501234567"},
        {"email": "not-an-email"},
        {"website": "javascript:alert(1)"},
        {"website": "garage-a.az"},
        {"description": ""},
        {"description": "x" * 2001},
        {"description": "Call us on WhatsApp: 050 123 45 67"},  # contacts stay hidden
        {"name": "New name"},  # admin-only
        {"latitude": 40.4, "longitude": 49.8},  # admin-only
        {"address_line": "Elsewhere"},
    ):
        response = market.staff_a.patch(_path(market), body)
        assert response.status_code == 422, body
    assert _public(market)["name"] == "Garage A"


# --- Pausing new requests ------------------------------------------------------------------


def test_owner_pauses_and_resumes_new_requests(market: Market) -> None:
    paused = market.staff_a.patch(_path(market), {"is_accepting_requests": False})
    assert paused.json()["is_accepting_requests"] is False
    assert _public(market)["is_accepting_requests"] is False
    # A paused garage does not see new requests.
    request_id = market.new_request().json()["id"]
    feed = f"/garage/{market.garage_a}/repair-requests"
    assert market.staff_a.get(feed).json()["total"] == 0

    market.staff_a.patch(_path(market), {"is_accepting_requests": False})  # no change
    market.staff_a.patch(_path(market), {"is_accepting_requests": True})
    assert [r["id"] for r in market.staff_a.get(feed).json()["items"]] == [request_id]
    actions = [e["action"] for e in _audit(market, market.garage_a)]
    assert actions == ["garage.requests_resumed", "garage.requests_paused"]


def test_pausing_keeps_offers_already_sent(market: Market) -> None:
    sent = market.new_request()
    waiting = market.new_request(title="Brakes grind")
    assert sent.status_code == waiting.status_code == 201
    offer = market.quote(market.staff_a, market.garage_a, sent.json()["id"])
    assert offer.status_code == 201, offer.text
    market.staff_a.patch(_path(market), {"is_accepting_requests": False})
    # The request it quoted on stays in the feed and the offer stays live ...
    feed = market.staff_a.get(f"/garage/{market.garage_a}/repair-requests").json()
    assert {r["id"] for r in feed["items"]} == {sent.json()["id"]}
    accepted = market.customer.post(
        f"/repair-requests/{sent.json()['id']}/quotations/{offer.json()['id']}/accept", {}
    )
    assert accepted.status_code == 201, accepted.text
    # ... but the other open request is off its board while paused (DESIGN.md §8).
    refused = market.quote(market.staff_a, market.garage_a, waiting.json()["id"])
    assert refused.status_code == 404


# --- Working hours -------------------------------------------------------------------------


def test_owner_sets_working_hours(market: Market) -> None:
    week = [{"weekday": d, "opens_at": "09:00", "closes_at": "19:00"} for d in range(5)] + [
        {"weekday": 5, "opens_at": "10:00", "closes_at": "15:30"}
    ]
    response = market.staff_a.put(_path(market, "working-hours"), {"working_hours": week})
    assert response.status_code == 200, response.text
    hours = response.json()["working_hours"]
    assert [h["weekday"] for h in hours] == [0, 1, 2, 3, 4, 5]  # Sunday closed
    assert hours[5] == {"weekday": 5, "opens_at": "10:00:00", "closes_at": "15:30:00"}
    assert _public(market)["working_hours"] == hours

    # Change one day, close another; then repeat it: one more entry only.
    week[0]["closes_at"] = "18:00"
    shorter = week[:5]
    market.staff_a.put(_path(market, "working-hours"), {"working_hours": shorter})
    market.staff_a.put(_path(market, "working-hours"), {"working_hours": shorter})
    hours = market.staff_a.get(_path(market)).json()["working_hours"]
    assert [h["weekday"] for h in hours] == [0, 1, 2, 3, 4]
    assert hours[0]["closes_at"] == "18:00:00"
    entries = [e for e in _audit(market, market.garage_a) if e["action"] == "garage.hours_set"]
    assert len(entries) == 2
    assert entries[0]["details"]["hours"][0] == [0, "09:00", "18:00"]

    # An empty list closes every day.
    market.staff_a.put(_path(market, "working-hours"), {"working_hours": []})
    assert _public(market)["working_hours"] == []
    assert _public(market)["is_open_now"] is None


def test_working_hours_are_validated(market: Market) -> None:
    cases = [
        ([{"weekday": 0, "opens_at": "18:00", "closes_at": "09:00"}], "invalid_hours"),
        ([{"weekday": 0, "opens_at": "09:00", "closes_at": "09:00"}], "invalid_hours"),
        (
            [
                {"weekday": 1, "opens_at": "09:00", "closes_at": "12:00"},
                {"weekday": 1, "opens_at": "13:00", "closes_at": "18:00"},
            ],
            "duplicate_weekday",
        ),
        ([{"weekday": 7, "opens_at": "09:00", "closes_at": "18:00"}], "validation_error"),
        ([{"weekday": 0, "opens_at": "nine", "closes_at": "18:00"}], "validation_error"),
    ]
    for hours, code in cases:
        response = market.staff_a.put(_path(market, "working-hours"), {"working_hours": hours})
        assert response.status_code == 422, hours
        assert error(response) == code
    assert market.staff_a.get(_path(market)).json()["working_hours"] == []


# --- Services, starting prices and radius ----------------------------------------------------


def test_owner_sets_services_prices_and_radius(market: Market) -> None:
    body: dict[str, Any] = {
        "services": [
            {"category_code": "BRAKES", "starting_price": "25.50"},
            {"category_code": "TYRES", "starting_price": None},
        ],
        "service_radius_km": 8.26,
    }
    response = market.staff_a.put(_path(market, "services"), body)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["service_radius_km"] == 8.3
    assert [(s["category"]["code"], s["starting_price"]) for s in saved["services"]] == [
        ("BRAKES", {"amount": "25.50", "currency": "AZN"}),
        ("TYRES", None),
    ]
    public = _public(market)
    assert [c["code"] for c in public["services"]] == ["BRAKES", "TYRES"]
    assert public["starting_price"] == {"amount": "25.50", "currency": "AZN"}

    # Engine dropped: engine requests are no longer on the garage's board.
    engine = market.new_request(service_category_id=str(market.categories["ENGINE"]))
    assert engine.status_code == 201, engine.text
    feed = market.staff_a.get(f"/garage/{market.garage_a}/repair-requests").json()
    assert feed["total"] == 0

    # Same again: nothing changes, nothing more in the log.
    market.staff_a.put(_path(market, "services"), body)
    entries = [e for e in _audit(market, market.garage_a) if e["action"] == "garage.services_set"]
    assert len(entries) == 1
    assert entries[0]["details"]["starting_prices"] == {"BRAKES": 2550, "TYRES": None}
    assert entries[0]["details"]["service_radius_km"] == "8.3"

    # Only the price changes: logged.
    body["services"][0]["starting_price"] = "30"
    assert market.staff_a.put(_path(market, "services"), body).status_code == 200
    assert _public(market)["starting_price"]["amount"] == "30.00"


def test_services_are_validated(market: Market) -> None:
    def put(services: list[dict[str, Any]], radius: Any = 10) -> Any:
        return market.staff_a.put(
            _path(market, "services"), {"services": services, "service_radius_km": radius}
        )

    assert error(put([{"category_code": "NOPE"}])) == "unknown_category"
    twice = [{"category_code": "BRAKES"}, {"category_code": "BRAKES"}]
    assert error(put(twice)) == "duplicate_category"
    for price in ("-1", "abc", "1e3", "10.555", "100000.01", 25):
        response = put([{"category_code": "BRAKES", "starting_price": price}])
        assert response.status_code == 422, price
    for radius in (0, -5, 501):
        assert put([{"category_code": "BRAKES"}], radius).status_code == 422
    services = market.staff_a.get(_path(market)).json()["services"]
    assert [s["category"]["code"] for s in services] == ["ENGINE", "BRAKES"]


def test_hidden_categories_cannot_be_added_and_are_kept(market: Market) -> None:
    engine = str(market.categories["ENGINE"])
    assert market.admin.post(f"/admin/service-categories/{engine}/hide").status_code == 200
    # The hidden category is not offered in the editor ...
    services = market.staff_a.get(_path(market)).json()["services"]
    assert [s["category"]["code"] for s in services] == ["BRAKES"]
    # ... cannot be chosen ...
    refused = market.staff_a.put(
        _path(market, "services"),
        {"services": [{"category_code": "ENGINE"}], "service_radius_km": 15},
    )
    assert error(refused) == "unknown_category"
    # ... and saving the rest leaves it on the garage, so showing it again restores it.
    saved = market.staff_a.put(
        _path(market, "services"),
        {"services": [{"category_code": "BRAKES"}], "service_radius_km": 15},
    )
    assert saved.status_code == 200
    assert market.admin.post(f"/admin/service-categories/{engine}/show").status_code == 200
    services = market.staff_a.get(_path(market)).json()["services"]
    assert [s["category"]["code"] for s in services] == ["ENGINE", "BRAKES"]
