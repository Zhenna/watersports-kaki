"""Invite only, shared by members; and an urgency level on every email

Phase 2A. Agreed on 24 Dec 2026.

1. session_members
   - state may also be a request's: waiting (asked through a member's link, not a member yet), declined, lapsed
     (still waiting when the roster locked or the session stopped) or withdrawn.
   - join_route may also be member_link: through a member's own invite link (invited_by says whose).
   - invite_token: each member's own invite link. Unique when set. The organiser's link stays
     activity_sessions.invite_token.
2. email_outbox
   - urgency: action (needs a reply before a deadline), alert (plans changed: go, or don't) or info (can wait).
     Every kind has one (services/sessions/mapping.py URGENCY); rows already queued get theirs here.
   - respond_by: for action emails, the deadline. A sender that runs late skips a row whose deadline has passed.
   Email stays the only channel. The levels are there for push and in-app notifications after the app's release.

The downgrade stops, changing nothing, if any row uses the new states or route; otherwise it removes all of this.

Revision ID: d8e4a6c2b913
Revises: c9e4b2a7f638
"""
import sqlalchemy as sa
from alembic import op

revision = "d8e4a6c2b913"
down_revision = "c9e4b2a7f638"
branch_labels = None
depends_on = None

OLD_STATES = ("joined", "going", "out", "left", "removed", "dropped")
NEW_STATES = OLD_STATES + ("waiting", "declined", "lapsed", "withdrawn")
OLD_ROUTES = ("organiser", "listing", "link", "code", "past_kaki_invite")
NEW_ROUTES = OLD_ROUTES + ("member_link",)
URGENCIES = ("action", "alert", "info")
# The kinds queued so far, and theirs. New kinds are given one in mapping.URGENCY.
BACKFILL = {"are_you_going": "action", "group_formed": "alert", "didnt_form": "alert", "change": "alert",
            "open_to_digest": "info"}
COUNT_NEW_SQL = ("SELECT count(*) FROM session_members WHERE state IN ('waiting', 'declined', 'lapsed', 'withdrawn') "
                 "OR join_route = 'member_link'")


def check_in(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def backfill_sql():
    cases = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in BACKFILL.items())
    return f"UPDATE email_outbox SET urgency = CASE kind {cases} ELSE 'info' END"


def downgrade_allowed(rows):
    if rows:
        raise RuntimeError(f"{rows} membership(s) are requests or came through a member's link. Nothing was changed.")
    return True


def upgrade():
    op.drop_constraint("ck_members_state", "session_members", type_="check")
    op.create_check_constraint("ck_members_state", "session_members", check_in("state", NEW_STATES))
    op.drop_constraint("ck_members_join_route", "session_members", type_="check")
    op.create_check_constraint("ck_members_join_route", "session_members", check_in("join_route", NEW_ROUTES))
    op.add_column("session_members", sa.Column("invite_token", sa.String(64), nullable=True))
    op.create_index("uq_session_members_invite_token", "session_members", ["invite_token"], unique=True,
                    postgresql_where=sa.text("invite_token IS NOT NULL"))

    op.add_column("email_outbox", sa.Column("urgency", sa.String(10), nullable=False, server_default="info"))
    op.add_column("email_outbox", sa.Column("respond_by", sa.DateTime(timezone=True), nullable=True))
    op.execute(backfill_sql())
    op.create_check_constraint("ck_outbox_urgency", "email_outbox", check_in("urgency", URGENCIES))


def downgrade():
    downgrade_allowed(op.get_bind().execute(sa.text(COUNT_NEW_SQL)).scalar())
    op.drop_constraint("ck_outbox_urgency", "email_outbox", type_="check")
    op.drop_column("email_outbox", "respond_by")
    op.drop_column("email_outbox", "urgency")
    op.drop_index("uq_session_members_invite_token", table_name="session_members")
    op.drop_column("session_members", "invite_token")
    op.drop_constraint("ck_members_join_route", "session_members", type_="check")
    op.create_check_constraint("ck_members_join_route", "session_members", check_in("join_route", OLD_ROUTES))
    op.drop_constraint("ck_members_state", "session_members", type_="check")
    op.create_check_constraint("ck_members_state", "session_members", check_in("state", OLD_STATES))
