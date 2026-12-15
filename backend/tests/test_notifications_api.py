"""In-app notifications: who is told what, and only their own (DESIGN.md §1.1)."""

from typing import Any

from tests.market import Actor, Market, market

__all__ = ["market"]


def _kinds(actor: Actor) -> list[tuple[str, Any]]:
    items = actor.get("/notifications").json()["items"]
    return [(n["kind"], n["payload"].get("status")) for n in reversed(items)]  # oldest first


def _unread(actor: Actor) -> int:
    count: int = actor.get("/notifications/unread-count").json()["unread"]
    return count


def test_the_repair_workflow_notifies_the_other_side(market: Market) -> None:
    request = market.new_request().json()
    garage_a = market.staff_a
    assert _kinds(garage_a) == [("REQUEST_RECEIVED", None)]
    assert _kinds(market.staff_b) == [("REQUEST_RECEIVED", None)]
    first = garage_a.get("/notifications").json()["items"][0]
    assert first["payload"] == {
        "request_id": request["id"],
        "garage_id": str(market.garage_a),
        "title": "Brakes squeal",
    }

    quote = market.quote(garage_a, market.garage_a, request["id"]).json()
    assert _kinds(market.customer) == [("OFFER_RECEIVED", None)]

    accepted = market.customer.post(
        f"/repair-requests/{request['id']}/quotations/{quote['id']}/accept", {"appointment": None}
    )
    booking_id = accepted.json()["id"]
    path = f"/garage/{market.garage_a}/bookings/{booking_id}"
    garage_a.post(f"{path}/status", {"status": "IN_REPAIR"})
    garage_a.post(f"{path}/progress", {"message": "Pads are off, discs look fine."})
    garage_a.post(f"{path}/status", {"status": "AWAITING_CONFIRMATION"})
    market.customer.post(f"/bookings/{booking_id}/confirm-completion")
    market.customer.post(f"/bookings/{booking_id}/review", {"rating": 5})

    assert _kinds(market.customer) == [
        ("OFFER_RECEIVED", None),
        ("BOOKING_STATUS", "IN_REPAIR"),
        ("PROGRESS_POSTED", None),
        ("BOOKING_STATUS", "AWAITING_CONFIRMATION"),
    ]
    assert _kinds(garage_a) == [
        ("REQUEST_RECEIVED", None),
        ("BOOKING_STATUS", "CONFIRMED"),
        ("BOOKING_STATUS", "COMPLETED"),
        ("REVIEW_RECEIVED", None),
    ]
    # The other garage only heard about the request.
    assert _kinds(market.staff_b) == [("REQUEST_RECEIVED", None)]


def test_reading_notifications(market: Market) -> None:
    market.new_request()
    market.new_request(title="Engine knocks")
    staff = market.staff_a
    assert _unread(staff) == 2
    newest = staff.get("/notifications").json()["items"][0]
    assert newest["payload"]["title"] == "Engine knocks"
    assert newest["read"] is False

    assert staff.post(f"/notifications/{newest['id']}/read").status_code == 204
    assert staff.post(f"/notifications/{newest['id']}/read").status_code == 204  # repeat is fine
    assert _unread(staff) == 1
    assert staff.get("/notifications?unread=true").json()["total"] == 1

    assert staff.post("/notifications/read-all").status_code == 204
    assert _unread(staff) == 0
    assert staff.get("/notifications").json()["total"] == 2


def test_users_see_and_mark_only_their_own(market: Market) -> None:
    market.new_request()
    theirs = market.staff_a.get("/notifications").json()["items"][0]["id"]
    assert market.customer.get("/notifications").json()["total"] == 0
    market.customer.post(f"/notifications/{theirs}/read")
    market.customer.post("/notifications/read-all")
    assert _unread(market.staff_a) == 1

    anonymous = market.customer.client.__class__(market.customer.client.app)
    assert anonymous.get("/api/v1/notifications").status_code == 401
    no_csrf = market.staff_a.client.post(f"/api/v1/notifications/{theirs}/read")
    assert no_csrf.status_code == 403
