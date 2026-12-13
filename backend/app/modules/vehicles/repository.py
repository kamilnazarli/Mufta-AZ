"""Queries for vehicles. Repositories never commit; services own transactions."""

import uuid

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.modules.vehicles.models import Vehicle


def _active_of(owner_id: uuid.UUID) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return (Vehicle.owner_id == owner_id, Vehicle.archived_at.is_(None))


def list_active(
    db: Session, owner_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[Vehicle], int]:
    conditions = _active_of(owner_id)
    total = db.scalar(select(func.count()).select_from(Vehicle).where(*conditions)) or 0
    items = db.scalars(
        select(Vehicle)
        .where(*conditions)
        .order_by(Vehicle.created_at.desc(), Vehicle.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def get_owned(db: Session, owner_id: uuid.UUID, vehicle_id: uuid.UUID) -> Vehicle | None:
    """The owner's vehicle, archived or not. None for other people's vehicles."""
    return db.scalars(
        select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.owner_id == owner_id)
    ).one_or_none()


def get_many(db: Session, vehicle_ids: list[uuid.UUID]) -> list[Vehicle]:
    """Vehicles by id, archived or not (for repair history)."""
    if not vehicle_ids:
        return []
    return list(db.scalars(select(Vehicle).where(Vehicle.id.in_(vehicle_ids))))
