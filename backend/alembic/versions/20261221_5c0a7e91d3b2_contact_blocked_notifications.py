"""Admins are notified of refused contact details (owner decision, 2026-12-21)

Revision ID: 5c0a7e91d3b2
Revises: 9e5d27b8f4c1
Create Date: 2026-12-21 12:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "5c0a7e91d3b2"
down_revision: str | None = "9e5d27b8f4c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = (
    "REQUEST_RECEIVED",
    "OFFER_RECEIVED",
    "BOOKING_STATUS",
    "PROGRESS_POSTED",
    "EXTRA_WORK_PROPOSED",
    "EXTRA_WORK_DECIDED",
    "REVIEW_RECEIVED",
    "MESSAGE_RECEIVED",
    "POST_COMMENTED",
)
NEW_KINDS = (*OLD_KINDS, "CONTACT_BLOCKED")
NAME = "ck_notifications_kind_valid"


def _kinds(kinds: Sequence[str]) -> str:
    return "kind IN (" + ", ".join(f"'{k}'" for k in kinds) + ")"


def upgrade() -> None:
    op.drop_constraint(op.f(NAME), "notifications", type_="check")
    op.create_check_constraint(op.f(NAME), "notifications", _kinds(NEW_KINDS))


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE kind = 'CONTACT_BLOCKED'")
    op.drop_constraint(op.f(NAME), "notifications", type_="check")
    op.create_check_constraint(op.f(NAME), "notifications", _kinds(OLD_KINDS))
