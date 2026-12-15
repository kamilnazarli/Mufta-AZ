"""In-app messages: conversations and messages (DESIGN.md §1.1, 2026-12-15)

Revision ID: e347bd864834
Revises: a498491881f8
Create Date: 2026-12-15 11:25:15.884172

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e347bd864834"
down_revision: str | None = "a498491881f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("garage_id", sa.Uuid(), nullable=True),
        sa.Column("other_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("other_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("blocked_by", sa.String(length=10), nullable=True),
        sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "blocked_by IS NULL OR blocked_by IN ('USER', 'OTHER')",
            name=op.f("ck_conversations_blocked_by_valid"),
        ),
        sa.CheckConstraint(
            "(blocked_by IS NULL) = (blocked_at IS NULL)",
            name=op.f("ck_conversations_blocked_together"),
        ),
        sa.CheckConstraint(
            "(garage_id IS NULL) <> (other_user_id IS NULL)",
            name=op.f("ck_conversations_one_counterpart"),
        ),
        sa.CheckConstraint(
            "other_user_id IS NULL OR user_id < other_user_id",
            name=op.f("ck_conversations_users_ordered"),
        ),
        sa.ForeignKeyConstraint(
            ["garage_id"],
            ["garages.id"],
            name=op.f("fk_conversations_garage_id_garages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["other_user_id"],
            ["users.id"],
            name=op.f("fk_conversations_other_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_conversations_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
    )
    op.create_index(
        op.f("ix_conversations_garage_id"), "conversations", ["garage_id"], unique=False
    )
    op.create_index(
        op.f("ix_conversations_other_user_id"), "conversations", ["other_user_id"], unique=False
    )
    op.create_index(op.f("ix_conversations_user_id"), "conversations", ["user_id"], unique=False)
    op.create_index(
        "uq_conversations_user_garage",
        "conversations",
        ["user_id", "garage_id"],
        unique=True,
        postgresql_where=sa.text("garage_id IS NOT NULL"),
    )
    op.create_index(
        "uq_conversations_user_pair",
        "conversations",
        ["user_id", "other_user_id"],
        unique=True,
        postgresql_where=sa.text("other_user_id IS NOT NULL"),
    )
    op.create_table(
        "messages",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("sender_id", sa.Uuid(), nullable=False),
        sa.Column("sender_side", sa.String(length=10), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("body <> ''", name=op.f("ck_messages_body_not_empty")),
        sa.CheckConstraint(
            "sender_side IN ('USER', 'OTHER')", name=op.f("ck_messages_sender_side_valid")
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_messages_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sender_id"],
            ["users.id"],
            name=op.f("fk_messages_sender_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messages")),
    )
    op.create_index(
        "ix_messages_conversation_id_created_at",
        "messages",
        ["conversation_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_messages_conversation_id_created_at", table_name="messages")
    op.drop_table("messages")
    op.drop_index(
        "uq_conversations_user_pair",
        table_name="conversations",
        postgresql_where=sa.text("other_user_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_conversations_user_garage",
        table_name="conversations",
        postgresql_where=sa.text("garage_id IS NOT NULL"),
    )
    op.drop_index(op.f("ix_conversations_user_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_other_user_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_garage_id"), table_name="conversations")
    op.drop_table("conversations")
