"""Persistence models for the community. Other modules must not import these."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import Timestamps, UUIDPrimaryKey
from app.modules.community.domain import (
    CAR_TEXT_MAX_LENGTH,
    CAR_YEAR_MIN,
    REASON_MAX_LENGTH,
    TITLE_MAX_LENGTH,
    AuthorRole,
    ReportAction,
    ReportStatus,
)


def _in(column: str, values: type[AuthorRole] | type[ReportStatus] | type[ReportAction]) -> str:
    return f"{column} IN ({', '.join(repr(v.value) for v in values)})"


_HIDDEN_TOGETHER = (
    "(hidden_at IS NULL) = (hidden_by_id IS NULL) AND (hidden_at IS NULL) = (hidden_reason IS NULL)"
)


class CommunityPost(UUIDPrimaryKey, Timestamps, Base):
    """A question or piece of advice. Text only until photo storage is decided (D-20)."""

    __tablename__ = "community_posts"
    __table_args__ = (
        CheckConstraint(_in("author_role", AuthorRole), name="author_role_valid"),
        CheckConstraint("title <> '' AND body <> ''", name="text_not_empty"),
        CheckConstraint(f"car_year IS NULL OR car_year >= {CAR_YEAR_MIN}", name="car_year_min"),
        CheckConstraint(_HIDDEN_TOGETHER, name="hidden_fields_together"),
        Index("ix_community_posts_created_at", text("created_at DESC")),
    )

    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    author_role: Mapped[str] = mapped_column(String(20), nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    car_make: Mapped[str | None] = mapped_column(String(CAR_TEXT_MAX_LENGTH), nullable=True)
    car_model: Mapped[str | None] = mapped_column(String(CAR_TEXT_MAX_LENGTH), nullable=True)
    car_year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    hidden_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH), nullable=True)
    # Set when the author deletes it: hidden from everyone, kept for moderation.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CommunityComment(UUIDPrimaryKey, Base):
    __tablename__ = "community_comments"
    __table_args__ = (
        CheckConstraint(_in("author_role", AuthorRole), name="author_role_valid"),
        CheckConstraint("body <> ''", name="body_not_empty"),
        CheckConstraint(_HIDDEN_TOGETHER, name="hidden_fields_together"),
    )

    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("community_posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    author_role: Mapped[str] = mapped_column(String(20), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    hidden_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH), nullable=True)
    # Set when the author deletes it: hidden from everyone, kept for moderation.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CommunityLike(Base):
    """One like per user per post (the primary key makes liking safe to repeat)."""

    __tablename__ = "community_likes"
    __table_args__ = (PrimaryKeyConstraint("post_id", "user_id"),)

    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("community_posts.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CommunityReport(UUIDPrimaryKey, Base):
    """A user's report of a post or a comment, for the admin queue. One per user per item."""

    __tablename__ = "community_reports"
    __table_args__ = (
        CheckConstraint("(post_id IS NULL) <> (comment_id IS NULL)", name="one_target"),
        CheckConstraint(_in("status", ReportStatus), name="status_valid"),
        CheckConstraint(
            f"resolution IS NULL OR {_in('resolution', ReportAction)}", name="resolution_valid"
        ),
        CheckConstraint(
            "(status = 'OPEN') = (resolution IS NULL)"
            " AND (status = 'OPEN') = (resolved_at IS NULL)"
            " AND (status = 'OPEN') = (resolved_by_id IS NULL)",
            name="resolution_matches_status",
        ),
        Index(
            "uq_community_reports_reporter_post",
            "reporter_id",
            "post_id",
            unique=True,
            postgresql_where=text("post_id IS NOT NULL"),
        ),
        Index(
            "uq_community_reports_reporter_comment",
            "reporter_id",
            "comment_id",
            unique=True,
            postgresql_where=text("comment_id IS NOT NULL"),
        ),
        Index("ix_community_reports_open", "created_at", postgresql_where=text("status = 'OPEN'")),
    )

    post_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("community_posts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    comment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("community_comments.id", ondelete="CASCADE"), nullable=True, index=True
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(REASON_MAX_LENGTH), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    resolution: Mapped[str | None] = mapped_column(String(10), nullable=True)
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
