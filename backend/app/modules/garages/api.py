"""HTTP routes for garages.

Public (no login): service categories, garage listing, cities, profiles,
reviews and questions. Logged in: asking questions and saved garages.
Garage staff: answering questions about their own garage; the owner edits its profile.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts.dependencies import CurrentUserDep, require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.garages import admin, service, workspace
from app.modules.garages.domain import RATING_MAX, RATING_MIN, SortOrder, VerificationStatus
from app.modules.garages.schemas import (
    AdminCategoryResponse,
    AdminGarageResponse,
    AdminReviewResponse,
    AnswerQuestionRequest,
    AskQuestionRequest,
    CityResponse,
    CreateCategoryRequest,
    CreateGarageRequest,
    GarageCardResponse,
    GarageProfileResponse,
    HideReviewRequest,
    MembershipResponse,
    OwnProfileResponse,
    QuestionResponse,
    RemoveGaragePhotoRequest,
    ReviewResponse,
    ServiceCategoryResponse,
    SetOwnServicesRequest,
    SetServicesRequest,
    SetWorkingHoursRequest,
    SuspendGarageRequest,
    UpdateCategoryRequest,
    UpdateOwnProfileRequest,
)
from app.modules.media.domain import GARAGE_PHOTO_SIZE
from app.modules.media.schemas import PhotoResponse
from app.modules.media.service import PhotoView
from app.modules.media.storage import Storage, get_storage
from app.modules.media.upload import UPLOAD_DESCRIPTION, receive_photo
from app.modules.repair_requests import service as repair_requests

router = APIRouter(prefix="/garages", tags=["garages"])
categories_router = APIRouter(prefix="/service-categories", tags=["garages"])
me_router = APIRouter(prefix="/users/me", tags=["garages"])
admin_router = APIRouter(prefix="/admin/reviews", tags=["admin"])
admin_garages_router = APIRouter(prefix="/admin/garages", tags=["admin"])
admin_categories_router = APIRouter(prefix="/admin/service-categories", tags=["admin"])
workspace_router = APIRouter(prefix="/garage/{garage_id}", tags=["garage workspace"])

DbDep = Annotated[Session, Depends(get_db)]
GarageStaffDep = Annotated[CurrentUser, Depends(require_role(Role.GARAGE_STAFF))]
AdminDep = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]
StorageDep = Annotated[Storage, Depends(get_storage)]

# Questions per user: enough for real use, too few for spamming garages.
QUESTIONS_PER_USER = (10, 60 * 60)
PHOTOS_PER_USER = (60, 60 * 60)


@dataclass
class GarageLimiters:
    questions: RateLimiter = field(default_factory=lambda: RateLimiter(*QUESTIONS_PER_USER))
    photos: RateLimiter = field(default_factory=lambda: RateLimiter(*PHOTOS_PER_USER))


_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Wrong role, or CSRF check failed (`csrf_failed`)"},
    404: {"description": "No such listed garage or question (`not_found`)"},
    422: {
        "description": "Invalid input, `location_required`, `location_outside_azerbaijan`, "
        "`location_incomplete`, `unknown_category` or `contact_info_not_allowed` "
        "(a question or answer with contact details)"
    },
    429: {"description": "Too many questions (`rate_limited`); see Retry-After"},
}


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {code: _ERRORS[code] for code in codes}


def _include_demo() -> bool:
    return get_settings().demo_data_visible


IncludeDemoDep = Annotated[bool, Depends(_include_demo)]


def _origin(
    lat: Annotated[float | None, Query(ge=-90, le=90, description="Your latitude")] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180, description="Your longitude")] = None,
) -> tuple[float, float] | None:
    """Optional location for distances. Used for this request only, never stored."""
    if lat is None and lon is None:
        return None
    if lat is None or lon is None:
        raise AppError(422, "location_incomplete", "Send both lat and lon, or neither.")
    return (lat, lon)


OriginDep = Annotated[tuple[float, float] | None, Depends(_origin)]


def _page[T](items: list[T], total: int, page: Any) -> dict[str, Any]:
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


# --- Public catalogue -----------------------------------------------------------


@categories_router.get(
    "", response_model=list[ServiceCategoryResponse], summary="Service categories"
)
def list_categories(db: DbDep) -> list[service.CategoryView]:
    return service.list_categories(db)


@router.get(
    "",
    response_model=Page[GarageCardResponse],
    summary="Find garages: search, filter and sort",
    responses=_errors(422),
)
def list_garages(
    db: DbDep,
    page: PageParamsDep,
    include_demo: IncludeDemoDep,
    origin: OriginDep,
    q: Annotated[str | None, Query(max_length=100, description="Part of the name")] = None,
    city: Annotated[str | None, Query(max_length=80)] = None,
    category: Annotated[str | None, Query(max_length=40, description="Category code")] = None,
    min_rating: Annotated[float | None, Query(ge=RATING_MIN, le=RATING_MAX)] = None,
    sort: SortOrder = SortOrder.RATING,
) -> dict[str, Any]:
    filters = service.GarageFilters(
        q=(q or "").strip() or None,
        city=(city or "").strip() or None,
        category=category or None,
        min_rating=min_rating,
        sort=sort,
        origin=origin,
    )
    items, total = service.list_garages(
        db,
        filters=filters,
        include_demo=include_demo,
        now=datetime.now(UTC),
        limit=page.limit,
        offset=page.offset,
    )
    return _page(items, total, page)


@router.get("/cities", response_model=list[CityResponse], summary="Cities with listed garages")
def list_cities(db: DbDep, include_demo: IncludeDemoDep) -> list[service.CityView]:
    return service.list_cities(db, include_demo=include_demo)


@router.get(
    "/{slug}",
    response_model=GarageProfileResponse,
    summary="A garage's public profile",
    responses=_errors(404, 422),
)
def get_garage(
    slug: str, db: DbDep, include_demo: IncludeDemoDep, origin: OriginDep
) -> service.GarageProfileView:
    return service.get_profile(
        db, slug=slug, include_demo=include_demo, now=datetime.now(UTC), origin=origin
    )


@router.get(
    "/{slug}/reviews",
    response_model=Page[ReviewResponse],
    summary="A garage's reviews, newest first",
    responses=_errors(404),
)
def list_reviews(
    slug: str, db: DbDep, page: PageParamsDep, include_demo: IncludeDemoDep
) -> dict[str, Any]:
    items, total = service.list_reviews(
        db, slug=slug, include_demo=include_demo, limit=page.limit, offset=page.offset
    )
    return _page(items, total, page)


@router.get(
    "/{slug}/questions",
    response_model=Page[QuestionResponse],
    summary="Questions about a garage and its answers, newest first",
    responses=_errors(404),
)
def list_questions(
    slug: str, db: DbDep, page: PageParamsDep, include_demo: IncludeDemoDep
) -> dict[str, Any]:
    items, total = service.list_questions(
        db, slug=slug, include_demo=include_demo, limit=page.limit, offset=page.offset
    )
    return _page(items, total, page)


# --- Questions and answers ---------------------------------------------------------


@router.post(
    "/{slug}/questions",
    status_code=status.HTTP_201_CREATED,
    response_model=QuestionResponse,
    summary="Ask a garage a public question",
    responses=_errors(401, 403, 404, 422, 429),
)
def ask_question(
    slug: str,
    body: AskQuestionRequest,
    request: Request,
    db: DbDep,
    user: CurrentUserDep,
    include_demo: IncludeDemoDep,
) -> service.QuestionView:
    limiter: RateLimiter = request.app.state.garage_limiters.questions
    key = str(user.id)
    wait = limiter.retry_after(key)
    if wait is not None:
        raise AppError(
            429,
            "rate_limited",
            "You have asked many questions recently. Please try again later.",
            headers={"Retry-After": str(wait)},
        )
    question = service.ask_question(
        db, slug=slug, include_demo=include_demo, author_id=user.id, text=body.question
    )
    limiter.record(key)
    return question


@router.post(
    "/{slug}/questions/{question_id}/answer",
    response_model=QuestionResponse,
    summary="Answer a question about your own garage (replaces an earlier answer)",
    responses=_errors(401, 403, 404, 422),
)
def answer_question(
    slug: str,
    question_id: uuid.UUID,
    body: AnswerQuestionRequest,
    db: DbDep,
    user: GarageStaffDep,
) -> service.QuestionView:
    return service.answer_question(
        db,
        slug=slug,
        question_id=question_id,
        user_id=user.id,
        text=body.answer,
        now=datetime.now(UTC),
    )


# --- The logged-in user's garages ------------------------------------------------


@me_router.get(
    "/saved-garages",
    response_model=Page[GarageCardResponse],
    summary="Your saved garages, most recently saved first",
    responses=_errors(401),
)
def list_saved_garages(
    db: DbDep, user: CurrentUserDep, page: PageParamsDep, include_demo: IncludeDemoDep
) -> dict[str, Any]:
    items, total = service.list_saved(
        db,
        user_id=user.id,
        include_demo=include_demo,
        now=datetime.now(UTC),
        limit=page.limit,
        offset=page.offset,
    )
    return _page(items, total, page)


@me_router.put(
    "/saved-garages/{garage_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Save a garage (safe to repeat)",
    responses=_errors(401, 403, 404),
)
def save_garage(
    garage_id: uuid.UUID, db: DbDep, user: CurrentUserDep, include_demo: IncludeDemoDep
) -> None:
    service.save_garage(db, user_id=user.id, garage_id=garage_id, include_demo=include_demo)


@me_router.delete(
    "/saved-garages/{garage_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a saved garage (safe to repeat)",
    responses=_errors(401, 403),
)
def unsave_garage(garage_id: uuid.UUID, db: DbDep, user: CurrentUserDep) -> None:
    service.unsave_garage(db, user_id=user.id, garage_id=garage_id)


@me_router.get(
    "/garages",
    response_model=list[MembershipResponse],
    summary="Garages you work for (garage staff)",
    responses=_errors(401),
)
def my_garages(db: DbDep, user: CurrentUserDep) -> list[service.MembershipView]:
    return service.my_memberships(db, user_id=user.id)


# --- Review moderation (admin) -------------------------------------------------


@admin_router.get(
    "",
    response_model=Page[AdminReviewResponse],
    summary="Reviews of every garage, newest first (shown or hidden)",
    responses={401: {"description": "Not logged in"}, 403: {"description": "Not an admin"}},
)
def admin_list_reviews(
    db: DbDep, user: AdminDep, page: PageParamsDep, hidden: bool = False
) -> dict[str, Any]:
    items, total = service.list_reviews_for_admin(
        db, hidden=hidden, limit=page.limit, offset=page.offset
    )
    return _page(items, total, page)


@admin_router.post(
    "/{review_id}/hide",
    response_model=AdminReviewResponse,
    summary="Hide a review from the garage page and its rating (safe to repeat)",
    responses={404: {"description": "No such review"}},
)
def admin_hide_review(
    review_id: uuid.UUID, body: HideReviewRequest, db: DbDep, user: AdminDep
) -> service.AdminReviewView:
    return service.set_review_hidden(
        db, admin_id=user.id, review_id=review_id, reason=body.reason, now=datetime.now(UTC)
    )


@admin_router.post(
    "/{review_id}/unhide",
    response_model=AdminReviewResponse,
    summary="Show a hidden review again (safe to repeat)",
    responses={404: {"description": "No such review"}},
)
def admin_unhide_review(review_id: uuid.UUID, db: DbDep, user: AdminDep) -> service.AdminReviewView:
    return service.set_review_hidden(
        db, admin_id=user.id, review_id=review_id, reason=None, now=datetime.now(UTC)
    )


# --- Garage administration (admin) --------------------------------------------------

_ADMIN_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Not an admin, or CSRF check failed"},
}
_NO_GARAGE: dict[int | str, dict[str, Any]] = {404: {"description": "No such garage"}}


@admin_garages_router.get(
    "",
    response_model=Page[AdminGarageResponse],
    summary="Every garage (pending, verified, suspended), newest first",
    responses=_ADMIN_ERRORS,
)
def admin_list_garages(
    db: DbDep,
    user: AdminDep,
    page: PageParamsDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    verification: Annotated[VerificationStatus | None, Query(alias="status")] = None,
    include_demo: bool = False,
) -> dict[str, Any]:
    items, total = admin.list_garages(
        db,
        q=q,
        status=verification,
        include_demo=include_demo,
        limit=page.limit,
        offset=page.offset,
    )
    return _page(items, total, page)


@admin_garages_router.post(
    "",
    response_model=AdminGarageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a PENDING garage and its owner's garage-staff account",
    responses={
        **_ADMIN_ERRORS,
        409: {"description": "The owner's email is taken (`email_taken`)"},
        422: {
            "description": "Invalid input, weak password (`password_too_short`, …) or a "
            "location outside Azerbaijan (`location_outside_azerbaijan`)"
        },
    },
)
def admin_create_garage(
    body: CreateGarageRequest, db: DbDep, user: AdminDep
) -> admin.AdminGarageView:
    created = admin.create_garage(
        db,
        garage=admin.NewGarage(
            name=body.name,
            description=body.description,
            phone=body.phone,
            email=body.email,
            address_line=body.address_line,
            city=body.city,
            district=body.district,
            latitude=_coordinate(body.latitude),
            longitude=_coordinate(body.longitude),
        ),
        owner=admin.NewOwner(
            email=body.owner.email, full_name=body.owner.full_name, password=body.owner.password
        ),
        actor_id=user.id,
    )
    return admin.get_garage(db, garage_id=created.garage_id)


@admin_garages_router.get(
    "/{garage_id}",
    response_model=AdminGarageResponse,
    summary="One garage with its services and members",
    responses={**_ADMIN_ERRORS, **_NO_GARAGE},
)
def admin_get_garage(garage_id: uuid.UUID, db: DbDep, user: AdminDep) -> admin.AdminGarageView:
    return admin.get_garage(db, garage_id=garage_id)


@admin_garages_router.post(
    "/{garage_id}/verify",
    response_model=AdminGarageResponse,
    summary="Verify a garage: it is listed and receives requests (safe to repeat)",
    responses={
        **_ADMIN_ERRORS,
        **_NO_GARAGE,
        409: {"description": "Demo garages cannot be verified (`demo_garage`)"},
    },
)
def admin_verify_garage(garage_id: uuid.UUID, db: DbDep, user: AdminDep) -> admin.AdminGarageView:
    admin.set_verification_by_id(
        db,
        garage_id=garage_id,
        status=VerificationStatus.VERIFIED,
        actor_id=user.id,
        reason=None,
    )
    return admin.get_garage(db, garage_id=garage_id)


@admin_garages_router.post(
    "/{garage_id}/suspend",
    response_model=AdminGarageResponse,
    summary="Suspend a garage: it leaves listings and new requests (safe to repeat)",
    responses={**_ADMIN_ERRORS, **_NO_GARAGE},
)
def admin_suspend_garage(
    garage_id: uuid.UUID, body: SuspendGarageRequest, db: DbDep, user: AdminDep
) -> admin.AdminGarageView:
    admin.set_verification_by_id(
        db,
        garage_id=garage_id,
        status=VerificationStatus.SUSPENDED,
        actor_id=user.id,
        reason=body.reason,
    )
    return admin.get_garage(db, garage_id=garage_id)


@admin_garages_router.put(
    "/{garage_id}/services",
    response_model=AdminGarageResponse,
    summary="Replace the service categories a garage offers, and optionally its radius",
    responses={
        **_ADMIN_ERRORS,
        **_NO_GARAGE,
        422: {"description": "`unknown_category` or `invalid_radius`"},
    },
)
def admin_set_services(
    garage_id: uuid.UUID, body: SetServicesRequest, db: DbDep, user: AdminDep
) -> admin.AdminGarageView:
    admin.set_services_by_id(
        db,
        garage_id=garage_id,
        category_codes=body.category_codes,
        service_radius_km=(
            None
            if body.service_radius_km is None
            else Decimal(str(round(body.service_radius_km, 1)))
        ),
        actor_id=user.id,
    )
    return admin.get_garage(db, garage_id=garage_id)


@admin_garages_router.post(
    "/{garage_id}/photos/{photo_id}/remove",
    response_model=AdminGarageResponse,
    summary="Remove a garage's photo for good, with a reason",
    responses={**_ADMIN_ERRORS, 404: {"description": "No such garage or photo"}},
)
def admin_remove_photo(
    garage_id: uuid.UUID,
    photo_id: uuid.UUID,
    body: RemoveGaragePhotoRequest,
    db: DbDep,
    user: AdminDep,
    storage: StorageDep,
) -> admin.AdminGarageView:
    admin.remove_photo(
        db,
        storage,
        garage_id=garage_id,
        photo_id=photo_id,
        actor_id=user.id,
        reason=body.reason,
    )
    return admin.get_garage(db, garage_id=garage_id)


# --- Service categories (admin) -------------------------------------------------------

_NO_CATEGORY: dict[int | str, dict[str, Any]] = {404: {"description": "No such category"}}


def _category(db: Session, category_id: uuid.UUID) -> admin.AdminCategoryView:
    return admin.get_category(
        db, category_id=category_id, open_requests=repair_requests.open_requests_by_category(db)
    )


@admin_categories_router.get(
    "",
    response_model=list[AdminCategoryResponse],
    summary="Every service category, shown and hidden, in display order",
    responses=_ADMIN_ERRORS,
)
def admin_list_categories(db: DbDep, user: AdminDep) -> list[admin.AdminCategoryView]:
    return admin.list_categories(db, open_requests=repair_requests.open_requests_by_category(db))


@admin_categories_router.post(
    "",
    response_model=AdminCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a service category (shown at once)",
    responses={
        **_ADMIN_ERRORS,
        409: {"description": "The code is taken (`category_code_taken`)"},
    },
)
def admin_create_category(
    body: CreateCategoryRequest, db: DbDep, user: AdminDep
) -> admin.AdminCategoryView:
    category_id = admin.create_category(
        db,
        code=body.code,
        name_en=body.name_en,
        name_az=body.name_az,
        position=body.position,
        actor_id=user.id,
    )
    return _category(db, category_id)


@admin_categories_router.patch(
    "/{category_id}",
    response_model=AdminCategoryResponse,
    summary="Rename a category or change its position (the code never changes)",
    responses={**_ADMIN_ERRORS, **_NO_CATEGORY},
)
def admin_update_category(
    category_id: uuid.UUID, body: UpdateCategoryRequest, db: DbDep, user: AdminDep
) -> admin.AdminCategoryView:
    admin.update_category(
        db,
        category_id=category_id,
        changes=admin.CategoryChanges(
            name_en=body.name_en, name_az=body.name_az, position=body.position
        ),
        actor_id=user.id,
    )
    return _category(db, category_id)


@admin_categories_router.post(
    "/{category_id}/hide",
    response_model=AdminCategoryResponse,
    summary="Hide a category from customers and garages (safe to repeat; nothing is deleted)",
    responses={
        **_ADMIN_ERRORS,
        **_NO_CATEGORY,
        409: {"description": "It has open requests (`category_has_open_requests`)"},
    },
)
def admin_hide_category(
    category_id: uuid.UUID, db: DbDep, user: AdminDep
) -> admin.AdminCategoryView:
    admin.set_category_active(
        db,
        category_id=category_id,
        active=False,
        actor_id=user.id,
        open_requests=repair_requests.open_requests_by_category,
    )
    return _category(db, category_id)


@admin_categories_router.post(
    "/{category_id}/show",
    response_model=AdminCategoryResponse,
    summary="Show a hidden category again (safe to repeat)",
    responses={**_ADMIN_ERRORS, **_NO_CATEGORY},
)
def admin_show_category(
    category_id: uuid.UUID, db: DbDep, user: AdminDep
) -> admin.AdminCategoryView:
    admin.set_category_active(
        db,
        category_id=category_id,
        active=True,
        actor_id=user.id,
        open_requests=repair_requests.open_requests_by_category,
    )
    return _category(db, category_id)


def _coordinate(value: float) -> Decimal:
    return Decimal(str(round(value, 6)))


# --- Garage workspace: the garage's own profile ---------------------------------------

_WORKSPACE_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Not garage staff, or `owner_only`: only the garage's owner edits"},
    404: {"description": "No such garage, or the user does not work there"},
}


@workspace_router.get(
    "/profile",
    response_model=OwnProfileResponse,
    summary="The garage's own profile, as its staff see it",
    responses=_WORKSPACE_ERRORS,
)
def own_profile(garage_id: uuid.UUID, db: DbDep, user: GarageStaffDep) -> workspace.OwnProfileView:
    return workspace.get_profile(db, user_id=user.id, garage_id=garage_id)


@workspace_router.patch(
    "/profile",
    response_model=OwnProfileResponse,
    summary="Change the description, contacts or the 'accepting new requests' switch",
    description="Owner only. Only the fields sent change; null clears a contact. "
    "Name, address and location are changed by an admin.",
    responses={
        **_WORKSPACE_ERRORS,
        422: {"description": "Invalid field, or `contact_info_not_allowed` (description)"},
    },
)
def update_own_profile(
    garage_id: uuid.UUID, body: UpdateOwnProfileRequest, db: DbDep, user: GarageStaffDep
) -> workspace.OwnProfileView:
    sent = body.model_fields_set
    return workspace.update_profile(
        db,
        user_id=user.id,
        garage_id=garage_id,
        changes={name: getattr(body, name) for name in workspace.PROFILE_FIELDS if name in sent},
        accepting_requests=body.is_accepting_requests,
    )


@workspace_router.put(
    "/working-hours",
    response_model=OwnProfileResponse,
    summary="Replace the garage's weekly opening hours",
    description="Owner only. One window per weekday, Baku time; a day left out is closed.",
    responses={
        **_WORKSPACE_ERRORS,
        422: {"description": "`duplicate_weekday` or `invalid_hours`"},
    },
)
def set_own_working_hours(
    garage_id: uuid.UUID, body: SetWorkingHoursRequest, db: DbDep, user: GarageStaffDep
) -> workspace.OwnProfileView:
    return workspace.set_working_hours(
        db,
        user_id=user.id,
        garage_id=garage_id,
        hours=[(h.weekday, h.opens_at, h.closes_at) for h in body.working_hours],
    )


@workspace_router.put(
    "/services",
    response_model=OwnProfileResponse,
    summary="Replace the garage's services, starting prices and service radius",
    description="Owner only. These decide which repair requests reach the garage.",
    responses={
        **_WORKSPACE_ERRORS,
        422: {"description": "`unknown_category`, `duplicate_category` or `invalid_radius`"},
    },
)
def set_own_services(
    garage_id: uuid.UUID, body: SetOwnServicesRequest, db: DbDep, user: GarageStaffDep
) -> workspace.OwnProfileView:
    return workspace.set_services(
        db,
        user_id=user.id,
        garage_id=garage_id,
        services=[
            workspace.ServiceChoice(s.category_code, s.starting_price) for s in body.services
        ],
        service_radius_km=Decimal(str(round(body.service_radius_km, 1))),
    )


@workspace_router.post(
    "/photos",
    status_code=status.HTTP_201_CREATED,
    response_model=PhotoResponse,
    summary="Add a public photo of the garage",
    description="Owner only. The oldest photo is the cover. "
    + UPLOAD_DESCRIPTION
    + " Garage photos are then centre-cropped to 3:2, at most 1600×1067 px.",
    responses={
        **_WORKSPACE_ERRORS,
        411: {"description": "The upload does not state its size (`length_required`)"},
        413: {"description": "The photo is too large (`photo_too_large`)"},
        415: {"description": "Not a JPEG, PNG or WebP photo (`unsupported_photo`)"},
        422: {"description": "`too_many_photos` or `photo_missing`"},
        429: {"description": "Too many uploads (`rate_limited`); see Retry-After"},
        503: {"description": "Photo storage is unavailable (`storage_unavailable`)"},
    },
)
async def add_own_photo(
    garage_id: uuid.UUID, request: Request, db: DbDep, user: GarageStaffDep, storage: StorageDep
) -> PhotoView:
    limiter: RateLimiter = request.app.state.garage_limiters.photos
    photo = await receive_photo(request, limiter, str(user.id), fit=GARAGE_PHOTO_SIZE)
    return await run_in_threadpool(
        workspace.add_photo,
        db,
        storage,
        user_id=user.id,
        garage_id=garage_id,
        photo=photo,
        max_photos=get_settings().max_photos_per_request,
    )


@workspace_router.delete(
    "/photos/{photo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a photo of the garage",
    description="Owner only.",
    responses=_WORKSPACE_ERRORS,
)
def remove_own_photo(
    garage_id: uuid.UUID, photo_id: uuid.UUID, db: DbDep, user: GarageStaffDep, storage: StorageDep
) -> None:
    workspace.remove_photo(db, storage, user_id=user.id, garage_id=garage_id, photo_id=photo_id)
