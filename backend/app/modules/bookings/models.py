"""Persistence models for bookings and repair tracking. Other modules must not import these.

History tables (status events, decided proposals, resolved disputes) are
append-only or only ever transitioned: the application never deletes them.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import Timestamps, UUIDPrimaryKey
from app.modules.bookings.domain import (
    NOTE_MAX_LENGTH,
    BookingStatus,
    CompletionSource,
    DisputeResolution,
    DisputeStatus,
    ProposalItemKind,
    ProposalStatus,
)
from app.modules.repair_requests.domain import ITEM_DESCRIPTION_MAX_LENGTH

_Enum = (
    type[BookingStatus]
    | type[CompletionSource]
    | type[ProposalStatus]
    | type[ProposalItemKind]
    | type[DisputeStatus]
    | type[DisputeResolution]
)


def _in(column: str, values: _Enum, *, nullable: bool = False) -> str:
    allowed = ", ".join(f"'{v.value}'" for v in values)
    check = f"{column} IN ({allowed})"
    return f"{column} IS NULL OR {check}" if nullable else check


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Booking(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(_in("status", BookingStatus), name="status_valid"),
        CheckConstraint(
            _in("completion_source", CompletionSource, nullable=True), name="source_valid"
        ),
        CheckConstraint(
            "(status = 'COMPLETED') = (completed_at IS NOT NULL)", name="completed_at_matches"
        ),
        CheckConstraint(
            "(status = 'COMPLETED') = (completion_source IS NOT NULL)", name="source_matches"
        ),
        CheckConstraint(
            "status NOT IN ('AWAITING_CONFIRMATION', 'DISPUTED') OR done_marked_at IS NOT NULL",
            name="done_marked_at_set",
        ),
        Index("ix_bookings_customer_created", "customer_id", "created_at"),
        Index("ix_bookings_garage_created", "garage_id", "created_at"),
        # The auto-confirmation sweep looks only at these.
        Index(
            "ix_bookings_awaiting_confirmation",
            "done_marked_at",
            postgresql_where=text("status = 'AWAITING_CONFIRMATION'"),
        ),
    )

    # One booking per request and per quote (DESIGN.md §7.3 backstop).
    repair_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repair_requests.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    quotation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quotations.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the garage last marked the repair done (starts the confirmation window).
    done_marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_source: Mapped[str | None] = mapped_column(String(20), nullable=True)


class BookingStatusEvent(UUIDPrimaryKey, Base):
    """Append-only history of every status change, written in the same transaction."""

    __tablename__ = "booking_status_events"
    __table_args__ = (
        CheckConstraint(_in("to_status", BookingStatus), name="to_status_valid"),
        CheckConstraint(_in("from_status", BookingStatus, nullable=True), name="from_status_valid"),
        CheckConstraint(
            "actor_role IN ('GARAGE', 'CUSTOMER', 'ADMIN', 'SYSTEM')", name="role_valid"
        ),
        CheckConstraint("(actor_role = 'SYSTEM') = (actor_id IS NULL)", name="actor_matches"),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    # NULL when the system acted (automatic confirmation).
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH), nullable=True)
    created_at: Mapped[datetime] = _created_at()


class ProgressUpdate(UUIDPrimaryKey, Base):
    __tablename__ = "progress_updates"
    __table_args__ = (CheckConstraint("message <> ''", name="message_not_empty"),)

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class AdditionalWorkProposal(UUIDPrimaryKey, Timestamps, Base):
    """Extra work the garage proposes; the customer approves or rejects it.

    Amounts are fixed when proposed. The decision records who, when and why.
    """

    __tablename__ = "additional_work_proposals"
    __table_args__ = (
        CheckConstraint(_in("status", ProposalStatus), name="status_valid"),
        CheckConstraint("reason <> ''", name="reason_not_empty"),
        CheckConstraint("labor_total >= 0 AND parts_total >= 0", name="totals_not_negative"),
        CheckConstraint("total = labor_total + parts_total", name="total_is_sum"),
        CheckConstraint("total > 0", name="total_positive"),
        CheckConstraint("currency = 'AZN'", name="currency_azn"),
        CheckConstraint("(status = 'PENDING') = (decided_at IS NULL)", name="decided_at_matches"),
        CheckConstraint("(status = 'PENDING') = (decided_by IS NULL)", name="decided_by_matches"),
        # One pending proposal per booking keeps the customer's decision unambiguous.
        Index(
            "uq_additional_work_one_pending",
            "booking_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    proposed_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    labor_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    parts_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="AZN")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=ProposalStatus.PENDING.value
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH), nullable=True)


class AdditionalWorkItem(UUIDPrimaryKey, Base):
    __tablename__ = "additional_work_items"
    __table_args__ = (
        CheckConstraint(_in("kind", ProposalItemKind), name="kind_valid"),
        CheckConstraint("description <> ''", name="description_not_empty"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_not_negative"),
        CheckConstraint("line_total >= 0", name="line_total_not_negative"),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("additional_work_proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(String(ITEM_DESCRIPTION_MAX_LENGTH), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    line_total: Mapped[int] = mapped_column(BigInteger, nullable=False)


class BookingDispute(UUIDPrimaryKey, Base):
    """A customer's disagreement that the repair is done; an admin resolves it."""

    __tablename__ = "booking_disputes"
    __table_args__ = (
        CheckConstraint(_in("status", DisputeStatus), name="status_valid"),
        CheckConstraint(
            _in("resolution", DisputeResolution, nullable=True), name="resolution_valid"
        ),
        CheckConstraint("reason <> ''", name="reason_not_empty"),
        CheckConstraint(
            "(status = 'OPEN') = (resolved_at IS NULL)"
            " AND (status = 'OPEN') = (resolved_by IS NULL)"
            " AND (status = 'OPEN') = (resolution IS NULL)",
            name="resolution_matches",
        ),
        Index(
            "uq_booking_disputes_one_open",
            "booking_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
        Index(
            "ix_booking_disputes_open_created",
            "created_at",
            postgresql_where=text("status = 'OPEN'"),
        ),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    raised_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=DisputeStatus.OPEN.value
    )
    resolution: Mapped[str | None] = mapped_column(String(20), nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH), nullable=True)
    created_at: Mapped[datetime] = _created_at()
