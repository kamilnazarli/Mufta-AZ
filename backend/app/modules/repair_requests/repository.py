"""Queries for repair requests and quotations. Repositories never commit; services own transactions.

Lock order (DESIGN.md §7.3): the repair request row first, then its
quotations. Every command that changes a quotation takes the request lock
first, so accept, withdraw, submit and cancel never race.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.repair_requests.domain import QuotationStatus, RequestStatus
from app.modules.repair_requests.models import (
    Quotation,
    QuotationItem,
    RepairRequest,
    RepairRequestRecipient,
)

LIVE_QUOTE = (QuotationStatus.SUBMITTED.value, QuotationStatus.ACCEPTED.value)
# Statuses a customer sees when comparing (withdrawn quotes are hidden).
SHOWN_TO_CUSTOMER = (
    QuotationStatus.SUBMITTED.value,
    QuotationStatus.ACCEPTED.value,
    QuotationStatus.NOT_SELECTED.value,
)


# --- Requests ------------------------------------------------------------------


def get_request(db: Session, request_id: uuid.UUID, *, lock: bool = False) -> RepairRequest | None:
    statement = select(RepairRequest).where(RepairRequest.id == request_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalars(statement).one_or_none()


def list_for_customer(
    db: Session,
    customer_id: uuid.UUID,
    *,
    statuses: Sequence[str] | None,
    limit: int,
    offset: int,
) -> tuple[list[RepairRequest], int]:
    conditions = [RepairRequest.customer_id == customer_id]
    if statuses:
        conditions.append(RepairRequest.status.in_(statuses))
    total = db.scalar(select(func.count()).select_from(RepairRequest).where(*conditions)) or 0
    items = db.scalars(
        select(RepairRequest)
        .where(*conditions)
        .order_by(RepairRequest.created_at.desc(), RepairRequest.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def list_for_garage(
    db: Session,
    garage_id: uuid.UUID,
    *,
    statuses: Sequence[str] | None,
    limit: int,
    offset: int,
) -> tuple[list[RepairRequest], int]:
    """Requests sent to the garage, newest first."""
    conditions = [RepairRequestRecipient.garage_id == garage_id]
    if statuses:
        conditions.append(RepairRequest.status.in_(statuses))
    base = select(RepairRequest).join(
        RepairRequestRecipient, RepairRequestRecipient.repair_request_id == RepairRequest.id
    )
    total = db.scalar(select(func.count()).select_from(base.where(*conditions).subquery())) or 0
    items = db.scalars(
        base.where(*conditions)
        .order_by(RepairRequest.created_at.desc(), RepairRequest.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def add_recipients(db: Session, request_id: uuid.UUID, garage_ids: Iterable[uuid.UUID]) -> None:
    for garage_id in garage_ids:
        db.add(RepairRequestRecipient(repair_request_id=request_id, garage_id=garage_id))


def recipients_of(
    db: Session, request_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    ids = list(request_ids)
    result: dict[uuid.UUID, list[uuid.UUID]] = {i: [] for i in ids}
    if not ids:
        return result
    rows = db.execute(
        select(RepairRequestRecipient.repair_request_id, RepairRequestRecipient.garage_id)
        .where(RepairRequestRecipient.repair_request_id.in_(ids))
        .order_by(RepairRequestRecipient.created_at, RepairRequestRecipient.garage_id)
    )
    for request_id, garage_id in rows:
        result[request_id].append(garage_id)
    return result


def is_recipient(db: Session, request_id: uuid.UUID, garage_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(RepairRequestRecipient.garage_id).where(
                RepairRequestRecipient.repair_request_id == request_id,
                RepairRequestRecipient.garage_id == garage_id,
            )
        )
        is not None
    )


def live_quote_counts(db: Session, request_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Number of SUBMITTED or ACCEPTED quotes per request."""
    ids = list(request_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(Quotation.repair_request_id, func.count())
        .where(Quotation.repair_request_id.in_(ids), Quotation.status.in_(LIVE_QUOTE))
        .group_by(Quotation.repair_request_id)
    )
    return {request_id: count for request_id, count in rows}


# --- Quotations ------------------------------------------------------------------


def get_quotation(db: Session, quotation_id: uuid.UUID, *, lock: bool = False) -> Quotation | None:
    statement = select(Quotation).where(Quotation.id == quotation_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalars(statement).one_or_none()


def quotations_of_request(
    db: Session, request_id: uuid.UUID, *, statuses: Sequence[str]
) -> list[Quotation]:
    return list(
        db.scalars(
            select(Quotation)
            .where(Quotation.repair_request_id == request_id, Quotation.status.in_(statuses))
            .order_by(Quotation.created_at, Quotation.id)
        )
    )


def has_any_quote(db: Session, request_id: uuid.UUID) -> bool:
    """True once any garage has sent an offer, even one later withdrawn."""
    statement = select(Quotation.id).where(Quotation.repair_request_id == request_id).limit(1)
    return db.scalar(statement) is not None


def garage_quotes_for_requests(
    db: Session, garage_id: uuid.UUID, request_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, Quotation]:
    """The garage's latest quote on each request (any status)."""
    ids = list(request_ids)
    if not ids:
        return {}
    rows = db.scalars(
        select(Quotation)
        .where(Quotation.garage_id == garage_id, Quotation.repair_request_id.in_(ids))
        .order_by(Quotation.created_at, Quotation.id)
    )
    return {q.repair_request_id: q for q in rows}  # later rows win


def list_for_garage_quotes(
    db: Session, garage_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[Quotation], int]:
    conditions = [Quotation.garage_id == garage_id]
    total = db.scalar(select(func.count()).select_from(Quotation).where(*conditions)) or 0
    items = db.scalars(
        select(Quotation)
        .where(*conditions)
        .order_by(Quotation.created_at.desc(), Quotation.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def live_quote_of_garage(
    db: Session, request_id: uuid.UUID, garage_id: uuid.UUID
) -> Quotation | None:
    return db.scalars(
        select(Quotation).where(
            Quotation.repair_request_id == request_id,
            Quotation.garage_id == garage_id,
            Quotation.status.in_(LIVE_QUOTE),
        )
    ).one_or_none()


def items_of(
    db: Session, quotation_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[QuotationItem]]:
    ids = list(quotation_ids)
    result: dict[uuid.UUID, list[QuotationItem]] = {i: [] for i in ids}
    if not ids:
        return result
    for item in db.scalars(
        select(QuotationItem)
        .where(QuotationItem.quotation_id.in_(ids))
        .order_by(QuotationItem.position)
    ):
        result[item.quotation_id].append(item)
    return result


def close_other_quotes(
    db: Session, request_id: uuid.UUID, *, keep: uuid.UUID | None, now: datetime
) -> None:
    """Mark every other SUBMITTED quote on the request NOT_SELECTED."""
    statement = (
        update(Quotation)
        .where(
            Quotation.repair_request_id == request_id,
            Quotation.status == QuotationStatus.SUBMITTED.value,
        )
        .values(status=QuotationStatus.NOT_SELECTED.value, decided_at=now)
    )
    if keep is not None:
        statement = statement.where(Quotation.id != keep)
    db.execute(statement)


def requests_by_id(db: Session, request_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, RepairRequest]:
    ids = list(request_ids)
    if not ids:
        return {}
    return {r.id: r for r in db.scalars(select(RepairRequest).where(RepairRequest.id.in_(ids)))}


def open_counts_by_category(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(RepairRequest.service_category_id, func.count())
        .where(RepairRequest.status == RequestStatus.OPEN.value)
        .group_by(RepairRequest.service_category_id)
    )
    return {category_id: count for category_id, count in rows}
