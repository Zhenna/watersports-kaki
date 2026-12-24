"""session_members.join_route: add "organiser", for the organiser's own membership

Phase 2A. The organiser is a member of their own session, but they didn't join through a listing, a link, a code or
an invitation. This lets their row say so. Data only in the sense that it changes one check: nothing on screen changes.

It replaces the check ck_members_join_route with one that also allows "organiser". The downgrade puts the old check
back, and stops, changing nothing, if any row uses "organiser".

Revision ID: a2d6f8c3e517
Revises: f6a2c8e4b071
"""
import sqlalchemy as sa
from alembic import op

revision = "a2d6f8c3e517"
down_revision = "f6a2c8e4b071"
branch_labels = None
depends_on = None

OLD_ROUTES = ("listing", "link", "code", "past_kaki_invite")
NEW_ROUTES = ("organiser",) + OLD_ROUTES
CHECK_NAME = "ck_members_join_route"
COUNT_ORGANISER_SQL = "SELECT count(*) FROM session_members WHERE join_route = 'organiser'"


def route_check(routes):
    return "join_route IN (" + ", ".join(f"'{r}'" for r in routes) + ")"


def downgrade_allowed(rows):
    if rows:
        raise RuntimeError(f"{rows} membership(s) use join_route 'organiser'. Nothing was changed.")
    return True


def upgrade():
    op.drop_constraint(CHECK_NAME, "session_members", type_="check")
    op.create_check_constraint(CHECK_NAME, "session_members", route_check(NEW_ROUTES))


def downgrade():
    downgrade_allowed(op.get_bind().execute(sa.text(COUNT_ORGANISER_SQL)).scalar())
    op.drop_constraint(CHECK_NAME, "session_members", type_="check")
    op.create_check_constraint(CHECK_NAME, "session_members", route_check(OLD_ROUTES))
