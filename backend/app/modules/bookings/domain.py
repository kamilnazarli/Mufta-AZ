"""Booking, repair tracking, additional work and dispute rules. Pure Python.

Owner decisions (2026-12-13, DESIGN.md §1.1, §6.3):
- Accepting a quote confirms the booking at once (D-10).
- The garage marks the repair done; the customer confirms. Without an answer
  it completes automatically `auto_confirm_days` (3) after it was marked done
  (D-12).
- Instead of confirming, the customer can open a dispute. An admin decides:
  completed, or back to repair (D-2, partly).
- Extra work needs the customer's approval; the garage cannot mark the
  repair done while a proposal is pending.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class BookingStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    IN_REPAIR = "IN_REPAIR"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    DISPUTED = "DISPUTED"
    COMPLETED = "COMPLETED"


class Actor(StrEnum):
    GARAGE = "GARAGE"
    CUSTOMER = "CUSTOMER"
    ADMIN = "ADMIN"
    SYSTEM = "SYSTEM"


class CompletionSource(StrEnum):
    CUSTOMER = "CUSTOMER"  # the customer confirmed
    AUTO = "AUTO"  # nobody answered within the confirmation window
    ADMIN = "ADMIN"  # an admin resolved a dispute as completed


class ProposalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class ProposalItemKind(StrEnum):
    LABOR = "LABOR"
    PART = "PART"


class DisputeStatus(StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


class DisputeResolution(StrEnum):
    COMPLETED = "COMPLETED"
    BACK_TO_REPAIR = "BACK_TO_REPAIR"


# Who may move a booking from one status to another. Anything else is a 409.
TRANSITIONS: dict[tuple[BookingStatus, BookingStatus], frozenset[Actor]] = {
    (BookingStatus.CONFIRMED, BookingStatus.IN_REPAIR): frozenset({Actor.GARAGE}),
    (BookingStatus.IN_REPAIR, BookingStatus.AWAITING_CONFIRMATION): frozenset({Actor.GARAGE}),
    (BookingStatus.AWAITING_CONFIRMATION, BookingStatus.COMPLETED): frozenset(
        {Actor.CUSTOMER, Actor.SYSTEM}
    ),
    (BookingStatus.AWAITING_CONFIRMATION, BookingStatus.DISPUTED): frozenset({Actor.CUSTOMER}),
    (BookingStatus.DISPUTED, BookingStatus.COMPLETED): frozenset({Actor.ADMIN}),
    (BookingStatus.DISPUTED, BookingStatus.IN_REPAIR): frozenset({Actor.ADMIN}),
}

# Statuses a garage may set through the status endpoint.
GARAGE_TARGETS = frozenset({BookingStatus.IN_REPAIR, BookingStatus.AWAITING_CONFIRMATION})

# Progress updates are allowed until the booking is completed.
PROGRESS_ALLOWED = frozenset(
    {
        BookingStatus.CONFIRMED,
        BookingStatus.IN_REPAIR,
        BookingStatus.AWAITING_CONFIRMATION,
        BookingStatus.DISPUTED,
    }
)


def can_move(current: BookingStatus, target: BookingStatus, actor: Actor) -> bool:
    return actor in TRANSITIONS.get((current, target), frozenset())


def auto_confirm_due(done_marked_at: datetime, now: datetime, days: int) -> bool:
    return now >= done_marked_at + timedelta(days=days)


def auto_confirm_at(done_marked_at: datetime | None, days: int) -> datetime | None:
    return done_marked_at + timedelta(days=days) if done_marked_at is not None else None


@dataclass(frozen=True)
class AgreedPrice:
    """The accepted quote plus approved extra work (derived, never stored)."""

    quotation_total: int
    approved_extra: int

    @property
    def total(self) -> int:
        return self.quotation_total + self.approved_extra


MESSAGE_MAX_LENGTH = 2000
REASON_MIN_LENGTH = 10
REASON_MAX_LENGTH = 2000
NOTE_MAX_LENGTH = 1000
