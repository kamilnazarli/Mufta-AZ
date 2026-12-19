"""Managing help articles. Every change is audited. Admins only: the routes
require the role, and the command-line tool runs without a login."""

import json
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity
from app.modules.knowledge.domain import ArticleStatus
from app.modules.knowledge.models import KbArticle

STARTER_FILE = Path(__file__).parent / "content" / "faq_az.jsonl"


@dataclass(frozen=True)
class ArticleText:
    question: str
    answer: str
    variants: list[str]


def _record(
    db: Session,
    article: KbArticle,
    action: AuditAction,
    actor_id: uuid.UUID | None,
    **details: Any,
) -> None:
    audit.record(
        db,
        actor_id=actor_id,
        action=action,
        entity_type=AuditEntity.KB_ARTICLE,
        entity_id=article.id,
        details={"name": article.question, **details},
    )


def _locked(db: Session, article_id: uuid.UUID) -> KbArticle:
    article = db.scalar(select(KbArticle).where(KbArticle.id == article_id).with_for_update())
    if article is None:
        raise AppError(404, "not_found", "No such article.")
    return article


def list_articles(
    db: Session, *, status: ArticleStatus, limit: int, offset: int
) -> tuple[Sequence[KbArticle], int]:
    """Articles with one status, in the order they were added."""
    condition = KbArticle.status == status.value
    total = db.scalar(select(func.count()).select_from(KbArticle).where(condition)) or 0
    rows = db.scalars(
        select(KbArticle)
        .where(condition)
        .order_by(KbArticle.created_at, KbArticle.source_key, KbArticle.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return rows, total


def create_article(db: Session, *, text: ArticleText, actor_id: uuid.UUID) -> KbArticle:
    """Add a draft. The assistant does not use it until it is published."""
    article = KbArticle(**asdict(text), status=ArticleStatus.DRAFT.value)
    db.add(article)
    db.flush()
    _record(db, article, AuditAction.ARTICLE_CREATED, actor_id)
    db.commit()
    return article


def update_article(
    db: Session, *, article_id: uuid.UUID, text: ArticleText, actor_id: uuid.UUID
) -> KbArticle:
    """Change the text. A published article changes for visitors at once."""
    article = _locked(db, article_id)
    changed = [name for name, value in asdict(text).items() if getattr(article, name) != value]
    if changed:
        for name in changed:
            setattr(article, name, getattr(text, name))
        _record(db, article, AuditAction.ARTICLE_UPDATED, actor_id, changed=changed)
        db.flush()
        db.refresh(article)  # updated_at comes from the database
    db.commit()
    return article


def publish(db: Session, *, article_id: uuid.UUID, actor_id: uuid.UUID, now: datetime) -> KbArticle:
    """Let the assistant use the article. Safe to repeat."""
    article = _locked(db, article_id)
    if article.status != ArticleStatus.PUBLISHED.value:
        article.published_at = now
        _set_status(db, article, ArticleStatus.PUBLISHED, AuditAction.ARTICLE_PUBLISHED, actor_id)
    db.commit()
    return article


def archive(db: Session, *, article_id: uuid.UUID, actor_id: uuid.UUID) -> KbArticle:
    """Take the article away from the assistant. Safe to repeat; nothing is deleted."""
    article = _locked(db, article_id)
    if article.status != ArticleStatus.ARCHIVED.value:
        _set_status(db, article, ArticleStatus.ARCHIVED, AuditAction.ARTICLE_ARCHIVED, actor_id)
    db.commit()
    return article


def _set_status(
    db: Session,
    article: KbArticle,
    status: ArticleStatus,
    action: AuditAction,
    actor_id: uuid.UUID,
) -> None:
    article.status = status.value
    _record(db, article, action, actor_id)
    db.flush()
    db.refresh(article)  # updated_at comes from the database


def import_starter(db: Session, *, now: datetime) -> tuple[int, int]:
    """Add the starter articles that are missing: (published, drafts).

    Articles already imported are left alone, so admins' edits are never overwritten.
    """
    existing = set(db.scalars(select(KbArticle.source_key)))
    published = drafts = 0
    for line in STARTER_FILE.read_text("utf-8").splitlines():
        entry = json.loads(line)
        if entry["key"] in existing:
            continue
        live: bool = entry["publish"]
        article = KbArticle(
            source_key=entry["key"],
            question=entry["question"],
            answer=entry["answer"],
            variants=entry["variants"],
            status=(ArticleStatus.PUBLISHED if live else ArticleStatus.DRAFT).value,
            published_at=now if live else None,
        )
        db.add(article)
        db.flush()
        _record(db, article, AuditAction.ARTICLE_CREATED, None)
        if live:
            _record(db, article, AuditAction.ARTICLE_PUBLISHED, None)
        published += live
        drafts += not live
    db.commit()
    return published, drafts
