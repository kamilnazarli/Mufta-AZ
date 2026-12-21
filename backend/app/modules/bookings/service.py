"""Booking use cases: acceptance, repair tracking, extra work, confirmation, disputes.

Authorization (DESIGN.md §4), checked here:
- The customer sees and acts on their own bookings only.
- Garage members see and act on their garage's bookings only. The booked
  garage sees the exact address and the plate number; never the customer's
  phone or email (contact goes through in-app messages, Phase 4).
- Admins read every booking and resolve disputes. They cannot accept quotes
  or approve extra work for a customer.
Anything the caller may not see is "not found" (404).

Automatic confirmation (owner decision 2026-12-13): a booking the garage
marked done completes by itself after `auto_confirm_days`. There is no
background worker: overdue bookings are settled whenever bookings are read
or changed, and by the `complete-overdue` command, which can run on a schedule.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.money import line_total
from app.modules.accounts import service as accounts
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity
from app.modules.bookings import repository
from app.modules.bookings.domain import (
    PROGRESS_ALLOWED,
    Actor,
    AgreedPrice,
    BookingStatus,
    CompletionSource,
    DisputeResolution,
    DisputeStatus,
    ProposalItemKind,
    ProposalStatus,
    auto_confirm_at,
    can_move,
)
from app.modules.bookings.models import (
    AdditionalWorkItem,
    AdditionalWorkProposal,
    Booking,
    BookingDispute,
    ProgressUpdate,
)
from app.modules.garages import service as garages
from app.modules.garages.service import CategoryView, GarageSummaryView, ReviewView
from app.modules.media import service as media
from app.modules.media.domain import OwnerType, ProcessedPhoto
from app.modules.media.service import PhotoView
from app.modules.media.storage import Storage, StorageError
from app.modules.notifications import service as notifications
from app.modules.notifications.contact_guard import ContactPlace, refuse_contacts
from app.modules.notifications.domain import NotificationKind
from app.modules.repair_requests import service as repair_requests
from app.modules.repair_requests.service import QuotationView, VehicleBrief

# --- Views --------------------------------------------------------------------------


@dataclass(frozen=True)
class BookingRequestView:
    id: uuid.UUID
    title: str
    symptoms: str
    category: CategoryView | None
    vehicle: VehicleBrief | None
    district: str
    latitude: float
    longitude: float
    address_details: str | None


@dataclass(frozen=True)
class EventView:
    from_status: BookingStatus | None
    to_status: BookingStatus
    actor_role: str
    note: str | None
    created_at: datetime


@dataclass(frozen=True)
class ProgressView:
    id: uuid.UUID
    message: str
    author_name: str
    created_at: datetime
    photos: list[PhotoView]


@dataclass(frozen=True)
class ProposalItemView:
    kind: str
    description: str
    quantity: str
    unit_price: int
    line_total: int


@dataclass(frozen=True)
class ProposalView:
    id: uuid.UUID
    status: ProposalStatus
    reason: str
    items: list[ProposalItemView]
    labor_total: int
    parts_total: int
    total: int
    created_at: datetime
    decided_at: datetime | None
    decision_note: str | None
    photos: list[PhotoView]


@dataclass(frozen=True)
class DisputeView:
    id: uuid.UUID
    booking_id: uuid.UUID
    status: DisputeStatus
    reason: str
    resolution: DisputeResolution | None
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None


@dataclass(frozen=True)
class PriceView:
    quotation_total: int
    approved_extra: int
    total: int


@dataclass(frozen=True)
class BookingView:
    id: uuid.UUID
    status: BookingStatus
    scheduled_for: datetime | None
    created_at: datetime
    done_marked_at: datetime | None
    auto_confirm_at: datetime | None
    completed_at: datetime | None
    completion_source: CompletionSource | None
    request: BookingRequestView
    quotation: QuotationView
    garage: GarageSummaryView | None
    customer_name: str
    agreed_price: PriceView
    has_pending_proposal: bool
    events: list[EventView]
    progress: list[ProgressView]
    proposals: list[ProposalView]
    dispute: DisputeView | None
    review: ReviewView | None


@dataclass(frozen=True)
class AdminDisputeView:
    dispute: DisputeView
    booking: BookingView


@dataclass(frozen=True)
class ProposalItemInput:
    kind: ProposalItemKind
    description: str
    quantity: Decimal
    unit_price: int


# --- Customer --------------------------------------------------------------------------


def accept_quotation(
    db: Session,
    *,
    customer_id: uuid.UUID,
    request_id: uuid.UUID,
    quotation_id: uuid.UUID,
    appointment: datetime | None,
    now: datetime,
    auto_days: int,
) -> tuple[BookingView, bool]:
    """Accept a quote and create the confirmed booking in one transaction (§7.3).

    Returns (booking, created). Repeating the same accept returns the existing
    booking with created=False; a competing accept gets 409.
    """
    try:
        result = repair_requests.accept_quotation(
            db,
            customer_id=customer_id,
            request_id=request_id,
            quotation_id=quotation_id,
            appointment=appointment,
            now=now,
        )
    except AppError:
        db.rollback()
        raise
    if not result.newly_accepted:
        db.rollback()
        existing = repository.get_by_quotation(db, quotation_id)
        if existing is None:  # accepted without a booking cannot happen; be safe
            raise AppError(409, "quote_already_accepted", "This offer was already accepted.")
        return _views(db, [existing], now=now, auto_days=auto_days)[0], False

    booking = Booking(
        repair_request_id=result.repair_request_id,
        quotation_id=result.quotation_id,
        customer_id=result.customer_id,
        garage_id=result.garage_id,
        status=BookingStatus.CONFIRMED.value,
        scheduled_for=result.scheduled_for,
    )
    db.add(booking)
    db.flush()
    repository.add_event(
        db,
        booking_id=booking.id,
        from_status=None,
        to_status=BookingStatus.CONFIRMED,
        actor_id=customer_id,
        actor_role=Actor.CUSTOMER.value,
    )
    _notify(db, booking, NotificationKind.BOOKING_STATUS, garage=True, status="CONFIRMED")
    try:
        db.commit()
    except IntegrityError:
        # Backstop: unique booking per request and per quote, one accepted quote.
        db.rollback()
        raise AppError(
            409, "quote_already_accepted", "Another offer was already accepted for this request."
        ) from None
    return _views(db, [booking], now=now, auto_days=auto_days)[0], True


def list_customer_bookings(
    db: Session,
    *,
    customer_id: uuid.UUID,
    statuses: list[BookingStatus] | None,
    limit: int,
    offset: int,
    now: datetime,
    auto_days: int,
    repair_request_id: uuid.UUID | None = None,
) -> tuple[list[BookingView], int]:
    scope = [Booking.customer_id == customer_id]
    if repair_request_id is not None:
        scope.append(Booking.repair_request_id == repair_request_id)
    settle_overdue(db, now=now, auto_days=auto_days, conditions=scope)
    return _list(db, scope, statuses, limit, offset, now, auto_days)


def customer_booking(
    db: Session, *, customer_id: uuid.UUID, booking_id: uuid.UUID, now: datetime, auto_days: int
) -> BookingView:
    settle_overdue(db, now=now, auto_days=auto_days, conditions=[Booking.id == booking_id])
    booking = repository.get(db, booking_id)
    if booking is None or booking.customer_id != customer_id:
        raise _not_found()
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def confirm_completion(
    db: Session, *, customer_id: uuid.UUID, booking_id: uuid.UUID, now: datetime, auto_days: int
) -> BookingView:
    """The customer agrees the repair is done. Safe to repeat."""
    settle_overdue(db, now=now, auto_days=auto_days, conditions=[Booking.id == booking_id])
    booking = _locked_for_customer(db, customer_id, booking_id)
    status = BookingStatus(booking.status)
    if status is not BookingStatus.COMPLETED:
        _require_move(db, status, BookingStatus.COMPLETED, Actor.CUSTOMER)
        _complete(db, booking, source=CompletionSource.CUSTOMER, actor_id=customer_id, now=now)
        db.commit()
    else:
        db.rollback()
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def open_dispute(
    db: Session,
    *,
    customer_id: uuid.UUID,
    booking_id: uuid.UUID,
    reason: str,
    now: datetime,
    auto_days: int,
) -> BookingView:
    """The customer disagrees that the repair is done: an admin will decide."""
    refuse_contacts(db, actor_id=customer_id, place=ContactPlace.DISPUTE, texts=[reason])
    settle_overdue(db, now=now, auto_days=auto_days, conditions=[Booking.id == booking_id])
    booking = _locked_for_customer(db, customer_id, booking_id)
    status = BookingStatus(booking.status)
    if status is BookingStatus.DISPUTED:
        db.rollback()
        raise AppError(409, "dispute_exists", "This repair is already being reviewed by our team.")
    _require_move(db, status, BookingStatus.DISPUTED, Actor.CUSTOMER)
    db.add(BookingDispute(booking_id=booking.id, raised_by=customer_id, reason=reason))
    _move(db, booking, BookingStatus.DISPUTED, Actor.CUSTOMER, customer_id, note=None)
    db.commit()
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def review_booking(
    db: Session,
    *,
    customer_id: uuid.UUID,
    booking_id: uuid.UUID,
    rating: int,
    comment: str | None,
    now: datetime,
    auto_days: int,
) -> BookingView:
    """The customer reviews the garage after a completed booking (DESIGN.md §7.6).

    One review per booking; reviews cannot be edited (D-13: no edits, no window).
    """
    refuse_contacts(db, actor_id=customer_id, place=ContactPlace.REVIEW, texts=[comment])
    settle_overdue(db, now=now, auto_days=auto_days, conditions=[Booking.id == booking_id])
    booking = _locked_for_customer(db, customer_id, booking_id)
    if booking.status != BookingStatus.COMPLETED:
        db.rollback()
        raise AppError(
            409, "booking_not_completed", "You can review the garage once the repair is completed."
        )
    if garages.reviews_by_booking(db, [booking.id]):
        db.rollback()
        raise _review_exists()
    try:
        garages.add_booking_review(
            db,
            garage_id=booking.garage_id,
            booking_id=booking.id,
            author_id=customer_id,
            rating=rating,
            comment=comment,
        )
        _notify(db, booking, NotificationKind.REVIEW_RECEIVED, garage=True, rating=rating)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _review_exists() from exc
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def _review_exists() -> AppError:
    return AppError(409, "review_exists", "You already reviewed this repair.")


def decide_proposal(
    db: Session,
    *,
    customer_id: uuid.UUID,
    booking_id: uuid.UUID,
    proposal_id: uuid.UUID,
    approve: bool,
    note: str | None,
    now: datetime,
    auto_days: int,
) -> BookingView:
    """Approve or reject extra work. Repeating the same decision is safe; changing it is a 409."""
    refuse_contacts(db, actor_id=customer_id, place=ContactPlace.BOOKING_NOTE, texts=[note])
    booking = _locked_for_customer(db, customer_id, booking_id)
    proposal = repository.get_proposal(db, proposal_id, lock=True)
    if proposal is None or proposal.booking_id != booking.id:
        db.rollback()
        raise AppError(404, "not_found", "Proposal not found.")
    target = ProposalStatus.APPROVED if approve else ProposalStatus.REJECTED
    current = ProposalStatus(proposal.status)
    if current is target:
        db.rollback()
    elif current is ProposalStatus.PENDING:
        proposal.status = target.value
        proposal.decided_by = customer_id
        proposal.decided_at = now
        proposal.decision_note = note
        _notify(db, booking, NotificationKind.EXTRA_WORK_DECIDED, garage=True, approved=approve)
        db.commit()
    else:
        db.rollback()
        raise AppError(
            409, "proposal_already_decided", "This proposal was already decided or withdrawn."
        )
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


# --- Garage ------------------------------------------------------------------------------


def list_garage_bookings(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    statuses: list[BookingStatus] | None,
    limit: int,
    offset: int,
    now: datetime,
    auto_days: int,
) -> tuple[list[BookingView], int]:
    _require_member(db, user_id, garage_id)
    scope = [Booking.garage_id == garage_id]
    settle_overdue(db, now=now, auto_days=auto_days, conditions=scope)
    return _list(db, scope, statuses, limit, offset, now, auto_days)


def garage_booking(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    now: datetime,
    auto_days: int,
) -> BookingView:
    _require_member(db, user_id, garage_id)
    settle_overdue(db, now=now, auto_days=auto_days, conditions=[Booking.id == booking_id])
    booking = repository.get(db, booking_id)
    if booking is None or booking.garage_id != garage_id:
        raise _not_found()
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def change_status(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    target: BookingStatus,
    note: str | None,
    now: datetime,
    auto_days: int,
) -> BookingView:
    """Start the repair, or mark it done. Repeating the current status is safe."""
    booking = _locked_for_garage(db, user_id, garage_id, booking_id)
    refuse_contacts(db, actor_id=user_id, place=ContactPlace.BOOKING_NOTE, texts=[note])
    current = BookingStatus(booking.status)
    if current is not target:
        _require_move(db, current, target, Actor.GARAGE)
        if target is BookingStatus.AWAITING_CONFIRMATION:
            if repository.has_pending_proposal(db, booking.id):
                db.rollback()
                raise AppError(
                    409,
                    "additional_work_pending",
                    "The customer has not answered your extra-work proposal yet.",
                )
            booking.done_marked_at = now
        _move(db, booking, target, Actor.GARAGE, user_id, note=note)
        db.commit()
    else:
        db.rollback()
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def post_progress(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    message: str,
    now: datetime,
    auto_days: int,
) -> BookingView:
    booking = _locked_for_garage(db, user_id, garage_id, booking_id)
    refuse_contacts(db, actor_id=user_id, place=ContactPlace.PROGRESS, texts=[message])
    if BookingStatus(booking.status) not in PROGRESS_ALLOWED:
        db.rollback()
        raise AppError(409, "booking_closed", "This booking is completed.")
    db.add(ProgressUpdate(booking_id=booking.id, author_id=user_id, message=message))
    _notify(db, booking, NotificationKind.PROGRESS_POSTED, customer=True)
    db.commit()
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def propose_additional_work(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    reason: str,
    items: list[ProposalItemInput],
    now: datetime,
    auto_days: int,
) -> BookingView:
    texts = [reason, *(i.description for i in items)]
    refuse_contacts(db, actor_id=user_id, place=ContactPlace.EXTRA_WORK, texts=texts)
    lines = [(i, line_total(i.quantity, i.unit_price)) for i in items]
    labor = sum(t for i, t in lines if i.kind is ProposalItemKind.LABOR)
    parts = sum(t for i, t in lines if i.kind is ProposalItemKind.PART)
    if labor + parts <= 0:
        raise AppError(422, "total_not_positive", "The extra work must cost more than 0 AZN.")

    booking = _locked_for_garage(db, user_id, garage_id, booking_id)
    if BookingStatus(booking.status) is not BookingStatus.IN_REPAIR:
        db.rollback()
        raise AppError(
            409, "invalid_state_transition", "Extra work can only be proposed during the repair."
        )
    if repository.has_pending_proposal(db, booking.id):
        db.rollback()
        raise AppError(
            409, "proposal_pending", "Wait for the customer to answer your current proposal."
        )
    proposal = AdditionalWorkProposal(
        booking_id=booking.id,
        proposed_by=user_id,
        reason=reason,
        labor_total=labor,
        parts_total=parts,
        total=labor + parts,
        status=ProposalStatus.PENDING.value,
    )
    db.add(proposal)
    db.flush()
    for position, (item, total) in enumerate(lines):
        db.add(
            AdditionalWorkItem(
                proposal_id=proposal.id,
                position=position,
                kind=item.kind.value,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=total,
            )
        )
    _notify(db, booking, NotificationKind.EXTRA_WORK_PROPOSED, customer=True)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(
            409, "proposal_pending", "Wait for the customer to answer your current proposal."
        ) from None
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def withdraw_proposal(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    proposal_id: uuid.UUID,
    now: datetime,
    auto_days: int,
) -> BookingView:
    booking = _locked_for_garage(db, user_id, garage_id, booking_id)
    proposal = repository.get_proposal(db, proposal_id, lock=True)
    if proposal is None or proposal.booking_id != booking.id:
        db.rollback()
        raise AppError(404, "not_found", "Proposal not found.")
    current = ProposalStatus(proposal.status)
    if current is ProposalStatus.WITHDRAWN:
        db.rollback()
    elif current is ProposalStatus.PENDING:
        proposal.status = ProposalStatus.WITHDRAWN.value
        proposal.decided_by = user_id
        proposal.decided_at = now
        db.commit()
    else:
        db.rollback()
        raise AppError(
            409, "proposal_already_decided", "The customer already answered this proposal."
        )
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


# --- Photos (DESIGN.md §9, D-20 part b) ----------------------------------------------------
#
# Garage staff add photos to a progress update while the booking is not completed,
# and to an extra-work proposal while the customer has not answered it. They remove
# photos under the same rule (owner decision 2026-12-19); afterwards the photos are
# fixed evidence. The booking row lock serializes this with status changes and the
# customer's decision.


def add_booking_photo(
    db: Session,
    storage: Storage,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    owner_type: OwnerType,
    owner_id: uuid.UUID,
    photo: ProcessedPhoto,
    max_photos: int,
) -> PhotoView:
    _locked_photo_owner(db, user_id, garage_id, booking_id, owner_type, owner_id)
    if media.count_photos(db, owner_type, owner_id) >= max_photos:
        db.rollback()
        raise AppError(422, "too_many_photos", f"You can add at most {max_photos} photos here.")
    try:
        view, key = media.store_photo(
            db, storage, owner_type=owner_type, owner_id=owner_id, uploaded_by=user_id, photo=photo
        )
    except StorageError:
        db.rollback()
        raise media.storage_unavailable() from None
    try:
        db.commit()
    except Exception:
        db.rollback()
        media.discard_file(storage, key)
        raise
    return view


def remove_booking_photo(
    db: Session,
    storage: Storage,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    owner_type: OwnerType,
    owner_id: uuid.UUID,
    attachment_id: uuid.UUID,
) -> None:
    _locked_photo_owner(db, user_id, garage_id, booking_id, owner_type, owner_id)
    key = media.remove_photo(
        db, owner_type=owner_type, owner_id=owner_id, attachment_id=attachment_id
    )
    if key is None:
        db.rollback()
        raise AppError(404, "not_found", "Photo not found.")
    db.commit()
    media.discard_file(storage, key)


def can_view_booking_photos(
    db: Session,
    *,
    user_id: uuid.UUID,
    is_admin: bool,
    owner_type: OwnerType,
    owner_id: uuid.UUID,
) -> bool:
    """Who may open a progress or extra-work photo (DESIGN.md §9): the booking's
    customer, members of the booked garage, and admins."""
    booking_id = _photo_owner_booking(db, owner_type, owner_id)
    if booking_id is None:
        return False
    if is_admin:
        return True
    booking = repository.get(db, booking_id)
    if booking is None:
        return False
    if booking.customer_id == user_id:
        return True
    return garages.member_role(db, user_id=user_id, garage_id=booking.garage_id) is not None


def _photo_owner_booking(
    db: Session, owner_type: OwnerType, owner_id: uuid.UUID
) -> uuid.UUID | None:
    if owner_type is OwnerType.PROGRESS_UPDATE:
        update = repository.get_progress(db, owner_id)
        return update.booking_id if update else None
    if owner_type is OwnerType.ADDITIONAL_WORK:
        proposal = repository.get_proposal(db, owner_id)
        return proposal.booking_id if proposal else None
    return None


def _locked_photo_owner(
    db: Session,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    owner_type: OwnerType,
    owner_id: uuid.UUID,
) -> None:
    """Lock the booking and check its photos on `owner_id` may change now."""
    booking = _locked_for_garage(db, user_id, garage_id, booking_id)
    if owner_type is OwnerType.PROGRESS_UPDATE:
        update = repository.get_progress(db, owner_id)
        if update is None or update.booking_id != booking.id:
            db.rollback()
            raise AppError(404, "not_found", "Progress update not found.")
        if BookingStatus(booking.status) not in PROGRESS_ALLOWED:
            db.rollback()
            raise AppError(409, "booking_closed", "This booking is completed.")
    else:
        proposal = repository.get_proposal(db, owner_id, lock=True)
        if proposal is None or proposal.booking_id != booking.id:
            db.rollback()
            raise AppError(404, "not_found", "Proposal not found.")
        if ProposalStatus(proposal.status) is not ProposalStatus.PENDING:
            db.rollback()
            raise AppError(
                409,
                "proposal_already_decided",
                "Photos can only be changed while the customer has not answered.",
            )


# --- Admin -------------------------------------------------------------------------------


def list_disputes(
    db: Session,
    *,
    status: DisputeStatus | None,
    limit: int,
    offset: int,
    now: datetime,
    auto_days: int,
) -> tuple[list[AdminDisputeView], int]:
    disputes, total = repository.list_disputes(db, status=status, limit=limit, offset=offset)
    bookings = repository.bookings_by_id(db, {d.booking_id for d in disputes})
    views = {v.id: v for v in _views(db, list(bookings.values()), now=now, auto_days=auto_days)}
    return [AdminDisputeView(_dispute(d), views[d.booking_id]) for d in disputes], total


def admin_booking(
    db: Session, *, booking_id: uuid.UUID, now: datetime, auto_days: int
) -> BookingView:
    settle_overdue(db, now=now, auto_days=auto_days, conditions=[Booking.id == booking_id])
    booking = repository.get(db, booking_id)
    if booking is None:
        raise _not_found()
    return _views(db, [booking], now=now, auto_days=auto_days)[0]


def resolve_dispute(
    db: Session,
    *,
    admin_id: uuid.UUID,
    dispute_id: uuid.UUID,
    resolution: DisputeResolution,
    note: str,
    now: datetime,
    auto_days: int,
) -> AdminDisputeView:
    """The admin decides: the repair is completed, or it goes back to the garage."""
    found = repository.get_dispute(db, dispute_id)
    if found is None:
        raise AppError(404, "not_found", "Dispute not found.")
    booking = repository.get(db, found.booking_id, lock=True)  # lock order: booking first
    dispute = repository.get_dispute(db, dispute_id, lock=True)
    if booking is None or dispute is None:
        db.rollback()
        raise AppError(404, "not_found", "Dispute not found.")

    if DisputeStatus(dispute.status) is DisputeStatus.RESOLVED:
        db.rollback()
        if dispute.resolution != resolution.value:
            raise AppError(409, "dispute_resolved", "This dispute was already resolved.")
    else:
        dispute.status = DisputeStatus.RESOLVED.value
        dispute.resolution = resolution.value
        dispute.resolved_by = admin_id
        dispute.resolved_at = now
        dispute.resolution_note = note
        if resolution is DisputeResolution.COMPLETED:
            _require_move(db, BookingStatus(booking.status), BookingStatus.COMPLETED, Actor.ADMIN)
            _complete(
                db, booking, source=CompletionSource.ADMIN, actor_id=admin_id, now=now, note=note
            )
        else:
            _require_move(db, BookingStatus(booking.status), BookingStatus.IN_REPAIR, Actor.ADMIN)
            booking.done_marked_at = None
            _move(db, booking, BookingStatus.IN_REPAIR, Actor.ADMIN, admin_id, note=note)
        audit.record(
            db,
            actor_id=admin_id,
            action=AuditAction.DISPUTE_RESOLVED,
            entity_type=AuditEntity.DISPUTE,
            entity_id=dispute.id,
            details={"booking_id": str(booking.id), "resolution": resolution.value, "note": note},
        )
        db.commit()
    view = _views(db, [booking], now=now, auto_days=auto_days)[0]
    return AdminDisputeView(_dispute(dispute), view)


# --- Automatic confirmation -----------------------------------------------------------------


def settle_overdue(
    db: Session,
    *,
    now: datetime,
    auto_days: int,
    conditions: list[ColumnElement[bool]] | None = None,
) -> int:
    """Complete bookings the customer did not answer within `auto_days`. Returns how many."""
    cutoff = now - timedelta(days=auto_days)
    due = repository.overdue_for_confirmation(db, cutoff=cutoff, conditions=conditions or [])
    for booking in due:
        _complete(db, booking, source=CompletionSource.AUTO, actor_id=None, now=now)
    if due:
        db.commit()
    else:
        db.rollback()  # release the (empty) lock set and end the transaction
    return len(due)


# --- Helpers ------------------------------------------------------------------------------


def _list(
    db: Session,
    scope: list[ColumnElement[bool]],
    statuses: list[BookingStatus] | None,
    limit: int,
    offset: int,
    now: datetime,
    auto_days: int,
) -> tuple[list[BookingView], int]:
    conditions = list(scope)
    if statuses:
        conditions.append(Booking.status.in_([s.value for s in statuses]))
    items, total = repository.list_bookings(db, conditions=conditions, limit=limit, offset=offset)
    return _views(db, items, now=now, auto_days=auto_days), total


def _locked_for_customer(db: Session, customer_id: uuid.UUID, booking_id: uuid.UUID) -> Booking:
    booking = repository.get(db, booking_id, lock=True)
    if booking is None or booking.customer_id != customer_id:
        db.rollback()
        raise _not_found()
    return booking


def _locked_for_garage(
    db: Session, user_id: uuid.UUID, garage_id: uuid.UUID, booking_id: uuid.UUID
) -> Booking:
    _require_member(db, user_id, garage_id)
    booking = repository.get(db, booking_id, lock=True)
    if booking is None or booking.garage_id != garage_id:
        db.rollback()
        raise _not_found()
    return booking


def _require_member(db: Session, user_id: uuid.UUID, garage_id: uuid.UUID) -> None:
    if garages.member_role(db, user_id=user_id, garage_id=garage_id) is None:
        raise AppError(404, "not_found", "Garage not found.")


def _require_move(db: Session, current: BookingStatus, target: BookingStatus, actor: Actor) -> None:
    if not can_move(current, target, actor):
        db.rollback()
        raise AppError(
            409,
            "invalid_state_transition",
            f"A booking that is {current.value} cannot become {target.value}.",
        )


def _move(
    db: Session,
    booking: Booking,
    target: BookingStatus,
    actor: Actor,
    actor_id: uuid.UUID | None,
    *,
    note: str | None,
) -> None:
    repository.add_event(
        db,
        booking_id=booking.id,
        from_status=BookingStatus(booking.status),
        to_status=target,
        actor_id=actor_id,
        actor_role=actor.value,
        note=note,
    )
    booking.status = target.value
    # Tell the side that did not act; an admin's or the system's move concerns both.
    _notify(
        db,
        booking,
        NotificationKind.BOOKING_STATUS,
        customer=actor is not Actor.CUSTOMER,
        garage=actor is not Actor.GARAGE,
        status=target.value,
    )


def _complete(
    db: Session,
    booking: Booking,
    *,
    source: CompletionSource,
    actor_id: uuid.UUID | None,
    now: datetime,
    note: str | None = None,
) -> None:
    actor = {
        CompletionSource.CUSTOMER: Actor.CUSTOMER,
        CompletionSource.AUTO: Actor.SYSTEM,
        CompletionSource.ADMIN: Actor.ADMIN,
    }[source]
    _move(db, booking, BookingStatus.COMPLETED, actor, actor_id, note=note)
    booking.completed_at = now
    booking.completion_source = source.value
    repair_requests.close_request(db, request_id=booking.repair_request_id)


def _notify(
    db: Session,
    booking: Booking,
    kind: NotificationKind,
    *,
    customer: bool = False,
    garage: bool = False,
    **extra: str | bool | int,
) -> None:
    payload = {
        "booking_id": str(booking.id),
        "garage_id": str(booking.garage_id),
        "title": repair_requests.request_title(db, booking.repair_request_id),
        **extra,
    }
    users: list[uuid.UUID] = [booking.customer_id] if customer else []
    if garage:
        users += garages.member_user_ids(db, booking.garage_id)
    notifications.notify(db, users, kind, payload)


def _dispute(d: BookingDispute) -> DisputeView:
    return DisputeView(
        id=d.id,
        booking_id=d.booking_id,
        status=DisputeStatus(d.status),
        reason=d.reason,
        resolution=DisputeResolution(d.resolution) if d.resolution else None,
        resolution_note=d.resolution_note,
        created_at=d.created_at,
        resolved_at=d.resolved_at,
    )


def _views(
    db: Session, bookings: list[Booking], *, now: datetime, auto_days: int
) -> list[BookingView]:
    if not bookings:
        return []
    ids = [b.id for b in bookings]
    requests = repair_requests.requests_by_id(db, [b.repair_request_id for b in bookings])
    quotes = repair_requests.quotations_by_id(db, [b.quotation_id for b in bookings])
    summaries = garages.garage_summaries(db, {b.garage_id for b in bookings})
    events = repository.events_of(db, ids)
    progress = repository.progress_of(db, ids)
    proposals = repository.proposals_of(db, ids)
    disputes = repository.disputes_of(db, ids)
    proposal_ids = [p.id for ps in proposals.values() for p in ps]
    items = repository.proposal_items_of(db, proposal_ids)
    progress_photos = media.photos_of(
        db, OwnerType.PROGRESS_UPDATE, [u.id for us in progress.values() for u in us]
    )
    proposal_photos = media.photos_of(db, OwnerType.ADDITIONAL_WORK, proposal_ids)
    authors = {u.author_id for us in progress.values() for u in us}
    names = accounts.public_names(db, {b.customer_id for b in bookings} | authors)
    reviews = garages.reviews_by_booking(db, ids)

    views = []
    for b in bookings:
        request = requests[b.repair_request_id]
        quote = quotes[b.quotation_id]
        booking_proposals = proposals[b.id]
        approved = sum(p.total for p in booking_proposals if p.status == ProposalStatus.APPROVED)
        price = AgreedPrice(quote.total, approved)
        booking_disputes = disputes[b.id]
        views.append(
            BookingView(
                id=b.id,
                status=BookingStatus(b.status),
                scheduled_for=b.scheduled_for,
                created_at=b.created_at,
                done_marked_at=b.done_marked_at,
                auto_confirm_at=(
                    auto_confirm_at(b.done_marked_at, auto_days)
                    if b.status == BookingStatus.AWAITING_CONFIRMATION
                    else None
                ),
                completed_at=b.completed_at,
                completion_source=(
                    CompletionSource(b.completion_source) if b.completion_source else None
                ),
                request=BookingRequestView(
                    id=request.id,
                    title=request.title,
                    symptoms=request.symptoms,
                    category=request.category,
                    vehicle=request.vehicle,
                    district=request.district,
                    latitude=request.latitude,
                    longitude=request.longitude,
                    address_details=request.address_details,
                ),
                quotation=quote,
                garage=summaries.get(b.garage_id),
                customer_name=names.get(b.customer_id, "Customer"),
                agreed_price=PriceView(price.quotation_total, price.approved_extra, price.total),
                has_pending_proposal=any(
                    p.status == ProposalStatus.PENDING for p in booking_proposals
                ),
                events=[
                    EventView(
                        BookingStatus(e.from_status) if e.from_status else None,
                        BookingStatus(e.to_status),
                        e.actor_role,
                        e.note,
                        e.created_at,
                    )
                    for e in events[b.id]
                ],
                progress=[
                    ProgressView(
                        u.id,
                        u.message,
                        names.get(u.author_id, "Garage"),
                        u.created_at,
                        progress_photos.get(u.id, []),
                    )
                    for u in progress[b.id]
                ],
                proposals=[
                    ProposalView(
                        id=p.id,
                        status=ProposalStatus(p.status),
                        reason=p.reason,
                        items=[
                            ProposalItemView(
                                i.kind,
                                i.description,
                                f"{i.quantity:.2f}",
                                i.unit_price,
                                i.line_total,
                            )
                            for i in items[p.id]
                        ],
                        labor_total=p.labor_total,
                        parts_total=p.parts_total,
                        total=p.total,
                        created_at=p.created_at,
                        decided_at=p.decided_at,
                        decision_note=p.decision_note,
                        photos=proposal_photos.get(p.id, []),
                    )
                    for p in booking_proposals
                ],
                dispute=_dispute(booking_disputes[-1]) if booking_disputes else None,
                review=reviews.get(b.id),
            )
        )
    return views


def _not_found() -> AppError:
    return AppError(404, "not_found", "Booking not found.")
