"""Day plans: which operator, where and when to meet, and the organiser's number for the day

Phase 2A. Agreed on 27 Dec 2026.

session_day_plans: one row per session, written by whoever checks with the operator (or the organiser):
operator_name, meet_at, meet_time and an optional note. Members see it as soon as it's posted, and it goes in the
"Are you going?" email.

organiser_phone: the organiser's number, asked for when they start a group. helper_phone: the number of the member
who checks with the operator (helper_id), used only if the organiser isn't going. A number is shown only to members
who are going, once the group is confirmed (Group formed), so someone who can't find the group can call.

Row-level security on, with no policies, as for every other table: only the backend reads it.

Revision ID: b2e6a9d4c731
Revises: e7a1c3f5b824
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "b2e6a9d4c731"
down_revision = "e7a1c3f5b824"
branch_labels = None
depends_on = None

RLS_SQL = 'ALTER TABLE public."session_day_plans" ENABLE ROW LEVEL SECURITY'


def upgrade():
    op.create_table(
        "session_day_plans",
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("activity_sessions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("operator_name", sa.String(80), nullable=True),
        sa.Column("meet_at", sa.String(120), nullable=True),
        sa.Column("meet_time", sa.Time, nullable=True),
        sa.Column("note", sa.String(200), nullable=True),
        sa.Column("posted_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organiser_phone", sa.String(20), nullable=True),
        sa.Column("helper_phone", sa.String(20), nullable=True),
        sa.Column("helper_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.execute(RLS_SQL)


def downgrade():
    op.drop_table("session_day_plans")
