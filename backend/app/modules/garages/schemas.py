"""API request/response schemas for garages. Separate from the ORM models.

Responses are built from the service's view dataclasses (`from_attributes`).
Money is `{"amount": "25.50", "currency": "AZN"}`: a decimal string, never a float.
"""

import uuid
from datetime import datetime, time
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from app.core.money import parse_azn
from app.core.schemas import MoneyFromQepik
from app.modules.accounts.schemas import Email, FullName, Password, Phone
from app.modules.garages.domain import (
    ANSWER_MAX_LENGTH,
    CATEGORY_CODE_MAX_LENGTH,
    CATEGORY_CODE_PATTERN,
    CATEGORY_NAME_MAX_LENGTH,
    CATEGORY_POSITION_MAX,
    HIDE_REASON_MAX_LENGTH,
    NAME_MAX_LENGTH,
    QUESTION_MAX_LENGTH,
    QUESTION_MIN_LENGTH,
    STARTING_PRICE_MAX_QEPIK,
)
from app.modules.media.schemas import PhotoResponse as UploadedPhotoResponse


class _FromView(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ServiceCategoryResponse(_FromView):
    id: uuid.UUID
    code: str
    name_en: str
    name_az: str


class PhotoResponse(_FromView):
    url: str
    alt: str


class RatingResponse(_FromView):
    average: float | None = Field(description="Average stars (1-5), one decimal; null if none")
    count: int


class CityResponse(_FromView):
    city: str
    garage_count: int


class GarageCardResponse(_FromView):
    """A garage in a list: what a card and a map marker need."""

    id: uuid.UUID
    slug: str
    name: str
    address_line: str
    city: str
    district: str | None
    latitude: float
    longitude: float
    phone: str | None = Field(description="Public business phone")
    is_demo: bool = Field(description="Fictional garage for development; not a real business")
    is_verified: bool = Field(description="Verified by Mufta.az (never true for demo garages)")
    cover_photo: PhotoResponse | None
    rating: RatingResponse
    distance_km: float | None = Field(description="Only when a location was given")
    services: list[ServiceCategoryResponse]
    starting_price: MoneyFromQepik = Field(
        description="Lowest 'from' price; for the chosen category when filtering by one"
    )
    is_open_now: bool | None = Field(description="Baku time; null when hours are not listed")


class ServicePriceResponse(_FromView):
    category: ServiceCategoryResponse
    starting_price: MoneyFromQepik = Field(description="'From' price; null = price on request")


class WorkingHoursResponse(_FromView):
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    opens_at: time
    closes_at: time


class GarageProfileResponse(GarageCardResponse):
    description: str | None
    email: str | None
    website: str | None
    is_accepting_requests: bool
    photos: list[PhotoResponse]
    service_prices: list[ServicePriceResponse]
    working_hours: list[WorkingHoursResponse] = Field(description="Baku time; missing day = closed")
    rating_breakdown: dict[int, int] = Field(description="Number of reviews per star value")


class ReviewResponse(_FromView):
    id: uuid.UUID
    rating: int
    comment: str | None
    author_name: str = Field(description="Public display name, e.g. 'Aysel M.'")
    is_demo: bool
    created_at: datetime


class AdminReviewResponse(_FromView):
    id: uuid.UUID
    garage_name: str
    garage_slug: str
    rating: int
    comment: str | None
    author_name: str
    is_demo: bool
    created_at: datetime
    hidden_at: datetime | None
    hidden_reason: str | None


class HideReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=3, max_length=HIDE_REASON_MAX_LENGTH),
    ] = Field(description="Why the review is hidden; kept for the record")


class QuestionResponse(_FromView):
    id: uuid.UUID
    question: str
    author_name: str
    created_at: datetime
    answer: str | None
    answered_at: datetime | None


class MembershipResponse(_FromView):
    garage_id: uuid.UUID
    slug: str
    name: str
    role: str


QuestionText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=QUESTION_MIN_LENGTH, max_length=QUESTION_MAX_LENGTH
    ),
]
AnswerText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=ANSWER_MAX_LENGTH)
]


class AskQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: QuestionText


class AnswerQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: AnswerText


# --- Admin: garages -----------------------------------------------------------------


class AdminMemberResponse(_FromView):
    user_id: uuid.UUID
    full_name: str
    role: str


class AdminGarageResponse(_FromView):
    id: uuid.UUID
    slug: str
    name: str
    description: str | None
    phone: str | None = Field(description="Public business phone")
    email: str | None = Field(description="Public business email")
    address_line: str
    city: str
    district: str | None
    latitude: float
    longitude: float
    service_radius_km: float
    verification_status: str = Field(description="PENDING, VERIFIED or SUSPENDED")
    is_demo: bool
    is_accepting_requests: bool
    created_at: datetime
    category_codes: list[str] = Field(description="Service categories the garage offers")
    members: list[AdminMemberResponse]
    photos: list[UploadedPhotoResponse] = Field(description="Uploaded photos, cover first")


GarageName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_LENGTH)
]
Line255 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Line80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class NewOwnerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email = Field(description="Login email of the owner's new garage-staff account")
    full_name: FullName
    password: Password = Field(
        description="Initial password; hand it to the owner privately (no email yet, D-4)"
    )


class CreateGarageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: GarageName
    description: Description | None = None
    phone: Phone | None = Field(default=None, description="Public business phone, +994…")
    email: Email | None = Field(default=None, description="Public business email")
    address_line: Line255
    city: Line80
    district: Line80 | None = None
    latitude: float = Field(ge=-90, le=90, description="Must be in Azerbaijan")
    longitude: float = Field(ge=-180, le=180, description="Must be in Azerbaijan")
    owner: NewOwnerRequest


class RemoveGaragePhotoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
    ] = Field(description="Why the photo is removed; kept in the audit log")


class SuspendGarageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
    ] = Field(description="Why the garage is suspended; kept in the audit log")


class SetServicesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_codes: list[Annotated[str, StringConstraints(max_length=40)]] = Field(
        max_length=50, description="Codes of active service categories; replaces the current set"
    )
    service_radius_km: float | None = Field(
        default=None, gt=0, le=500, description="Leave out to keep the current radius"
    )


# --- Admin: service categories ------------------------------------------------------

CategoryName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=CATEGORY_NAME_MAX_LENGTH),
]
CategoryPosition = Annotated[int, Field(ge=0, le=CATEGORY_POSITION_MAX)]


class AdminCategoryResponse(_FromView):
    id: uuid.UUID
    code: str
    name_en: str
    name_az: str
    position: int = Field(description="Display order, smallest first")
    is_active: bool = Field(description="False = hidden from customers and garages")
    garage_count: int = Field(description="Garages that offer it")
    open_request_count: int = Field(description="OPEN repair requests in it")


class CreateCategoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Annotated[
        str,
        BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
        StringConstraints(
            min_length=1, max_length=CATEGORY_CODE_MAX_LENGTH, pattern=CATEGORY_CODE_PATTERN
        ),
    ] = Field(description="Capital letters and _, e.g. GLASS (lower case is upper-cased); fixed")
    name_en: CategoryName
    name_az: CategoryName
    position: CategoryPosition | None = Field(default=None, description="Leave out to add it last")


class UpdateCategoryRequest(BaseModel):
    """Only the fields sent are changed. The code cannot be changed."""

    model_config = ConfigDict(extra="forbid")

    name_en: CategoryName | None = None
    name_az: CategoryName | None = None
    position: CategoryPosition | None = None


# --- Garage workspace: the owner edits the garage's own profile ----------------------

Website = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=255, pattern=r"^https?://[^\s/?#]+\.[^\s]+$"
    ),
]


def _starting_price(value: object) -> object:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError('send the price as a string such as "25.50"')
    qepik = parse_azn(value)
    if qepik > STARTING_PRICE_MAX_QEPIK:
        raise ValueError("starting price is too large")
    return qepik


StartingPrice = Annotated[int | None, BeforeValidator(_starting_price)]


class OwnProfileResponse(_FromView):
    garage_id: uuid.UUID
    slug: str
    name: str = Field(description="Changed only by an admin")
    address_line: str = Field(description="Changed only by an admin")
    city: str
    district: str | None
    verification_status: str
    is_demo: bool
    description: str | None
    phone: str | None = Field(description="Public business phone")
    email: str | None = Field(description="Public business email")
    website: str | None
    is_accepting_requests: bool = Field(description="Off: no new repair requests reach the garage")
    service_radius_km: float
    services: list[ServicePriceResponse] = Field(description="Active categories only")
    working_hours: list[WorkingHoursResponse] = Field(description="Baku time; missing day = closed")
    photos: list[UploadedPhotoResponse] = Field(description="Uploaded photos, cover first")
    my_role: str = Field(description="OWNER or STAFF")
    can_edit: bool = Field(description="Only the owner edits the profile")


class UpdateOwnProfileRequest(BaseModel):
    """Only the fields sent change; null clears a field."""

    model_config = ConfigDict(extra="forbid")

    description: Description | None = None
    phone: Phone | None = Field(default=None, description="Public business phone, +994…")
    email: Email | None = Field(default=None, description="Public business email")
    website: Website | None = Field(default=None, description="http:// or https:// address")
    is_accepting_requests: bool | None = Field(
        default=None, description="Pause (false) or resume (true) new repair requests"
    )


class OpeningHoursInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    opens_at: time
    closes_at: time


class SetWorkingHoursRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    working_hours: list[OpeningHoursInput] = Field(
        max_length=7, description="One window per open weekday, Baku time; leave a day out = closed"
    )


class ServiceChoiceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_code: Annotated[str, StringConstraints(max_length=CATEGORY_CODE_MAX_LENGTH)]
    starting_price: StartingPrice = Field(
        default=None, description='"From" price in AZN, e.g. "25.50"; null = price on request'
    )


class SetOwnServicesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    services: list[ServiceChoiceInput] = Field(
        max_length=50, description="Replaces the set of active categories the garage offers"
    )
    service_radius_km: float = Field(gt=0, le=500)
