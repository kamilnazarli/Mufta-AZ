"""Repair request and quotation use cases. The module's public interface.

Authorization (DESIGN.md §4), checked here and not only in routes:
- A customer sees and changes only their own requests. Other requests are
  "not found" (404), so IDs cannot be probed.
- A garage member sees only requests sent to that garage, and acts only for
  garages they belong to. Non-members get 404 for the garage.
- Garages never see the exact address here, only the district and a
  location rounded to about 1 km. The booked garage gets the address
  through the bookings module.

Transactions: each command commits once. `accept_quotation` and
`close_request` are building blocks for the bookings module and do not
commit; the caller commits the whole acceptance at once.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.geo import haversine_km, in_azerbaijan
from app.modules.accounts import service as accounts
from app.modules.garages import service as garages
from app.modules.garages.domain import VerificationStatus
from app.modules.garages.service import CategoryView, GarageSummaryView
from app.modules.media import service as media
from app.modules.media.domain import OwnerType, ProcessedPhoto
from app.modules.media.service import PhotoView
from app.modules.media.storage import Storage, StorageError
from app.modules.notifications import service as notifications
from app.modules.notifications.contact_guard import ContactPlace, refuse_contacts
from app.modules.notifications.domain import NotificationKind
from app.modules.repair_requests import repository
from app.modules.repair_requests.domain import (
    APPOINTMENT_DAYS_AHEAD_MAX,
    ItemInput,
    PriceType,
    QuotationStatus,
    QuoteSort,
    RequestStatus,
    approximate,
    price_items,
    quotation_can_move,
    request_can_move,
)
from app.modules.repair_requests.models import Quotation, QuotationItem, RepairRequest
from app.modules.vehicles import service as vehicles

# --- Views (no ORM objects leave this module) ------------------------------------


@dataclass(frozen=True)
class VehicleBrief:
    id: uuid.UUID
    make: str
    model: str
    year: int
    plate_number: str | None


@dataclass(frozen=True)
class ItemView:
    kind: str
    description: str
    quantity: str
    unit_price: int
    line_total: int


@dataclass(frozen=True)
class QuotationView:
    id: uuid.UUID
    repair_request_id: uuid.UUID
    garage: GarageSummaryView | None
    status: QuotationStatus
    price_type: PriceType
    items: list[ItemView]
    labor_total: int
    parts_total: int
    diagnostic_total: int
    total: int
    estimated_duration_hours: int
    notes: str | None
    appointment_options: list[datetime]
    created_at: datetime
    decided_at: datetime | None
    distance_km: float | None = None
    request_title: str | None = None


@dataclass(frozen=True)
class RequestView:
    """The customer's (and the booked garage's) full view, with the exact address."""

    id: uuid.UUID
    customer_id: uuid.UUID
    status: RequestStatus
    title: str
    symptoms: str
    category: CategoryView | None
    vehicle: VehicleBrief | None
    latitude: float
    longitude: float
    district: str
    address_details: str | None
    recipients: list[GarageSummaryView]
    live_quote_count: int
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None
    photos: list[PhotoView]


@dataclass(frozen=True)
class GarageRequestView:
    """What a garage the request was sent to sees: no exact address, no contacts."""

    id: uuid.UUID
    status: RequestStatus
    title: str
    symptoms: str
    category: CategoryView | None
    vehicle: VehicleBrief | None
    customer_name: str
    approximate_latitude: float
    approximate_longitude: float
    district: str
    distance_km: float | None
    created_at: datetime
    my_quotation: QuotationView | None
    # Only while the request is open, or for the booked garage (DESIGN.md §9).
    photos: list[PhotoView]


@dataclass(frozen=True)
class NewRequest:
    vehicle_id: uuid.UUID
    service_category_id: uuid.UUID
    title: str
    symptoms: str
    latitude: float
    longitude: float
    district: str
    address_details: str | None
    garage_ids: list[uuid.UUID]


@dataclass(frozen=True)
class NewQuotation:
    price_type: PriceType
    items: list[ItemInput]
    estimated_duration_hours: int
    notes: str | None
    appointment_options: list[datetime]


@dataclass(frozen=True)
class AcceptResult:
    """Outcome of accepting a quote, for the bookings module."""

    repair_request_id: uuid.UUID
    quotation_id: uuid.UUID
    garage_id: uuid.UUID
    customer_id: uuid.UUID
    scheduled_for: datetime | None
    newly_accepted: bool


# --- Customer: choosing garages and creating requests ------------------------------


ELIGIBLE_LIST_LIMIT = 30


def list_eligible_garages(
    db: Session, *, category_id: uuid.UUID, lat: float, lon: float
) -> list[garages.EligibleGarageView]:
    """Garages the customer may send a request to, nearest first (rule-based, §8)."""
    _check_location(lat, lon)
    if garages.get_active_category(db, category_id) is None:
        raise AppError(422, "invalid_category", "Choose one of the listed service categories.")
    return garages.eligible_garages(
        db, category_id=category_id, lat=lat, lon=lon, limit=ELIGIBLE_LIST_LIMIT
    )


def create_request(
    db: Session, *, customer_id: uuid.UUID, data: NewRequest, max_recipients: int
) -> RequestView:
    _check_location(data.latitude, data.longitude)
    # The exact address is not checked: only the booked garage sees it, and it is an address.
    texts = [data.title, data.symptoms]
    refuse_contacts(db, actor_id=customer_id, place=ContactPlace.REQUEST, texts=texts)
    try:
        vehicles.get_vehicle(db, owner_id=customer_id, vehicle_id=data.vehicle_id)
    except AppError:
        raise AppError(422, "invalid_vehicle", "Choose one of your vehicles.") from None
    if garages.get_active_category(db, data.service_category_id) is None:
        raise AppError(422, "invalid_category", "Choose one of the listed service categories.")

    chosen = list(dict.fromkeys(data.garage_ids))  # drop duplicates, keep order
    if not chosen:
        raise AppError(422, "no_garages", "Choose at least one garage.")
    if len(chosen) > max_recipients:
        raise AppError(
            422,
            "too_many_garages",
            f"You can send a request to at most {max_recipients} garages.",
        )
    eligible = {
        e.garage.id
        for e in garages.eligible_garages(
            db,
            category_id=data.service_category_id,
            lat=data.latitude,
            lon=data.longitude,
            garage_ids=chosen,
        )
    }
    if any(garage_id not in eligible for garage_id in chosen):
        raise AppError(
            422,
            "garage_not_eligible",
            "One of the chosen garages cannot take this request. Refresh the list and try again.",
        )

    request = RepairRequest(
        customer_id=customer_id,
        vehicle_id=data.vehicle_id,
        service_category_id=data.service_category_id,
        title=data.title,
        symptoms=data.symptoms,
        latitude=_coordinate(data.latitude),
        longitude=_coordinate(data.longitude),
        district=data.district,
        address_details=data.address_details,
        status=RequestStatus.OPEN.value,
    )
    db.add(request)
    db.flush()
    repository.add_recipients(db, request.id, chosen)
    for garage_id in chosen:
        notifications.notify(
            db,
            garages.member_user_ids(db, garage_id),
            NotificationKind.REQUEST_RECEIVED,
            {"request_id": str(request.id), "garage_id": str(garage_id), "title": request.title},
        )
    db.commit()
    return _request_views(db, [request])[0]


def list_my_requests(
    db: Session,
    *,
    customer_id: uuid.UUID,
    statuses: list[RequestStatus] | None,
    limit: int,
    offset: int,
) -> tuple[list[RequestView], int]:
    items, total = repository.list_for_customer(
        db, customer_id, statuses=_values(statuses), limit=limit, offset=offset
    )
    return _request_views(db, items), total


def get_my_request(db: Session, *, customer_id: uuid.UUID, request_id: uuid.UUID) -> RequestView:
    return _request_views(db, [_owned(db, customer_id, request_id)])[0]


def cancel_request(
    db: Session, *, customer_id: uuid.UUID, request_id: uuid.UUID, now: datetime
) -> RequestView:
    """Cancel before an offer is accepted (owner decision). Safe to repeat."""
    request = _owned(db, customer_id, request_id, lock=True)
    status = RequestStatus(request.status)
    if status is not RequestStatus.CANCELLED:
        if not request_can_move(status, RequestStatus.CANCELLED):
            db.rollback()
            raise AppError(
                409,
                "invalid_state_transition",
                "This request can no longer be cancelled: an offer was already accepted.",
            )
        request.status = RequestStatus.CANCELLED.value
        request.cancelled_at = now
        repository.close_other_quotes(db, request.id, keep=None, now=now)
        db.commit()
    return _request_views(db, [request])[0]


EDITABLE_FIELDS = frozenset({"title", "symptoms", "address_details"})


def update_request(
    db: Session, *, customer_id: uuid.UUID, request_id: uuid.UUID, changes: dict[str, str | None]
) -> RequestView:
    """Edit the text of a request (owner decision 2026-12-15).

    Only the title, description and exact address, and only while the request
    is open and no garage has sent an offer: garages must never quote on text
    that changes afterwards. The request row lock serializes this with
    `submit_quotation`, which takes the same lock.
    """
    unknown = set(changes) - EDITABLE_FIELDS
    if unknown:
        raise AppError(422, "validation_error", "These fields cannot be changed.")
    texts = [changes.get("title"), changes.get("symptoms")]  # not the exact address
    refuse_contacts(db, actor_id=customer_id, place=ContactPlace.REQUEST, texts=texts)
    request = _owned(db, customer_id, request_id, lock=True)
    if request.status != RequestStatus.OPEN:
        db.rollback()
        raise AppError(409, "invalid_state_transition", "Only an open request can be edited.")
    if repository.has_any_quote(db, request.id):
        db.rollback()
        raise AppError(
            409, "request_has_offers", "A garage already sent an offer, so the request is fixed."
        )
    for name, value in changes.items():
        setattr(request, name, value)
    db.commit()
    return _request_views(db, [request])[0]


def list_quotations_for_customer(
    db: Session, *, customer_id: uuid.UUID, request_id: uuid.UUID, sort: QuoteSort
) -> list[QuotationView]:
    """Quotes to compare. Withdrawn quotes are hidden. Every sort uses visible fields only."""
    request = _owned(db, customer_id, request_id)
    quotes = repository.quotations_of_request(db, request.id, statuses=repository.SHOWN_TO_CUSTOMER)
    views = _quotation_views(db, quotes, origin=(float(request.latitude), float(request.longitude)))
    return _sorted(views, sort)


# --- Garage: feed, quoting, withdrawing ------------------------------------------------


def garage_feed(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    statuses: list[RequestStatus] | None,
    limit: int,
    offset: int,
) -> tuple[list[GarageRequestView], int]:
    garage = _require_member(db, user_id, garage_id)
    items, total = repository.list_for_garage(
        db, garage_id, statuses=_values(statuses), limit=limit, offset=offset
    )
    return _garage_request_views(db, garage, items), total


def garage_request(
    db: Session, *, user_id: uuid.UUID, garage_id: uuid.UUID, request_id: uuid.UUID
) -> GarageRequestView:
    garage = _require_member(db, user_id, garage_id)
    request = repository.get_request(db, request_id)
    if request is None or not repository.is_recipient(db, request_id, garage_id):
        raise _request_not_found()
    return _garage_request_views(db, garage, [request])[0]


def submit_quotation(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    request_id: uuid.UUID,
    data: NewQuotation,
    now: datetime,
) -> QuotationView:
    garage = _require_member(db, user_id, garage_id)
    texts = [data.notes, *(i.description for i in data.items)]
    refuse_contacts(db, actor_id=user_id, place=ContactPlace.QUOTE, texts=texts)
    _check_appointments(data.appointment_options, now)
    priced, totals = price_items(data.items)
    if totals.total <= 0:
        raise AppError(422, "total_not_positive", "The offer total must be more than 0 AZN.")

    request = repository.get_request(db, request_id, lock=True)  # lock order: request first
    if request is None or not repository.is_recipient(db, request_id, garage_id):
        db.rollback()
        raise _request_not_found()
    if RequestStatus(request.status) is not RequestStatus.OPEN:
        db.rollback()
        raise AppError(409, "request_not_open", "This request no longer accepts offers.")
    if repository.live_quote_of_garage(db, request_id, garage_id) is not None:
        db.rollback()
        raise AppError(
            409,
            "quotation_exists",
            "Your garage already has an offer on this request. Withdraw it to send a new one.",
        )
    still_eligible = garages.eligible_garages(
        db,
        category_id=request.service_category_id,
        lat=float(request.latitude),
        lon=float(request.longitude),
        garage_ids=[garage_id],
    )
    if not still_eligible:
        db.rollback()
        raise AppError(
            409,
            "garage_not_eligible",
            "Your garage cannot send offers for this request (check verification, "
            "services, service radius and whether it is accepting new requests).",
        )

    quote = Quotation(
        repair_request_id=request_id,
        garage_id=garage.id,
        submitted_by=user_id,
        status=QuotationStatus.SUBMITTED.value,
        price_type=data.price_type.value,
        labor_total=totals.labor,
        parts_total=totals.parts,
        diagnostic_total=totals.diagnostic,
        total=totals.total,
        estimated_duration_hours=data.estimated_duration_hours,
        notes=data.notes,
        appointment_options=sorted(data.appointment_options),
    )
    db.add(quote)
    db.flush()
    for position, item in enumerate(priced):
        db.add(
            QuotationItem(
                quotation_id=quote.id,
                position=position,
                kind=item.kind.value,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
            )
        )
    notifications.notify(
        db,
        [request.customer_id],
        NotificationKind.OFFER_RECEIVED,
        {"request_id": str(request_id), "title": request.title, "garage_name": garage.name},
    )
    try:
        db.commit()
    except IntegrityError:
        # Backstop for the partial unique index (a concurrent duplicate submit).
        db.rollback()
        raise AppError(
            409, "quotation_exists", "Your garage already has an offer on this request."
        ) from None
    return _quotation_views(db, [quote], origin=None)[0]


def withdraw_quotation(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    quotation_id: uuid.UUID,
    now: datetime,
) -> QuotationView:
    """Withdraw a submitted quote while the request is open. Safe to repeat."""
    _require_member(db, user_id, garage_id)
    quote = repository.get_quotation(db, quotation_id)
    if quote is None or quote.garage_id != garage_id:
        raise _quotation_not_found()
    repository.get_request(db, quote.repair_request_id, lock=True)  # lock order: request first
    quote = repository.get_quotation(db, quotation_id, lock=True)
    if quote is None:  # quotes are never deleted; defensive only
        db.rollback()
        raise _quotation_not_found()
    status = QuotationStatus(quote.status)
    if status is not QuotationStatus.WITHDRAWN:
        if not quotation_can_move(status, QuotationStatus.WITHDRAWN):
            db.rollback()
            raise AppError(
                409,
                "invalid_state_transition",
                "This offer can no longer be withdrawn.",
            )
        quote.status = QuotationStatus.WITHDRAWN.value
        quote.decided_at = now
        db.commit()
    return _quotation_views(db, [quote], origin=None)[0]


def list_garage_quotations(
    db: Session, *, user_id: uuid.UUID, garage_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[QuotationView], int]:
    _require_member(db, user_id, garage_id)
    quotes, total = repository.list_for_garage_quotes(db, garage_id, limit=limit, offset=offset)
    requests = repository.requests_by_id(db, {q.repair_request_id for q in quotes})
    views = _quotation_views(db, quotes, origin=None)
    titled = [replace(v, request_title=requests[v.repair_request_id].title) for v in views]
    return titled, total


# --- Building blocks for the bookings module (no commit) ---------------------------


def accept_quotation(
    db: Session,
    *,
    customer_id: uuid.UUID,
    request_id: uuid.UUID,
    quotation_id: uuid.UUID,
    appointment: datetime | None,
    now: datetime,
) -> AcceptResult:
    """Accept one quote: lock, check, accept, close the others, mark the request BOOKED.

    Does not commit: the bookings module creates the booking in the same
    transaction. Accepting the same quote again returns `newly_accepted=False`;
    accepting a different quote after one was accepted is a 409.
    """
    request = _owned(db, customer_id, request_id, lock=True)
    quote = repository.get_quotation(db, quotation_id, lock=True)
    if quote is None or quote.repair_request_id != request.id:
        raise _quotation_not_found()
    quote_status = QuotationStatus(quote.status)
    request_status = RequestStatus(request.status)

    if quote_status is QuotationStatus.ACCEPTED:
        return _accept_result(request, quote, newly_accepted=False)
    if request_status is not RequestStatus.OPEN:
        if request_status in (RequestStatus.BOOKED, RequestStatus.CLOSED):
            raise AppError(
                409,
                "quote_already_accepted",
                "Another offer was already accepted for this request.",
            )
        raise AppError(409, "request_not_open", "This request is no longer open.")
    if quote_status is not QuotationStatus.SUBMITTED:
        raise AppError(409, "quotation_not_available", "This offer is no longer available.")
    # A suspended garage takes no new bookings, so its earlier offers cannot be
    # accepted (owner decision D-22, 2026-12-16). Paused garages still can.
    garage = garages.garage_summaries(db, [quote.garage_id]).get(quote.garage_id)
    if garage is None or garage.verification_status is VerificationStatus.SUSPENDED:
        raise AppError(
            409,
            "garage_suspended",
            "This garage is suspended on Mufta.az and cannot take new bookings.",
        )
    if appointment is not None and appointment not in quote.appointment_options:
        raise AppError(422, "invalid_appointment", "Choose one of the times the garage offered.")

    quote.status = QuotationStatus.ACCEPTED.value
    quote.decided_at = now
    repository.close_other_quotes(db, request.id, keep=quote.id, now=now)
    request.status = RequestStatus.BOOKED.value
    db.flush()
    return AcceptResult(
        repair_request_id=request.id,
        quotation_id=quote.id,
        garage_id=quote.garage_id,
        customer_id=request.customer_id,
        scheduled_for=appointment,
        newly_accepted=True,
    )


def request_title(db: Session, request_id: uuid.UUID) -> str:
    """The request's title, for notification text."""
    request = repository.get_request(db, request_id)
    return request.title if request is not None else ""


def close_request(db: Session, *, request_id: uuid.UUID) -> None:
    """BOOKED -> CLOSED when the booking completes. Does not commit. Safe to repeat."""
    request = repository.get_request(db, request_id, lock=True)
    if request is None:
        return
    status = RequestStatus(request.status)
    if status is RequestStatus.BOOKED:
        request.status = RequestStatus.CLOSED.value


def open_requests_by_category(db: Session) -> dict[uuid.UUID, int]:
    """How many OPEN requests each service category has (categories with none are left out).

    The admin category screen uses it: hiding a category would leave its open
    requests unable to receive offers (DESIGN.md §8 eligibility needs an active category).
    """
    return repository.open_counts_by_category(db)


def requests_by_id(db: Session, request_ids: list[uuid.UUID]) -> dict[uuid.UUID, RequestView]:
    """Full request views (with the exact address). The caller authorizes access."""
    found = repository.requests_by_id(db, request_ids)
    return {v.id: v for v in _request_views(db, list(found.values()))}


def quotations_by_id(db: Session, quotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, QuotationView]:
    """Quotation views. The caller authorizes access."""
    quotes = [q for q in (repository.get_quotation(db, i) for i in quotation_ids) if q is not None]
    return {v.id: v for v in _quotation_views(db, quotes, origin=None)}


# --- Helpers -----------------------------------------------------------------------


# --- Photos (DESIGN.md §9, D-20) -------------------------------------------------------


def add_request_photo(
    db: Session,
    storage: Storage,
    *,
    customer_id: uuid.UUID,
    request_id: uuid.UUID,
    photo: ProcessedPhoto,
    max_photos: int,
) -> PhotoView:
    """Add a photo the customer uploaded (already checked and cleaned).

    Same rule as editing the request (owner decision 2026-12-15, confirmed
    for photos 2026-12-18): only while it is open and no garage has sent an
    offer, so garages never quote on a request that changes afterwards. The
    request row lock serializes this with `submit_quotation`.
    """
    request = _owned(db, customer_id, request_id, lock=True)
    _require_changeable(db, request)
    if media.count_photos(db, OwnerType.REPAIR_REQUEST, request.id) >= max_photos:
        db.rollback()
        raise AppError(422, "too_many_photos", f"A request can have at most {max_photos} photos.")
    try:
        view, key = media.store_photo(
            db,
            storage,
            owner_type=OwnerType.REPAIR_REQUEST,
            owner_id=request.id,
            uploaded_by=customer_id,
            photo=photo,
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


def remove_request_photo(
    db: Session,
    storage: Storage,
    *,
    customer_id: uuid.UUID,
    request_id: uuid.UUID,
    attachment_id: uuid.UUID,
) -> None:
    """Remove one of the request's photos, under the same rule as adding."""
    request = _owned(db, customer_id, request_id, lock=True)
    _require_changeable(db, request)
    key = media.remove_photo(
        db, owner_type=OwnerType.REPAIR_REQUEST, owner_id=request.id, attachment_id=attachment_id
    )
    if key is None:
        db.rollback()
        raise AppError(404, "not_found", "Photo not found.")
    db.commit()
    media.discard_file(storage, key)


def can_view_request_photos(
    db: Session, *, user_id: uuid.UUID, is_admin: bool, request_id: uuid.UUID
) -> bool:
    """Who may open a request's photos (DESIGN.md §9): the customer, staff of
    the garages it was sent to while it is open, staff of the booked garage,
    and admins."""
    if is_admin:
        return True
    request = repository.get_request(db, request_id)
    if request is None:
        return False
    if request.customer_id == user_id:
        return True
    for garage_id in garages.member_garage_ids(db, user_id):
        if not repository.is_recipient(db, request_id, garage_id):
            continue
        if RequestStatus(request.status) is RequestStatus.OPEN:
            return True
        quote = repository.garage_quotes_for_requests(db, garage_id, [request_id]).get(request_id)
        if quote is not None and QuotationStatus(quote.status) is QuotationStatus.ACCEPTED:
            return True
    return False


def _require_changeable(db: Session, request: RepairRequest) -> None:
    """Open and no offer yet; rolls back (releasing the lock) otherwise."""
    if request.status != RequestStatus.OPEN:
        db.rollback()
        raise AppError(
            409, "invalid_state_transition", "Photos can only be changed on an open request."
        )
    if repository.has_any_quote(db, request.id):
        db.rollback()
        raise AppError(
            409, "request_has_offers", "A garage already sent an offer, so the request is fixed."
        )


def _garage_sees_photos(request: RepairRequest, my_quote: QuotationView | None) -> bool:
    if RequestStatus(request.status) is RequestStatus.OPEN:
        return True
    return my_quote is not None and my_quote.status is QuotationStatus.ACCEPTED


def _owned(
    db: Session, customer_id: uuid.UUID, request_id: uuid.UUID, *, lock: bool = False
) -> RepairRequest:
    request = repository.get_request(db, request_id, lock=lock)
    if request is None or request.customer_id != customer_id:
        if lock:
            db.rollback()
        raise _request_not_found()
    return request


def _require_member(db: Session, user_id: uuid.UUID, garage_id: uuid.UUID) -> GarageSummaryView:
    if garages.member_role(db, user_id=user_id, garage_id=garage_id) is None:
        raise AppError(404, "not_found", "Garage not found.")
    return garages.garage_summaries(db, [garage_id])[garage_id]


def _check_location(lat: float, lon: float) -> None:
    if not in_azerbaijan(lat, lon):
        raise AppError(422, "location_outside_azerbaijan", "Choose a location in Azerbaijan.")


def _check_appointments(options: list[datetime], now: datetime) -> None:
    latest = now + timedelta(days=APPOINTMENT_DAYS_AHEAD_MAX)
    for option in options:
        if option <= now or option > latest:
            raise AppError(
                422,
                "invalid_appointment",
                f"Offer times must be in the next {APPOINTMENT_DAYS_AHEAD_MAX} days.",
            )
    if len(set(options)) != len(options):
        raise AppError(422, "invalid_appointment", "Offer each time only once.")


def _coordinate(value: float) -> Decimal:
    return Decimal(str(round(value, 6)))


def _values(statuses: list[RequestStatus] | None) -> list[str] | None:
    return [s.value for s in statuses] if statuses else None


def _vehicle_briefs(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, VehicleBrief]:
    return {
        v.id: VehicleBrief(v.id, v.make, v.model, v.year, v.plate_number)
        for v in vehicles.vehicles_by_id(db, ids).values()
    }


def _request_views(db: Session, requests: list[RepairRequest]) -> list[RequestView]:
    if not requests:
        return []
    ids = [r.id for r in requests]
    recipients = repository.recipients_of(db, ids)
    summaries = garages.garage_summaries(db, {g for gs in recipients.values() for g in gs})
    categories = garages.categories_by_id(db, {r.service_category_id for r in requests})
    vehicle_map = _vehicle_briefs(db, list({r.vehicle_id for r in requests}))
    counts = repository.live_quote_counts(db, ids)
    photos = media.photos_of(db, OwnerType.REPAIR_REQUEST, ids)
    return [
        RequestView(
            id=r.id,
            customer_id=r.customer_id,
            status=RequestStatus(r.status),
            title=r.title,
            symptoms=r.symptoms,
            category=categories.get(r.service_category_id),
            vehicle=vehicle_map.get(r.vehicle_id),
            latitude=float(r.latitude),
            longitude=float(r.longitude),
            district=r.district,
            address_details=r.address_details,
            recipients=[summaries[g] for g in recipients[r.id] if g in summaries],
            live_quote_count=counts.get(r.id, 0),
            created_at=r.created_at,
            updated_at=r.updated_at,
            cancelled_at=r.cancelled_at,
            photos=photos.get(r.id, []),
        )
        for r in requests
    ]


def _garage_request_views(
    db: Session, garage: GarageSummaryView, requests: list[RepairRequest]
) -> list[GarageRequestView]:
    if not requests:
        return []
    ids = [r.id for r in requests]
    categories = garages.categories_by_id(db, {r.service_category_id for r in requests})
    vehicle_map = _vehicle_briefs(db, list({r.vehicle_id for r in requests}))
    names = accounts.public_names(db, {r.customer_id for r in requests})
    my_quotes = repository.garage_quotes_for_requests(db, garage.id, ids)
    quote_views = {
        v.repair_request_id: v for v in _quotation_views(db, list(my_quotes.values()), origin=None)
    }
    photos = media.photos_of(db, OwnerType.REPAIR_REQUEST, ids)
    return [
        GarageRequestView(
            id=r.id,
            status=RequestStatus(r.status),
            title=r.title,
            symptoms=r.symptoms,
            category=categories.get(r.service_category_id),
            vehicle=_without_plate(vehicle_map.get(r.vehicle_id)),
            customer_name=names.get(r.customer_id, "Customer"),
            approximate_latitude=approximate(float(r.latitude)),
            approximate_longitude=approximate(float(r.longitude)),
            district=r.district,
            distance_km=_distance(garage, r),
            created_at=r.created_at,
            my_quotation=quote_views.get(r.id),
            photos=photos.get(r.id, []) if _garage_sees_photos(r, quote_views.get(r.id)) else [],
        )
        for r in requests
    ]


def _distance(garage: GarageSummaryView, request: RepairRequest) -> float:
    lat, lon = float(request.latitude), float(request.longitude)
    return round(haversine_km(garage.latitude, garage.longitude, lat, lon), 1)


def _without_plate(vehicle: VehicleBrief | None) -> VehicleBrief | None:
    """Garages that are not booked do not need the plate number."""
    if vehicle is None:
        return None
    return VehicleBrief(vehicle.id, vehicle.make, vehicle.model, vehicle.year, None)


def _quotation_views(
    db: Session, quotes: list[Quotation], *, origin: tuple[float, float] | None
) -> list[QuotationView]:
    if not quotes:
        return []
    items = repository.items_of(db, [q.id for q in quotes])
    summaries = garages.garage_summaries(db, {q.garage_id for q in quotes})
    views = []
    for q in quotes:
        garage = summaries.get(q.garage_id)
        distance = None
        if origin is not None and garage is not None:
            distance = round(haversine_km(*origin, garage.latitude, garage.longitude), 1)
        views.append(
            QuotationView(
                id=q.id,
                repair_request_id=q.repair_request_id,
                garage=garage,
                status=QuotationStatus(q.status),
                price_type=PriceType(q.price_type),
                items=[
                    ItemView(i.kind, i.description, f"{i.quantity:.2f}", i.unit_price, i.line_total)
                    for i in items[q.id]
                ],
                labor_total=q.labor_total,
                parts_total=q.parts_total,
                diagnostic_total=q.diagnostic_total,
                total=q.total,
                estimated_duration_hours=q.estimated_duration_hours,
                notes=q.notes,
                appointment_options=list(q.appointment_options),
                created_at=q.created_at,
                decided_at=q.decided_at,
                distance_km=distance,
            )
        )
    return views


def _sorted(views: list[QuotationView], sort: QuoteSort) -> list[QuotationView]:
    def key(v: QuotationView) -> tuple[float, int, str]:
        if sort is QuoteSort.DURATION:
            primary = float(v.estimated_duration_hours)
        elif sort is QuoteSort.DISTANCE:
            primary = v.distance_km if v.distance_km is not None else float("inf")
        elif sort is QuoteSort.RATING:
            rating = v.garage.rating.average if v.garage else None
            primary = -rating if rating is not None else float("inf")
        else:
            primary = float(v.total)
        return (primary, v.total, str(v.id))

    return sorted(views, key=key)


def _accept_result(
    request: RepairRequest, quote: Quotation, *, newly_accepted: bool
) -> AcceptResult:
    return AcceptResult(
        repair_request_id=request.id,
        quotation_id=quote.id,
        garage_id=quote.garage_id,
        customer_id=request.customer_id,
        scheduled_for=None,
        newly_accepted=newly_accepted,
    )


def _request_not_found() -> AppError:
    return AppError(404, "not_found", "Repair request not found.")


def _quotation_not_found() -> AppError:
    return AppError(404, "not_found", "Offer not found.")
