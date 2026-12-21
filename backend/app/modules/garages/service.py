"""Garage use cases. This is the module's public interface for other modules.

Visibility: verified real garages are public; demo garages are public only
while demo data is enabled (`include_demo`). A garage that is not visible
behaves as if it does not exist (404).

Answering a question needs a membership of that garage; for anyone else the
question is "not found", so garage IDs and question IDs cannot be probed.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.geo import in_azerbaijan
from app.modules.accounts import service as accounts
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity
from app.modules.garages import repository
from app.modules.garages.domain import (
    MembershipRole,
    OpeningSlot,
    SortOrder,
    VerificationStatus,
    is_open_at,
)
from app.modules.garages.models import (
    Garage,
    GarageQuestion,
    GarageReview,
    GarageWorkingHours,
    ServiceCategory,
)
from app.modules.garages.repository import GarageRow, ListQuery
from app.modules.media import service as media
from app.modules.media.domain import OwnerType
from app.modules.notifications.contact_guard import ContactPlace, refuse_contacts

# --- Views (no ORM objects leave this module) ---------------------------------


@dataclass(frozen=True)
class CategoryView:
    id: uuid.UUID
    code: str
    name_en: str
    name_az: str


@dataclass(frozen=True)
class PhotoView:
    url: str
    alt: str


@dataclass(frozen=True)
class RatingView:
    average: float | None
    count: int


@dataclass(frozen=True)
class CityView:
    city: str
    garage_count: int


@dataclass(frozen=True)
class GarageCardView:
    id: uuid.UUID
    slug: str
    name: str
    address_line: str
    city: str
    district: str | None
    latitude: float
    longitude: float
    is_demo: bool
    is_verified: bool
    cover_photo: PhotoView | None
    rating: RatingView
    distance_km: float | None
    services: list[CategoryView]
    starting_price: int | None  # qəpik
    is_open_now: bool | None


@dataclass(frozen=True)
class ServicePriceView:
    category: CategoryView
    starting_price: int | None  # qəpik; None = price on request


@dataclass(frozen=True)
class HoursView:
    weekday: int
    opens_at: time
    closes_at: time


@dataclass(frozen=True)
class GarageProfileView(GarageCardView):
    description: str | None
    is_accepting_requests: bool
    photos: list[PhotoView] = field(default_factory=list)
    service_prices: list[ServicePriceView] = field(default_factory=list)
    working_hours: list[HoursView] = field(default_factory=list)
    rating_breakdown: dict[int, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ReviewView:
    id: uuid.UUID
    rating: int
    comment: str | None
    author_name: str
    is_demo: bool
    created_at: datetime
    hidden: bool = False


@dataclass(frozen=True)
class AdminReviewView:
    id: uuid.UUID
    garage_name: str
    garage_slug: str
    rating: int
    comment: str | None
    author_name: str
    is_demo: bool
    created_at: datetime
    hidden_at: datetime | None
    hidden_reason: str | None


@dataclass(frozen=True)
class QuestionView:
    id: uuid.UUID
    question: str
    author_name: str
    created_at: datetime
    answer: str | None
    answered_at: datetime | None


@dataclass(frozen=True)
class MembershipView:
    garage_id: uuid.UUID
    slug: str
    name: str
    role: str


@dataclass(frozen=True)
class GarageFilters:
    """Validated listing input (the API layer checks types and ranges)."""

    q: str | None = None
    city: str | None = None
    category: str | None = None
    min_rating: float | None = None
    sort: SortOrder = SortOrder.RATING
    origin: tuple[float, float] | None = None


# --- Catalogue -----------------------------------------------------------------


def list_categories(db: Session) -> list[CategoryView]:
    return [_category(c) for c in repository.list_categories(db)]


def list_cities(db: Session, *, include_demo: bool) -> list[CityView]:
    return [CityView(city, n) for city, n in repository.list_cities(db, include_demo=include_demo)]


def list_garages(
    db: Session,
    *,
    filters: GarageFilters,
    include_demo: bool,
    now: datetime,
    limit: int,
    offset: int,
) -> tuple[list[GarageCardView], int]:
    _check_origin(filters.origin)
    if filters.sort is SortOrder.DISTANCE and filters.origin is None:
        raise AppError(422, "location_required", "Share or pick a location to sort by distance.")
    if filters.category is not None and not repository.category_exists(db, filters.category):
        raise AppError(422, "unknown_category", "Unknown service category.")
    query = ListQuery(
        include_demo=include_demo,
        q=filters.q,
        city=filters.city,
        category_code=filters.category,
        min_rating=filters.min_rating,
        sort=filters.sort,
        origin=filters.origin,
    )
    rows, total = repository.list_garages(db, query, limit=limit, offset=offset)
    return _cards(db, rows, now), total


def get_profile(
    db: Session,
    *,
    slug: str,
    include_demo: bool,
    now: datetime,
    origin: tuple[float, float] | None = None,
) -> GarageProfileView:
    _check_origin(origin)
    row = repository.get_row_by_slug(db, ListQuery(include_demo=include_demo, origin=origin), slug)
    if row is None:
        raise _garage_not_found()
    garage = row.garage
    services = repository.services_of(db, [garage.id])
    photos = _photos(db, [garage])[garage.id]
    hours = repository.hours_of(db, [garage.id])
    card = _card(row, services=[s for _, s, _ in services], photos=photos, hours=hours, now=now)
    breakdown = repository.rating_breakdown(db, garage.id)
    return GarageProfileView(
        **{name: getattr(card, name) for name in GarageCardView.__dataclass_fields__},
        description=garage.description,
        is_accepting_requests=garage.is_accepting_requests,
        photos=photos,
        service_prices=[ServicePriceView(_category(c), price) for _, c, price in services],
        working_hours=[HoursView(h.weekday, h.opens_at, h.closes_at) for h in hours],
        rating_breakdown={stars: breakdown.get(stars, 0) for stars in range(1, 6)},
    )


# --- Reviews and questions ---------------------------------------------------------


def list_reviews(
    db: Session, *, slug: str, include_demo: bool, limit: int, offset: int
) -> tuple[list[ReviewView], int]:
    garage = _visible_by_slug(db, slug, include_demo)
    reviews, total = repository.list_reviews(db, garage.id, limit=limit, offset=offset)
    names = accounts.public_names(db, (r.author_id for r in reviews if r.author_id))
    return [_review(r, names) for r in reviews], total


def add_booking_review(
    db: Session,
    *,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    author_id: uuid.UUID,
    rating: int,
    comment: str | None,
) -> None:
    """Add the customer's review of a completed booking (not committed).

    Only the bookings module calls this, after checking that the booking is
    the author's and is completed; it owns the transaction. The unique
    `booking_id` keeps it to one review per booking.
    """
    db.add(
        GarageReview(
            garage_id=garage_id,
            booking_id=booking_id,
            author_id=author_id,
            rating=rating,
            comment=comment,
        )
    )
    db.flush()


def reviews_by_booking(
    db: Session, booking_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, ReviewView]:
    """The review of each booking that has one."""
    reviews = repository.reviews_by_booking(db, booking_ids)
    names = accounts.public_names(db, (r.author_id for r in reviews.values() if r.author_id))
    return {booking_id: _review(r, names) for booking_id, r in reviews.items()}


# --- Review moderation (admin) -----------------------------------------------


def list_reviews_for_admin(
    db: Session, *, hidden: bool, limit: int, offset: int
) -> tuple[list[AdminReviewView], int]:
    rows, total = repository.list_all_reviews(db, hidden=hidden, limit=limit, offset=offset)
    names = accounts.public_names(db, (r.author_id for r, _ in rows if r.author_id))
    return [_admin_review(r, g, names) for r, g in rows], total


def set_review_hidden(
    db: Session,
    *,
    admin_id: uuid.UUID,
    review_id: uuid.UUID,
    reason: str | None,
    now: datetime,
) -> AdminReviewView:
    """Hide a review (with a reason) or, with `reason=None`, show it again.

    Hiding an already hidden review keeps the first decision, so a repeated
    click is safe. A hidden review leaves the public list and the rating.
    """
    review = repository.get_review(db, review_id, lock=True)
    if review is None:
        db.rollback()
        raise AppError(404, "not_found", "Review not found.")
    if reason is None and review.hidden_at is not None:
        review.hidden_at = review.hidden_by_id = review.hidden_reason = None
        _audit_review(db, admin_id, review, AuditAction.REVIEW_SHOWN, {})
    elif reason is not None and review.hidden_at is None:
        review.hidden_at, review.hidden_by_id, review.hidden_reason = now, admin_id, reason
        _audit_review(db, admin_id, review, AuditAction.REVIEW_HIDDEN, {"reason": reason})
    db.commit()
    garage = db.get_one(Garage, review.garage_id)  # NOT NULL foreign key
    names = accounts.public_names(db, [review.author_id] if review.author_id else [])
    return _admin_review(review, garage, names)


def _audit_review(
    db: Session,
    admin_id: uuid.UUID,
    review: GarageReview,
    action: AuditAction,
    details: dict[str, str],
) -> None:
    audit.record(
        db,
        actor_id=admin_id,
        action=action,
        entity_type=AuditEntity.REVIEW,
        entity_id=review.id,
        details={"garage_id": str(review.garage_id), **details},
    )


def list_questions(
    db: Session, *, slug: str, include_demo: bool, limit: int, offset: int
) -> tuple[list[QuestionView], int]:
    garage = _visible_by_slug(db, slug, include_demo)
    questions, total = repository.list_questions(db, garage.id, limit=limit, offset=offset)
    names = accounts.public_names(db, (q.author_id for q in questions))
    return [_question(q, names) for q in questions], total


def ask_question(
    db: Session, *, slug: str, include_demo: bool, author_id: uuid.UUID, text: str
) -> QuestionView:
    garage = _visible_by_slug(db, slug, include_demo)
    refuse_contacts(db, actor_id=author_id, place=ContactPlace.QUESTION, texts=[text])
    question = GarageQuestion(garage_id=garage.id, author_id=author_id, question=text)
    db.add(question)
    db.commit()
    db.refresh(question)
    return _question(question, accounts.public_names(db, [author_id]))


def answer_question(
    db: Session,
    *,
    slug: str,
    question_id: uuid.UUID,
    user_id: uuid.UUID,
    text: str,
    now: datetime,
) -> QuestionView:
    """Answer (or correct the answer to) a question about the user's own garage."""
    garage = repository.get_by_slug(db, slug)
    if garage is None or repository.membership_role(db, user_id, garage.id) is None:
        raise _question_not_found()
    refuse_contacts(db, actor_id=user_id, place=ContactPlace.ANSWER, texts=[text])
    question = repository.get_question(db, garage.id, question_id, for_update=True)
    if question is None:
        raise _question_not_found()
    question.answer = text
    question.answered_by = user_id
    question.answered_at = now
    db.commit()
    db.refresh(question)
    return _question(question, accounts.public_names(db, [question.author_id]))


# --- Saved garages and memberships -----------------------------------------------


def list_saved(
    db: Session, *, user_id: uuid.UUID, include_demo: bool, now: datetime, limit: int, offset: int
) -> tuple[list[GarageCardView], int]:
    """The user's saved garages that are still listed, most recently saved first."""
    query = ListQuery(include_demo=include_demo, saved_by=user_id)
    rows, total = repository.list_garages(db, query, limit=limit, offset=offset)
    return _cards(db, rows, now), total


def save_garage(
    db: Session, *, user_id: uuid.UUID, garage_id: uuid.UUID, include_demo: bool
) -> None:
    if repository.get_visible(db, include_demo=include_demo, garage_id=garage_id) is None:
        raise _garage_not_found()
    repository.save(db, user_id, garage_id)
    db.commit()


def unsave_garage(db: Session, *, user_id: uuid.UUID, garage_id: uuid.UUID) -> None:
    """Idempotent: removing a garage that is not saved changes nothing."""
    repository.unsave(db, user_id, garage_id)
    db.commit()


def my_memberships(db: Session, *, user_id: uuid.UUID) -> list[MembershipView]:
    return [
        MembershipView(garage.id, garage.slug, garage.name, role)
        for garage, role in repository.memberships_of(db, user_id)
    ]


# --- Public interface for other modules (matching, summaries, membership) -------


@dataclass(frozen=True)
class GarageSummaryView:
    """What other modules show about a garage next to a request, quote or booking.

    Only public business details: name and address. Contacts stay hidden: customers and
    garages talk only through in-app messages (owner decision, 2026-12-21).
    """

    id: uuid.UUID
    slug: str
    name: str
    city: str
    district: str | None
    address_line: str
    latitude: float
    longitude: float
    rating: RatingView
    verification_status: VerificationStatus


@dataclass(frozen=True)
class EligibleGarageView:
    garage: GarageSummaryView
    distance_km: float


def get_active_category(db: Session, category_id: uuid.UUID) -> CategoryView | None:
    category = repository.get_active_category(db, category_id)
    return _category(category) if category is not None else None


def categories_by_id(db: Session, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, CategoryView]:
    return {c.id: _category(c) for c in repository.categories_by_id(db, ids)}


def eligible_garages(
    db: Session,
    *,
    category_id: uuid.UUID,
    lat: float,
    lon: float,
    garage_ids: Iterable[uuid.UUID] | None = None,
    limit: int | None = None,
) -> list[EligibleGarageView]:
    """Garages eligible for a request at (lat, lon) in the category, nearest first.

    Rule-based (DESIGN.md §8): verified, real, accepting requests, offers the
    category, and the location is within the garage's service radius.
    """
    rows = repository.eligible_for_request(
        db, category_id=category_id, lat=lat, lon=lon, garage_ids=garage_ids, limit=limit
    )
    return [
        EligibleGarageView(_summary(garage, average, count), distance)
        for garage, distance, average, count in rows
    ]


@dataclass(frozen=True)
class RequestArea:
    """Where and what a garage may take new requests for (DESIGN.md §8)."""

    latitude: float
    longitude: float
    radius_km: float
    category_ids: list[uuid.UUID]


def request_area(db: Session, garage_id: uuid.UUID) -> RequestArea | None:
    """None when the garage cannot take new requests (demo, not verified or paused)."""
    found = repository.request_area(db, garage_id)
    if found is None:
        return None
    garage, category_ids = found
    return RequestArea(
        float(garage.latitude),
        float(garage.longitude),
        float(garage.service_radius_km),
        category_ids,
    )


def garage_summaries(
    db: Session, garage_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, GarageSummaryView]:
    return {g.id: _summary(g, a, c) for g, a, c in repository.summaries(db, garage_ids)}


def member_role(db: Session, *, user_id: uuid.UUID, garage_id: uuid.UUID) -> MembershipRole | None:
    """The user's role in the garage, or None when they are not a member."""
    role = repository.membership_role(db, user_id, garage_id)
    return MembershipRole(role) if role is not None else None


def can_view_garage_photos(
    db: Session,
    *,
    user_id: uuid.UUID | None,
    is_admin: bool,
    garage_id: uuid.UUID,
    include_demo: bool,
) -> bool:
    """Who may open a garage's uploaded photo (DESIGN.md §9): everyone while the
    garage is listed; otherwise only its members and admins."""
    if is_admin or repository.get_visible(db, include_demo=include_demo, garage_id=garage_id):
        return True
    return user_id is not None and member_role(db, user_id=user_id, garage_id=garage_id) is not None


def member_garage_ids(db: Session, user_id: uuid.UUID) -> list[uuid.UUID]:
    """The garages the user works for."""
    return repository.garage_ids_of_member(db, user_id)


def member_user_ids(db: Session, garage_id: uuid.UUID) -> list[uuid.UUID]:
    """Every staff account of the garage (they all get the garage's notifications)."""
    return repository.member_user_ids(db, garage_id)


def _summary(garage: Garage, average: float | None, count: int) -> GarageSummaryView:
    return GarageSummaryView(
        id=garage.id,
        slug=garage.slug,
        name=garage.name,
        city=garage.city,
        district=garage.district,
        address_line=garage.address_line,
        latitude=float(garage.latitude),
        longitude=float(garage.longitude),
        rating=RatingView(round(average, 2) if average is not None else None, count),
        verification_status=VerificationStatus(garage.verification_status),
    )


# --- Helpers -----------------------------------------------------------------------


def _check_origin(origin: tuple[float, float] | None) -> None:
    if origin is not None and not in_azerbaijan(*origin):
        raise AppError(
            422, "location_outside_azerbaijan", "Mufta.az works with locations in Azerbaijan."
        )


def _visible_by_slug(db: Session, slug: str, include_demo: bool) -> Garage:
    garage = repository.get_visible_by_slug(db, include_demo=include_demo, slug=slug)
    if garage is None:
        raise _garage_not_found()
    return garage


def _cards(db: Session, rows: list[GarageRow], now: datetime) -> list[GarageCardView]:
    ids = [row.garage.id for row in rows]
    services: dict[uuid.UUID, list[ServiceCategory]] = defaultdict(list)
    for garage_id, category, _ in repository.services_of(db, ids):
        services[garage_id].append(category)
    photos = _photos(db, [row.garage for row in rows])
    hours: dict[uuid.UUID, list[GarageWorkingHours]] = defaultdict(list)
    for slot in repository.hours_of(db, ids):
        hours[slot.garage_id].append(slot)
    return [
        _card(
            row,
            services=services[row.garage.id],
            photos=photos[row.garage.id],
            hours=hours[row.garage.id],
            now=now,
        )
        for row in rows
    ]


def _photos(db: Session, garages: Sequence[Garage]) -> dict[uuid.UUID, list[PhotoView]]:
    """Each garage's photos, cover first: demo images, then uploads, oldest first."""
    ids = [garage.id for garage in garages]
    photos: dict[uuid.UUID, list[PhotoView]] = defaultdict(list)
    for row in repository.photos_of(db, ids):
        photos[row.garage_id].append(PhotoView(row.url, row.alt))
    uploaded = media.photos_of(db, OwnerType.GARAGE, ids)
    for garage in garages:
        photos[garage.id] += [PhotoView(p.url, garage.name) for p in uploaded.get(garage.id, [])]
    return photos


def _card(
    row: GarageRow,
    *,
    services: Sequence[ServiceCategory],
    photos: Sequence[PhotoView],
    hours: Sequence[GarageWorkingHours],
    now: datetime,
) -> GarageCardView:
    garage = row.garage
    return GarageCardView(
        id=garage.id,
        slug=garage.slug,
        name=garage.name,
        address_line=garage.address_line,
        city=garage.city,
        district=garage.district,
        latitude=float(garage.latitude),
        longitude=float(garage.longitude),
        is_demo=garage.is_demo,
        # Demo garages are never presented as verified businesses.
        is_verified=(
            not garage.is_demo and garage.verification_status == VerificationStatus.VERIFIED.value
        ),
        cover_photo=photos[0] if photos else None,
        rating=RatingView(
            average=round(row.rating_average, 1) if row.rating_average is not None else None,
            count=row.rating_count,
        ),
        distance_km=round(row.distance_km, 1) if row.distance_km is not None else None,
        services=[_category(c) for c in services],
        starting_price=row.starting_price,
        is_open_now=is_open_at(
            (OpeningSlot(h.weekday, h.opens_at, h.closes_at) for h in hours), now
        ),
    )


def _category(category: ServiceCategory) -> CategoryView:
    return CategoryView(category.id, category.code, category.name_en, category.name_az)


def _review(review: GarageReview, names: dict[uuid.UUID, str]) -> ReviewView:
    if review.author_id is not None:
        author = names.get(review.author_id, "Mufta user")
    else:
        author = review.author_name or "Mufta user"
    return ReviewView(
        review.id,
        review.rating,
        review.comment,
        author,
        review.is_demo,
        review.created_at,
        hidden=review.hidden_at is not None,
    )


def _admin_review(
    review: GarageReview, garage: Garage, names: dict[uuid.UUID, str]
) -> AdminReviewView:
    public = _review(review, names)
    return AdminReviewView(
        id=review.id,
        garage_name=garage.name,
        garage_slug=garage.slug,
        rating=review.rating,
        comment=review.comment,
        author_name=public.author_name,
        is_demo=review.is_demo,
        created_at=review.created_at,
        hidden_at=review.hidden_at,
        hidden_reason=review.hidden_reason,
    )


def _question(question: GarageQuestion, names: dict[uuid.UUID, str]) -> QuestionView:
    return QuestionView(
        id=question.id,
        question=question.question,
        author_name=names.get(question.author_id, "Mufta user"),
        created_at=question.created_at,
        answer=question.answer,
        answered_at=question.answered_at,
    )


def _garage_not_found() -> AppError:
    return AppError(404, "not_found", "Garage not found.")


def _question_not_found() -> AppError:
    return AppError(404, "not_found", "Question not found.")
