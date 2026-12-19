"""Uploaded garage photos (DESIGN.md §9, photo uploads part d)

Revision ID: c3f86a15d2be
Revises: b7d41e2c9a6f
Create Date: 2026-12-19 18:00:00.000000

Widens the `attachments.owner_type` check to accept GARAGE. Downgrading
fails while such photos exist (the narrower check rejects them), so it
never deletes photos silently.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c3f86a15d2be"
down_revision: str | None = "b7d41e2c9a6f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAME = "ck_attachments_owner_type_valid"


def upgrade() -> None:
    op.drop_constraint(op.f(_NAME), "attachments", type_="check")
    op.create_check_constraint(
        op.f(_NAME),
        "attachments",
        "owner_type IN ('REPAIR_REQUEST', 'PROGRESS_UPDATE', 'ADDITIONAL_WORK', 'GARAGE')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_NAME), "attachments", type_="check")
    op.create_check_constraint(
        op.f(_NAME),
        "attachments",
        "owner_type IN ('REPAIR_REQUEST', 'PROGRESS_UPDATE', 'ADDITIONAL_WORK')",
    )
