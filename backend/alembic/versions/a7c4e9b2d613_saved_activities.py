"""Recent conditions choices: saved_activities

A signed-in member's last 5 choices on the Your activity card (sport, spot, level, trip, route, craft and the chip's
label), for one-tap switching. Private to the member, deleted with the account (ON DELETE CASCADE). route and craft are
"" when there is none, so one choice is one row. Row-level security is on, like every other table in the public schema.

Revision ID: a7c4e9b2d613
Revises: e5f2a8c1d934
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a7c4e9b2d613"
down_revision = "e5f2a8c1d934"
branch_labels = None
depends_on = None

TABLE = "saved_activities"
RLS_SQL = f'ALTER TABLE public."{TABLE}" ENABLE ROW LEVEL SECURITY'


def upgrade():
    op.create_table(
        TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("activity", sa.String(30), nullable=False),
        sa.Column("spot", sa.String(60), nullable=False),
        sa.Column("level", sa.String(30), nullable=False),
        sa.Column("trip", sa.String(3), nullable=False, server_default="rec"),
        sa.Column("route", sa.String(80), nullable=False, server_default=""),
        sa.Column("craft", sa.String(30), nullable=False, server_default=""),
        sa.Column("label", sa.String(60), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("trip IN ('rec', 'exp')", name="ck_saved_activities_trip"),
        sa.UniqueConstraint("user_id", "activity", "spot", "trip", "route", "craft", name="uq_saved_activities_choice"),
    )
    op.create_index("ix_saved_activities_user_id", TABLE, ["user_id"])
    op.get_bind().execute(sa.text(RLS_SQL))


def downgrade():
    op.drop_index("ix_saved_activities_user_id", table_name=TABLE)
    op.drop_table(TABLE)
