"""API request/response schemas for vehicles. Separate from the ORM model."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints, model_validator

from app.modules.vehicles.domain import (
    MAKE_MAX_LENGTH,
    MODEL_MAX_LENGTH,
    PLATE_MAX_LENGTH,
    YEAR_MIN,
    FuelType,
    Transmission,
    normalize_plate,
    normalize_text,
    normalize_vin,
    vin_is_valid,
    year_is_valid,
    year_max,
)


def _year(value: int) -> int:
    today = datetime.now(UTC).date()
    if not year_is_valid(value, today):
        raise ValueError(f"year must be between {YEAR_MIN} and {year_max(today)}")
    return value


def _plate(value: str) -> str:
    plate = normalize_plate(value)
    if not plate:
        raise ValueError("plate number cannot be empty; send null to remove it")
    if len(plate) > PLATE_MAX_LENGTH:
        raise ValueError(f"plate number must be at most {PLATE_MAX_LENGTH} characters")
    return plate


def _vin(value: str) -> str:
    vin = normalize_vin(value)
    if not vin_is_valid(vin):
        raise ValueError("VIN must be 17 letters and digits, without I, O or Q")
    return vin


Make = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAKE_MAX_LENGTH),
    AfterValidator(normalize_text),
]
Model = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MODEL_MAX_LENGTH),
    AfterValidator(normalize_text),
]
Year = Annotated[int, AfterValidator(_year)]
Plate = Annotated[str, StringConstraints(max_length=40), AfterValidator(_plate)]
Vin = Annotated[str, StringConstraints(max_length=40), AfterValidator(_vin)]


class _Input(BaseModel):
    # Unknown fields (e.g. "owner_id") are rejected, never silently ignored.
    model_config = ConfigDict(extra="forbid")


class VehicleCreate(_Input):
    make: Make
    model: Model
    year: Year
    fuel_type: FuelType | None = None
    transmission: Transmission | None = None
    plate_number: Plate | None = None
    vin: Vin | None = None


class VehicleUpdate(_Input):
    """Partial update: only the fields sent change. Optional fields accept null to clear."""

    make: Make | None = None
    model: Model | None = None
    year: Year | None = None
    fuel_type: FuelType | None = None
    transmission: Transmission | None = None
    plate_number: Plate | None = None
    vin: Vin | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self) -> "VehicleUpdate":
        for name in ("make", "model", "year"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class VehicleResponse(BaseModel):
    id: uuid.UUID
    make: str
    model: str
    year: int
    fuel_type: FuelType | None
    transmission: Transmission | None
    plate_number: str | None
    vin: str | None
    created_at: datetime
    updated_at: datetime
