"""Integration tests: database constraints on vehicles (PostgreSQL)."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.accounts.domain import Role
from app.modules.accounts.models import User
from app.modules.accounts.security import hash_password
from app.modules.vehicles.models import Vehicle


@pytest.fixture
def owner(db_session: Session) -> User:
    user = User(
        email=f"owner-{uuid.uuid4().hex[:8]}@example.az",
        password_hash=hash_password("correct horse battery"),
        full_name="Car Owner",
        role=Role.CUSTOMER.value,
    )
    db_session.add(user)
    db_session.flush()
    return user


def _vehicle(owner: User, **overrides: object) -> Vehicle:
    values: dict[str, object] = {
        "owner_id": owner.id,
        "make": "Toyota",
        "model": "Prius",
        "year": 2018,
    }
    values.update(overrides)
    return Vehicle(**values)


def test_minimal_vehicle_is_active(db_session: Session, owner: User) -> None:
    vehicle = _vehicle(owner)
    db_session.add(vehicle)
    db_session.flush()
    db_session.refresh(vehicle)

    assert vehicle.archived_at is None
    assert vehicle.fuel_type is None
    assert vehicle.created_at is not None


def test_full_vehicle_is_accepted(db_session: Session, owner: User) -> None:
    db_session.add(
        _vehicle(
            owner,
            fuel_type="HYBRID",
            transmission="AUTOMATIC",
            plate_number="10-AB-123",
            vin="1HGCM82633A004352",
            archived_at=datetime.now(UTC),
        )
    )
    db_session.flush()


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("make", "", "ck_vehicles_make_not_empty"),
        ("model", "", "ck_vehicles_model_not_empty"),
        ("year", 1949, "ck_vehicles_year_min"),
        ("fuel_type", "STEAM", "ck_vehicles_fuel_type_valid"),
        ("transmission", "CVT", "ck_vehicles_transmission_valid"),
        ("plate_number", "10-ab-123", "ck_vehicles_plate_number_normalized"),
        ("plate_number", "", "ck_vehicles_plate_number_normalized"),
        ("vin", "1HGCM82633AO04352", "ck_vehicles_vin_format"),
        ("vin", "1hgcm82633a004352", "ck_vehicles_vin_format"),
    ],
)
def test_vehicle_check_constraints(
    db_session: Session, owner: User, field: str, value: object, constraint: str
) -> None:
    db_session.add(_vehicle(owner, **{field: value}))

    with pytest.raises(IntegrityError, match=constraint):
        db_session.flush()


def test_vehicle_needs_an_existing_owner(db_session: Session, owner: User) -> None:
    vehicle = _vehicle(owner)
    vehicle.owner_id = uuid.uuid4()
    db_session.add(vehicle)

    with pytest.raises(IntegrityError, match="fk_vehicles_owner_id_users"):
        db_session.flush()


def test_owner_with_cars_cannot_be_deleted(db_session: Session, owner: User) -> None:
    db_session.add(_vehicle(owner))
    db_session.flush()

    db_session.delete(owner)
    with pytest.raises(IntegrityError, match="fk_vehicles_owner_id_users"):
        db_session.flush()


def test_duplicate_plates_are_allowed(db_session: Session, owner: User) -> None:
    db_session.add_all([_vehicle(owner, plate_number="10-AB-123") for _ in range(2)])
    db_session.flush()
