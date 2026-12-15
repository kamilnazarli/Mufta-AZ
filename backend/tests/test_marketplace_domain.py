"""Unit tests for Phase 3 rules: money, quote totals and booking transitions (no database)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.money import azn_amount, line_total, parse_azn
from app.modules.bookings.domain import Actor, BookingStatus, auto_confirm_due, can_move
from app.modules.repair_requests.domain import (
    ItemInput,
    ItemKind,
    QuotationStatus,
    RequestStatus,
    approximate,
    price_items,
    quotation_can_move,
    request_can_move,
)


@pytest.mark.parametrize(
    ("text", "qepik"), [("0", 0), ("25", 2500), ("25.5", 2550), ("25.50", 2550), (" 0.01 ", 1)]
)
def test_parse_azn(text: str, qepik: int) -> None:
    assert parse_azn(text) == qepik


@pytest.mark.parametrize("text", ["", "abc", "-1", "1.005", "1e3", "NaN", "Infinity"])
def test_parse_azn_rejects(text: str) -> None:
    with pytest.raises(ValueError):
        parse_azn(text)


def test_line_total_rounds_half_up() -> None:
    assert line_total(Decimal("0.5"), 1) == 1
    assert line_total(Decimal("1.25"), 333) == 416  # 416.25
    assert azn_amount(41625) == "416.25"


def test_price_items_sums_per_kind() -> None:
    items = [
        ItemInput(ItemKind.LABOR, "Work", Decimal("1.5"), 3000),
        ItemInput(ItemKind.PART, "Pads", Decimal("2"), 4525),
        ItemInput(ItemKind.PART, "Clips", Decimal("4"), 100),
        ItemInput(ItemKind.DIAGNOSTIC, "Check", Decimal("1"), 1000),
    ]
    priced, totals = price_items(items)
    assert [p.line_total for p in priced] == [4500, 9050, 400, 1000]
    assert (totals.labor, totals.parts, totals.diagnostic, totals.total) == (
        4500,
        9450,
        1000,
        14950,
    )


def test_request_and_quote_transitions() -> None:
    assert request_can_move(RequestStatus.OPEN, RequestStatus.CANCELLED)
    assert not request_can_move(RequestStatus.BOOKED, RequestStatus.CANCELLED)
    assert request_can_move(RequestStatus.BOOKED, RequestStatus.CLOSED)
    assert quotation_can_move(QuotationStatus.SUBMITTED, QuotationStatus.ACCEPTED)
    assert not quotation_can_move(QuotationStatus.ACCEPTED, QuotationStatus.WITHDRAWN)
    assert not quotation_can_move(QuotationStatus.WITHDRAWN, QuotationStatus.SUBMITTED)


@pytest.mark.parametrize(
    ("current", "target", "actor", "allowed"),
    [
        (BookingStatus.CONFIRMED, BookingStatus.IN_REPAIR, Actor.GARAGE, True),
        (BookingStatus.CONFIRMED, BookingStatus.IN_REPAIR, Actor.CUSTOMER, False),
        (BookingStatus.IN_REPAIR, BookingStatus.AWAITING_CONFIRMATION, Actor.GARAGE, True),
        (BookingStatus.IN_REPAIR, BookingStatus.COMPLETED, Actor.GARAGE, False),
        (BookingStatus.AWAITING_CONFIRMATION, BookingStatus.COMPLETED, Actor.CUSTOMER, True),
        (BookingStatus.AWAITING_CONFIRMATION, BookingStatus.COMPLETED, Actor.SYSTEM, True),
        (BookingStatus.AWAITING_CONFIRMATION, BookingStatus.COMPLETED, Actor.GARAGE, False),
        (BookingStatus.AWAITING_CONFIRMATION, BookingStatus.DISPUTED, Actor.CUSTOMER, True),
        (BookingStatus.DISPUTED, BookingStatus.COMPLETED, Actor.SYSTEM, False),
        (BookingStatus.DISPUTED, BookingStatus.COMPLETED, Actor.ADMIN, True),
        (BookingStatus.DISPUTED, BookingStatus.IN_REPAIR, Actor.ADMIN, True),
        (BookingStatus.COMPLETED, BookingStatus.IN_REPAIR, Actor.ADMIN, False),
    ],
)
def test_booking_transitions(
    current: BookingStatus, target: BookingStatus, actor: Actor, allowed: bool
) -> None:
    assert can_move(current, target, actor) is allowed


def test_auto_confirm_window() -> None:
    done = datetime(2026, 12, 1, 12, tzinfo=UTC)
    assert not auto_confirm_due(done, done + timedelta(days=3) - timedelta(seconds=1), 3)
    assert auto_confirm_due(done, done + timedelta(days=3), 3)


def test_approximate_location_is_about_a_kilometre() -> None:
    assert approximate(40.389312) == 40.39
