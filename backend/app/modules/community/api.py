"""HTTP routes for the community. Reading is public; writing needs a customer or
garage staff account; moderation is for admins."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts.dependencies import OptionalUserDep, require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.community import service
from app.modules.community.domain import (
    COMMENTS_PER_HOUR,
    POSTS_PER_HOUR,
    REPORTS_PER_HOUR,
    AuthorRole,
    ReportStatus,
)
from app.modules.community.schemas import (
    CommentCreate,
    CommentResponse,
    PostCreate,
    PostDetailResponse,
    PostResponse,
    ReportCreate,
    ReportReceipt,
    ReportResolve,
    ReportResponse,
)

router = APIRouter(prefix="/community", tags=["community"])
admin_router = APIRouter(prefix="/admin/community-reports", tags=["admin"])

DbDep = Annotated[Session, Depends(get_db)]
WriterDep = Annotated[CurrentUser, Depends(require_role(Role.CUSTOMER, Role.GARAGE_STAFF))]
AdminDep = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]

_HOUR = 60 * 60
_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Admins cannot post, or CSRF check failed"},
    404: {"description": "No such post or comment, or it was hidden (`not_found`)"},
    422: {"description": "Invalid input, `invalid_category` or `contact_info_not_allowed`"},
    429: {"description": "Too many posts, comments or reports (`rate_limited`)"},
}


@dataclass
class CommunityLimiters:
    posts: RateLimiter = field(default_factory=lambda: RateLimiter(POSTS_PER_HOUR, _HOUR))
    comments: RateLimiter = field(default_factory=lambda: RateLimiter(COMMENTS_PER_HOUR, _HOUR))
    reports: RateLimiter = field(default_factory=lambda: RateLimiter(REPORTS_PER_HOUR, _HOUR))


def _limit(limiter: RateLimiter, user: CurrentUser) -> None:
    wait = limiter.retry_after(str(user.id))
    if wait is not None:
        raise AppError(
            429,
            "rate_limited",
            "You have posted a lot recently. Please try again later.",
            headers={"Retry-After": str(wait)},
        )
    limiter.record(str(user.id))


def _limiters(request: Request) -> CommunityLimiters:
    limiters: CommunityLimiters = request.app.state.community_limiters
    return limiters


def _role(user: CurrentUser) -> AuthorRole:
    return AuthorRole(user.role.value)


@router.get("/posts", response_model=Page[PostResponse], summary="Posts, newest first")
def list_posts(
    db: DbDep,
    user: OptionalUserDep,
    page: PageParamsDep,
    category_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> dict[str, Any]:
    items, total = service.list_posts(
        db,
        viewer_id=user.id if user else None,
        category_id=category_id,
        query=q.strip() if q else None,
        limit=page.limit,
        offset=page.offset,
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.post(
    "/posts",
    status_code=status.HTTP_201_CREATED,
    response_model=PostDetailResponse,
    summary="Ask a question or share advice",
    responses=_ERRORS,
)
def create_post(body: PostCreate, request: Request, db: DbDep, user: WriterDep) -> service.PostView:
    _limit(_limiters(request).posts, user)
    return service.create_post(
        db, author_id=user.id, author_role=_role(user), data=service.NewPost(**body.model_dump())
    )


@router.get(
    "/posts/{post_id}",
    response_model=PostDetailResponse,
    summary="One post with its comments",
    responses={404: _ERRORS[404]},
)
def get_post(post_id: uuid.UUID, db: DbDep, user: OptionalUserDep) -> service.PostView:
    return service.get_post(db, viewer_id=user.id if user else None, post_id=post_id)


@router.get(
    "/posts/{post_id}/comments",
    response_model=Page[CommentResponse],
    summary="A post's comments, oldest first (the post page shows the first 50)",
    responses={404: _ERRORS[404]},
)
def list_comments(
    post_id: uuid.UUID, db: DbDep, user: OptionalUserDep, page: PageParamsDep
) -> dict[str, Any]:
    items, total = service.list_comments(
        db,
        viewer_id=user.id if user else None,
        post_id=post_id,
        limit=page.limit,
        offset=page.offset,
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.post(
    "/posts/{post_id}/comments",
    status_code=status.HTTP_201_CREATED,
    response_model=PostDetailResponse,
    summary="Comment on a post (the author is notified)",
    responses=_ERRORS,
)
def add_comment(
    post_id: uuid.UUID, body: CommentCreate, request: Request, db: DbDep, user: WriterDep
) -> service.PostView:
    _limit(_limiters(request).comments, user)
    return service.add_comment(
        db, author_id=user.id, author_role=_role(user), post_id=post_id, body=body.body
    )


@router.put(
    "/posts/{post_id}/like",
    response_model=PostResponse,
    summary="Like a post (safe to repeat)",
    responses=_ERRORS,
)
def like(post_id: uuid.UUID, db: DbDep, user: WriterDep) -> service.PostView:
    return service.set_like(db, user_id=user.id, post_id=post_id, liked=True)


@router.delete(
    "/posts/{post_id}/like",
    response_model=PostResponse,
    summary="Remove your like (safe to repeat)",
    responses=_ERRORS,
)
def unlike(post_id: uuid.UUID, db: DbDep, user: WriterDep) -> service.PostView:
    return service.set_like(db, user_id=user.id, post_id=post_id, liked=False)


@router.delete(
    "/posts/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete your own post (hidden from everyone, kept for moderation; safe to repeat)",
    responses={**_ERRORS, 403: {"description": "`not_author`: someone else wrote it"}},
)
def delete_post(post_id: uuid.UUID, db: DbDep, user: WriterDep) -> Response:
    service.delete_post(db, user_id=user.id, post_id=post_id, now=datetime.now(UTC))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete your own comment (hidden from everyone, kept for moderation; safe to repeat)",
    responses={**_ERRORS, 403: {"description": "`not_author`: someone else wrote it"}},
)
def delete_comment(comment_id: uuid.UUID, db: DbDep, user: WriterDep) -> Response:
    service.delete_comment(db, user_id=user.id, comment_id=comment_id, now=datetime.now(UTC))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _report(
    request: Request, response: Response, db: Session, user: CurrentUser, **target: Any
) -> dict[str, bool]:
    _limit(_limiters(request).reports, user)
    created = service.report(db, reporter_id=user.id, **target)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return {"created": created}


@router.post(
    "/posts/{post_id}/report",
    response_model=ReportReceipt,
    status_code=status.HTTP_201_CREATED,
    summary="Report a post to the admins (201 new, 200 if you already did)",
    responses=_ERRORS,
)
def report_post(
    post_id: uuid.UUID,
    body: ReportCreate,
    request: Request,
    response: Response,
    db: DbDep,
    user: WriterDep,
) -> dict[str, bool]:
    return _report(request, response, db, user, post_id=post_id, reason=body.reason)


@router.post(
    "/comments/{comment_id}/report",
    response_model=ReportReceipt,
    status_code=status.HTTP_201_CREATED,
    summary="Report a comment to the admins (201 new, 200 if you already did)",
    responses=_ERRORS,
)
def report_comment(
    comment_id: uuid.UUID,
    body: ReportCreate,
    request: Request,
    response: Response,
    db: DbDep,
    user: WriterDep,
) -> dict[str, bool]:
    return _report(request, response, db, user, comment_id=comment_id, reason=body.reason)


# --- Moderation -------------------------------------------------------------------


@admin_router.get(
    "",
    response_model=Page[ReportResponse],
    summary="Reported posts and comments (open: oldest first)",
    responses={401: _ERRORS[401], 403: {"description": "Not an admin"}},
)
def list_reports(
    db: DbDep,
    user: AdminDep,
    page: PageParamsDep,
    status: ReportStatus = ReportStatus.OPEN,
) -> dict[str, Any]:
    items, total = service.list_reports(db, status=status, limit=page.limit, offset=page.offset)
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.post(
    "/{report_id}/resolve",
    response_model=ReportResponse,
    summary="Hide the reported content, or dismiss the report",
    description="Every open report of the same post or comment gets the same decision. "
    "Repeating the same decision is safe; a different one is 409 `report_resolved`.",
    responses={404: {"description": "No such report"}, 409: {"description": "report_resolved"}},
)
def resolve_report(
    report_id: uuid.UUID, body: ReportResolve, db: DbDep, user: AdminDep
) -> service.ReportView:
    return service.resolve_report(
        db,
        admin_id=user.id,
        report_id=report_id,
        action=body.action,
        note=body.note,
        now=datetime.now(UTC),
    )


@admin_router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a report (open or decided); the post or comment is not changed",
    description="Recorded in the audit log. Safe to repeat: an unknown report is also 204.",
    responses={401: _ERRORS[401], 403: {"description": "Not an admin, or CSRF check failed"}},
)
def delete_report(report_id: uuid.UUID, db: DbDep, user: AdminDep) -> Response:
    service.delete_report(db, admin_id=user.id, report_id=report_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin_router.post(
    "/{report_id}/unhide",
    response_model=ReportResponse,
    summary="Show the reported post or comment again (safe to repeat)",
    description="Undoes a HIDE decision. The report keeps its recorded decision.",
    responses={404: {"description": "No such report"}},
)
def unhide_reported(report_id: uuid.UUID, db: DbDep, user: AdminDep) -> service.ReportView:
    return service.unhide_reported(db, admin_id=user.id, report_id=report_id)
