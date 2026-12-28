"""Ideas: "I'd be willing to start it", besides "I'd go"

For ideas whose sport has no groups in the app yet, "I'll organise this" sent WSK a note, which made WSK the one to
arrange it. Now people say they'd be willing to start it: counted beside "would go", with no promise from WSK.
It tells which activities could run peer-led and which would need an operator to lead.

idea_interest.would_start: true when the person would start it (they're counted as "would go" too).

Revision ID: f1c7d3e9a582
Revises: e8b3c5d7a241
"""
import sqlalchemy as sa
from alembic import op

revision = "f1c7d3e9a582"
down_revision = "e8b3c5d7a241"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("idea_interest", sa.Column("would_start", sa.Boolean, nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("idea_interest", "would_start")
