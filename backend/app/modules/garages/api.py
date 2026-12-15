"""HTTP routes for garages.

Public (no login): service categories, garage listing, cities, profiles,
reviews and questions. Logged in: asking questions and saved garages.
Garage staff: answering questions about their own garage.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts.dependencies import CurrentUserDep, require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.garages import service
from app.modules.garages.domain import RATING_MAX, RATING_MIN, SortOrder
from app.modules.garages.schemas import (
    AdminReviewResponse,
    AnswerQuestionRequest,
    AskQuestionRequest,
    CityResponse,
    GarageCardResponse,
    GarageProfileResponse,
    HideReviewRequest,
    MembershipResponse,
    QuestionResponse,
    ReviewResponse,
    ServiceCategoryResponse,
)

router = APIRouter(prefix="/garages", tags=["garages"])
categories_router = APIRouter(prefix="/service-categories", tags=["garages"])
me_router = APIRouter(prefix="/users/me", tags=["garages"])
admin_router = APIRouter(prefix="/admin/reviews", tags=["admin"])

DbDep = Annotated[Session, Depends(get_db)]
GarageStaffDep = Annotated[CurrentUser, Depends(require_role(Role.GARAGE_STAFF))]
AdminDep = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]

# Questions per user: enough for real use, too few for spamming garages.
QUESTIONS_PER_USER = (10, 60 * 60)


@dataclass
class GarageLimiters:
    questions: RateLimiter = field(default_factory=lambda: RateLimiter(*QUESTIONS_PER_USER))


_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Wrong role, or CSRF check failed (`csrf_failed`)"},
    404: {"description": "No such listed garage or question (`not_found`)"},
    422: {
        "description": "Invalid input, `location_required`, `location_outside_azerbaijan`, "
        "`location_incomplete` or `unknown_category`"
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
