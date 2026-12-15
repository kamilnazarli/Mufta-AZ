"""Vehicle use cases. This is the module's public interface for other modules.

Every function is scoped to one owner: other people's vehicles behave as if
they do not exist (404), so vehicle IDs cannot be probed. Archived vehicles
are hidden from the customer but kept for repair history.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.vehicles import repository
from app.modules.vehicles.domain import FuelType, Transmission
from app.modules.vehicles.models import Vehicle


@dataclass(frozen=True)
class VehicleView:
    """A vehicle as other layers and modules see it (no ORM objects)."""

    id: uuid.UUID
    owner_id: uuid.UUID
    make: str
    model: str
    year: int
    fuel_type: FuelType | None
    transmission: Transmission | None
    plate_number: str | None
    vin: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class VehicleData:
    """Validated and normalized input (the API schemas do the checking)."""

    make: str
    model: str
    year: int
    fuel_type: FuelType | None = None
    transmission: Transmission | None = None
    plate_number: str | None = None
    vin: str | None = None


@dataclass(frozen=True)
class VehicleChanges:
    """A partial update. Only the fields named in `fields` are applied."""

    values: dict[str, object] = field(default_factory=dict)
    fields: frozenset[str] = frozenset()


_UPDATABLE = frozenset(
    {"make", "model", "year", "fuel_type", "transmission", "plate_number", "vin"}
)


def list_vehicles(
    db: Session, *, owner_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[VehicleView], int]:
    items, total = repository.list_active(db, owner_id, limit=limit, offset=offset)
    return [_view(v) for v in items], total


def get_vehicle(db: Session, *, owner_id: uuid.UUID, vehicle_id: uuid.UUID) -> VehicleView:
    return _view(_get_active(db, owner_id, vehicle_id))


def add_vehicle(db: Session, *, owner_id: uuid.UUID, data: VehicleData) -> VehicleView:
    vehicle = Vehicle(
        owner_id=owner_id,
        make=data.make,
        model=data.model,
        year=data.year,
        fuel_type=_value(data.fuel_type),
        transmission=_value(data.transmission),
        plate_number=data.plate_number,
        vin=data.vin,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return _view(vehicle)


def update_vehicle(
    db: Session, *, owner_id: uuid.UUID, vehicle_id: uuid.UUID, changes: VehicleChanges
) -> VehicleView:
    """Archived vehicles cannot be edited (they are not found)."""
    vehicle = _get_active(db, owner_id, vehicle_id)
    for name in changes.fields & _UPDATABLE:
        value = changes.values.get(name)
        if name in ("make", "model", "year") and value is None:
            continue  # required fields are never cleared (the schema rejects null)
        setattr(vehicle, name, _value(value))
    db.commit()
    db.refresh(vehicle)
    return _view(vehicle)


def archive_vehicle(
    db: Session, *, owner_id: uuid.UUID, vehicle_id: uuid.UUID, now: datetime
) -> None:
    """Remove the vehicle from the owner's list, keeping it for history.

    Safe to repeat: archiving an already archived vehicle changes nothing.
    """
    vehicle = repository.get_owned(db, owner_id, vehicle_id)
    if vehicle is None:
        raise _not_found()
    if vehicle.archived_at is None:
        vehicle.archived_at = now
        db.commit()


def vehicles_by_id(db: Session, vehicle_ids: list[uuid.UUID]) -> dict[uuid.UUID, VehicleView]:
    """Vehicles by id, archived or not, for modules that show repair history.

    No ownership check: the caller must already have authorized access to the
    record (for example a repair request) that refers to these vehicles.
    """
    return {v.id: _view(v) for v in repository.get_many(db, vehicle_ids)}


def _get_active(db: Session, owner_id: uuid.UUID, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = repository.get_owned(db, owner_id, vehicle_id)
    if vehicle is None or vehicle.archived_at is not None:
        raise _not_found()
    return vehicle


def _value(value: object) -> object:
    """Enums are stored as their string value."""
    return value.value if isinstance(value, FuelType | Transmission) else value


def _view(vehicle: Vehicle) -> VehicleView:
    return VehicleView(
        id=vehicle.id,
        owner_id=vehicle.owner_id,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
        fuel_type=FuelType(vehicle.fuel_type) if vehicle.fuel_type else None,
        transmission=Transmission(vehicle.transmission) if vehicle.transmission else None,
        plate_number=vehicle.plate_number,
        vin=vehicle.vin,
        created_at=vehicle.created_at,
        updated_at=vehicle.updated_at,
    )


def _not_found() -> AppError:
    return AppError(404, "not_found", "Vehicle not found.")
