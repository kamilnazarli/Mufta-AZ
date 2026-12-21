"""Garage self-management: the garage's own staff read and edit its profile.

Owner decision (2026-12-16): the garage's OWNER edits the description and
public contacts, working hours, services with starting prices and service
radius, and pauses or resumes new requests. Name, address and map location
stay with the admin. The OWNER also adds and removes photos (2026-12-19).
STAFF members can read the profile but not change it.

Every change is one transaction and is written to the audit log, only when
something changed.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity
from app.modules.garages import repository
from app.modules.garages.domain import MembershipRole
from app.modules.garages.models import Garage, GarageService, GarageWorkingHours, ServiceCategory
from app.modules.garages.service import CategoryView, HoursView, ServicePriceView
from app.modules.media import service as media
from app.modules.media.domain import OwnerType, ProcessedPhoto
from app.modules.media.service import PhotoView
from app.modules.media.storage import Storage, StorageError
from app.modules.notifications.contact_guard import ContactPlace, refuse_contacts

SERVICE_RADIUS_MAX_KM = Decimal(500)


@dataclass(frozen=True)
class OwnProfileView:
    garage_id: uuid.UUID
    slug: str
    name: str
    address_line: str
    city: str
    district: str | None
    verification_status: str
    is_demo: bool
    description: str | None
    phone: str | None
    email: str | None
    website: str | None
    is_accepting_requests: bool
    service_radius_km: Decimal
    services: list[ServicePriceView]
    working_hours: list[HoursView]
    photos: list[PhotoView]
    my_role: str
    can_edit: bool


# Fields the owner may change with `update_profile`; `None` clears a contact.
PROFILE_FIELDS = ("description", "phone", "email", "website")


@dataclass(frozen=True)
class ServiceChoice:
    category_code: str
    starting_price: int | None  # qəpik; None = price on request


def get_profile(db: Session, *, user_id: uuid.UUID, garage_id: uuid.UUID) -> OwnProfileView:
    """Any member of the garage can read its profile; others get 404."""
    role = _role(db, user_id, garage_id)
    garage = db.get(Garage, garage_id)
    if garage is None:  # pragma: no cover - membership implies the garage exists
        raise _not_found()
    return _view(db, garage, role)


def update_profile(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    changes: dict[str, str | None],
    accepting_requests: bool | None,
) -> OwnProfileView:
    """Change the description, public contacts and/or the 'accepting new requests' switch."""
    garage = _owned_garage(db, user_id, garage_id)
    # The description is public; the contacts are not (owner decisions, 2026-12-21).
    refuse_contacts(
        db,
        actor_id=user_id,
        place=ContactPlace.GARAGE_DESCRIPTION,
        texts=[changes.get("description")],
    )
    changed: dict[str, object] = {}
    for name, value in changes.items():
        if name not in PROFILE_FIELDS:  # pragma: no cover - the schema only sends these
            raise ValueError(name)
        old = getattr(garage, name)
        if old == value:
            continue
        setattr(garage, name, value)
        # The description can be long: the log notes that it changed, not the text.
        changed[name] = "changed" if name == "description" else [old, value]
    if changed:
        audit.record(
            db,
            actor_id=user_id,
            action=AuditAction.GARAGE_PROFILE_UPDATED,
            entity_type=AuditEntity.GARAGE,
            entity_id=garage.id,
            details={"name": garage.name, "changes": changed},
        )
    if accepting_requests is not None and accepting_requests != garage.is_accepting_requests:
        garage.is_accepting_requests = accepting_requests
        audit.record(
            db,
            actor_id=user_id,
            action=(
                AuditAction.GARAGE_REQUESTS_RESUMED
                if accepting_requests
                else AuditAction.GARAGE_REQUESTS_PAUSED
            ),
            entity_type=AuditEntity.GARAGE,
            entity_id=garage.id,
            details={"name": garage.name},
        )
    db.commit()
    return _view(db, garage, MembershipRole.OWNER)


def set_working_hours(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    hours: Sequence[tuple[int, time, time]],
) -> OwnProfileView:
    """Replace the weekly opening hours: one window per weekday; a missing day is closed."""
    weekdays = [weekday for weekday, _, _ in hours]
    if len(set(weekdays)) != len(weekdays):
        raise AppError(422, "duplicate_weekday", "Give each weekday at most once.")
    for _, opens_at, closes_at in hours:
        if closes_at <= opens_at:
            raise AppError(422, "invalid_hours", "Closing time must be after opening time.")
    garage = _owned_garage(db, user_id, garage_id)
    current = {h.weekday: h for h in repository.hours_of(db, [garage.id])}
    before = {d: (h.opens_at, h.closes_at) for d, h in current.items()}
    after = {weekday: (opens_at, closes_at) for weekday, opens_at, closes_at in hours}
    if before != after:
        for weekday, old_row in current.items():
            if weekday not in after:
                db.delete(old_row)
        for weekday, (opens_at, closes_at) in after.items():
            row = current.get(weekday)
            if row is None:
                db.add(
                    GarageWorkingHours(
                        garage_id=garage.id, weekday=weekday, opens_at=opens_at, closes_at=closes_at
                    )
                )
            else:
                row.opens_at, row.closes_at = opens_at, closes_at
        audit.record(
            db,
            actor_id=user_id,
            action=AuditAction.GARAGE_HOURS_SET,
            entity_type=AuditEntity.GARAGE,
            entity_id=garage.id,
            details={
                "name": garage.name,
                "hours": [
                    [weekday, f"{o:%H:%M}", f"{c:%H:%M}"]
                    for weekday, (o, c) in sorted(after.items())
                ],
            },
        )
    db.commit()
    return _view(db, garage, MembershipRole.OWNER)


def set_services(
    db: Session,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    services: Sequence[ServiceChoice],
    service_radius_km: Decimal,
) -> OwnProfileView:
    """Replace the categories the garage offers, their starting prices and its radius.

    These decide which repair requests reach the garage (DESIGN.md §8). Only
    active categories can be chosen; a category an admin has hidden stays on
    the garage untouched, so showing it again restores it.
    """
    codes = [s.category_code for s in services]
    if len(set(codes)) != len(codes):
        raise AppError(422, "duplicate_category", "Give each service at most once.")
    if not (0 < service_radius_km <= SERVICE_RADIUS_MAX_KM):
        raise AppError(422, "invalid_radius", "The service radius must be between 0 and 500 km.")
    garage = _owned_garage(db, user_id, garage_id)
    categories = {
        c.code: c
        for c in db.scalars(
            select(ServiceCategory).where(
                ServiceCategory.code.in_(codes), ServiceCategory.is_active.is_(True)
            )
        )
    }
    unknown = set(codes) - categories.keys()
    if unknown:
        db.rollback()
        raise AppError(422, "unknown_category", f"Unknown categories: {', '.join(sorted(unknown))}")
    existing = {
        row.service_category_id: row
        for row in db.scalars(
            select(GarageService)
            .join(ServiceCategory, ServiceCategory.id == GarageService.service_category_id)
            .where(GarageService.garage_id == garage.id, ServiceCategory.is_active.is_(True))
        )
    }
    wanted = {categories[s.category_code].id: s.starting_price for s in services}
    changed = garage.service_radius_km != service_radius_km
    for category_id, old_service in existing.items():
        if category_id not in wanted:
            db.delete(old_service)
            changed = True
    for category_id, price in wanted.items():
        row = existing.get(category_id)
        if row is None:
            db.add(
                GarageService(
                    garage_id=garage.id, service_category_id=category_id, price_from=price
                )
            )
            changed = True
        elif row.price_from != price:
            row.price_from = price
            changed = True
    if changed:
        garage.service_radius_km = service_radius_km
        audit.record(
            db,
            actor_id=user_id,
            action=AuditAction.GARAGE_SERVICES_SET,
            entity_type=AuditEntity.GARAGE,
            entity_id=garage.id,
            details={
                "name": garage.name,
                "categories": sorted(codes),
                "starting_prices": {
                    s.category_code: s.starting_price for s in sorted(services, key=_by_code)
                },
                "service_radius_km": str(service_radius_km),
            },
        )
    db.commit()
    return _view(db, garage, MembershipRole.OWNER)


def add_photo(
    db: Session,
    storage: Storage,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    photo: ProcessedPhoto,
    max_photos: int,
) -> PhotoView:
    """Add a public photo; the garage's oldest photo is its cover."""
    garage = _owned_garage(db, user_id, garage_id)
    if media.count_photos(db, OwnerType.GARAGE, garage.id) >= max_photos:
        db.rollback()
        raise AppError(422, "too_many_photos", f"You can add at most {max_photos} photos here.")
    try:
        view, key = media.store_photo(
            db,
            storage,
            owner_type=OwnerType.GARAGE,
            owner_id=garage.id,
            uploaded_by=user_id,
            photo=photo,
        )
    except StorageError:
        db.rollback()
        raise media.storage_unavailable() from None
    try:
        audit.record(
            db,
            actor_id=user_id,
            action=AuditAction.GARAGE_PHOTO_ADDED,
            entity_type=AuditEntity.GARAGE,
            entity_id=garage.id,
            details={"name": garage.name, "photo_id": str(view.id)},
        )
        db.commit()
    except Exception:
        db.rollback()
        media.discard_file(storage, key)
        raise
    return view


def remove_photo(
    db: Session,
    storage: Storage,
    *,
    user_id: uuid.UUID,
    garage_id: uuid.UUID,
    photo_id: uuid.UUID,
) -> None:
    garage = _owned_garage(db, user_id, garage_id)
    delete_photo(db, storage, garage=garage, photo_id=photo_id, actor_id=user_id, reason=None)


def delete_photo(
    db: Session,
    storage: Storage,
    *,
    garage: Garage,
    photo_id: uuid.UUID,
    actor_id: uuid.UUID,
    reason: str | None,
) -> None:
    """Delete one uploaded photo and commit, for the owner and for admins (`admin.remove_photo`).
    The caller has checked access and locked the garage."""
    key = media.remove_photo(
        db, owner_type=OwnerType.GARAGE, owner_id=garage.id, attachment_id=photo_id
    )
    if key is None:
        db.rollback()
        raise AppError(404, "not_found", "Photo not found.")
    details = {"name": garage.name, "photo_id": str(photo_id)}
    if reason:
        details["reason"] = reason
    audit.record(
        db,
        actor_id=actor_id,
        action=AuditAction.GARAGE_PHOTO_REMOVED,
        entity_type=AuditEntity.GARAGE,
        entity_id=garage.id,
        details=details,
    )
    db.commit()
    media.discard_file(storage, key)


# --- helpers -----------------------------------------------------------------------


def _by_code(choice: ServiceChoice) -> str:
    return choice.category_code


def _role(db: Session, user_id: uuid.UUID, garage_id: uuid.UUID) -> MembershipRole:
    role = repository.membership_role(db, user_id, garage_id)
    if role is None:
        raise _not_found()
    return MembershipRole(role)


def _owned_garage(db: Session, user_id: uuid.UUID, garage_id: uuid.UUID) -> Garage:
    """The garage, locked for the change; only its OWNER may edit (404 for non-members)."""
    if _role(db, user_id, garage_id) is not MembershipRole.OWNER:
        raise AppError(403, "owner_only", "Only the garage's owner can change its profile.")
    garage = db.scalars(select(Garage).where(Garage.id == garage_id).with_for_update()).one()
    return garage


def _view(db: Session, garage: Garage, role: MembershipRole) -> OwnProfileView:
    services = repository.services_of(db, [garage.id])
    hours = repository.hours_of(db, [garage.id])
    return OwnProfileView(
        garage_id=garage.id,
        slug=garage.slug,
        name=garage.name,
        address_line=garage.address_line,
        city=garage.city,
        district=garage.district,
        verification_status=garage.verification_status,
        is_demo=garage.is_demo,
        description=garage.description,
        phone=garage.phone,
        email=garage.email,
        website=garage.website,
        is_accepting_requests=garage.is_accepting_requests,
        service_radius_km=garage.service_radius_km,
        services=[
            ServicePriceView(CategoryView(c.id, c.code, c.name_en, c.name_az), price)
            for _, c, price in services
        ],
        working_hours=[HoursView(h.weekday, h.opens_at, h.closes_at) for h in hours],
        photos=media.photos_of(db, OwnerType.GARAGE, [garage.id]).get(garage.id, []),
        my_role=role.value,
        can_edit=role is MembershipRole.OWNER,
    )


def _not_found() -> AppError:
    return AppError(404, "not_found", "Garage not found.")
