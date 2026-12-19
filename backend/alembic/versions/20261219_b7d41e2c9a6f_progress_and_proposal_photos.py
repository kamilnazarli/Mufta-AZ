"""Progress and additional-work photos (DESIGN.md §9, photo uploads part b)

Revision ID: b7d41e2c9a6f
Revises: 30b1af63fb05
Create Date: 2026-12-19 12:00:00.000000

Widens the `attachments.owner_type` check to accept PROGRESS_UPDATE and
ADDITIONAL_WORK. Downgrading fails while such photos exist (the narrower
check rejects them), so it never deletes photos silently.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7d41e2c9a6f"
down_revision: str | None = "30b1af63fb05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAME = "ck_attachments_owner_type_valid"


def upgrade() -> None:
    op.drop_constraint(op.f(_NAME), "attachments", type_="check")
    op.create_check_constraint(
        op.f(_NAME),
        "attachments",
        "owner_type IN ('REPAIR_REQUEST', 'PROGRESS_UPDATE', 'ADDITIONAL_WORK')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_NAME), "attachments", type_="check")
    op.create_check_constraint(op.f(_NAME), "attachments", "owner_type IN ('REPAIR_REQUEST')")
