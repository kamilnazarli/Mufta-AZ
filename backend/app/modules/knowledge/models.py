"""Persistence model for help articles. Other modules must not import this."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import Timestamps, UUIDPrimaryKey
from app.modules.knowledge.domain import QUESTION_MAX_LENGTH, ArticleStatus


class KbArticle(UUIDPrimaryKey, Timestamps, Base):
    """One question and its approved answer. Only PUBLISHED ones reach the assistant."""

    __tablename__ = "kb_articles"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(s.value) for s in ArticleStatus)})", name="status_valid"
        ),
        CheckConstraint("question <> '' AND answer <> ''", name="text_not_empty"),
    )

    # Set for articles from the starter file, so importing it again adds no copies.
    source_key: Mapped[str | None] = mapped_column(String(60), nullable=True, unique=True)
    question: Mapped[str] = mapped_column(String(QUESTION_MAX_LENGTH), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    # Other ways people ask the same thing; used for searching only.
    variants: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'")
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=ArticleStatus.DRAFT.value, index=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
