"""Group chat: members talk in the group's page until 7 days after it ends, then the messages are deleted

Phase 2A, agreed on 28 Dec 2026. Text only (up to 500 characters), no photos yet, no email for chat.

session_messages: one row per message. kind 'text' (user_id set) or 'system' (user_id NULL: "Mei T. joined",
"Day plan posted", "Group confirmed"). Deleted by the background job 7 days after the group's end.
session_chat_reads: how far each member has read, for the "2 new" badge.

Row-level security on, no policies, as for every other table: only the backend reads them.

Revision ID: e8b3c5d7a241
Revises: d5a1e7c3f824
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "e8b3c5d7a241"
down_revision = "d5a1e7c3f824"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "session_messages",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("activity_sessions.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(8), nullable=False, server_default="text"),
        sa.Column("body", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('text', 'system')", name="ck_session_messages_kind"),
    )
    op.create_index("ix_session_messages_session_id_id", "session_messages", ["session_id", "id"])
    op.create_table(
        "session_chat_reads",
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("activity_sessions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("last_id", sa.BigInteger, nullable=False, server_default="0"),
    )
    for t in ("session_messages", "session_chat_reads"):
        op.execute(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY')


def downgrade():
    op.drop_table("session_chat_reads")
    op.drop_index("ix_session_messages_session_id_id", table_name="session_messages")
    op.drop_table("session_messages")
