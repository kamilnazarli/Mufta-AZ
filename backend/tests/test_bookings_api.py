"""API tests for accepting quotes, bookings, repair tracking, extra work and disputes."""

import threading
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update

from app.db.session import get_sessionmaker
from app.modules.bookings import cli
from app.modules.bookings.models import Booking
from app.modules.garages.models import Garage
from tests.market import Market, error, market

__all__ = ["market"]

EXTRA = {
    "reason": "The brake discs are also worn below the limit.",
    "items": [
        {"kind": "PART", "description": "Brake discs", "quantity": "2", "unit_price": "60"},
        {"kind": "LABOR", "description": "Fit discs", "quantity": "1", "unit_price": "20.50"},
    ],
}


def _quoted(market: Market) -> tuple[str, str, str]:
    """A request with quotes from garages A and B: (request_id, quote_a, quote_b)."""
    request_id = market.new_request().json()["id"]
    quote_a = market.quote(market.staff_a, market.garage_a, request_id).json()
    quote_b = market.quote(market.staff_b, market.garage_b, request_id).json()
    return request_id, quote_a["id"], quote_b["id"]


def _accept(market: Market, request_id: str, quote_id: str, **body: Any) -> Any:
    return market.customer.post(f"/repair-requests/{request_id}/quotations/{quote_id}/accept", body)


def _booked(market: Market) -> dict[str, Any]:
    request_id, quote_a, _ = _quoted(market)
    response = _accept(market, request_id, quote_a)
    assert response.status_code == 201, response.text
    booking: dict[str, Any] = response.json()
    return booking


def _garage(market: Market, booking_id: str, action: str, body: Any = None) -> Any:
    return market.staff_a.post(f"/garage/{market.garage_a}/bookings/{booking_id}/{action}", body)


def _status(market: Market, booking_id: str, status: str) -> Any:
    return _garage(market, booking_id, "status", {"status": status})


def _in_repair(market: Market) -> dict[str, Any]:
    booking = _booked(market)
    response = _status(market, booking["id"], "IN_REPAIR")
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


# --- Accepting ---------------------------------------------------------------------------


def test_accepting_creates_a_confirmed_booking(market: Market) -> None:
    request_id, quote_a, quote_b = _quoted(market)
    appointment = market.customer.get(f"/repair-requests/{request_id}/quotations").json()
    slot = next(q for q in appointment if q["id"] == quote_a)["appointment_options"][0]

    response = _accept(market, request_id, quote_a, appointment=slot)
    assert response.status_code == 201, response.text
    booking = response.json()
    assert booking["status"] == "CONFIRMED"
    assert datetime.fromisoformat(booking["scheduled_for"]) == datetime.fromisoformat(slot)
    assert booking["agreed_price"]["total"]["amount"] == "135.50"
    assert booking["garage"]["id"] == str(market.garage_a)
    assert not {"phone", "email"} & booking["garage"].keys()  # contact goes through messages
    assert [e["to_status"] for e in booking["events"]] == ["CONFIRMED"]

    request = market.customer.get(f"/repair-requests/{request_id}").json()
    assert request["status"] == "BOOKED"
    quotes = {
        q["id"]: q["status"]
        for q in market.customer.get(f"/repair-requests/{request_id}/quotations").json()
    }
    assert quotes == {quote_a: "ACCEPTED", quote_b: "NOT_SELECTED"}

    # Cancelling is no longer possible (owner decision).
    cancel = market.customer.post(f"/repair-requests/{request_id}/cancel")
    assert cancel.status_code == 409


def test_accepting_again_is_safe_and_a_second_quote_is_refused(market: Market) -> None:
    request_id, quote_a, quote_b = _quoted(market)
    first = _accept(market, request_id, quote_a)
    again = _accept(market, request_id, quote_a)
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    other = _accept(market, request_id, quote_b)
    assert other.status_code == 409
    assert error(other) == "quote_already_accepted"


def test_concurrent_accepts_create_exactly_one_booking(market: Market) -> None:
    request_id, quote_a, quote_b = _quoted(market)
    results: list[int] = []

    def accept(quote_id: str) -> None:
        results.append(_accept(market, request_id, quote_id).status_code)

    threads = [threading.Thread(target=accept, args=(q,)) for q in (quote_a, quote_b) * 3]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(201) == 1
    assert set(results) <= {200, 201, 409}
    with get_sessionmaker()() as db:
        assert db.scalar(select(func.count()).select_from(Booking)) == 1


def test_accept_rules(market: Market) -> None:
    request_id, quote_a, _ = _quoted(market)
    bad_slot = _accept(market, request_id, quote_a, appointment="2031-01-01T09:00:00Z")
    assert bad_slot.status_code == 422
    assert error(bad_slot) == "invalid_appointment"

    # Someone else's request, a withdrawn quote, a garage or admin user.
    other = market.other_customer.post(
        f"/repair-requests/{request_id}/quotations/{quote_a}/accept", {}
    )
    assert other.status_code == 404
    assert (
        market.staff_a.post(
            f"/repair-requests/{request_id}/quotations/{quote_a}/accept", {}
        ).status_code
        == 403
    )
    assert (
        market.admin.post(
            f"/repair-requests/{request_id}/quotations/{quote_a}/accept", {}
        ).status_code
        == 403
    )
    market.staff_a.post(f"/garage/{market.garage_a}/quotations/{quote_a}/withdraw")
    withdrawn = _accept(market, request_id, quote_a)
    assert withdrawn.status_code == 409
    assert error(withdrawn) == "quotation_not_available"


def _suspend(garage_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        db.execute(
            update(Garage).where(Garage.id == garage_id).values(verification_status="SUSPENDED")
        )
        db.commit()


def test_offers_from_a_suspended_garage_cannot_be_accepted(market: Market) -> None:
    request_id, quote_a, quote_b = _quoted(market)
    _suspend(market.garage_a)
    refused = _accept(market, request_id, quote_a)
    assert refused.status_code == 409
    assert error(refused) == "garage_suspended"
    # The other garage's offer is still open and can be accepted.
    assert _accept(market, request_id, quote_b).status_code == 201


def test_a_repair_in_progress_continues_after_suspension(market: Market) -> None:
    booking = _in_repair(market)
    _suspend(market.garage_a)
    update_note = _garage(market, booking["id"], "progress", {"message": "Pads fitted."})
    assert update_note.status_code in (200, 201), update_note.text
    done = _status(market, booking["id"], "AWAITING_CONFIRMATION")
    assert done.status_code == 200, done.text
    confirmed = market.customer.post(f"/bookings/{booking['id']}/confirm-completion")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "COMPLETED"


# --- Who sees what --------------------------------------------------------------------------


def test_only_the_booked_garage_sees_the_booking_and_address(market: Market) -> None:
    booking = _booked(market)
    path = f"/garage/{market.garage_a}/bookings/{booking['id']}"
    seen = market.staff_a.get(path).json()
    assert seen["request"]["address_details"] == "Füzuli küç. 10, mənzil 5"
    assert seen["request"]["vehicle"]["plate_number"] == "10-AB-123"
    assert seen["customer_name"] == "Aysel T."
    assert "email" not in str(seen["customer_name"])

    assert (
        market.staff_b.get(f"/garage/{market.garage_b}/bookings/{booking['id']}").status_code == 404
    )
    assert market.staff_b.get(path).status_code == 404  # not a member of garage A
    assert market.other_customer.get(f"/bookings/{booking['id']}").status_code == 404
    assert market.customer.get("/bookings").json()["total"] == 1
    by_request = market.customer.get(
        "/bookings", params={"repair_request_id": seen["request"]["id"]}
    ).json()
    assert [b["id"] for b in by_request["items"]] == [booking["id"]]
    assert market.staff_a.get(f"/garage/{market.garage_a}/bookings").json()["total"] == 1
    assert market.staff_b.get(f"/garage/{market.garage_b}/bookings").json()["total"] == 0


# --- Repair flow ----------------------------------------------------------------------------


def test_full_repair_with_approved_extra_work(market: Market) -> None:
    booking = _in_repair(market)
    booking_id = booking["id"]
    assert booking["status"] == "IN_REPAIR"

    progress = _garage(market, booking_id, "progress", {"message": "Wheels are off."})
    assert progress.status_code == 201
    assert progress.json()["progress"][0]["message"] == "Wheels are off."

    proposed = _garage(market, booking_id, "additional-work", EXTRA)
    assert proposed.status_code == 201, proposed.text
    proposal = proposed.json()["proposals"][0]
    assert proposal["status"] == "PENDING"
    assert proposal["total"]["amount"] == "140.50"  # 2 × 60 + 20.50, computed by the server

    # Cannot finish, or propose more, while the customer has not answered.
    done = _status(market, booking_id, "AWAITING_CONFIRMATION")
    assert done.status_code == 409
    assert error(done) == "additional_work_pending"
    again = _garage(market, booking_id, "additional-work", EXTRA)
    assert error(again) == "proposal_pending"

    approve = f"/bookings/{booking_id}/additional-work/{proposal['id']}/approve"
    approved = market.customer.post(approve, {"note": "Go ahead"})
    assert approved.status_code == 200
    assert approved.json()["agreed_price"]["total"]["amount"] == "276.00"  # 135.50 + 140.50
    assert market.customer.post(approve, {}).status_code == 200  # repeat is safe
    reject = f"/bookings/{booking_id}/additional-work/{proposal['id']}/reject"
    assert market.customer.post(reject, {}).status_code == 409

    done = _status(market, booking_id, "AWAITING_CONFIRMATION")
    assert done.status_code == 200
    assert done.json()["auto_confirm_at"] is not None

    confirmed = market.customer.post(f"/bookings/{booking_id}/confirm-completion")
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["status"] == "COMPLETED"
    assert body["completion_source"] == "CUSTOMER"
    assert [e["to_status"] for e in body["events"]] == [
        "CONFIRMED",
        "IN_REPAIR",
        "AWAITING_CONFIRMATION",
        "COMPLETED",
    ]
    request = market.customer.get(f"/repair-requests/{body['request']['id']}").json()
    assert request["status"] == "CLOSED"

    late = _garage(market, booking_id, "progress", {"message": "One more thing"})
    assert late.status_code == 409


def test_rejected_and_withdrawn_extra_work_never_count(market: Market) -> None:
    booking_id = _in_repair(market)["id"]
    first = _garage(market, booking_id, "additional-work", EXTRA).json()["proposals"][0]
    rejected = market.customer.post(
        f"/bookings/{booking_id}/additional-work/{first['id']}/reject", {"note": "Too expensive"}
    ).json()
    assert rejected["proposals"][0]["decision_note"] == "Too expensive"

    second = _garage(market, booking_id, "additional-work", EXTRA).json()["proposals"][1]
    withdraw = f"additional-work/{second['id']}/withdraw"
    assert _garage(market, booking_id, withdraw).json()["proposals"][1]["status"] == "WITHDRAWN"
    late = market.customer.post(
        f"/bookings/{booking_id}/additional-work/{second['id']}/approve", {}
    )
    assert late.status_code == 409
    final = market.customer.get(f"/bookings/{booking_id}").json()
    assert final["agreed_price"]["approved_extra"]["amount"] == "0.00"
    assert final["agreed_price"]["total"]["amount"] == "135.50"


def test_extra_work_only_during_the_repair(market: Market) -> None:
    booking_id = _booked(market)["id"]
    response = _garage(market, booking_id, "additional-work", EXTRA)
    assert response.status_code == 409
    assert error(response) == "invalid_state_transition"


def test_status_transitions_are_enforced(market: Market) -> None:
    booking_id = _booked(market)["id"]
    skip = _status(market, booking_id, "AWAITING_CONFIRMATION")
    assert skip.status_code == 409
    assert error(skip) == "invalid_state_transition"
    assert _status(market, booking_id, "COMPLETED").status_code == 422  # garages cannot complete
    assert _status(market, booking_id, "IN_REPAIR").status_code == 200
    assert _status(market, booking_id, "IN_REPAIR").status_code == 200  # repeat is safe
    early = market.customer.post(f"/bookings/{booking_id}/confirm-completion")
    assert early.status_code == 409
    assert (
        market.customer.post(
            f"/garage/{market.garage_a}/bookings/{booking_id}/status", {"status": "IN_REPAIR"}
        ).status_code
        == 403
    )


# --- Automatic confirmation ---------------------------------------------------------------------


def _mark_done_days_ago(market: Market, days: float) -> str:
    booking_id: str = _in_repair(market)["id"]
    assert _status(market, booking_id, "AWAITING_CONFIRMATION").status_code == 200
    with get_sessionmaker()() as db:
        db.execute(
            update(Booking)
            .where(Booking.id == booking_id)
            .values(done_marked_at=datetime.now(UTC) - timedelta(days=days))
        )
        db.commit()
    return booking_id


def test_booking_completes_by_itself_after_three_days(market: Market) -> None:
    booking_id = _mark_done_days_ago(market, 3.01)
    body = market.customer.get(f"/bookings/{booking_id}").json()
    assert body["status"] == "COMPLETED"
    assert body["completion_source"] == "AUTO"
    assert body["events"][-1]["actor_role"] == "SYSTEM"
    # Confirming afterwards is harmless.
    assert market.customer.post(f"/bookings/{booking_id}/confirm-completion").status_code == 200


def test_booking_waits_within_the_window(market: Market) -> None:
    booking_id = _mark_done_days_ago(market, 2.9)
    assert market.customer.get(f"/bookings/{booking_id}").json()["status"] == (
        "AWAITING_CONFIRMATION"
    )


def test_complete_overdue_command(market: Market, capsys: Any) -> None:
    booking_id = _mark_done_days_ago(market, 5)
    assert cli.main(["complete-overdue"]) == 0
    assert "Completed 1" in capsys.readouterr().out
    with get_sessionmaker()() as db:
        booking = db.get(Booking, booking_id)
        assert booking is not None
        assert booking.status == "COMPLETED"


# --- Disputes ---------------------------------------------------------------------------------


def test_dispute_goes_to_the_admin_who_sends_it_back_to_repair(market: Market) -> None:
    booking_id = _mark_done_days_ago(market, 1)
    reason = {"reason": "The squeal is still there when braking."}
    disputed = market.customer.post(f"/bookings/{booking_id}/dispute", reason)
    assert disputed.status_code == 200
    assert disputed.json()["status"] == "DISPUTED"
    again = market.customer.post(f"/bookings/{booking_id}/dispute", reason)
    assert error(again) == "dispute_exists"

    # A dispute stops the automatic confirmation.
    with get_sessionmaker()() as db:
        db.execute(
            update(Booking)
            .where(Booking.id == booking_id)
            .values(done_marked_at=datetime.now(UTC) - timedelta(days=10))
        )
        db.commit()
    assert market.customer.get(f"/bookings/{booking_id}").json()["status"] == "DISPUTED"

    assert market.customer.get("/admin/disputes").status_code == 403
    assert market.staff_a.get("/admin/disputes").status_code == 403
    queue = market.admin.get("/admin/disputes").json()
    assert queue["total"] == 1
    dispute = queue["items"][0]["dispute"]
    assert queue["items"][0]["booking"]["id"] == booking_id

    resolve = f"/admin/disputes/{dispute['id']}/resolve"
    decision = {"resolution": "BACK_TO_REPAIR", "note": "Garage to recheck the pads."}
    resolved = market.admin.post(resolve, decision)
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["booking"]["status"] == "IN_REPAIR"
    assert market.admin.post(resolve, decision).status_code == 200  # repeat is safe
    other = market.admin.post(resolve, {"resolution": "COMPLETED", "note": "Changed my mind"})
    assert other.status_code == 409
    assert market.admin.get("/admin/disputes").json()["total"] == 0
    assert market.admin.get("/admin/disputes", params={"status": "RESOLVED"}).json()["total"] == 1
    # The decision is audited once, even though it was sent twice.
    audit = market.admin.get("/admin/audit-log", params={"entity_type": "dispute"}).json()
    assert [(e["action"], e["entity_id"]) for e in audit["items"]] == [
        ("dispute.resolved", dispute["id"])
    ]
    assert audit["items"][0]["details"]["resolution"] == "BACK_TO_REPAIR"
    assert audit["items"][0]["actor_id"] == str(market.admin.user_id)

    # The garage fixes it and marks it done again; the customer confirms.
    assert _status(market, booking_id, "AWAITING_CONFIRMATION").status_code == 200
    final = market.customer.post(f"/bookings/{booking_id}/confirm-completion").json()
    assert final["status"] == "COMPLETED"
    assert final["dispute"]["resolution"] == "BACK_TO_REPAIR"


def test_admin_can_resolve_a_dispute_as_completed(market: Market) -> None:
    booking_id = _mark_done_days_ago(market, 0)
    market.customer.post(f"/bookings/{booking_id}/dispute", {"reason": "Not fixed at all, sorry."})
    dispute_id = market.admin.get("/admin/disputes").json()["items"][0]["dispute"]["id"]
    resolved = market.admin.post(
        f"/admin/disputes/{dispute_id}/resolve",
        {"resolution": "COMPLETED", "note": "Photos show the work was done."},
    ).json()
    assert resolved["booking"]["status"] == "COMPLETED"
    assert resolved["booking"]["completion_source"] == "ADMIN"
    admin_view = market.admin.get(f"/admin/bookings/{booking_id}").json()
    assert admin_view["events"][-1]["actor_role"] == "ADMIN"


def test_dispute_only_after_the_garage_marked_it_done(market: Market) -> None:
    booking_id = _in_repair(market)["id"]
    response = market.customer.post(
        f"/bookings/{booking_id}/dispute", {"reason": "Nothing happened yet here."}
    )
    assert response.status_code == 409
    short = market.customer.post(f"/bookings/{booking_id}/dispute", {"reason": "bad"})
    assert short.status_code == 422


# --- Reviews (DESIGN.md §7.6) -------------------------------------------------


def _completed(market: Market) -> dict[str, Any]:
    booking = _in_repair(market)
    assert _status(market, booking["id"], "AWAITING_CONFIRMATION").status_code == 200
    response = market.customer.post(f"/bookings/{booking['id']}/confirm-completion")
    assert response.json()["status"] == "COMPLETED"
    result: dict[str, Any] = response.json()
    return result


def _review(market: Market, booking_id: str, body: Any) -> Any:
    return market.customer.post(f"/bookings/{booking_id}/review", body)


def test_customer_reviews_a_completed_booking_once(market: Market) -> None:
    booking = _completed(market)
    assert booking["review"] is None
    slug = booking["garage"]["slug"]

    response = _review(market, booking["id"], {"rating": 4, "comment": "  Quick and fair.  "})

    assert response.status_code == 201, response.text
    review = response.json()["review"]
    assert review["rating"] == 4
    assert review["comment"] == "Quick and fair."
    # The garage sees it on its booking, and it is public on the garage profile.
    garage_view = market.staff_a.get(f"/garage/{market.garage_a}/bookings/{booking['id']}").json()
    assert garage_view["review"]["rating"] == 4
    public = market.customer.client.get(f"/api/v1/garages/{slug}/reviews").json()
    assert [(r["rating"], r["is_demo"]) for r in public["items"]] == [(4, False)]
    profile = market.customer.client.get(f"/api/v1/garages/{slug}").json()
    assert profile["rating"] == {"average": 4.0, "count": 1}

    # One review per booking, and no edits (D-13).
    again = _review(market, booking["id"], {"rating": 5})
    assert again.status_code == 409
    assert error(again) == "review_exists"


def test_review_only_after_completion_and_only_by_the_customer(market: Market) -> None:
    booking = _in_repair(market)
    early = _review(market, booking["id"], {"rating": 5})
    assert early.status_code == 409
    assert error(early) == "booking_not_completed"

    completed = _completed(market)
    path = f"/bookings/{completed['id']}/review"
    assert market.other_customer.post(path, {"rating": 1}).status_code == 404
    assert market.staff_a.post(path, {"rating": 5}).status_code == 403
    assert market.admin.post(path, {"rating": 5}).status_code == 403
    anonymous = market.customer.client.__class__(market.customer.client.app)
    assert anonymous.post(f"/api/v1{path}", json={"rating": 5}).status_code in (401, 403)


def test_review_input_is_validated(market: Market) -> None:
    booking = _completed(market)
    for body in (
        {"rating": 0},
        {"rating": 6},
        {"rating": "five"},
        {"comment": "no rating"},
        {"rating": 5, "comment": "x" * 2001},
        {"rating": 5, "garage_id": str(market.garage_b)},
    ):
        response = _review(market, booking["id"], body)
        assert response.status_code == 422, body
    with_phone = _review(market, booking["id"], {"rating": 5, "comment": "Call 055 123 45 67"})
    assert error(with_phone) == "contact_info_not_allowed"
    assert market.customer.get(f"/bookings/{booking['id']}").json()["review"] is None


# --- Admin review moderation ---------------------------------------------------


def test_admin_hides_a_review_from_the_page_and_the_rating(market: Market) -> None:
    booking = _completed(market)
    slug = booking["garage"]["slug"]
    review_id = _review(market, booking["id"], {"rating": 1, "comment": "Rude!"}).json()["review"][
        "id"
    ]
    queue = market.admin.get("/admin/reviews").json()
    assert [r["id"] for r in queue["items"]] == [review_id]
    assert queue["items"][0]["garage_slug"] == slug

    hidden = market.admin.post(f"/admin/reviews/{review_id}/hide", {"reason": "Insults staff"})

    assert hidden.status_code == 200, hidden.text
    assert hidden.json()["hidden_reason"] == "Insults staff"
    public = market.customer.client.get(f"/api/v1/garages/{slug}/reviews").json()
    assert public["total"] == 0
    profile = market.customer.client.get(f"/api/v1/garages/{slug}").json()
    assert profile["rating"]["count"] == 0
    # The author still sees it on the booking, marked hidden.
    mine = market.customer.get(f"/bookings/{booking['id']}").json()["review"]
    assert mine["hidden"] is True
    assert market.admin.get("/admin/reviews").json()["total"] == 0
    assert market.admin.get("/admin/reviews?hidden=true").json()["total"] == 1

    # Repeating keeps the first decision; unhiding restores it.
    again = market.admin.post(f"/admin/reviews/{review_id}/hide", {"reason": "Other reason"})
    assert again.json()["hidden_reason"] == "Insults staff"
    shown = market.admin.post(f"/admin/reviews/{review_id}/unhide")
    assert shown.json()["hidden_at"] is None
    assert market.customer.client.get(f"/api/v1/garages/{slug}").json()["rating"]["count"] == 1
    assert market.admin.post(f"/admin/reviews/{review_id}/unhide").status_code == 200

    # One entry per change; repeats are not audited.
    audit = market.admin.get("/admin/audit-log", params={"entity_id": review_id}).json()
    assert [e["action"] for e in audit["items"]] == ["review.shown", "review.hidden"]
    assert audit["items"][1]["details"]["reason"] == "Insults staff"


def test_only_admins_moderate_reviews(market: Market) -> None:
    booking = _completed(market)
    review_id = _review(market, booking["id"], {"rating": 5}).json()["review"]["id"]
    for actor in (market.customer, market.staff_a):
        assert actor.get("/admin/reviews").status_code == 403
        assert actor.post(f"/admin/reviews/{review_id}/hide", {"reason": "Spam"}).status_code == 403
    assert market.admin.post(f"/admin/reviews/{review_id}/hide", {"reason": ""}).status_code == 422
    assert market.admin.post(f"/admin/reviews/{review_id}/hide", {}).status_code == 422
    missing = market.admin.post(f"/admin/reviews/{uuid.uuid4()}/hide", {"reason": "Spam"})
    assert missing.status_code == 404
