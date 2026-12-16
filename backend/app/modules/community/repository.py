"""Queries for the community. No commits: the service owns transactions."""

import uuid
from collections.abc import Iterable

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.orm import Session

from app.modules.community.domain import ReportStatus
from app.modules.community.models import (
    CommunityComment,
    CommunityLike,
    CommunityPost,
    CommunityReport,
)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_posts(
    db: Session,
    *,
    category_id: uuid.UUID | None,
    query: str | None,
    limit: int,
    offset: int,
) -> tuple[list[CommunityPost], int]:
    conditions: list[ColumnElement[bool]] = [
        CommunityPost.hidden_at.is_(None),
        CommunityPost.deleted_at.is_(None),
    ]
    if category_id is not None:
        conditions.append(CommunityPost.category_id == category_id)
    if query:
        pattern = f"%{_escape_like(query)}%"
        conditions.append(
            or_(
                CommunityPost.title.ilike(pattern, escape="\\"),
                CommunityPost.body.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(CommunityPost).where(*conditions)) or 0
    rows = db.scalars(
        select(CommunityPost)
        .where(*conditions)
        .order_by(CommunityPost.created_at.desc(), CommunityPost.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def get_post(db: Session, post_id: uuid.UUID, *, lock: bool = False) -> CommunityPost | None:
    statement = select(CommunityPost).where(CommunityPost.id == post_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalar(statement)


def get_comment(
    db: Session, comment_id: uuid.UUID, *, lock: bool = False
) -> CommunityComment | None:
    statement = select(CommunityComment).where(CommunityComment.id == comment_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalar(statement)


def visible_comments(
    db: Session, post_id: uuid.UUID, *, limit: int, offset: int
) -> list[CommunityComment]:
    """Oldest first, so new comments only add pages at the end."""
    return list(
        db.scalars(
            select(CommunityComment)
            .where(
                CommunityComment.post_id == post_id,
                CommunityComment.hidden_at.is_(None),
                CommunityComment.deleted_at.is_(None),
            )
            .order_by(CommunityComment.created_at, CommunityComment.id)
            .limit(limit)
            .offset(offset)
        )
    )


def comment_counts(db: Session, post_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    ids = list(post_ids)
    rows = db.execute(
        select(CommunityComment.post_id, func.count())
        .where(
            CommunityComment.post_id.in_(ids),
            CommunityComment.hidden_at.is_(None),
            CommunityComment.deleted_at.is_(None),
        )
        .group_by(CommunityComment.post_id)
    )
    return {post_id: count for post_id, count in rows}


def like_counts(db: Session, post_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    ids = list(post_ids)
    rows = db.execute(
        select(CommunityLike.post_id, func.count())
        .where(CommunityLike.post_id.in_(ids))
        .group_by(CommunityLike.post_id)
    )
    return {post_id: count for post_id, count in rows}


def liked_by(db: Session, user_id: uuid.UUID, post_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    ids = list(post_ids)
    return set(
        db.scalars(
            select(CommunityLike.post_id).where(
                CommunityLike.user_id == user_id, CommunityLike.post_id.in_(ids)
            )
        )
    )


def has_like(db: Session, post_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    return db.get(CommunityLike, (post_id, user_id)) is not None


def report_by(
    db: Session,
    reporter_id: uuid.UUID,
    *,
    post_id: uuid.UUID | None,
    comment_id: uuid.UUID | None,
) -> CommunityReport | None:
    condition = (
        CommunityReport.post_id == post_id
        if post_id is not None
        else CommunityReport.comment_id == comment_id
    )
    return db.scalar(
        select(CommunityReport).where(CommunityReport.reporter_id == reporter_id, condition)
    )


def list_reports(
    db: Session, *, status: ReportStatus, limit: int, offset: int
) -> tuple[list[CommunityReport], int]:
    condition = CommunityReport.status == status.value
    total = db.scalar(select(func.count()).select_from(CommunityReport).where(condition)) or 0
    order = (
        (CommunityReport.created_at, CommunityReport.id)  # the queue: oldest first
        if status is ReportStatus.OPEN
        else (CommunityReport.resolved_at.desc(), CommunityReport.id.desc())
    )
    rows = db.scalars(
        select(CommunityReport).where(condition).order_by(*order).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def get_report(db: Session, report_id: uuid.UUID, *, lock: bool = False) -> CommunityReport | None:
    statement = select(CommunityReport).where(CommunityReport.id == report_id)
    if lock:
        statement = statement.with_for_update()
    return db.scalar(statement)


def resolve_open_reports(
    db: Session,
    *,
    post_id: uuid.UUID | None,
    comment_id: uuid.UUID | None,
    values: dict[str, object],
) -> None:
    """Every open report of the same post or comment gets the same decision."""
    target = (
        CommunityReport.post_id == post_id
        if post_id is not None
        else CommunityReport.comment_id == comment_id
    )
    db.execute(
        update(CommunityReport)
        .where(target, CommunityReport.status == ReportStatus.OPEN.value)
        .values(**values)
    )
