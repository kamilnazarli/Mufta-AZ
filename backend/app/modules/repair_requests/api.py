"""HTTP routes for repair requests and quotations. Each route calls one service function.

Customer routes live under /repair-requests. Garage routes live under
/garage/{garage_id}/..., because a user may belong to several garages;
membership is checked on every call (DESIGN.md §10).
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts.dependencies import require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.media.domain import PhotoRejected, process_photo
from app.modules.media.schemas import PhotoResponse
from app.modules.media.service import PhotoView
from app.modules.media.storage import Storage, get_storage
from app.modules.repair_requests import service
from app.modules.repair_requests.domain import ItemInput, QuoteSort, RequestStatus
from app.modules.repair_requests.schemas import (
    EligibleGarageResponse,
    GarageRepairRequestResponse,
    QuotationCreate,
    QuotationResponse,
    RepairRequestCreate,
    RepairRequestResponse,
    RepairRequestUpdate,
)

router = APIRouter(prefix="/repair-requests", tags=["repair requests"])
garage_router = APIRouter(prefix="/garage/{garage_id}", tags=["garage workspace"])

DbDep = Annotated[Session, Depends(get_db)]
CustomerDep = Annotated[CurrentUser, Depends(require_role(Role.CUSTOMER))]
GarageStaffDep = Annotated[CurrentUser, Depends(require_role(Role.GARAGE_STAFF))]

StorageDep = Annotated[Storage, Depends(get_storage)]

# New requests per customer: enough for real use, too few to flood garages.
REQUESTS_PER_CUSTOMER = (10, 60 * 60)
# Photo uploads per customer: several requests' worth of photos an hour.
PHOTOS_PER_CUSTOMER = (60, 60 * 60)
# Room for the multipart framing around the file itself.
MULTIPART_OVERHEAD_BYTES = 64 * 1024


@dataclass
class RepairRequestLimiters:
    create: RateLimiter = field(default_factory=lambda: RateLimiter(*REQUESTS_PER_CUSTOMER))
    photos: RateLimiter = field(default_factory=lambda: RateLimiter(*PHOTOS_PER_CUSTOMER))


_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Wrong role, or CSRF check failed (`csrf_failed`)"},
    404: {"description": "No such request, offer or garage of yours (`not_found`)"},
    409: {
        "description": "State conflict: `invalid_state_transition`, `request_not_open`, "
        "`request_has_offers`, `quotation_exists`, `garage_not_eligible`"
    },
    411: {"description": "The upload has no Content-Length (`length_required`)"},
    413: {"description": "The photo is larger than the limit (`photo_too_large`)"},
    415: {"description": "Not a readable JPEG, PNG or WebP photo (`unsupported_photo`)"},
    422: {
        "description": "Invalid input, `invalid_vehicle`, `invalid_category`, `no_garages`, "
        "`too_many_garages`, `garage_not_eligible`, `location_outside_azerbaijan`, "
        "`invalid_appointment`, `total_not_positive`, `too_many_photos`, `photo_missing`"
    },
    429: {"description": "Too many new requests or uploads (`rate_limited`); see Retry-After"},
    503: {"description": "Photo storage is unavailable (`storage_unavailable`)"},
}


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {code: _ERRORS[code] for code in codes}


def _page[T](items: list[T], total: int, page: Any) -> dict[str, Any]:
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


StatusFilter = Annotated[
    list[RequestStatus] | None, Query(description="Only these statuses (repeat the parameter)")
]


# --- Customer --------------------------------------------------------------------------


@router.get(
    "/eligible-garages",
    response_model=list[EligibleGarageResponse],
    summary="Garages you can send a request to, nearest first",
    description="Verified garages that offer the category and serve the location "
    "(rule-based: category, service radius, accepting requests). The location is not stored.",
    responses=_errors(401, 403, 422),
)
def eligible_garages(
    db: DbDep,
    user: CustomerDep,
    category_id: Annotated[uuid.UUID, Query()],
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
) -> list[Any]:
    return list(service.list_eligible_garages(db, category_id=category_id, lat=lat, lon=lon))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=RepairRequestResponse,
    summary="Send a repair request to garages you choose",
    responses=_errors(401, 403, 422, 429),
)
def create_request(
    body: RepairRequestCreate, request: Request, db: DbDep, user: CustomerDep
) -> service.RequestView:
    limiter: RateLimiter = request.app.state.repair_request_limiters.create
    key = str(user.id)
    wait = limiter.retry_after(key)
    if wait is not None:
        raise AppError(
            429,
            "rate_limited",
            "You have sent many requests recently. Please try again later.",
            headers={"Retry-After": str(wait)},
        )
    data = service.NewRequest(**body.model_dump())
    created = service.create_request(
        db,
        customer_id=user.id,
        data=data,
        max_recipients=get_settings().max_request_recipients,
    )
    limiter.record(key)
    return created


@router.get(
    "",
    response_model=Page[RepairRequestResponse],
    summary="Your repair requests, newest first",
    responses=_errors(401, 403),
)
def list_my_requests(
    db: DbDep, user: CustomerDep, page: PageParamsDep, status: StatusFilter = None
) -> dict[str, Any]:
    items, total = service.list_my_requests(
        db, customer_id=user.id, statuses=status, limit=page.limit, offset=page.offset
    )
    return _page(items, total, page)


@router.get(
    "/{request_id}",
    response_model=RepairRequestResponse,
    summary="One of your repair requests",
    responses=_errors(401, 403, 404),
)
def get_my_request(request_id: uuid.UUID, db: DbDep, user: CustomerDep) -> service.RequestView:
    return service.get_my_request(db, customer_id=user.id, request_id=request_id)


@router.patch(
    "/{request_id}",
    response_model=RepairRequestResponse,
    summary="Edit the title, description or address while no garage has sent an offer",
    responses=_errors(401, 403, 404, 409, 422),
)
def update_my_request(
    request_id: uuid.UUID, body: RepairRequestUpdate, db: DbDep, user: CustomerDep
) -> service.RequestView:
    changes = body.model_dump(include=set(body.model_fields_set))
    return service.update_request(db, customer_id=user.id, request_id=request_id, changes=changes)


@router.post(
    "/{request_id}/cancel",
    response_model=RepairRequestResponse,
    summary="Cancel a request before accepting an offer (safe to repeat)",
    responses=_errors(401, 403, 404, 409),
)
def cancel_request(request_id: uuid.UUID, db: DbDep, user: CustomerDep) -> service.RequestView:
    return service.cancel_request(
        db, customer_id=user.id, request_id=request_id, now=datetime.now(UTC)
    )


@router.post(
    "/{request_id}/photos",
    status_code=status.HTTP_201_CREATED,
    response_model=PhotoResponse,
    summary="Add a photo while no garage has sent an offer",
    description="`multipart/form-data` with one file in the `file` field: JPEG, PNG or WebP. "
    "The type is checked from the image itself. The photo is re-encoded, which removes "
    "its metadata (including GPS location), and its longer side is capped at 2560 px.",
    responses=_errors(401, 403, 404, 409, 411, 413, 415, 422, 429, 503),
)
async def add_photo(
    request_id: uuid.UUID,
    request: Request,
    db: DbDep,
    user: CustomerDep,
    storage: StorageDep,
) -> PhotoView:
    settings = get_settings()
    limit = settings.max_upload_bytes
    # Refuse oversized uploads before reading the body.
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise AppError(411, "length_required", "The upload must state its size.")
    if int(length) > limit + MULTIPART_OVERHEAD_BYTES:
        raise _photo_too_large(limit)
    limiter: RateLimiter = request.app.state.repair_request_limiters.photos
    key = str(user.id)
    wait = limiter.retry_after(key)
    if wait is not None:
        raise AppError(
            429,
            "rate_limited",
            "You have uploaded many photos recently. Please try again later.",
            headers={"Retry-After": str(wait)},
        )
    async with request.form(max_files=1, max_fields=0) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise AppError(422, "photo_missing", "Choose a photo to upload.")
        raw = await upload.read(limit + 1)
    if len(raw) > limit:
        raise _photo_too_large(limit)
    try:
        photo = await run_in_threadpool(process_photo, raw)
    except PhotoRejected as exc:
        raise AppError(415, "unsupported_photo", str(exc)) from None
    limiter.record(key)
    return await run_in_threadpool(
        service.add_request_photo,
        db,
        storage,
        customer_id=user.id,
        request_id=request_id,
        photo=photo,
        max_photos=settings.max_photos_per_request,
    )


@router.delete(
    "/{request_id}/photos/{photo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a photo while no garage has sent an offer",
    responses=_errors(401, 403, 404, 409),
)
def remove_photo(
    request_id: uuid.UUID, photo_id: uuid.UUID, db: DbDep, user: CustomerDep, storage: StorageDep
) -> Response:
    service.remove_request_photo(
        db, storage, customer_id=user.id, request_id=request_id, attachment_id=photo_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _photo_too_large(limit: int) -> AppError:
    megabytes = limit // (1024 * 1024)
    return AppError(413, "photo_too_large", f"A photo can be at most {megabytes} MB.")


@router.get(
    "/{request_id}/quotations",
    response_model=list[QuotationResponse],
    summary="Offers on your request, to compare",
    description="Withdrawn offers are hidden. Sort by total price (default), estimated "
    "duration, distance or garage rating; ties go to the lower total.",
    responses=_errors(401, 403, 404),
)
def list_quotations(
    request_id: uuid.UUID,
    db: DbDep,
    user: CustomerDep,
    sort: Annotated[QuoteSort, Query()] = QuoteSort.PRICE,
) -> list[service.QuotationView]:
    return service.list_quotations_for_customer(
        db, customer_id=user.id, request_id=request_id, sort=sort
    )


# --- Garage workspace --------------------------------------------------------------------


@garage_router.get(
    "/repair-requests",
    response_model=Page[GarageRepairRequestResponse],
    summary="Requests customers sent to your garage, newest first",
    responses=_errors(401, 403, 404),
)
def garage_feed(
    garage_id: uuid.UUID,
    db: DbDep,
    user: GarageStaffDep,
    page: PageParamsDep,
    status: StatusFilter = None,
) -> dict[str, Any]:
    items, total = service.garage_feed(
        db,
        user_id=user.id,
        garage_id=garage_id,
        statuses=status,
        limit=page.limit,
        offset=page.offset,
    )
    return _page(items, total, page)


@garage_router.get(
    "/repair-requests/{request_id}",
    response_model=GarageRepairRequestResponse,
    summary="A request sent to your garage (no exact address until booked)",
    responses=_errors(401, 403, 404),
)
def garage_request(
    garage_id: uuid.UUID, request_id: uuid.UUID, db: DbDep, user: GarageStaffDep
) -> service.GarageRequestView:
    return service.garage_request(db, user_id=user.id, garage_id=garage_id, request_id=request_id)


@garage_router.post(
    "/repair-requests/{request_id}/quotations",
    status_code=status.HTTP_201_CREATED,
    response_model=QuotationResponse,
    summary="Send an itemized offer (the server computes every total)",
    responses=_errors(401, 403, 404, 409, 422),
)
def submit_quotation(
    garage_id: uuid.UUID,
    request_id: uuid.UUID,
    body: QuotationCreate,
    db: DbDep,
    user: GarageStaffDep,
) -> service.QuotationView:
    data = service.NewQuotation(
        price_type=body.price_type,
        items=[ItemInput(i.kind, i.description, i.quantity, int(i.unit_price)) for i in body.items],
        estimated_duration_hours=body.estimated_duration_hours,
        notes=body.notes,
        appointment_options=list(body.appointment_options),
    )
    return service.submit_quotation(
        db,
        user_id=user.id,
        garage_id=garage_id,
        request_id=request_id,
        data=data,
        now=datetime.now(UTC),
    )


@garage_router.get(
    "/quotations",
    response_model=Page[QuotationResponse],
    summary="Your garage's offers, newest first",
    responses=_errors(401, 403, 404),
)
def list_garage_quotations(
    garage_id: uuid.UUID, db: DbDep, user: GarageStaffDep, page: PageParamsDep
) -> dict[str, Any]:
    items, total = service.list_garage_quotations(
        db, user_id=user.id, garage_id=garage_id, limit=page.limit, offset=page.offset
    )
    return _page(items, total, page)


@garage_router.post(
    "/quotations/{quotation_id}/withdraw",
    response_model=QuotationResponse,
    summary="Withdraw an offer while the request is open (safe to repeat)",
    responses=_errors(401, 403, 404, 409),
)
def withdraw_quotation(
    garage_id: uuid.UUID, quotation_id: uuid.UUID, db: DbDep, user: GarageStaffDep
) -> service.QuotationView:
    return service.withdraw_quotation(
        db, user_id=user.id, garage_id=garage_id, quotation_id=quotation_id, now=datetime.now(UTC)
    )
