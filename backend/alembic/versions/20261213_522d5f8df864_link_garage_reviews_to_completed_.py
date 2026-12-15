"""Link garage reviews to completed bookings (one review per booking)

Revision ID: 522d5f8df864
Revises: 82abe881b585
Create Date: 2026-12-13 01:04:46.863519

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "522d5f8df864"
down_revision: str | None = "82abe881b585"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("garage_reviews", sa.Column("booking_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint(
        op.f("uq_garage_reviews_booking_id"), "garage_reviews", ["booking_id"]
    )
    op.create_foreign_key(
        op.f("fk_garage_reviews_booking_id_bookings"),
        "garage_reviews",
        "bookings",
        ["booking_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_garage_reviews_demo_has_no_booking"),
        "garage_reviews",
        "booking_id IS NULL OR NOT is_demo",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_garage_reviews_demo_has_no_booking"), "garage_reviews", type_="check"
    )
    op.drop_constraint(
        op.f("fk_garage_reviews_booking_id_bookings"), "garage_reviews", type_="foreignkey"
    )
    op.drop_constraint(op.f("uq_garage_reviews_booking_id"), "garage_reviews", type_="unique")
    op.drop_column("garage_reviews", "booking_id")
