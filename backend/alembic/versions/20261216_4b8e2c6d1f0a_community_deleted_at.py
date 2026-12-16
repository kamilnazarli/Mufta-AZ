"""Authors delete their own community posts and comments (DESIGN.md §1.1)

Revision ID: 4b8e2c6d1f0a
Revises: 7c1f0a9e2b3d
Create Date: 2026-12-16 18:00:00.000000

Additive only: a nullable `deleted_at` on posts and comments. A deleted item
is hidden from everyone but kept, so admins can still review reports of it.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "4b8e2c6d1f0a"
down_revision: str | None = "7c1f0a9e2b3d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("community_posts", "community_comments"):
        op.add_column(table, sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for table in ("community_comments", "community_posts"):
        op.drop_column(table, "deleted_at")
