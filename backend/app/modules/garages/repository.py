"""Queries for garages. Repositories never commit; services own transactions.

Ratings, starting prices and distances are computed in SQL so that filtering,
sorting and pagination happen in the database (no PostGIS needed).
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Float,
    Select,
    and_,
    cast,
    delete,
    func,
    null,
    nulls_last,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.geo import haversine_km_sql
from app.modules.garages.domain import SortOrder, VerificationStatus
from app.modules.garages.models import (
    Garage,
    GarageMembership,
    GaragePhoto,
    GarageQuestion,
    GarageReview,
    GarageService,
    GarageWorkingHours,
    SavedGarage,
    ServiceCategory,
)


@dataclass(frozen=True)
class ListQuery:
    include_demo: bool
    q: str | None = None
    city: str | None = None
    category_code: str | None = None
    min_rating: float | None = None
    sort: SortOrder = SortOrder.RATING
    origin: tuple[float, float] | None = None
    saved_by: uuid.UUID | None = None


@dataclass(frozen=True)
class GarageRow:
    garage: Garage
    rating_average: float | None
    rating_count: int
    starting_price: int | None
    distance_km: float | None


def visible(include_demo: bool) -> ColumnElement[bool]:
    """Listed garages: verified real garages, plus demo garages when enabled.

    Pending and suspended real garages are never listed; demo garages are
    hidden when demo data is off and whenever they are suspended.
    """
    real = and_(
        Garage.is_demo.is_(False),
        Garage.verification_status == VerificationStatus.VERIFIED.value,
    )
    if not include_demo:
        return real
    demo = and_(
        Garage.is_demo.is_(True),
        Garage.verification_status != VerificationStatus.SUSPENDED.value,
    )
    return or_(real, demo)


def _distance_km(lat: float, lon: float) -> ColumnElement[float]:
    """Haversine distance from (lat, lon) to the garage, in kilometres."""
    return haversine_km_sql(lat, lon, Garage.latitude, Garage.longitude)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _list_statement(query: ListQuery) -> Select[Any]:
    ratings = (
        select(
            GarageReview.garage_id.label("garage_id"),
            func.avg(GarageReview.rating).label("average"),
            func.count().label("count"),
        )
        .where(GarageReview.hidden_at.is_(None))
        .group_by(GarageReview.garage_id)
        .subquery()
    )
    if query.category_code is not None:
        # Filter and price by the chosen category.
        prices = (
            select(
                GarageService.garage_id.label("garage_id"),
                GarageService.price_from.label("price"),
            )
            .join(ServiceCategory, ServiceCategory.id == GarageService.service_category_id)
            .where(ServiceCategory.code == query.category_code)
            .subquery()
        )
    else:
        prices = (
            select(
                GarageService.garage_id.label("garage_id"),
                func.min(GarageService.price_from).label("price"),
            )
            .group_by(GarageService.garage_id)
            .subquery()
        )

    average = cast(ratings.c.average, Float)
    count = func.coalesce(ratings.c.count, 0)
    distance = _distance_km(*query.origin) if query.origin else cast(null(), Float)

    statement = (
        select(Garage, average, count, prices.c.price, distance)
        .outerjoin(ratings, ratings.c.garage_id == Garage.id)
        .where(visible(query.include_demo))
    )
    if query.category_code is not None:
        statement = statement.join(prices, prices.c.garage_id == Garage.id)
    else:
        statement = statement.outerjoin(prices, prices.c.garage_id == Garage.id)

    if query.q:
        statement = statement.where(Garage.name.ilike(f"%{_escape_like(query.q)}%", escape="\\"))
    if query.city:
        statement = statement.where(Garage.city == query.city)
    if query.min_rating is not None:
        statement = statement.where(average >= query.min_rating)
    if query.saved_by is not None:
        statement = statement.join(
            SavedGarage,
            and_(SavedGarage.garage_id == Garage.id, SavedGarage.user_id == query.saved_by),
        )

    if query.saved_by is not None:
        order: list[ColumnElement[Any]] = [SavedGarage.created_at.desc()]
    elif query.sort is SortOrder.DISTANCE:
        order = [distance.asc()]
    elif query.sort is SortOrder.PRICE:
        order = [nulls_last(prices.c.price.asc()), nulls_last(average.desc())]
    else:
        order = [nulls_last(average.desc()), count.desc()]
    # Name and id make the order total, so pages never overlap or skip.
    return statement.order_by(*order, Garage.name, Garage.id)


def list_garages(
    db: Session, query: ListQuery, *, limit: int, offset: int
) -> tuple[list[GarageRow], int]:
    statement = _list_statement(query)
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    rows = db.execute(statement.limit(limit).offset(offset))
    return [
        GarageRow(
            garage=garage,
            rating_average=average,
            rating_count=count,
            starting_price=price,
            distance_km=distance,
        )
        for garage, average, count, price, distance in rows
    ], total


def get_row_by_slug(db: Session, query: ListQuery, slug: str) -> GarageRow | None:
    """A visible garage by slug, with rating, overall starting price and distance."""
    statement = _list_statement(query).where(Garage.slug == slug)
    row = db.execute(statement).one_or_none()
    if row is None:
        return None
    garage, average, count, price, distance = row
    return GarageRow(garage, average, count, price, distance)


def get_visible(db: Session, *, include_demo: bool, garage_id: uuid.UUID) -> Garage | None:
    return db.scalars(
        select(Garage).where(Garage.id == garage_id, visible(include_demo))
    ).one_or_none()


def get_visible_by_slug(db: Session, *, include_demo: bool, slug: str) -> Garage | None:
    return db.scalars(
        select(Garage).where(Garage.slug == slug, visible(include_demo))
    ).one_or_none()


def get_by_slug(db: Session, slug: str) -> Garage | None:
    """Any garage, listed or not (for members of that garage)."""
    return db.scalars(select(Garage).where(Garage.slug == slug)).one_or_none()


def list_cities(db: Session, *, include_demo: bool) -> list[tuple[str, int]]:
    rows = db.execute(
        select(Garage.city, func.count())
        .where(visible(include_demo))
        .group_by(Garage.city)
        .order_by(func.count().desc(), Garage.city)
    )
    return list(rows)


def list_categories(db: Session) -> Sequence[ServiceCategory]:
    return db.scalars(
        select(ServiceCategory)
        .where(ServiceCategory.is_active.is_(True))
        .order_by(ServiceCategory.position, ServiceCategory.code)
    ).all()


def category_exists(db: Session, code: str) -> bool:
    statement = select(ServiceCategory.id).where(
        ServiceCategory.code == code, ServiceCategory.is_active.is_(True)
    )
    return db.scalar(statement) is not None


# --- Details loaded for a page of garages -----------------------------------


def services_of(
    db: Session, garage_ids: Iterable[uuid.UUID]
) -> list[tuple[uuid.UUID, ServiceCategory, int | None]]:
    ids = list(garage_ids)
    if not ids:
        return []
    rows = db.execute(
        select(GarageService.garage_id, ServiceCategory, GarageService.price_from)
        .join(ServiceCategory, ServiceCategory.id == GarageService.service_category_id)
        .where(GarageService.garage_id.in_(ids), ServiceCategory.is_active.is_(True))
        .order_by(ServiceCategory.position, ServiceCategory.code)
    )
    return list(rows)


def photos_of(db: Session, garage_ids: Iterable[uuid.UUID]) -> Sequence[GaragePhoto]:
    ids = list(garage_ids)
    if not ids:
        return []
    return db.scalars(
        select(GaragePhoto)
        .where(GaragePhoto.garage_id.in_(ids))
        .order_by(GaragePhoto.garage_id, GaragePhoto.position)
    ).all()


def hours_of(db: Session, garage_ids: Iterable[uuid.UUID]) -> Sequence[GarageWorkingHours]:
    ids = list(garage_ids)
    if not ids:
        return []
    return db.scalars(
        select(GarageWorkingHours)
        .where(GarageWorkingHours.garage_id.in_(ids))
        .order_by(GarageWorkingHours.garage_id, GarageWorkingHours.weekday)
    ).all()


def rating_breakdown(db: Session, garage_id: uuid.UUID) -> dict[int, int]:
    rows = db.execute(
        select(GarageReview.rating, func.count())
        .where(GarageReview.garage_id == garage_id, GarageReview.hidden_at.is_(None))
        .group_by(GarageReview.rating)
    )
    return {rating: count for rating, count in rows}


# --- Reviews and questions ----------------------------------------------------


def list_reviews(
    db: Session, garage_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[GarageReview], int]:
    condition = (GarageReview.garage_id == garage_id) & GarageReview.hidden_at.is_(None)
    total = db.scalar(select(func.count()).select_from(GarageReview).where(condition)) or 0
    items = db.scalars(
        select(GarageReview)
        .where(condition)
        .order_by(GarageReview.created_at.desc(), GarageReview.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def list_all_reviews(
    db: Session, *, hidden: bool, limit: int, offset: int
) -> tuple[list[tuple[GarageReview, Garage]], int]:
    """Every garage's reviews for admin moderation, newest first."""
    condition = GarageReview.hidden_at.is_not(None) if hidden else GarageReview.hidden_at.is_(None)
    total = db.scalar(select(func.count()).select_from(GarageReview).where(condition)) or 0
    rows = db.execute(
        select(GarageReview, Garage)
        .join(Garage, Garage.id == GarageReview.garage_id)
        .where(condition)
        .order_by(GarageReview.created_at.desc(), GarageReview.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [(r, g) for r, g in rows], total


def get_review(db: Session, review_id: uuid.UUID, *, lock: bool = False) -> GarageReview | None:
    statement = select(GarageReview).where(GarageReview.id == review_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalar(statement)


def reviews_by_booking(
    db: Session, booking_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, GarageReview]:
    ids = list(booking_ids)
    if not ids:
        return {}
    rows = db.scalars(select(GarageReview).where(GarageReview.booking_id.in_(ids)))
    return {r.booking_id: r for r in rows if r.booking_id is not None}


def list_questions(
    db: Session, garage_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[GarageQuestion], int]:
    condition = GarageQuestion.garage_id == garage_id
    total = db.scalar(select(func.count()).select_from(GarageQuestion).where(condition)) or 0
    items = db.scalars(
        select(GarageQuestion)
        .where(condition)
        .order_by(GarageQuestion.created_at.desc(), GarageQuestion.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def get_question(
    db: Session, garage_id: uuid.UUID, question_id: uuid.UUID, *, for_update: bool = False
) -> GarageQuestion | None:
    statement = select(GarageQuestion).where(
        GarageQuestion.id == question_id, GarageQuestion.garage_id == garage_id
    )
    if for_update:
        statement = statement.with_for_update()
    return db.scalars(statement).one_or_none()


# --- Memberships and saved garages ---------------------------------------------


def membership_role(db: Session, user_id: uuid.UUID, garage_id: uuid.UUID) -> str | None:
    return db.scalar(
        select(GarageMembership.role).where(
            GarageMembership.user_id == user_id, GarageMembership.garage_id == garage_id
        )
    )


def memberships_of(db: Session, user_id: uuid.UUID) -> list[tuple[Garage, str]]:
    rows = db.execute(
        select(Garage, GarageMembership.role)
        .join(GarageMembership, GarageMembership.garage_id == Garage.id)
        .where(GarageMembership.user_id == user_id)
        .order_by(Garage.name)
    )
    return list(rows)


def save(db: Session, user_id: uuid.UUID, garage_id: uuid.UUID) -> None:
    """Idempotent: saving an already saved garage changes nothing."""
    db.execute(
        insert(SavedGarage)
        .values(user_id=user_id, garage_id=garage_id)
        .on_conflict_do_nothing(index_elements=["user_id", "garage_id"])
    )


def unsave(db: Session, user_id: uuid.UUID, garage_id: uuid.UUID) -> None:
    db.execute(
        delete(SavedGarage).where(
            SavedGarage.user_id == user_id, SavedGarage.garage_id == garage_id
        )
    )


# --- Matching and summaries for other modules (DESIGN.md §8) -------------------


def _ratings_subquery() -> Any:
    return (
        select(
            GarageReview.garage_id.label("garage_id"),
            func.avg(GarageReview.rating).label("average"),
            func.count().label("count"),
        )
        .where(GarageReview.hidden_at.is_(None))
        .group_by(GarageReview.garage_id)
        .subquery()
    )


def eligible_for_request(
    db: Session,
    *,
    category_id: uuid.UUID,
    lat: float,
    lon: float,
    garage_ids: Iterable[uuid.UUID] | None = None,
    limit: int | None = None,
) -> list[tuple[Garage, float, float | None, int]]:
    """Garages that may receive a request: (garage, distance_km, rating avg, rating count).

    Eligible (DESIGN.md §8): a real (not demo) VERIFIED garage that accepts
    requests, offers the category, and has the location within its service
    radius. Nearest first.
    """
    ratings = _ratings_subquery()
    distance = _distance_km(lat, lon)
    statement = (
        select(
            Garage,
            distance,
            cast(ratings.c.average, Float),
            func.coalesce(ratings.c.count, 0),
        )
        .join(
            GarageService,
            and_(
                GarageService.garage_id == Garage.id,
                GarageService.service_category_id == category_id,
            ),
        )
        .outerjoin(ratings, ratings.c.garage_id == Garage.id)
        .where(
            Garage.is_demo.is_(False),
            Garage.verification_status == VerificationStatus.VERIFIED.value,
            Garage.is_accepting_requests.is_(True),
            distance <= cast(Garage.service_radius_km, Float),
        )
        .order_by(distance, Garage.name, Garage.id)
    )
    if garage_ids is not None:
        statement = statement.where(Garage.id.in_(list(garage_ids)))
    if limit is not None:
        statement = statement.limit(limit)
    return [(g, d, a, c) for g, d, a, c in db.execute(statement)]


def summaries(
    db: Session, garage_ids: Iterable[uuid.UUID]
) -> list[tuple[Garage, float | None, int]]:
    """Any garages by id (whatever their status), with rating average and count."""
    ids = list(garage_ids)
    if not ids:
        return []
    ratings = _ratings_subquery()
    rows = db.execute(
        select(Garage, cast(ratings.c.average, Float), func.coalesce(ratings.c.count, 0))
        .outerjoin(ratings, ratings.c.garage_id == Garage.id)
        .where(Garage.id.in_(ids))
    )
    return [(g, a, c) for g, a, c in rows]


def get_active_category(db: Session, category_id: uuid.UUID) -> ServiceCategory | None:
    return db.scalars(
        select(ServiceCategory).where(
            ServiceCategory.id == category_id, ServiceCategory.is_active.is_(True)
        )
    ).one_or_none()


def categories_by_id(db: Session, ids: Iterable[uuid.UUID]) -> Sequence[ServiceCategory]:
    wanted = list(ids)
    if not wanted:
        return []
    return db.scalars(select(ServiceCategory).where(ServiceCategory.id.in_(wanted))).all()


def member_user_ids(db: Session, garage_id: uuid.UUID) -> list[uuid.UUID]:
    statement = select(GarageMembership.user_id).where(GarageMembership.garage_id == garage_id)
    return list(db.scalars(statement.order_by(GarageMembership.user_id)))


def garage_ids_of_member(db: Session, user_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(select(GarageMembership.garage_id).where(GarageMembership.user_id == user_id))
    )


def request_area(db: Session, garage_id: uuid.UUID) -> tuple[Garage, list[uuid.UUID]] | None:
    """The garage and its service categories, if it may take new requests (the same rule
    as `eligible_for_request`, minus the location)."""
    garage = db.scalar(
        select(Garage).where(
            Garage.id == garage_id,
            Garage.is_demo.is_(False),
            Garage.verification_status == VerificationStatus.VERIFIED.value,
            Garage.is_accepting_requests.is_(True),
        )
    )
    if garage is None:
        return None
    categories = db.scalars(
        select(GarageService.service_category_id).where(GarageService.garage_id == garage_id)
    )
    return garage, list(categories)
