"""Help assistant articles (DESIGN.md §13)

Revision ID: 9e5d27b8f4c1
Revises: c3f86a15d2be
Create Date: 2026-12-19 21:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "9e5d27b8f4c1"
down_revision: str | None = "c3f86a15d2be"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "kb_articles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_key", sa.String(length=60), nullable=True),
        sa.Column("question", sa.String(length=200), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column(
            "variants", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("status", sa.String(length=20), server_default="DRAFT", nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')", name=op.f("ck_kb_articles_status_valid")
        ),
        sa.CheckConstraint(
            "question <> '' AND answer <> ''", name=op.f("ck_kb_articles_text_not_empty")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kb_articles")),
        sa.UniqueConstraint("source_key", name=op.f("uq_kb_articles_source_key")),
    )
    op.create_index(op.f("ix_kb_articles_status"), "kb_articles", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_kb_articles_status"), table_name="kb_articles")
    op.drop_table("kb_articles")
