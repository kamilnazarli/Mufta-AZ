"""Requests are a live board for all matching garages (owner decision, 2026-12-21)

The customer no longer picks garages, so the list of chosen garages goes. The
downgrade brings the table back empty: who an old request was sent to is lost.

Revision ID: 8d2f4b6a1c90
Revises: 5c0a7e91d3b2
Create Date: 2026-12-21 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "8d2f4b6a1c90"
down_revision: str | None = "5c0a7e91d3b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f("ix_repair_request_recipients_garage_id"), "repair_request_recipients")
    op.drop_table("repair_request_recipients")


def downgrade() -> None:
    op.create_table(
        "repair_request_recipients",
        sa.Column("repair_request_id", sa.Uuid(), nullable=False),
        sa.Column("garage_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["garage_id"],
            ["garages.id"],
            name=op.f("fk_repair_request_recipients_garage_id_garages"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["repair_request_id"],
            ["repair_requests.id"],
            name=op.f("fk_repair_request_recipients_repair_request_id_repair_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "repair_request_id", "garage_id", name=op.f("pk_repair_request_recipients")
        ),
    )
    op.create_index(
        op.f("ix_repair_request_recipients_garage_id"),
        "repair_request_recipients",
        ["garage_id"],
        unique=False,
    )
