"""Queries for bookings. Repositories never commit; services own transactions.

Lock order: repair request (taken by the repair_requests module when
accepting) -> booking -> proposal or dispute. Every command on a booking
locks the booking row first.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.modules.bookings.domain import BookingStatus, DisputeStatus, ProposalStatus
from app.modules.bookings.models import (
    AdditionalWorkItem,
    AdditionalWorkProposal,
    Booking,
    BookingDispute,
    BookingStatusEvent,
    ProgressUpdate,
)


def get(db: Session, booking_id: uuid.UUID, *, lock: bool = False) -> Booking | None:
    statement = select(Booking).where(Booking.id == booking_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalars(statement).one_or_none()


def get_by_quotation(db: Session, quotation_id: uuid.UUID) -> Booking | None:
    return db.scalars(select(Booking).where(Booking.quotation_id == quotation_id)).one_or_none()


def list_bookings(
    db: Session,
    *,
    conditions: Sequence[ColumnElement[bool]],
    limit: int,
    offset: int,
) -> tuple[list[Booking], int]:
    total = db.scalar(select(func.count()).select_from(Booking).where(*conditions)) or 0
    items = db.scalars(
        select(Booking)
        .where(*conditions)
        .order_by(Booking.created_at.desc(), Booking.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def overdue_for_confirmation(
    db: Session, *, cutoff: datetime, conditions: Sequence[ColumnElement[bool]] = ()
) -> list[Booking]:
    """Bookings marked done on or before `cutoff` and still awaiting the customer.

    Locked; rows another transaction holds are skipped (they are handled next time).
    """
    return list(
        db.scalars(
            select(Booking)
            .where(
                Booking.status == BookingStatus.AWAITING_CONFIRMATION.value,
                Booking.done_marked_at <= cutoff,
                *conditions,
            )
            .order_by(Booking.done_marked_at)
            .with_for_update(skip_locked=True)
        )
    )


def add_event(
    db: Session,
    *,
    booking_id: uuid.UUID,
    from_status: BookingStatus | None,
    to_status: BookingStatus,
    actor_id: uuid.UUID | None,
    actor_role: str,
    note: str | None = None,
) -> None:
    db.add(
        BookingStatusEvent(
            booking_id=booking_id,
            from_status=from_status.value if from_status else None,
            to_status=to_status.value,
            actor_id=actor_id,
            actor_role=actor_role,
            note=note,
        )
    )


def events_of(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[BookingStatusEvent]]:
    result: dict[uuid.UUID, list[BookingStatusEvent]] = {i: [] for i in ids}
    if ids:
        for row in db.scalars(
            select(BookingStatusEvent)
            .where(BookingStatusEvent.booking_id.in_(ids))
            .order_by(BookingStatusEvent.created_at, BookingStatusEvent.id)
        ):
            result[row.booking_id].append(row)
    return result


def progress_of(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ProgressUpdate]]:
    result: dict[uuid.UUID, list[ProgressUpdate]] = {i: [] for i in ids}
    if ids:
        for row in db.scalars(
            select(ProgressUpdate)
            .where(ProgressUpdate.booking_id.in_(ids))
            .order_by(ProgressUpdate.created_at, ProgressUpdate.id)
        ):
            result[row.booking_id].append(row)
    return result


def get_progress(db: Session, update_id: uuid.UUID) -> ProgressUpdate | None:
    return db.get(ProgressUpdate, update_id)


def proposals_of(
    db: Session, ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[AdditionalWorkProposal]]:
    result: dict[uuid.UUID, list[AdditionalWorkProposal]] = {i: [] for i in ids}
    if ids:
        for row in db.scalars(
            select(AdditionalWorkProposal)
            .where(AdditionalWorkProposal.booking_id.in_(ids))
            .order_by(AdditionalWorkProposal.created_at, AdditionalWorkProposal.id)
        ):
            result[row.booking_id].append(row)
    return result


def disputes_of(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[BookingDispute]]:
    result: dict[uuid.UUID, list[BookingDispute]] = {i: [] for i in ids}
    if ids:
        for row in db.scalars(
            select(BookingDispute)
            .where(BookingDispute.booking_id.in_(ids))
            .order_by(BookingDispute.created_at, BookingDispute.id)
        ):
            result[row.booking_id].append(row)
    return result


def proposal_items_of(
    db: Session, proposal_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[AdditionalWorkItem]]:
    ids = list(proposal_ids)
    result: dict[uuid.UUID, list[AdditionalWorkItem]] = {i: [] for i in ids}
    if not ids:
        return result
    for item in db.scalars(
        select(AdditionalWorkItem)
        .where(AdditionalWorkItem.proposal_id.in_(ids))
        .order_by(AdditionalWorkItem.position)
    ):
        result[item.proposal_id].append(item)
    return result


def get_proposal(
    db: Session, proposal_id: uuid.UUID, *, lock: bool = False
) -> AdditionalWorkProposal | None:
    statement = select(AdditionalWorkProposal).where(AdditionalWorkProposal.id == proposal_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalars(statement).one_or_none()


def has_pending_proposal(db: Session, booking_id: uuid.UUID) -> bool:
    statement = select(AdditionalWorkProposal.id).where(
        AdditionalWorkProposal.booking_id == booking_id,
        AdditionalWorkProposal.status == ProposalStatus.PENDING.value,
    )
    return db.scalar(statement) is not None


def get_dispute(db: Session, dispute_id: uuid.UUID, *, lock: bool = False) -> BookingDispute | None:
    statement = select(BookingDispute).where(BookingDispute.id == dispute_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalars(statement).one_or_none()


def list_disputes(
    db: Session, *, status: DisputeStatus | None, limit: int, offset: int
) -> tuple[list[BookingDispute], int]:
    conditions = [BookingDispute.status == status.value] if status else []
    total = db.scalar(select(func.count()).select_from(BookingDispute).where(*conditions)) or 0
    items = db.scalars(
        select(BookingDispute)
        .where(*conditions)
        .order_by(BookingDispute.created_at, BookingDispute.id)  # oldest first: a queue
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def bookings_by_id(db: Session, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Booking]:
    wanted = list(ids)
    if not wanted:
        return {}
    return {b.id: b for b in db.scalars(select(Booking).where(Booking.id.in_(wanted)))}
