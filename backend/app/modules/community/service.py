"""Community use cases: posts, comments, likes, reports and their moderation."""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.accounts import service as accounts
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity
from app.modules.community import repository
from app.modules.community.domain import (
    COMMENTS_PAGE_SIZE,
    AuthorRole,
    ReportAction,
    ReportStatus,
)
from app.modules.community.models import (
    CommunityComment,
    CommunityLike,
    CommunityPost,
    CommunityReport,
)
from app.modules.garages import service as garages
from app.modules.garages.service import CategoryView
from app.modules.notifications import service as notifications
from app.modules.notifications.contact_guard import ContactPlace, refuse_contacts
from app.modules.notifications.domain import NotificationKind

EXCERPT_LENGTH = 280


@dataclass(frozen=True)
class NewPost:
    category_id: uuid.UUID
    title: str
    body: str
    car_make: str | None
    car_model: str | None
    car_year: int | None


@dataclass(frozen=True)
class CommentView:
    id: uuid.UUID
    author_name: str
    author_role: AuthorRole
    body: str
    created_at: datetime
    is_mine: bool


@dataclass(frozen=True)
class PostView:
    id: uuid.UUID
    title: str
    body: str
    excerpt: str
    category: CategoryView | None
    car_make: str | None
    car_model: str | None
    car_year: int | None
    author_name: str
    author_role: AuthorRole
    created_at: datetime
    like_count: int
    comment_count: int
    liked_by_me: bool
    is_mine: bool
    comments: list[CommentView] | None = None  # only on the post page


@dataclass(frozen=True)
class ReportedContent:
    kind: str  # "POST" or "COMMENT"
    post_id: uuid.UUID
    comment_id: uuid.UUID | None
    title: str
    text: str
    author_name: str
    hidden: bool
    deleted_by_author: bool


@dataclass(frozen=True)
class ReportView:
    id: uuid.UUID
    reason: str
    reporter_name: str
    status: ReportStatus
    created_at: datetime
    resolution: ReportAction | None
    resolved_at: datetime | None
    content: ReportedContent


# --- Reading ----------------------------------------------------------------------


def list_posts(
    db: Session,
    *,
    viewer_id: uuid.UUID | None,
    category_id: uuid.UUID | None,
    query: str | None,
    limit: int,
    offset: int,
) -> tuple[list[PostView], int]:
    posts, total = repository.list_posts(
        db, category_id=category_id, query=query, limit=limit, offset=offset
    )
    return _post_views(db, posts, viewer_id), total


def get_post(db: Session, *, viewer_id: uuid.UUID | None, post_id: uuid.UUID) -> PostView:
    """The post with its first page of comments; `comment_count` tells if there are more."""
    post = _visible_post(db, post_id)
    view = _post_views(db, [post], viewer_id)[0]
    comments = _comment_views(db, post.id, viewer_id, limit=COMMENTS_PAGE_SIZE, offset=0)
    return replace(view, comments=comments)


def list_comments(
    db: Session, *, viewer_id: uuid.UUID | None, post_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[CommentView], int]:
    post = _visible_post(db, post_id)
    total = repository.comment_counts(db, [post.id]).get(post.id, 0)
    return _comment_views(db, post.id, viewer_id, limit=limit, offset=offset), total


def _comment_views(
    db: Session, post_id: uuid.UUID, viewer_id: uuid.UUID | None, *, limit: int, offset: int
) -> list[CommentView]:
    comments = repository.visible_comments(db, post_id, limit=limit, offset=offset)
    names = accounts.public_names(db, {c.author_id for c in comments})
    return [
        CommentView(
            id=c.id,
            author_name=names.get(c.author_id, "Mufta user"),
            author_role=AuthorRole(c.author_role),
            body=c.body,
            created_at=c.created_at,
            is_mine=c.author_id == viewer_id,
        )
        for c in comments
    ]


def author_of(
    db: Session, *, post_id: uuid.UUID | None = None, comment_id: uuid.UUID | None = None
) -> uuid.UUID | None:
    """The author of a visible post or comment (messaging starts from one, §1.1)."""
    if post_id is not None:
        post = repository.get_post(db, post_id)
        return post.author_id if post is not None and _shown(post) else None
    if comment_id is not None:
        comment = repository.get_comment(db, comment_id)
        if comment is None or not _shown(comment):
            return None
        parent = repository.get_post(db, comment.post_id)
        return comment.author_id if parent is not None and _shown(parent) else None
    return None


# --- Writing ----------------------------------------------------------------------


def create_post(
    db: Session, *, author_id: uuid.UUID, author_role: AuthorRole, data: NewPost
) -> PostView:
    refuse_contacts(
        db,
        actor_id=author_id,
        place=ContactPlace.POST,
        texts=[data.title, data.body, data.car_make, data.car_model],
    )
    if garages.get_active_category(db, data.category_id) is None:
        raise AppError(422, "invalid_category", "Choose one of the listed topics.")
    post = CommunityPost(
        author_id=author_id,
        author_role=author_role.value,
        category_id=data.category_id,
        title=data.title,
        body=data.body,
        car_make=data.car_make,
        car_model=data.car_model,
        car_year=data.car_year,
    )
    db.add(post)
    db.commit()
    return get_post(db, viewer_id=author_id, post_id=post.id)


def add_comment(
    db: Session, *, author_id: uuid.UUID, author_role: AuthorRole, post_id: uuid.UUID, body: str
) -> PostView:
    refuse_contacts(db, actor_id=author_id, place=ContactPlace.COMMENT, texts=[body])
    post = _visible_post(db, post_id)
    db.add(
        CommunityComment(
            post_id=post.id, author_id=author_id, author_role=author_role.value, body=body
        )
    )
    sender = accounts.public_names(db, [author_id]).get(author_id, "Someone")
    notifications.notify(
        db,
        [post.author_id],
        NotificationKind.POST_COMMENTED,
        {"post_id": str(post.id), "title": post.title, "sender_name": sender},
        skip=author_id,
    )
    db.commit()
    return get_post(db, viewer_id=author_id, post_id=post.id)


def set_like(db: Session, *, user_id: uuid.UUID, post_id: uuid.UUID, liked: bool) -> PostView:
    """Like or unlike. Safe to repeat either way."""
    post = _visible_post(db, post_id)
    if liked and not repository.has_like(db, post.id, user_id):
        db.add(CommunityLike(post_id=post.id, user_id=user_id))
        try:
            db.commit()
        except IntegrityError:  # a concurrent identical like
            db.rollback()
    elif not liked:
        existing = db.get(CommunityLike, (post.id, user_id))
        if existing is not None:
            db.delete(existing)
            db.commit()
    return _post_views(db, [post], user_id)[0]


def report(
    db: Session,
    *,
    reporter_id: uuid.UUID,
    post_id: uuid.UUID | None = None,
    comment_id: uuid.UUID | None = None,
    reason: str,
) -> bool:
    """Report a visible post or comment. Returns True when new; a repeat keeps the first."""
    if post_id is not None:
        _visible_post(db, post_id)
    else:
        comment = repository.get_comment(db, comment_id) if comment_id else None
        if comment is None or not _shown(comment):
            raise AppError(404, "not_found", "Comment not found.")
        _visible_post(db, comment.post_id)
    if repository.report_by(db, reporter_id, post_id=post_id, comment_id=comment_id):
        return False
    db.add(
        CommunityReport(
            post_id=post_id,
            comment_id=comment_id,
            reporter_id=reporter_id,
            reason=reason,
            status=ReportStatus.OPEN.value,
        )
    )
    try:
        db.commit()
    except IntegrityError:  # a concurrent identical report
        db.rollback()
        return False
    return True


def delete_post(db: Session, *, user_id: uuid.UUID, post_id: uuid.UUID, now: datetime) -> None:
    """The author deletes their post: hidden from everyone with its comments, kept for
    moderation (owner decision 2026-12-17). Safe to repeat."""
    post = repository.get_post(db, post_id, lock=True)
    _check_author(db, post, user_id, "Post not found.")
    assert post is not None  # noqa: S101  (checked above)
    if post.deleted_at is None:
        post.deleted_at = now
    db.commit()


def delete_comment(
    db: Session, *, user_id: uuid.UUID, comment_id: uuid.UUID, now: datetime
) -> None:
    """The author deletes their comment; kept for moderation. Safe to repeat."""
    comment = repository.get_comment(db, comment_id, lock=True)
    _check_author(db, comment, user_id, "Comment not found.")
    assert comment is not None  # noqa: S101  (checked above)
    if comment.deleted_at is None:
        comment.deleted_at = now
    db.commit()


def _check_author(
    db: Session,
    item: CommunityPost | CommunityComment | None,
    user_id: uuid.UUID,
    missing: str,
) -> None:
    """404 when the item is gone or hidden from this user; 403 when someone else wrote it."""
    if item is None or (item.author_id != user_id and not _shown(item)):
        db.rollback()
        raise AppError(404, "not_found", missing)
    if item.author_id != user_id:
        db.rollback()
        raise AppError(403, "not_author", "Only the author can delete this.")


# --- Moderation (admin) ----------------------------------------------------------------


def list_reports(
    db: Session, *, status: ReportStatus, limit: int, offset: int
) -> tuple[list[ReportView], int]:
    reports, total = repository.list_reports(db, status=status, limit=limit, offset=offset)
    return [_report_view(db, r) for r in reports], total


def resolve_report(
    db: Session,
    *,
    admin_id: uuid.UUID,
    report_id: uuid.UUID,
    action: ReportAction,
    note: str,
    now: datetime,
) -> ReportView:
    """Hide the reported content, or dismiss the report. Every open report of the
    same item gets the same decision. Repeating the same decision is safe."""
    found = repository.get_report(db, report_id)
    if found is None:
        raise AppError(404, "not_found", "Report not found.")
    # Lock order: content first, then reports (as `report` inserts against content).
    target: CommunityPost | CommunityComment | None
    if found.post_id is not None:
        target = repository.get_post(db, found.post_id, lock=True)
    else:
        assert found.comment_id is not None  # noqa: S101  (CHECK one_target)
        target = repository.get_comment(db, found.comment_id, lock=True)
    current = repository.get_report(db, report_id, lock=True)
    if target is None or current is None:
        db.rollback()
        raise AppError(404, "not_found", "Report not found.")

    if current.status == ReportStatus.RESOLVED.value:
        db.rollback()
        if current.resolution != action.value:
            raise AppError(409, "report_resolved", "This report was already decided.")
        return _report_view(db, current)

    if action is ReportAction.HIDE and target.hidden_at is None:
        target.hidden_at, target.hidden_by_id, target.hidden_reason = now, admin_id, note
    audit.record(
        db,
        actor_id=admin_id,
        action=AuditAction.REPORT_RESOLVED,
        entity_type=AuditEntity.COMMUNITY_REPORT,
        entity_id=current.id,
        details={**_report_target(current), "resolution": action.value, "note": note},
    )
    repository.resolve_open_reports(
        db,
        post_id=current.post_id,
        comment_id=current.comment_id,
        values={
            "status": ReportStatus.RESOLVED.value,
            "resolution": action.value,
            "resolved_by_id": admin_id,
            "resolved_at": now,
        },
    )
    db.commit()
    db.refresh(current)
    return _report_view(db, current)


def unhide_reported(db: Session, *, admin_id: uuid.UUID, report_id: uuid.UUID) -> ReportView:
    """Show the post or comment behind a report again. Safe to repeat.

    The report keeps its recorded decision; only the content's visibility changes.
    """
    found = repository.get_report(db, report_id)
    if found is None:
        raise AppError(404, "not_found", "Report not found.")
    target: CommunityPost | CommunityComment | None
    if found.post_id is not None:
        target = repository.get_post(db, found.post_id, lock=True)
    else:
        assert found.comment_id is not None  # noqa: S101  (CHECK one_target)
        target = repository.get_comment(db, found.comment_id, lock=True)
    if target is None:
        db.rollback()
        raise AppError(404, "not_found", "Report not found.")
    if target.hidden_at is not None:
        target.hidden_at = target.hidden_by_id = target.hidden_reason = None
        audit.record(
            db,
            actor_id=admin_id,
            action=AuditAction.REPORT_CONTENT_SHOWN,
            entity_type=AuditEntity.COMMUNITY_REPORT,
            entity_id=found.id,
            details=_report_target(found),
        )
    db.commit()
    return _report_view(db, found)


# --- Helpers --------------------------------------------------------------------


def delete_report(db: Session, *, admin_id: uuid.UUID, report_id: uuid.UUID) -> None:
    """Remove a report from the admin queue (owner decision, 2026-12-21). The post or
    comment stays as it is. The audit log keeps who deleted which report, and why
    it was made. Deleting an already deleted report changes nothing."""
    report = repository.get_report(db, report_id, lock=True)
    if report is None:
        db.rollback()
        return
    audit.record(
        db,
        actor_id=admin_id,
        action=AuditAction.REPORT_DELETED,
        entity_type=AuditEntity.COMMUNITY_REPORT,
        entity_id=report.id,
        details={**_report_target(report), "status": report.status, "reason": report.reason},
    )
    db.delete(report)
    db.commit()


def _report_target(report: CommunityReport) -> dict[str, str]:
    if report.post_id is not None:
        return {"post_id": str(report.post_id)}
    return {"comment_id": str(report.comment_id)}


def _visible_post(db: Session, post_id: uuid.UUID) -> CommunityPost:
    post = repository.get_post(db, post_id)
    if post is None or not _shown(post):
        raise AppError(404, "not_found", "Post not found.")
    return post


def _shown(item: CommunityPost | CommunityComment) -> bool:
    """Neither hidden by an admin nor deleted by its author."""
    return item.hidden_at is None and item.deleted_at is None


def _post_views(
    db: Session, posts: list[CommunityPost], viewer_id: uuid.UUID | None
) -> list[PostView]:
    if not posts:
        return []
    ids = [p.id for p in posts]
    names = accounts.public_names(db, {p.author_id for p in posts})
    categories = garages.categories_by_id(db, {p.category_id for p in posts})
    likes = repository.like_counts(db, ids)
    comments = repository.comment_counts(db, ids)
    mine = repository.liked_by(db, viewer_id, ids) if viewer_id is not None else set()
    return [
        PostView(
            id=p.id,
            title=p.title,
            body=p.body,
            excerpt=_excerpt(p.body),
            category=categories.get(p.category_id),
            car_make=p.car_make,
            car_model=p.car_model,
            car_year=p.car_year,
            author_name=names.get(p.author_id, "Mufta user"),
            author_role=AuthorRole(p.author_role),
            created_at=p.created_at,
            like_count=likes.get(p.id, 0),
            comment_count=comments.get(p.id, 0),
            liked_by_me=p.id in mine,
            is_mine=p.author_id == viewer_id,
        )
        for p in posts
    ]


def _excerpt(body: str) -> str:
    text = " ".join(body.split())
    return text if len(text) <= EXCERPT_LENGTH else text[: EXCERPT_LENGTH - 1].rstrip() + "…"


def _report_view(db: Session, r: CommunityReport) -> ReportView:
    if r.post_id is not None:
        post = repository.get_post(db, r.post_id)
        assert post is not None  # noqa: S101  (foreign key, cascades on delete)
        kind, post_id, comment_id, title = "POST", post.id, None, post.title
        text, author, hidden = post.body, post.author_id, post.hidden_at is not None
        deleted = post.deleted_at is not None
    else:
        assert r.comment_id is not None  # noqa: S101  (CHECK one_target)
        comment = repository.get_comment(db, r.comment_id)
        assert comment is not None  # noqa: S101  (foreign key, cascades on delete)
        parent = repository.get_post(db, comment.post_id)
        kind, post_id, comment_id = "COMMENT", comment.post_id, comment.id
        title = parent.title if parent is not None else ""
        text, author, hidden = comment.body, comment.author_id, comment.hidden_at is not None
        deleted = comment.deleted_at is not None
    names = accounts.public_names(db, {author, r.reporter_id})
    return ReportView(
        id=r.id,
        reason=r.reason,
        reporter_name=names.get(r.reporter_id, "Mufta user"),
        status=ReportStatus(r.status),
        created_at=r.created_at,
        resolution=ReportAction(r.resolution) if r.resolution else None,
        resolved_at=r.resolved_at,
        content=ReportedContent(
            kind,
            post_id,
            comment_id,
            title,
            text,
            names.get(author, "Mufta user"),
            hidden,
            deleted,
        ),
    )
