"""HTTP routes for the help assistant (public) and its articles (admins)."""

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts.dependencies import OptionalUserDep, require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.knowledge import assistant, service
from app.modules.knowledge.ai import AIUnavailableError, AssistantAI, get_assistant_ai
from app.modules.knowledge.domain import (
    ASKS_PER_PERSON,
    ASKS_PER_SITE,
    MAX_CONCURRENT_ASKS,
    ArticleStatus,
)
from app.modules.knowledge.models import KbArticle
from app.modules.knowledge.schemas import (
    ArticleResponse,
    ArticleWrite,
    AskRequest,
    AskResponse,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])
admin_router = APIRouter(prefix="/admin/kb-articles", tags=["admin"])

DbDep = Annotated[Session, Depends(get_db)]
AIDep = Annotated[AssistantAI, Depends(get_assistant_ai)]
AdminDep = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]

_ADMIN_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Not an admin, or CSRF check failed"},
}
_NO_ARTICLE: dict[int | str, dict[str, Any]] = {404: {"description": "No such article"}}


@dataclass
class AssistantState:
    """One per app instance: rate limits, the article index and the concurrency cap."""

    per_person: RateLimiter = field(default_factory=lambda: RateLimiter(*ASKS_PER_PERSON))
    per_site: RateLimiter = field(default_factory=lambda: RateLimiter(*ASKS_PER_SITE))
    index: assistant.ArticleIndex = field(default_factory=assistant.ArticleIndex)
    slots: threading.BoundedSemaphore = field(
        default_factory=lambda: threading.BoundedSemaphore(MAX_CONCURRENT_ASKS)
    )


def _unavailable() -> AppError:
    return AppError(503, "assistant_unavailable", "The assistant is not available right now.")


def _limit(state: AssistantState, person: str) -> None:
    for limiter, key, code in (
        (state.per_person, person, "rate_limited"),
        (state.per_site, "site", "assistant_busy"),
    ):
        wait = limiter.retry_after(key)
        if wait is not None:
            raise AppError(
                429,
                code,
                "Too many questions. Please try again later.",
                headers={"Retry-After": str(wait)},
            )
    state.per_person.record(person)
    state.per_site.record("site")


@router.post(
    "/ask",
    response_model=AskResponse,
    summary="Ask the help assistant (no login needed; the question is not stored)",
    responses={
        429: {"description": "`rate_limited` (this person) or `assistant_busy` (whole site)"},
        503: {"description": "`assistant_unavailable`: not configured, failed or overloaded"},
    },
)
def ask(
    body: AskRequest, request: Request, db: DbDep, user: OptionalUserDep, ai: AIDep
) -> assistant.Reply:
    # OptionalUserDep skips the CSRF check, which is fine here: asking changes nothing.
    state: AssistantState = request.app.state.assistant
    ip = request.client.host if request.client else "unknown"
    _limit(state, f"user:{user.id}" if user else f"ip:{ip}")
    if not state.slots.acquire(blocking=False):
        raise _unavailable()
    try:
        history = [(turn.question, turn.answer) for turn in body.history]
        return assistant.ask(db, ai, state.index, body.question, history)
    except AIUnavailableError as exc:
        raise _unavailable() from exc
    finally:
        state.slots.release()


@admin_router.get(
    "",
    response_model=Page[ArticleResponse],
    summary="Help articles with one status",
    responses=_ADMIN_ERRORS,
)
def list_articles(
    db: DbDep,
    user: AdminDep,
    page: PageParamsDep,
    article_status: Annotated[ArticleStatus, Query(alias="status")] = ArticleStatus.PUBLISHED,
) -> dict[str, Any]:
    items, total = service.list_articles(
        db, status=article_status, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.post(
    "",
    response_model=ArticleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a draft article",
    responses=_ADMIN_ERRORS,
)
def create_article(body: ArticleWrite, db: DbDep, user: AdminDep) -> KbArticle:
    text = service.ArticleText(**body.model_dump())
    return service.create_article(db, text=text, actor_id=user.id)


@admin_router.put(
    "/{article_id}",
    response_model=ArticleResponse,
    summary="Change an article's text (a published article changes at once)",
    responses={**_ADMIN_ERRORS, **_NO_ARTICLE},
)
def update_article(
    article_id: uuid.UUID, body: ArticleWrite, db: DbDep, user: AdminDep
) -> KbArticle:
    text = service.ArticleText(**body.model_dump())
    return service.update_article(db, article_id=article_id, text=text, actor_id=user.id)


@admin_router.post(
    "/{article_id}/publish",
    response_model=ArticleResponse,
    summary="Let the assistant use an article (safe to repeat)",
    responses={**_ADMIN_ERRORS, **_NO_ARTICLE},
)
def publish_article(article_id: uuid.UUID, db: DbDep, user: AdminDep) -> KbArticle:
    return service.publish(db, article_id=article_id, actor_id=user.id, now=datetime.now(UTC))


@admin_router.post(
    "/{article_id}/archive",
    response_model=ArticleResponse,
    summary="Take an article away from the assistant (safe to repeat; nothing is deleted)",
    responses={**_ADMIN_ERRORS, **_NO_ARTICLE},
)
def archive_article(article_id: uuid.UUID, db: DbDep, user: AdminDep) -> KbArticle:
    return service.archive(db, article_id=article_id, actor_id=user.id)
