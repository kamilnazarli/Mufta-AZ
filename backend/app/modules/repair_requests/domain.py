"""Repair request and quotation rules. Pure Python: no I/O, no framework imports.

Owner decisions (DESIGN.md §1.1):
- A request is a live board (2026-12-21): every garage that matches it (service,
  service radius, verified, accepting requests) sees it while it is open; the
  customer does not pick garages.
- A customer cancels a request only before accepting an offer.
- Offers are itemized (labor, parts, diagnostic lines); the server computes
  every total. An offer is flagged as an estimate or a confirmed price.
- The exact address is shown only to the booked garage.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.core.money import line_total


class RequestStatus(StrEnum):
    OPEN = "OPEN"
    BOOKED = "BOOKED"
    CANCELLED = "CANCELLED"
    CLOSED = "CLOSED"


class QuotationStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    WITHDRAWN = "WITHDRAWN"
    ACCEPTED = "ACCEPTED"
    NOT_SELECTED = "NOT_SELECTED"


class ItemKind(StrEnum):
    LABOR = "LABOR"
    PART = "PART"
    DIAGNOSTIC = "DIAGNOSTIC"


class PriceType(StrEnum):
    """ESTIMATE: may change after inspection. CONFIRMED: the garage commits to it."""

    ESTIMATE = "ESTIMATE"
    CONFIRMED = "CONFIRMED"


class QuoteSort(StrEnum):
    PRICE = "price"
    DURATION = "duration"
    DISTANCE = "distance"
    RATING = "rating"


# Allowed transitions (DESIGN.md §6.1, §6.2). Anything else is a 409.
REQUEST_TRANSITIONS: dict[RequestStatus, frozenset[RequestStatus]] = {
    RequestStatus.OPEN: frozenset({RequestStatus.BOOKED, RequestStatus.CANCELLED}),
    RequestStatus.BOOKED: frozenset({RequestStatus.CLOSED}),
    RequestStatus.CANCELLED: frozenset(),
    RequestStatus.CLOSED: frozenset(),
}

QUOTATION_TRANSITIONS: dict[QuotationStatus, frozenset[QuotationStatus]] = {
    QuotationStatus.SUBMITTED: frozenset(
        {QuotationStatus.WITHDRAWN, QuotationStatus.ACCEPTED, QuotationStatus.NOT_SELECTED}
    ),
    QuotationStatus.WITHDRAWN: frozenset(),
    QuotationStatus.ACCEPTED: frozenset(),
    QuotationStatus.NOT_SELECTED: frozenset(),
}


def request_can_move(current: RequestStatus, target: RequestStatus) -> bool:
    return target in REQUEST_TRANSITIONS[current]


def quotation_can_move(current: QuotationStatus, target: QuotationStatus) -> bool:
    return target in QUOTATION_TRANSITIONS[current]


# --- Limits ------------------------------------------------------------------

TITLE_MAX_LENGTH = 120
SYMPTOMS_MIN_LENGTH = 10
SYMPTOMS_MAX_LENGTH = 4000
DISTRICT_MAX_LENGTH = 80
ADDRESS_MAX_LENGTH = 500

ITEMS_MIN = 1
ITEMS_MAX = 50
ITEM_DESCRIPTION_MAX_LENGTH = 255
QUANTITY_MAX = Decimal("9999.99")
UNIT_PRICE_MAX_QEPIK = 100_000_000  # 1,000,000 AZN: a sanity cap, not a business rule
NOTES_MAX_LENGTH = 2000
DURATION_HOURS_MAX = 2000
APPOINTMENT_OPTIONS_MAX = 3
APPOINTMENT_DAYS_AHEAD_MAX = 60

# Garages see the request location rounded to 2 decimal places (about 1 km)
# until they are booked; the exact address is only for the booked garage.
APPROXIMATE_DECIMALS = 2


def approximate(coordinate: float) -> float:
    return round(coordinate, APPROXIMATE_DECIMALS)


# --- Totals ------------------------------------------------------------------


@dataclass(frozen=True)
class ItemInput:
    kind: ItemKind
    description: str
    quantity: Decimal
    unit_price: int  # qəpik


@dataclass(frozen=True)
class PricedItem:
    kind: ItemKind
    description: str
    quantity: Decimal
    unit_price: int
    line_total: int


@dataclass(frozen=True)
class Totals:
    labor: int
    parts: int
    diagnostic: int

    @property
    def total(self) -> int:
        return self.labor + self.parts + self.diagnostic


def price_items(items: Iterable[ItemInput]) -> tuple[list[PricedItem], Totals]:
    """Line totals and per-kind totals, all computed here (never by the client)."""
    priced = [
        PricedItem(
            i.kind, i.description, i.quantity, i.unit_price, line_total(i.quantity, i.unit_price)
        )
        for i in items
    ]
    sums = {kind: 0 for kind in ItemKind}
    for item in priced:
        sums[item.kind] += item.line_total
    return priced, Totals(sums[ItemKind.LABOR], sums[ItemKind.PART], sums[ItemKind.DIAGNOSTIC])
