"""session_members: the Sweep role and "up for food after"

Phase 2A step 2. Nothing on screen changes yet.

1. is_sweep: the optional expedition role of paddling at the back. At most one per session, only for a member who is
   going, and never the Lead (the rules in services/sessions/engine.py keep it so; these checks make sure).
2. up_for_food: "Up for food or drinks after". Members see only the count, never who ticked it.

Both default to false. The downgrade drops them.

Revision ID: c9e4b2a7f638
Revises: a2d6f8c3e517
"""
import sqlalchemy as sa
from alembic import op

revision = "c9e4b2a7f638"
down_revision = "a2d6f8c3e517"
branch_labels = None
depends_on = None

SWEEP_CHECK = "NOT is_sweep OR (state = 'going' AND NOT is_lead)"


def upgrade():
    op.add_column("session_members", sa.Column("is_sweep", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("session_members", sa.Column("up_for_food", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_check_constraint("ck_members_sweep", "session_members", SWEEP_CHECK)
    op.create_index("uq_session_one_sweep", "session_members", ["session_id"], unique=True,
                    postgresql_where=sa.text("is_sweep"))


def downgrade():
    op.drop_index("uq_session_one_sweep", table_name="session_members")
    op.drop_constraint("ck_members_sweep", "session_members", type_="check")
    op.drop_column("session_members", "up_for_food")
    op.drop_column("session_members", "is_sweep")
