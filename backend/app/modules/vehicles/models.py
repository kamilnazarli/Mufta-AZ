"""Persistence model for vehicles. Other modules must not import this."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import Timestamps, UUIDPrimaryKey
from app.modules.vehicles.domain import (
    MAKE_MAX_LENGTH,
    MODEL_MAX_LENGTH,
    PLATE_MAX_LENGTH,
    VIN_PATTERN,
    YEAR_MIN,
    FuelType,
    Transmission,
)


def _in_or_null(column: str, values: type[FuelType] | type[Transmission]) -> str:
    allowed = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IS NULL OR {column} IN ({allowed})"


class Vehicle(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint("make <> ''", name="make_not_empty"),
        CheckConstraint("model <> ''", name="model_not_empty"),
        # The upper bound (next year) moves with time, so the app checks it.
        CheckConstraint(f"year >= {YEAR_MIN}", name="year_min"),
        CheckConstraint(_in_or_null("fuel_type", FuelType), name="fuel_type_valid"),
        CheckConstraint(_in_or_null("transmission", Transmission), name="transmission_valid"),
        CheckConstraint(
            "plate_number IS NULL OR (plate_number <> '' AND plate_number = upper(plate_number))",
            name="plate_number_normalized",
        ),
        CheckConstraint(f"vin IS NULL OR vin ~ '{VIN_PATTERN}'", name="vin_format"),
    )

    # A business record: an owner with cars cannot be deleted outright.
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    make: Mapped[str] = mapped_column(String(MAKE_MAX_LENGTH), nullable=False)
    model: Mapped[str] = mapped_column(String(MODEL_MAX_LENGTH), nullable=False)
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    fuel_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    transmission: Mapped[str | None] = mapped_column(String(20), nullable=True)
    plate_number: Mapped[str | None] = mapped_column(String(PLATE_MAX_LENGTH), nullable=True)
    vin: Mapped[str | None] = mapped_column(String(17), nullable=True)
    # Set when the customer removes the car; archived cars are kept for history.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
