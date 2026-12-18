"""Photo attachments (DESIGN.md §5 `attachments`, §9; D-20)

Revision ID: 30b1af63fb05
Revises: 6fef66952259
Create Date: 2026-12-18 21:08:31.191382

Additive only: a new table and its indexes. The files themselves live in
private S3-compatible storage under random `media/{uuid}` keys.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "30b1af63fb05"
down_revision: str | None = "6fef66952259"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "attachments",
        sa.Column("owner_type", sa.String(length=30), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(length=100), nullable=False),
        sa.Column("content_type", sa.String(length=30), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name=op.f("ck_attachments_content_type_valid"),
        ),
        sa.CheckConstraint(
            "owner_type IN ('REPAIR_REQUEST')", name=op.f("ck_attachments_owner_type_valid")
        ),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_attachments_size_positive")),
        sa.CheckConstraint(
            "width > 0 AND height > 0", name=op.f("ck_attachments_dimensions_positive")
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name=op.f("fk_attachments_uploaded_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attachments")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_attachments_storage_key")),
    )
    op.create_index("ix_attachments_owner", "attachments", ["owner_type", "owner_id"], unique=False)
    op.create_index(
        op.f("ix_attachments_uploaded_by"), "attachments", ["uploaded_by"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_attachments_uploaded_by"), table_name="attachments")
    op.drop_index("ix_attachments_owner", table_name="attachments")
    op.drop_table("attachments")
