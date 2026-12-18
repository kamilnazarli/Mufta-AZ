"""API request/response schemas for repair requests and quotations. Separate from the ORM models.

Money in responses is `{"amount": "25.50", "currency": "AZN"}`. Money in
requests is a decimal string such as "25.50" (at most 2 decimal places).
Totals are never accepted from the client: the server computes them.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.core.money import parse_azn
from app.core.schemas import RequiredMoneyFromQepik
from app.modules.garages.domain import VerificationStatus
from app.modules.media.schemas import PhotoResponse
from app.modules.repair_requests.domain import (
    ADDRESS_MAX_LENGTH,
    APPOINTMENT_OPTIONS_MAX,
    DISTRICT_MAX_LENGTH,
    DURATION_HOURS_MAX,
    ITEM_DESCRIPTION_MAX_LENGTH,
    ITEMS_MAX,
    ITEMS_MIN,
    NOTES_MAX_LENGTH,
    QUANTITY_MAX,
    SYMPTOMS_MAX_LENGTH,
    SYMPTOMS_MIN_LENGTH,
    TITLE_MAX_LENGTH,
    UNIT_PRICE_MAX_QEPIK,
    ItemKind,
    PriceType,
    QuotationStatus,
    RequestStatus,
)


def _collapse(value: str) -> str:
    return " ".join(value.split())


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _unit_price(value: str) -> int:
    qepik = parse_azn(value)
    if qepik > UNIT_PRICE_MAX_QEPIK:
        raise ValueError("unit price is too large")
    return qepik


def _to_minute_utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(second=0, microsecond=0)


Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=TITLE_MAX_LENGTH),
    AfterValidator(_collapse),
]
Symptoms = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=SYMPTOMS_MIN_LENGTH, max_length=SYMPTOMS_MAX_LENGTH
    ),
]
District = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=DISTRICT_MAX_LENGTH),
    AfterValidator(_collapse),
]
Address = Annotated[
    str | None,
    StringConstraints(max_length=ADDRESS_MAX_LENGTH),
    AfterValidator(_blank_to_none),
]
Notes = Annotated[
    str | None,
    StringConstraints(max_length=NOTES_MAX_LENGTH),
    AfterValidator(_blank_to_none),
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=ITEM_DESCRIPTION_MAX_LENGTH),
    AfterValidator(_collapse),
]
UnitPrice = Annotated[
    str,
    StringConstraints(max_length=20),
    AfterValidator(_unit_price),
    Field(description='Price per unit in AZN as a decimal string, e.g. "25.50"'),
]
Appointment = Annotated[AwareDatetime, AfterValidator(_to_minute_utc)]


class _Input(BaseModel):
    # Unknown fields (e.g. "total", "status", "customer_id") are rejected.
    model_config = ConfigDict(extra="forbid")


class RepairRequestCreate(_Input):
    vehicle_id: uuid.UUID
    service_category_id: uuid.UUID
    title: Title
    symptoms: Symptoms
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    district: District
    address_details: Address = Field(
        default=None, description="Exact address; shown only to the garage you book"
    )
    garage_ids: list[uuid.UUID] = Field(
        min_length=1,
        max_length=20,
        description="Garages to send the request to (the limit is a server setting, 5 now)",
    )


class RepairRequestUpdate(_Input):
    """Partial edit: only the fields sent change. `address_details: null` removes it."""

    title: Title | None = None
    symptoms: Symptoms | None = None
    address_details: Address = None

    @model_validator(mode="after")
    def _check(self) -> "RepairRequestUpdate":
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        for name in ("title", "symptoms"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be empty")
        return self


class QuotationItemCreate(_Input):
    kind: ItemKind
    description: Description
    quantity: Decimal = Field(gt=0, le=QUANTITY_MAX, decimal_places=2, max_digits=6)
    unit_price: UnitPrice


class QuotationCreate(_Input):
    price_type: PriceType = Field(
        description="ESTIMATE may change after inspection; CONFIRMED is a firm price"
    )
    items: list[QuotationItemCreate] = Field(min_length=ITEMS_MIN, max_length=ITEMS_MAX)
    estimated_duration_hours: int = Field(ge=1, le=DURATION_HOURS_MAX)
    notes: Notes = Field(default=None, description="Explanation for the customer")
    appointment_options: list[Appointment] = Field(
        default_factory=list,
        max_length=APPOINTMENT_OPTIONS_MAX,
        description="Up to 3 start times you can offer; the customer picks one",
    )


# --- Responses ------------------------------------------------------------------------


class _FromView(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CategoryBrief(_FromView):
    id: uuid.UUID
    code: str
    name_en: str
    name_az: str


class VehicleBriefResponse(_FromView):
    id: uuid.UUID
    make: str
    model: str
    year: int
    plate_number: str | None


class RatingResponse(_FromView):
    average: float | None
    count: int


class GarageBrief(_FromView):
    id: uuid.UUID
    slug: str
    name: str
    city: str
    district: str | None
    address_line: str
    phone: str | None
    email: str | None
    latitude: float
    longitude: float
    rating: RatingResponse
    verification_status: VerificationStatus


class EligibleGarageResponse(_FromView):
    garage: GarageBrief
    distance_km: float


class QuotationItemResponse(_FromView):
    kind: ItemKind
    description: str
    quantity: str = Field(examples=["1.00"])
    unit_price: RequiredMoneyFromQepik
    line_total: RequiredMoneyFromQepik


class QuotationResponse(_FromView):
    id: uuid.UUID
    repair_request_id: uuid.UUID
    garage: GarageBrief | None
    status: QuotationStatus
    price_type: PriceType
    items: list[QuotationItemResponse]
    labor_total: RequiredMoneyFromQepik
    parts_total: RequiredMoneyFromQepik
    diagnostic_total: RequiredMoneyFromQepik
    total: RequiredMoneyFromQepik
    estimated_duration_hours: int
    notes: str | None
    appointment_options: list[datetime]
    created_at: datetime
    decided_at: datetime | None
    distance_km: float | None = Field(
        description="From the request location to the garage (customer view only)"
    )
    request_title: str | None = Field(
        default=None, description="The request's title (garage offer list only)"
    )


class RepairRequestResponse(_FromView):
    id: uuid.UUID
    status: RequestStatus
    title: str
    symptoms: str
    category: CategoryBrief | None
    vehicle: VehicleBriefResponse | None
    latitude: float
    longitude: float
    district: str
    address_details: str | None
    recipients: list[GarageBrief]
    live_quote_count: int
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None
    photos: list[PhotoResponse]


class GarageRepairRequestResponse(_FromView):
    id: uuid.UUID
    status: RequestStatus
    title: str
    symptoms: str
    category: CategoryBrief | None
    vehicle: VehicleBriefResponse | None
    customer_name: str
    approximate_latitude: float = Field(description="Rounded to about 1 km")
    approximate_longitude: float
    district: str
    distance_km: float | None
    created_at: datetime
    my_quotation: QuotationResponse | None
    photos: list[PhotoResponse] = Field(
        description="Shown while the request is open, and to the booked garage"
    )
