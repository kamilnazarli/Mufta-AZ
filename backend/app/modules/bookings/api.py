"""HTTP routes for bookings. Each route calls one service function.

- Customer: /repair-requests/{id}/quotations/{qid}/accept and /bookings/...
- Garage: /garage/{garage_id}/bookings/... (membership checked on every call)
- Admin: /admin/disputes and /admin/bookings/{id}
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts.dependencies import require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.bookings import service
from app.modules.bookings.domain import BookingStatus, DisputeStatus
from app.modules.bookings.schemas import (
    AcceptQuotation,
    AdminDisputeResponse,
    BookingResponse,
    Decision,
    DisputeCreate,
    DisputeResolve,
    ProgressCreate,
    ProposalCreate,
    ReviewCreate,
    StatusChange,
)
from app.modules.bookings.service import BookingView, ProposalItemInput
from app.modules.media.domain import OwnerType
from app.modules.media.schemas import PhotoResponse
from app.modules.media.service import PhotoView
from app.modules.media.storage import Storage, get_storage
from app.modules.media.upload import UPLOAD_DESCRIPTION, receive_photo

accept_router = APIRouter(prefix="/repair-requests", tags=["bookings"])
router = APIRouter(prefix="/bookings", tags=["bookings"])
garage_router = APIRouter(prefix="/garage/{garage_id}/bookings", tags=["garage workspace"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])

DbDep = Annotated[Session, Depends(get_db)]
CustomerDep = Annotated[CurrentUser, Depends(require_role(Role.CUSTOMER))]
GarageStaffDep = Annotated[CurrentUser, Depends(require_role(Role.GARAGE_STAFF))]
AdminDep = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]
StorageDep = Annotated[Storage, Depends(get_storage)]

# Photo uploads per garage user: a busy day of progress photos within an hour.
PHOTOS_PER_GARAGE_USER = (120, 60 * 60)


@dataclass
class BookingLimiters:
    photos: RateLimiter = field(default_factory=lambda: RateLimiter(*PHOTOS_PER_GARAGE_USER))


_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Wrong role, or CSRF check failed (`csrf_failed`)"},
    404: {"description": "No such booking, offer, proposal, dispute or garage of yours"},
    409: {
        "description": "State conflict: `invalid_state_transition`, `quote_already_accepted`, "
        "`request_not_open`, `quotation_not_available`, `garage_suspended`, "
        "`additional_work_pending`, "
        "`proposal_pending`, `proposal_already_decided`, `dispute_exists`, "
        "`dispute_resolved`, `booking_closed`"
    },
    411: {"description": "The upload has no Content-Length (`length_required`)"},
    413: {"description": "The photo is larger than the limit (`photo_too_large`)"},
    415: {"description": "Not a readable JPEG, PNG or WebP photo (`unsupported_photo`)"},
    422: {
        "description": "Invalid input, `invalid_appointment`, `total_not_positive`, "
        "`too_many_photos`, `photo_missing` or `contact_info_not_allowed` (review comment)"
    },
    429: {"description": "Too many uploads (`rate_limited`); see Retry-After"},
    503: {"description": "Photo storage is unavailable (`storage_unavailable`)"},
}


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {code: _ERRORS[code] for code in codes}


def _page[T](items: list[T], total: int, page: Any) -> dict[str, Any]:
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


def _now() -> datetime:
    return datetime.now(UTC)


def _days() -> int:
    return get_settings().auto_confirm_days


StatusFilter = Annotated[
    list[BookingStatus] | None, Query(description="Only these statuses (repeat the parameter)")
]


# --- Customer --------------------------------------------------------------------------------


@accept_router.post(
    "/{request_id}/quotations/{quotation_id}/accept",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Accept an offer: creates the confirmed booking",
    description="Safe to repeat: accepting the same offer again returns the existing booking "
    "with 200. Accepting another offer after one was accepted returns 409.",
    responses={
        200: {"description": "Already accepted: the existing booking"},
        **_errors(401, 403, 404, 409, 422),
    },
)
def accept(
    request_id: uuid.UUID,
    quotation_id: uuid.UUID,
    body: AcceptQuotation,
    response: Response,
    db: DbDep,
    user: CustomerDep,
) -> BookingView:
    booking, created = service.accept_quotation(
        db,
        customer_id=user.id,
        request_id=request_id,
        quotation_id=quotation_id,
        appointment=body.appointment,
        now=_now(),
        auto_days=_days(),
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return booking


@router.get(
    "",
    response_model=Page[BookingResponse],
    summary="Your bookings, newest first",
    responses=_errors(401, 403),
)
def list_my_bookings(
    db: DbDep,
    user: CustomerDep,
    page: PageParamsDep,
    status: StatusFilter = None,
    repair_request_id: Annotated[
        uuid.UUID | None, Query(description="Only the booking for this request")
    ] = None,
) -> dict[str, Any]:
    items, total = service.list_customer_bookings(
        db,
        customer_id=user.id,
        statuses=status,
        repair_request_id=repair_request_id,
        limit=page.limit,
        offset=page.offset,
        now=_now(),
        auto_days=_days(),
    )
    return _page(items, total, page)


@router.get(
    "/{booking_id}",
    response_model=BookingResponse,
    summary="One of your bookings, with its full history",
    responses=_errors(401, 403, 404),
)
def get_my_booking(booking_id: uuid.UUID, db: DbDep, user: CustomerDep) -> BookingView:
    return service.customer_booking(
        db, customer_id=user.id, booking_id=booking_id, now=_now(), auto_days=_days()
    )


@router.post(
    "/{booking_id}/confirm-completion",
    response_model=BookingResponse,
    summary="Confirm the garage finished the repair (safe to repeat)",
    responses=_errors(401, 403, 404, 409),
)
def confirm_completion(booking_id: uuid.UUID, db: DbDep, user: CustomerDep) -> BookingView:
    return service.confirm_completion(
        db, customer_id=user.id, booking_id=booking_id, now=_now(), auto_days=_days()
    )


@router.post(
    "/{booking_id}/dispute",
    response_model=BookingResponse,
    summary="Disagree that the repair is done: our team reviews it",
    responses=_errors(401, 403, 404, 409, 422),
)
def open_dispute(
    booking_id: uuid.UUID, body: DisputeCreate, db: DbDep, user: CustomerDep
) -> BookingView:
    return service.open_dispute(
        db,
        customer_id=user.id,
        booking_id=booking_id,
        reason=body.reason,
        now=_now(),
        auto_days=_days(),
    )


@router.post(
    "/{booking_id}/review",
    response_model=BookingResponse,
    status_code=201,
    summary="Review the garage after a completed repair (one review, no edits)",
    responses=_errors(401, 403, 404, 409, 422),
)
def review_booking(
    booking_id: uuid.UUID, body: ReviewCreate, db: DbDep, user: CustomerDep
) -> BookingView:
    return service.review_booking(
        db,
        customer_id=user.id,
        booking_id=booking_id,
        rating=body.rating,
        comment=body.comment,
        now=_now(),
        auto_days=_days(),
    )


@router.post(
    "/{booking_id}/additional-work/{proposal_id}/approve",
    response_model=BookingResponse,
    summary="Approve proposed extra work (safe to repeat)",
    responses=_errors(401, 403, 404, 409, 422),
)
def approve_proposal(
    booking_id: uuid.UUID, proposal_id: uuid.UUID, body: Decision, db: DbDep, user: CustomerDep
) -> BookingView:
    return service.decide_proposal(
        db,
        customer_id=user.id,
        booking_id=booking_id,
        proposal_id=proposal_id,
        approve=True,
        note=body.note,
        now=_now(),
        auto_days=_days(),
    )


@router.post(
    "/{booking_id}/additional-work/{proposal_id}/reject",
    response_model=BookingResponse,
    summary="Reject proposed extra work (safe to repeat)",
    responses=_errors(401, 403, 404, 409, 422),
)
def reject_proposal(
    booking_id: uuid.UUID, proposal_id: uuid.UUID, body: Decision, db: DbDep, user: CustomerDep
) -> BookingView:
    return service.decide_proposal(
        db,
        customer_id=user.id,
        booking_id=booking_id,
        proposal_id=proposal_id,
        approve=False,
        note=body.note,
        now=_now(),
        auto_days=_days(),
    )


# --- Garage ----------------------------------------------------------------------------------


@garage_router.get(
    "",
    response_model=Page[BookingResponse],
    summary="Your garage's bookings, newest first",
    responses=_errors(401, 403, 404),
)
def list_garage_bookings(
    garage_id: uuid.UUID,
    db: DbDep,
    user: GarageStaffDep,
    page: PageParamsDep,
    status: StatusFilter = None,
) -> dict[str, Any]:
    items, total = service.list_garage_bookings(
        db,
        user_id=user.id,
        garage_id=garage_id,
        statuses=status,
        limit=page.limit,
        offset=page.offset,
        now=_now(),
        auto_days=_days(),
    )
    return _page(items, total, page)


@garage_router.get(
    "/{booking_id}",
    response_model=BookingResponse,
    summary="A booking of your garage (with the exact address)",
    responses=_errors(401, 403, 404),
)
def get_garage_booking(
    garage_id: uuid.UUID, booking_id: uuid.UUID, db: DbDep, user: GarageStaffDep
) -> BookingView:
    return service.garage_booking(
        db,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        now=_now(),
        auto_days=_days(),
    )


@garage_router.post(
    "/{booking_id}/status",
    response_model=BookingResponse,
    summary="Start the repair (IN_REPAIR) or mark it done (AWAITING_CONFIRMATION)",
    responses=_errors(401, 403, 404, 409, 422),
)
def change_status(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    body: StatusChange,
    db: DbDep,
    user: GarageStaffDep,
) -> BookingView:
    return service.change_status(
        db,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        target=BookingStatus(body.status),
        note=body.note,
        now=_now(),
        auto_days=_days(),
    )


@garage_router.post(
    "/{booking_id}/progress",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Post a progress update for the customer",
    responses=_errors(401, 403, 404, 409, 422),
)
def post_progress(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    body: ProgressCreate,
    db: DbDep,
    user: GarageStaffDep,
) -> BookingView:
    return service.post_progress(
        db,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        message=body.message,
        now=_now(),
        auto_days=_days(),
    )


@garage_router.post(
    "/{booking_id}/additional-work",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Propose extra work; the customer must approve it first",
    responses=_errors(401, 403, 404, 409, 422),
)
def propose_additional_work(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    body: ProposalCreate,
    db: DbDep,
    user: GarageStaffDep,
) -> BookingView:
    items = [
        ProposalItemInput(i.kind, i.description, i.quantity, int(i.unit_price)) for i in body.items
    ]
    return service.propose_additional_work(
        db,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        reason=body.reason,
        items=items,
        now=_now(),
        auto_days=_days(),
    )


@garage_router.post(
    "/{booking_id}/additional-work/{proposal_id}/withdraw",
    response_model=BookingResponse,
    summary="Withdraw a pending extra-work proposal (safe to repeat)",
    responses=_errors(401, 403, 404, 409),
)
def withdraw_proposal(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    proposal_id: uuid.UUID,
    db: DbDep,
    user: GarageStaffDep,
) -> BookingView:
    return service.withdraw_proposal(
        db,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        proposal_id=proposal_id,
        now=_now(),
        auto_days=_days(),
    )


# Photos on progress updates and extra-work proposals (DESIGN.md §9). Added and
# removed while the booking is not completed (progress) or the proposal is pending.

_PHOTO_ERRORS = _errors(401, 403, 404, 409, 411, 413, 415, 422, 429, 503)


async def _add_photo(
    request: Request,
    db: Session,
    user: CurrentUser,
    storage: Storage,
    *,
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    owner_type: OwnerType,
    owner_id: uuid.UUID,
) -> PhotoView:
    limiter: RateLimiter = request.app.state.booking_limiters.photos
    photo = await receive_photo(request, limiter, str(user.id))
    return await run_in_threadpool(
        service.add_booking_photo,
        db,
        storage,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        owner_type=owner_type,
        owner_id=owner_id,
        photo=photo,
        max_photos=get_settings().max_photos_per_request,
    )


@garage_router.post(
    "/{booking_id}/progress/{update_id}/photos",
    status_code=status.HTTP_201_CREATED,
    response_model=PhotoResponse,
    summary="Add a photo to a progress update (until the booking is completed)",
    description=UPLOAD_DESCRIPTION,
    responses=_PHOTO_ERRORS,
)
async def add_progress_photo(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    update_id: uuid.UUID,
    request: Request,
    db: DbDep,
    user: GarageStaffDep,
    storage: StorageDep,
) -> PhotoView:
    return await _add_photo(
        request,
        db,
        user,
        storage,
        garage_id=garage_id,
        booking_id=booking_id,
        owner_type=OwnerType.PROGRESS_UPDATE,
        owner_id=update_id,
    )


@garage_router.delete(
    "/{booking_id}/progress/{update_id}/photos/{photo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a progress photo (until the booking is completed)",
    responses=_errors(401, 403, 404, 409),
)
def remove_progress_photo(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    update_id: uuid.UUID,
    photo_id: uuid.UUID,
    db: DbDep,
    user: GarageStaffDep,
    storage: StorageDep,
) -> Response:
    service.remove_booking_photo(
        db,
        storage,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        owner_type=OwnerType.PROGRESS_UPDATE,
        owner_id=update_id,
        attachment_id=photo_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@garage_router.post(
    "/{booking_id}/additional-work/{proposal_id}/photos",
    status_code=status.HTTP_201_CREATED,
    response_model=PhotoResponse,
    summary="Add a photo to an extra-work proposal the customer has not answered",
    description=UPLOAD_DESCRIPTION,
    responses=_PHOTO_ERRORS,
)
async def add_proposal_photo(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    proposal_id: uuid.UUID,
    request: Request,
    db: DbDep,
    user: GarageStaffDep,
    storage: StorageDep,
) -> PhotoView:
    return await _add_photo(
        request,
        db,
        user,
        storage,
        garage_id=garage_id,
        booking_id=booking_id,
        owner_type=OwnerType.ADDITIONAL_WORK,
        owner_id=proposal_id,
    )


@garage_router.delete(
    "/{booking_id}/additional-work/{proposal_id}/photos/{photo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a photo from an extra-work proposal the customer has not answered",
    responses=_errors(401, 403, 404, 409),
)
def remove_proposal_photo(
    garage_id: uuid.UUID,
    booking_id: uuid.UUID,
    proposal_id: uuid.UUID,
    photo_id: uuid.UUID,
    db: DbDep,
    user: GarageStaffDep,
    storage: StorageDep,
) -> Response:
    service.remove_booking_photo(
        db,
        storage,
        user_id=user.id,
        garage_id=garage_id,
        booking_id=booking_id,
        owner_type=OwnerType.ADDITIONAL_WORK,
        owner_id=proposal_id,
        attachment_id=photo_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Admin ----------------------------------------------------------------------------------


@admin_router.get(
    "/disputes",
    response_model=Page[AdminDisputeResponse],
    summary="Dispute queue, oldest first",
    responses=_errors(401, 403),
)
def list_disputes(
    db: DbDep,
    user: AdminDep,
    page: PageParamsDep,
    status: Annotated[DisputeStatus | None, Query()] = DisputeStatus.OPEN,
) -> dict[str, Any]:
    items, total = service.list_disputes(
        db, status=status, limit=page.limit, offset=page.offset, now=_now(), auto_days=_days()
    )
    return _page(items, total, page)


@admin_router.post(
    "/disputes/{dispute_id}/resolve",
    response_model=AdminDisputeResponse,
    summary="Decide a dispute: completed, or back to repair",
    responses=_errors(401, 403, 404, 409, 422),
)
def resolve_dispute(
    dispute_id: uuid.UUID, body: DisputeResolve, db: DbDep, user: AdminDep
) -> service.AdminDisputeView:
    return service.resolve_dispute(
        db,
        admin_id=user.id,
        dispute_id=dispute_id,
        resolution=body.resolution,
        note=body.note,
        now=_now(),
        auto_days=_days(),
    )


@admin_router.get(
    "/bookings/{booking_id}",
    response_model=BookingResponse,
    summary="Any booking, with its full history",
    responses=_errors(401, 403, 404),
)
def admin_booking(booking_id: uuid.UUID, db: DbDep, user: AdminDep) -> BookingView:
    return service.admin_booking(db, booking_id=booking_id, now=_now(), auto_days=_days())
