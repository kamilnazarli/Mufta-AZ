"""Operator use cases for garages: onboarding, verification and demo data.

Called by the command-line tool (and later by an admin screen), never by
public endpoints. Each function is one transaction.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.geo import in_azerbaijan
from app.modules.accounts import admin as accounts_admin
from app.modules.accounts import service as accounts
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity
from app.modules.garages import workspace
from app.modules.garages.demo_data import PHOTO_DIR, DemoGarage
from app.modules.garages.domain import (
    CATEGORY_POSITION_MAX,
    MembershipRole,
    VerificationStatus,
    qepik_from_azn,
    slugify,
)
from app.modules.garages.models import (
    Garage,
    GarageMembership,
    GaragePhoto,
    GarageReview,
    GarageService,
    GarageWorkingHours,
    ServiceCategory,
)
from app.modules.media import service as media
from app.modules.media.domain import OwnerType
from app.modules.media.service import PhotoView
from app.modules.media.storage import Storage

# A fresh slug is tried this many times when concurrent creates collide.
_SLUG_ATTEMPTS = 3

_STATUS_ACTIONS = {
    VerificationStatus.VERIFIED: AuditAction.GARAGE_VERIFIED,
    VerificationStatus.SUSPENDED: AuditAction.GARAGE_SUSPENDED,
}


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


def create_garage(
    db: Session, *, garage: NewGarage, owner: NewOwner, actor_id: uuid.UUID | None = None
) -> CreatedGarage:
    """Create a PENDING garage, its owner account and the OWNER membership.

    All or nothing: if the owner's email is taken or the password is too weak,
    no garage is created. The garage is not listed until it is verified.
    `actor_id` is the admin who asked (None from the command line); the
    action is written to the audit log in the same transaction.
    """
    _check_location(garage.latitude, garage.longitude)
    for attempt in range(_SLUG_ATTEMPTS):
        try:
            return _insert_garage(db, garage, owner, actor_id)
        except IntegrityError as exc:
            db.rollback()
            # Two garages with the same name created at once picked the same
            # slug; the unique constraint decides and the loser tries again.
            if "uq_garages_slug" not in str(exc.orig) or attempt == _SLUG_ATTEMPTS - 1:
                raise
        except Exception:
            db.rollback()
            raise
    raise AssertionError("unreachable")  # the loop returns or raises


def _insert_garage(
    db: Session, garage: NewGarage, owner: NewOwner, actor_id: uuid.UUID | None
) -> CreatedGarage:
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
    db.add(row)
    db.flush()
    owner_id = accounts.create_garage_staff(
        db, email=owner.email, password=owner.password, full_name=owner.full_name
    )
    db.add(GarageMembership(user_id=owner_id, garage_id=row.id, role=MembershipRole.OWNER.value))
    # Never the password; the owner is named by id (admins see the user record).
    audit.record(
        db,
        actor_id=actor_id,
        action=AuditAction.GARAGE_CREATED,
        entity_type=AuditEntity.GARAGE,
        entity_id=row.id,
        details={"slug": slug, "name": garage.name, "owner_id": str(owner_id)},
    )
    db.commit()
    return CreatedGarage(garage_id=row.id, slug=slug, owner_id=owner_id)


def set_verification(
    db: Session,
    *,
    slug: str,
    status: VerificationStatus,
    actor_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> None:
    """Verify or suspend a real garage by slug (the command-line tool)."""
    garage_id = db.scalar(select(Garage.id).where(Garage.slug == slug))
    if garage_id is None:
        raise _garage_not_found()
    set_verification_by_id(db, garage_id=garage_id, status=status, actor_id=actor_id, reason=reason)


def set_verification_by_id(
    db: Session,
    *,
    garage_id: uuid.UUID,
    status: VerificationStatus,
    actor_id: uuid.UUID | None,
    reason: str | None,
) -> None:
    """Verify or suspend a garage. Demo garages are never verified.

    Safe to repeat: setting the status a garage already has changes nothing
    and writes no audit entry. A change is audited with the old and new
    status and the admin's reason.
    """
    garage = db.scalars(
        select(Garage).where(Garage.id == garage_id).with_for_update()
    ).one_or_none()
    if garage is None:
        db.rollback()
        raise _garage_not_found()
    if garage.is_demo and status is VerificationStatus.VERIFIED:
        db.rollback()
        raise AppError(409, "demo_garage", "Demo garages cannot be verified.")
    previous = garage.verification_status
    if previous != status.value:
        garage.verification_status = status.value
        details: dict[str, str] = {"from": previous, "to": status.value}
        if reason:
            details["reason"] = reason
        audit.record(
            db,
            actor_id=actor_id,
            action=_STATUS_ACTIONS[status],
            entity_type=AuditEntity.GARAGE,
            entity_id=garage.id,
            details=details,
        )
    db.commit()


def set_services(
    db: Session,
    *,
    slug: str,
    category_codes: Sequence[str],
    service_radius_km: Decimal | None = None,
    actor_id: uuid.UUID | None = None,
) -> None:
    """Replace a garage's categories by slug (the command-line tool)."""
    garage_id = db.scalar(select(Garage.id).where(Garage.slug == slug))
    if garage_id is None:
        raise _garage_not_found()
    set_services_by_id(
        db,
        garage_id=garage_id,
        category_codes=category_codes,
        service_radius_km=service_radius_km,
        actor_id=actor_id,
    )


def set_services_by_id(
    db: Session,
    *,
    garage_id: uuid.UUID,
    category_codes: Sequence[str],
    service_radius_km: Decimal | None,
    actor_id: uuid.UUID | None,
) -> None:
    """Replace the categories a garage offers (no prices), and optionally its service radius.

    These decide which repair requests the garage is eligible for (DESIGN.md §8).
    Starting prices of categories the garage keeps are left as they are.
    """
    garage = db.scalars(
        select(Garage).where(Garage.id == garage_id).with_for_update()
    ).one_or_none()
    if garage is None:
        db.rollback()
        raise _garage_not_found()
    codes = list(dict.fromkeys(category_codes))
    categories = db.scalars(
        select(ServiceCategory).where(
            ServiceCategory.code.in_(codes), ServiceCategory.is_active.is_(True)
        )
    ).all()
    unknown = set(codes) - {c.code for c in categories}
    if unknown:
        db.rollback()
        raise AppError(422, "unknown_category", f"Unknown categories: {', '.join(sorted(unknown))}")
    if service_radius_km is not None and not (0 < service_radius_km <= 500):
        db.rollback()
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
    audit.record(
        db,
        actor_id=actor_id,
        action=AuditAction.GARAGE_SERVICES_SET,
        entity_type=AuditEntity.GARAGE,
        entity_id=garage.id,
        details={
            "name": garage.name,
            "categories": sorted(codes),
            "service_radius_km": str(garage.service_radius_km),
        },
    )
    db.commit()


def remove_photo(
    db: Session,
    storage: Storage,
    *,
    garage_id: uuid.UUID,
    photo_id: uuid.UUID,
    actor_id: uuid.UUID,
    reason: str,
) -> None:
    """Remove any garage's uploaded photo for good, with the admin's reason."""
    garage = db.scalars(
        select(Garage).where(Garage.id == garage_id).with_for_update()
    ).one_or_none()
    if garage is None:
        db.rollback()
        raise _garage_not_found()
    workspace.delete_photo(
        db, storage, garage=garage, photo_id=photo_id, actor_id=actor_id, reason=reason
    )


# --- Admin screens: reading ---------------------------------------------------------


@dataclass(frozen=True)
class AdminMemberView:
    user_id: uuid.UUID
    full_name: str
    role: MembershipRole


@dataclass(frozen=True)
class AdminGarageView:
    id: uuid.UUID
    slug: str
    name: str
    description: str | None
    phone: str | None
    email: str | None
    website: str | None
    address_line: str
    city: str
    district: str | None
    latitude: float
    longitude: float
    service_radius_km: float
    verification_status: VerificationStatus
    is_demo: bool
    is_accepting_requests: bool
    created_at: datetime
    category_codes: list[str]
    members: list[AdminMemberView]
    photos: list[PhotoView]  # uploaded ones, cover first


def list_garages(
    db: Session,
    *,
    q: str | None,
    status: VerificationStatus | None,
    include_demo: bool,
    limit: int,
    offset: int,
) -> tuple[list[AdminGarageView], int]:
    """Every garage (pending, verified, suspended), newest first.

    `q` matches part of the name or slug. Demo garages are left out unless
    `include_demo`.
    """
    conditions = []
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        conditions.append(
            or_(Garage.name.ilike(pattern, escape="\\"), Garage.slug.ilike(pattern, escape="\\"))
        )
    if status is not None:
        conditions.append(Garage.verification_status == status.value)
    if not include_demo:
        conditions.append(Garage.is_demo.is_(False))
    total = db.scalar(select(func.count()).select_from(Garage).where(*conditions)) or 0
    rows = db.scalars(
        select(Garage)
        .where(*conditions)
        .order_by(Garage.created_at.desc(), Garage.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return _admin_views(db, list(rows)), total


def get_garage(db: Session, *, garage_id: uuid.UUID) -> AdminGarageView:
    garage = db.get(Garage, garage_id)
    if garage is None:
        raise _garage_not_found()
    return _admin_views(db, [garage])[0]


def _admin_views(db: Session, garages: list[Garage]) -> list[AdminGarageView]:
    ids = [g.id for g in garages]
    codes: dict[uuid.UUID, list[str]] = {i: [] for i in ids}
    members: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = {i: [] for i in ids}
    if ids:
        for garage_id, code in db.execute(
            select(GarageService.garage_id, ServiceCategory.code)
            .join(ServiceCategory, ServiceCategory.id == GarageService.service_category_id)
            .where(GarageService.garage_id.in_(ids))
            .order_by(ServiceCategory.position, ServiceCategory.code)
        ):
            codes[garage_id].append(code)
        for garage_id, user_id, role in db.execute(
            select(GarageMembership.garage_id, GarageMembership.user_id, GarageMembership.role)
            .where(GarageMembership.garage_id.in_(ids))
            .order_by(GarageMembership.role, GarageMembership.user_id)
        ):
            members[garage_id].append((user_id, role))
    photos = media.photos_of(db, OwnerType.GARAGE, ids)
    names = accounts_admin.full_names(db, [u for rows in members.values() for u, _ in rows])
    return [
        AdminGarageView(
            id=g.id,
            slug=g.slug,
            name=g.name,
            description=g.description,
            phone=g.phone,
            email=g.email,
            website=g.website,
            address_line=g.address_line,
            city=g.city,
            district=g.district,
            latitude=float(g.latitude),
            longitude=float(g.longitude),
            service_radius_km=float(g.service_radius_km),
            verification_status=VerificationStatus(g.verification_status),
            is_demo=g.is_demo,
            is_accepting_requests=g.is_accepting_requests,
            created_at=g.created_at,
            category_codes=codes[g.id],
            members=[
                AdminMemberView(user_id=u, full_name=names.get(u, ""), role=MembershipRole(r))
                for u, r in members[g.id]
            ],
            photos=photos.get(g.id, []),
        )
        for g in garages
    ]


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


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


def _garage_not_found() -> AppError:
    return AppError(404, "not_found", "Garage not found.")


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


# --- Service categories (admin) --------------------------------------------------------


@dataclass(frozen=True)
class AdminCategoryView:
    id: uuid.UUID
    code: str
    name_en: str
    name_az: str
    position: int
    is_active: bool
    garage_count: int  # garages offering it (any verification status, demo included)
    open_request_count: int  # filled in by the caller (repair_requests owns requests)


@dataclass(frozen=True)
class CategoryChanges:
    """Only the fields that are not None are changed. The code never changes:
    it is used in links (`/garages?category=BRAKES`), the CLI and demo data."""

    name_en: str | None = None
    name_az: str | None = None
    position: int | None = None


def list_categories(db: Session, *, open_requests: dict[uuid.UUID, int]) -> list[AdminCategoryView]:
    """Every category, shown and hidden, in display order."""
    categories = db.scalars(
        select(ServiceCategory).order_by(ServiceCategory.position, ServiceCategory.code)
    ).all()
    counts: dict[uuid.UUID, int] = {
        category_id: count
        for category_id, count in db.execute(
            select(GarageService.service_category_id, func.count()).group_by(
                GarageService.service_category_id
            )
        )
    }
    return [_category_view(c, counts.get(c.id, 0), open_requests.get(c.id, 0)) for c in categories]


def create_category(
    db: Session,
    *,
    code: str,
    name_en: str,
    name_az: str,
    position: int | None,
    actor_id: uuid.UUID,
) -> uuid.UUID:
    """Add a shown category. Without a position it goes last."""
    if db.scalar(select(ServiceCategory.id).where(ServiceCategory.code == code)) is not None:
        raise _code_taken()
    if position is None:
        last = db.scalar(select(func.max(ServiceCategory.position)))
        position = 0 if last is None else min(last + 10, CATEGORY_POSITION_MAX)
    category = ServiceCategory(code=code, name_en=name_en, name_az=name_az, position=position)
    db.add(category)
    try:
        db.flush()
    except IntegrityError as exc:
        # Two admins added the same code at once; the unique constraint decides.
        db.rollback()
        if "uq_service_categories_code" in str(exc.orig):
            raise _code_taken() from exc
        raise
    audit.record(
        db,
        actor_id=actor_id,
        action=AuditAction.CATEGORY_CREATED,
        entity_type=AuditEntity.SERVICE_CATEGORY,
        entity_id=category.id,
        details={"code": code, "name": name_en},
    )
    db.commit()
    return category.id


def update_category(
    db: Session, *, category_id: uuid.UUID, changes: CategoryChanges, actor_id: uuid.UUID
) -> None:
    """Rename or move a category. Audited with the old and new values of what changed."""
    category = _locked_category(db, category_id)
    changed: dict[str, list[str | int]] = {}
    for field in ("name_en", "name_az", "position"):
        new = getattr(changes, field)
        old = getattr(category, field)
        if new is not None and new != old:
            setattr(category, field, new)
            changed[field] = [old, new]
    if changed:
        audit.record(
            db,
            actor_id=actor_id,
            action=AuditAction.CATEGORY_UPDATED,
            entity_type=AuditEntity.SERVICE_CATEGORY,
            entity_id=category.id,
            details={"code": category.code, **changed},
        )
    db.commit()


def set_category_active(
    db: Session,
    *,
    category_id: uuid.UUID,
    active: bool,
    actor_id: uuid.UUID,
    open_requests: Callable[[Session], dict[uuid.UUID, int]],
) -> None:
    """Show or hide a category. Safe to repeat.

    A hidden category leaves the category lists, garage search filters and
    garage profiles, and cannot be chosen for new requests or posts. Existing
    requests, bookings and posts keep showing it. Hiding is refused while the
    category has OPEN requests: garages could no longer send offers on them.
    `open_requests` comes from the repair_requests module (garages may not
    import it). Nothing is ever deleted.
    """
    category = _locked_category(db, category_id)
    if category.is_active == active:
        db.rollback()
        return
    if not active:
        waiting = open_requests(db).get(category.id, 0)
        if waiting:
            db.rollback()
            raise AppError(
                409,
                "category_has_open_requests",
                f"{waiting} open request(s) use this category. Hide it once they are booked, "
                "cancelled or closed.",
            )
    category.is_active = active
    audit.record(
        db,
        actor_id=actor_id,
        action=AuditAction.CATEGORY_SHOWN if active else AuditAction.CATEGORY_HIDDEN,
        entity_type=AuditEntity.SERVICE_CATEGORY,
        entity_id=category.id,
        details={"code": category.code},
    )
    db.commit()


def get_category(
    db: Session, *, category_id: uuid.UUID, open_requests: dict[uuid.UUID, int]
) -> AdminCategoryView:
    category = db.get(ServiceCategory, category_id)
    if category is None:
        raise _category_not_found()
    garages = (
        db.scalar(
            select(func.count())
            .select_from(GarageService)
            .where(GarageService.service_category_id == category.id)
        )
        or 0
    )
    return _category_view(category, garages, open_requests.get(category.id, 0))


def _locked_category(db: Session, category_id: uuid.UUID) -> ServiceCategory:
    category = db.scalars(
        select(ServiceCategory).where(ServiceCategory.id == category_id).with_for_update()
    ).one_or_none()
    if category is None:
        db.rollback()
        raise _category_not_found()
    return category


def _category_view(
    category: ServiceCategory, garages: int, open_requests: int
) -> AdminCategoryView:
    return AdminCategoryView(
        id=category.id,
        code=category.code,
        name_en=category.name_en,
        name_az=category.name_az,
        position=category.position,
        is_active=category.is_active,
        garage_count=garages,
        open_request_count=open_requests,
    )


def _code_taken() -> AppError:
    return AppError(409, "category_code_taken", "Another category already uses this code.")


def _category_not_found() -> AppError:
    return AppError(404, "not_found", "Service category not found.")
