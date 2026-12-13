"""Operator use cases for garages: onboarding, verification and demo data.

Called by the command-line tool (and later by an admin screen), never by
public endpoints. Each function is one transaction.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.geo import in_azerbaijan
from app.modules.accounts import service as accounts
from app.modules.garages.demo_data import PHOTO_DIR, DemoGarage
from app.modules.garages.domain import MembershipRole, VerificationStatus, qepik_from_azn, slugify
from app.modules.garages.models import (
    Garage,
    GarageMembership,
    GaragePhoto,
    GarageReview,
    GarageService,
    GarageWorkingHours,
    ServiceCategory,
)


@dataclass(frozen=True)
class NewGarage:
    name: str
    address_line: str
    city: str
    latitude: Decimal
    longitude: Decimal
    district: str | None = None
    phone: str | None = None
    email: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class NewOwner:
    email: str
    full_name: str
    password: str


@dataclass(frozen=True)
class CreatedGarage:
    garage_id: uuid.UUID
    slug: str
    owner_id: uuid.UUID


@dataclass(frozen=True)
class SeedResult:
    created: int
    updated: int


def create_garage(db: Session, *, garage: NewGarage, owner: NewOwner) -> CreatedGarage:
    """Create a PENDING garage, its owner account and the OWNER membership.

    All or nothing: if the owner's email is taken or the password is too weak,
    no garage is created. The garage is not listed until it is verified.
    """
    _check_location(garage.latitude, garage.longitude)
    slug = _free_slug(db, garage.name)
    row = Garage(
        slug=slug,
        name=garage.name,
        description=garage.description,
        phone=garage.phone,
        email=garage.email,
        address_line=garage.address_line,
        city=garage.city,
        district=garage.district,
        latitude=garage.latitude,
        longitude=garage.longitude,
        verification_status=VerificationStatus.PENDING.value,
    )
    try:
        db.add(row)
        db.flush()
        owner_id = accounts.create_garage_staff(
            db, email=owner.email, password=owner.password, full_name=owner.full_name
        )
        db.add(
            GarageMembership(user_id=owner_id, garage_id=row.id, role=MembershipRole.OWNER.value)
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return CreatedGarage(garage_id=row.id, slug=slug, owner_id=owner_id)


def set_verification(db: Session, *, slug: str, status: VerificationStatus) -> None:
    """Verify or suspend a real garage. Demo garages are never verified."""
    garage = db.scalars(select(Garage).where(Garage.slug == slug)).one_or_none()
    if garage is None:
        raise AppError(404, "not_found", "Garage not found.")
    if garage.is_demo and status is VerificationStatus.VERIFIED:
        raise AppError(409, "demo_garage", "Demo garages cannot be verified.")
    garage.verification_status = status.value
    db.commit()


def set_services(
    db: Session,
    *,
    slug: str,
    category_codes: Sequence[str],
    service_radius_km: Decimal | None = None,
) -> None:
    """Replace the categories a garage offers (no prices), and optionally its service radius.

    These decide which repair requests the garage is eligible for (DESIGN.md §8).
    """
    garage = db.scalars(select(Garage).where(Garage.slug == slug)).one_or_none()
    if garage is None:
        raise AppError(404, "not_found", "Garage not found.")
    codes = list(dict.fromkeys(category_codes))
    categories = db.scalars(
        select(ServiceCategory).where(
            ServiceCategory.code.in_(codes), ServiceCategory.is_active.is_(True)
        )
    ).all()
    unknown = set(codes) - {c.code for c in categories}
    if unknown:
        raise AppError(422, "unknown_category", f"Unknown categories: {', '.join(sorted(unknown))}")
    if service_radius_km is not None and not (0 < service_radius_km <= 500):
        raise AppError(422, "invalid_radius", "The service radius must be between 0 and 500 km.")
    existing = {
        s.service_category_id: s
        for s in db.scalars(select(GarageService).where(GarageService.garage_id == garage.id))
    }
    wanted = {c.id for c in categories}
    for category_id, row in existing.items():
        if category_id not in wanted:
            db.delete(row)
    for category_id in wanted - existing.keys():
        db.add(GarageService(garage_id=garage.id, service_category_id=category_id))
    if service_radius_km is not None:
        garage.service_radius_km = service_radius_km
    db.commit()


def seed_demo(db: Session, garages: Sequence[DemoGarage], *, now: datetime) -> SeedResult:
    """Insert or refresh the demo garages (matched by slug). Safe to repeat.

    A real (non-demo) garage with the same slug is never touched: the seed
    stops with an error instead. Questions and saved-garage entries on
    existing demo garages are kept; their hours, services, photos and demo
    reviews are replaced.
    """
    categories = {c.code: c.id for c in db.scalars(select(ServiceCategory))}
    created = updated = 0
    try:
        for demo in garages:
            _check_location(Decimal(demo.latitude), Decimal(demo.longitude))
            garage = db.scalars(select(Garage).where(Garage.slug == demo.slug)).one_or_none()
            if garage is None:
                garage = Garage(slug=demo.slug, is_demo=True)
                db.add(garage)
                created += 1
            elif not garage.is_demo:
                raise AppError(
                    409, "slug_taken", f"A real garage already uses the slug {demo.slug!r}."
                )
            else:
                updated += 1
                for model in (GarageWorkingHours, GarageService, GaragePhoto):
                    db.execute(delete(model).where(model.garage_id == garage.id))
                db.execute(
                    delete(GarageReview).where(
                        GarageReview.garage_id == garage.id, GarageReview.is_demo.is_(True)
                    )
                )
            _apply_demo(garage, demo)
            db.flush()
            _add_demo_children(db, garage.id, demo, categories, now)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return SeedResult(created=created, updated=updated)


def remove_demo(db: Session) -> int:
    """Delete every demo garage and everything attached to it."""
    result = db.execute(delete(Garage).where(Garage.is_demo.is_(True)))
    db.commit()
    return int(result.rowcount)  # type: ignore[attr-defined]


# --- Helpers --------------------------------------------------------------------


def _check_location(latitude: Decimal, longitude: Decimal) -> None:
    if not in_azerbaijan(float(latitude), float(longitude)):
        raise AppError(
            422, "location_outside_azerbaijan", "The garage location must be in Azerbaijan."
        )


def _free_slug(db: Session, name: str) -> str:
    base = slugify(name) or "garage"
    taken = set(db.scalars(select(Garage.slug).where(Garage.slug.like(f"{base}%"))))
    if base not in taken:
        return base
    number = 2
    while f"{base}-{number}" in taken:
        number += 1
    return f"{base}-{number}"


def _apply_demo(garage: Garage, demo: DemoGarage) -> None:
    garage.name = demo.name
    garage.description = demo.description
    garage.phone = demo.phone
    garage.email = demo.email
    garage.website = None
    garage.address_line = demo.address_line
    garage.city = demo.city
    garage.district = demo.district
    garage.latitude = Decimal(demo.latitude)
    garage.longitude = Decimal(demo.longitude)
    garage.service_radius_km = Decimal(demo.service_radius_km)
    garage.is_accepting_requests = demo.is_accepting_requests
    # Demo garages stay PENDING: they are listed only as demo data.
    garage.verification_status = VerificationStatus.PENDING.value


def _add_demo_children(
    db: Session,
    garage_id: uuid.UUID,
    demo: DemoGarage,
    categories: dict[str, uuid.UUID],
    now: datetime,
) -> None:
    for code, azn in demo.services.items():
        if code not in categories:
            raise AppError(422, "unknown_category", f"Unknown service category {code!r}.")
        db.add(
            GarageService(
                garage_id=garage_id,
                service_category_id=categories[code],
                price_from=None if azn is None else qepik_from_azn(azn),
            )
        )
    for weekdays, opens_at, closes_at in demo.hours:
        for weekday in weekdays:
            db.add(
                GarageWorkingHours(
                    garage_id=garage_id, weekday=weekday, opens_at=opens_at, closes_at=closes_at
                )
            )
    for position, (file, alt) in enumerate(demo.photos):
        db.add(
            GaragePhoto(garage_id=garage_id, url=f"{PHOTO_DIR}/{file}", alt=alt, position=position)
        )
    for review in demo.reviews:
        db.add(
            GarageReview(
                garage_id=garage_id,
                author_name=review.author,
                rating=review.rating,
                comment=review.comment,
                is_demo=True,
                created_at=now - timedelta(days=review.days_ago),
            )
        )
