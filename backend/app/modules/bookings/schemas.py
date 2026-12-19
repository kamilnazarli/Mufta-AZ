"""API request/response schemas for bookings. Separate from the ORM models."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from app.core.schemas import RequiredMoneyFromQepik
from app.modules.bookings.domain import (
    MESSAGE_MAX_LENGTH,
    NOTE_MAX_LENGTH,
    REASON_MAX_LENGTH,
    REASON_MIN_LENGTH,
    BookingStatus,
    CompletionSource,
    DisputeResolution,
    DisputeStatus,
    ProposalItemKind,
    ProposalStatus,
)
from app.modules.garages.domain import RATING_MAX, RATING_MIN, REVIEW_COMMENT_MAX_LENGTH
from app.modules.media.schemas import PhotoResponse
from app.modules.repair_requests.domain import ITEMS_MAX, QUANTITY_MAX
from app.modules.repair_requests.schemas import (
    CategoryBrief,
    Description,
    GarageBrief,
    QuotationResponse,
    UnitPrice,
    VehicleBriefResponse,
)


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _to_minute_utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(second=0, microsecond=0)


Note = Annotated[
    str | None, StringConstraints(max_length=NOTE_MAX_LENGTH), AfterValidator(_blank_to_none)
]
Reason = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=REASON_MIN_LENGTH, max_length=REASON_MAX_LENGTH
    ),
]
ReviewComment = Annotated[
    str | None,
    StringConstraints(strip_whitespace=True, max_length=REVIEW_COMMENT_MAX_LENGTH),
    AfterValidator(_blank_to_none),
]
Message = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_MAX_LENGTH)
]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AcceptQuotation(_Input):
    appointment: Annotated[AwareDatetime, AfterValidator(_to_minute_utc)] | None = Field(
        default=None, description="One of the start times the garage offered, or null"
    )


class StatusChange(_Input):
    status: Literal[BookingStatus.IN_REPAIR, BookingStatus.AWAITING_CONFIRMATION] = Field(
        description="IN_REPAIR to start the work; AWAITING_CONFIRMATION when it is done"
    )
    note: Note = None


class ProgressCreate(_Input):
    message: Message


class ProposalItemCreate(_Input):
    kind: ProposalItemKind
    description: Description
    quantity: Decimal = Field(gt=0, le=QUANTITY_MAX, decimal_places=2, max_digits=6)
    unit_price: UnitPrice


class ProposalCreate(_Input):
    reason: Reason
    items: list[ProposalItemCreate] = Field(min_length=1, max_length=ITEMS_MAX)


class Decision(_Input):
    note: Note = None


class DisputeCreate(_Input):
    reason: Reason = Field(description="What is still wrong with the repair")


class ReviewCreate(_Input):
    rating: int = Field(ge=RATING_MIN, le=RATING_MAX, description="1 (poor) to 5 (excellent)")
    comment: ReviewComment = None


class DisputeResolve(_Input):
    resolution: DisputeResolution
    note: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=NOTE_MAX_LENGTH)
    ] = Field(description="The decision and its reason; shown to the customer and the garage")


# --- Responses ----------------------------------------------------------------------------


class _FromView(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BookingRequestResponse(_FromView):
    id: uuid.UUID
    title: str
    symptoms: str
    category: CategoryBrief | None
    vehicle: VehicleBriefResponse | None
    district: str
    latitude: float
    longitude: float
    address_details: str | None


class EventResponse(_FromView):
    from_status: BookingStatus | None
    to_status: BookingStatus
    actor_role: str = Field(examples=["GARAGE"])
    note: str | None
    created_at: datetime


class ProgressResponse(_FromView):
    id: uuid.UUID
    message: str
    author_name: str
    created_at: datetime
    photos: list[PhotoResponse]


class ProposalItemResponse(_FromView):
    kind: ProposalItemKind
    description: str
    quantity: str
    unit_price: RequiredMoneyFromQepik
    line_total: RequiredMoneyFromQepik


class ProposalResponse(_FromView):
    id: uuid.UUID
    status: ProposalStatus
    reason: str
    items: list[ProposalItemResponse]
    labor_total: RequiredMoneyFromQepik
    parts_total: RequiredMoneyFromQepik
    total: RequiredMoneyFromQepik
    created_at: datetime
    decided_at: datetime | None
    decision_note: str | None
    photos: list[PhotoResponse]


class DisputeResponse(_FromView):
    id: uuid.UUID
    booking_id: uuid.UUID
    status: DisputeStatus
    reason: str
    resolution: DisputeResolution | None
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None


class ReviewResponse(_FromView):
    id: uuid.UUID
    rating: int
    comment: str | None
    author_name: str
    created_at: datetime
    hidden: bool = Field(description="Hidden by an admin: not public and not in the rating")


class PriceResponse(_FromView):
    quotation_total: RequiredMoneyFromQepik
    approved_extra: RequiredMoneyFromQepik
    total: RequiredMoneyFromQepik


class BookingResponse(_FromView):
    id: uuid.UUID
    status: BookingStatus
    scheduled_for: datetime | None
    created_at: datetime
    done_marked_at: datetime | None
    auto_confirm_at: datetime | None = Field(
        description="When the repair completes by itself if the customer does not answer"
    )
    completed_at: datetime | None
    completion_source: CompletionSource | None
    request: BookingRequestResponse
    quotation: QuotationResponse
    garage: GarageBrief | None
    customer_name: str
    agreed_price: PriceResponse
    has_pending_proposal: bool
    events: list[EventResponse]
    progress: list[ProgressResponse]
    proposals: list[ProposalResponse]
    dispute: DisputeResponse | None
    review: ReviewResponse | None


class AdminDisputeResponse(_FromView):
    dispute: DisputeResponse
    booking: BookingResponse
