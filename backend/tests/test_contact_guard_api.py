"""No contact details between customers and garages, and admins hear about every attempt
(owner decisions, 2026-12-19 and 2026-12-21)."""

from typing import Any

from tests.market import Market, error, market
from tests.test_bookings_api import EXTRA, _booked, _garage, _in_repair, _status

__all__ = ["market"]


def _refused(response: Any) -> None:
    assert response.status_code == 422, response.text
    assert error(response) == "contact_info_not_allowed"


def _alerts(market: Market) -> list[dict[str, Any]]:
    items = market.admin.get("/notifications").json()["items"]
    return [n["payload"] for n in items if n["kind"] == "CONTACT_BLOCKED"]


def test_a_refused_text_notifies_admins_without_the_text(market: Market) -> None:
    _refused(market.new_request(symptoms="Squeal. Write me on WhatsApp, 050 123 45 67"))

    alerts = _alerts(market)
    assert len(alerts) == 1
    assert alerts[0]["place"] == "request"
    assert alerts[0]["kinds"] == ["messenger", "phone"]
    assert alerts[0]["sender_name"] and "@" not in alerts[0]["sender_name"]
    assert "0501234567" not in str(alerts).replace(" ", "")
    # Nothing was saved, and only admins are told.
    assert market.customer.get("/repair-requests").json()["total"] == 0
    assert market.staff_a.get("/notifications").json()["items"] == []


def test_requests_and_quotes_refuse_contact_details(market: Market) -> None:
    _refused(market.new_request(title="Viber var?"))
    request_id = market.new_request().json()["id"]
    edit = market.customer.patch(f"/repair-requests/{request_id}", {"symptoms": "insta: driver"})
    _refused(edit)
    # The exact address is for the booked garage, so it is not checked.
    address = {"address_details": "Nizami küç. 5, mənzil 3"}
    assert market.customer.patch(f"/repair-requests/{request_id}", address).status_code == 200

    _refused(market.quote(market.staff_a, market.garage_a, request_id, notes="Zəng: 0551234567"))
    item = {"kind": "LABOR", "description": "See usta.az", "quantity": "1", "unit_price": "10"}
    _refused(market.quote(market.staff_a, market.garage_a, request_id, items=[item]))
    assert market.quote(market.staff_a, market.garage_a, request_id).status_code == 201
    assert sorted(a["place"] for a in _alerts(market)) == ["quote", "quote", "request", "request"]


def test_booking_texts_refuse_contact_details(market: Market) -> None:
    booking_id = _booked(market)["id"]
    _refused(_garage(market, booking_id, "status", {"status": "IN_REPAIR", "note": "wp yaz"}))
    assert _status(market, booking_id, "IN_REPAIR").status_code == 200
    _refused(_garage(market, booking_id, "progress", {"message": "Telegramda yazın"}))
    _refused(_garage(market, booking_id, "additional-work", {**EXTRA, "reason": "@usta_baku"}))
    extra = _garage(market, booking_id, "additional-work", EXTRA).json()["proposals"][0]
    reject = f"/bookings/{booking_id}/additional-work/{extra['id']}/reject"
    _refused(market.customer.post(reject, {"note": "Call me: 050 123 45 67"}))
    assert {a["place"] for a in _alerts(market)} == {
        "booking_note",
        "progress",
        "extra_work",
    }


def test_a_dispute_reason_refuses_contact_details(market: Market) -> None:
    booking_id = _in_repair(market)["id"]
    assert _status(market, booking_id, "AWAITING_CONFIRMATION").status_code == 200
    reason = {"reason": "Not fixed. Call me on WhatsApp"}
    _refused(market.customer.post(f"/bookings/{booking_id}/dispute", reason))
    assert [a["place"] for a in _alerts(market)] == ["dispute"]
