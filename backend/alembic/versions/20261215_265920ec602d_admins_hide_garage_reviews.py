"""Admins hide garage reviews (moderation, DESIGN.md §7.6)

Revision ID: 265920ec602d
Revises: 522d5f8df864
Create Date: 2026-12-15 10:56:22.026830

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "265920ec602d"
down_revision: str | None = "522d5f8df864"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "garage_reviews", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("garage_reviews", sa.Column("hidden_by_id", sa.Uuid(), nullable=True))
    op.add_column(
        "garage_reviews", sa.Column("hidden_reason", sa.String(length=500), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_garage_reviews_hidden_by_id_users"),
        "garage_reviews",
        "users",
        ["hidden_by_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_garage_reviews_hidden_fields_together"),
        "garage_reviews",
        "(hidden_at IS NULL) = (hidden_by_id IS NULL)"
        " AND (hidden_at IS NULL) = (hidden_reason IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_garage_reviews_hidden_fields_together"), "garage_reviews", type_="check"
    )
    op.drop_constraint(
        op.f("fk_garage_reviews_hidden_by_id_users"), "garage_reviews", type_="foreignkey"
    )
    op.drop_column("garage_reviews", "hidden_reason")
    op.drop_column("garage_reviews", "hidden_by_id")
    op.drop_column("garage_reviews", "hidden_at")
