"""Reports: a member reports another member, or a group, to WaterSports Kaki

Phase 2A, step 3b. Agreed on 25 Dec 2026.

reports: who reported (reporter_id), whom (subject_id) or which group (session_id), a reason, an optional note
(up to 1,000 characters), whether they also blocked, and its handling: status open or handled, handled_at and
handled_note (from moderate.py). emailed_at: when the background job emailed it to WSK_REPORTS_TO (empty until then).
The person reported is never told. People's rows going away keeps the report (SET NULL), for the moderation log.

Row-level security on, with no policies, as for every other table: only the backend reads it.

Revision ID: e7a1c3f5b824
Revises: d8e4a6c2b913
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "e7a1c3f5b824"
down_revision = "d8e4a6c2b913"
branch_labels = None
depends_on = None

REASONS = ("unsafe", "harassment", "not_who_they_say", "money", "other")
STATUSES = ("open", "handled")
RLS_SQL = 'ALTER TABLE public."reports" ENABLE ROW LEVEL SECURITY'


def check_in(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade():
    op.create_table(
        "reports",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("reporter_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("subject_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("activity_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.String(20), nullable=False),
        sa.Column("note", sa.String(1000), nullable=True),
        sa.Column("also_blocked", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handled_note", sa.String(500), nullable=True),
        sa.CheckConstraint(check_in("reason", REASONS), name="ck_reports_reason"),
        sa.CheckConstraint(check_in("status", STATUSES), name="ck_reports_status"),
        sa.CheckConstraint("(status = 'handled') = (handled_at IS NOT NULL)", name="ck_reports_handled"),
    )
    op.create_index("ix_reports_open", "reports", ["created_at"], postgresql_where=sa.text("status = 'open'"))
    op.create_index("ix_reports_reporter", "reports", ["reporter_id", "created_at"])
    op.execute(RLS_SQL)


def downgrade():
    op.drop_table("reports")
