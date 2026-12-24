"""Phase 2A step 1: the tables for group sessions (Phase 2A v5, with the decisions of 24 December 2026)

Nothing on screen changes. This builds the tables the session screens will use, and checks that the old prototype
tables are empty before replacing them.

1. users.gender narrows to woman or man (shown as Female and Male). Any other value (non_binary, prefer_not_to_say)
   becomes blank, which counts as not specified and can't join a women-only session.

2. The prototype tables activity_sessions, session_members and checkins were built for operator bookings, fees and GPS
   check-ins. They must be empty; if any holds a row, the migration stops and changes nothing. They are dropped and
   created again to match v5:
   - activity_sessions: one group session. Recreational or expedition (route_slug from the spot's expedition routes).
     The organiser, start and end, Public or Invite only, women only, minimum and maximum, the level an expedition
     needs, the operator's rule copied at creation, registration open, roster_locked_at (set once by the first I'm
     going, never cleared), guide booked, stage (open, didnt_form, cancelled, completed), the cut-off having run,
     schedule and roster versions, and the invite link's token.
   - session_members: one row per person per session. state is joined, going, out (said I'm out), left, removed
     (by the organiser, before the lock) or dropped (no answer at the cut-off). Their level statement, or that a
     sit-on-top is fine; the Lead and the "Check with the operator" roles; how they joined.
   - checkins: one per member per session, a time and nothing else. Undo deletes the row.

3. New tables:
   - session_codes: every code ever issued, SPORT-MMDD-HHMM-XXX. Never deleted: a reschedule marks the old code
     rescheduled and points it at the new one. One current code per session.
   - session_events: every change to a session (joined, left, removed, locked, rescheduled, cancelled, cut-off, ...),
     who and when. No profile details are copied in.
   - session_invitations: a past-kaki invitation, with expiry and revocation.
   - kaki_removals, user_blocks: who removed or blocked whom.
   - email_outbox: each email to send, deduplicated by a key, with attempts and sent time.
   - operator_rules: an operator's minimum and maximum for a spot and trip type. WSK never goes below 2.

4. PAssion Wave is added to operators (for kayak), with a recreational kayak rule of minimum 2 and maximum 5 at
   Pasir Ris, Bedok Reservoir, Jurong Lake Gardens and Marina Reservoir. Their real limit on a day is set by the boats
   they have; a member takes on "Check with the operator" to confirm it. Expeditions take their minimum from the route.

5. Row-level security is turned on for every new table, with no policies, as for every other table: the backend
   enforces who may see and do what.

The downgrade drops the new tables and puts the prototype tables back, empty. It stops, changing nothing, if any
session, membership or check-in exists. It can't bring back cleared gender values.

Revision ID: f6a2c8e4b071
Revises: b4f9d7e1a650
"""
import re

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "f6a2c8e4b071"
down_revision = "b4f9d7e1a650"
branch_labels = None
depends_on = None

GENDERS = ("woman", "man")
OLD_GENDERS = ("woman", "man", "non_binary", "prefer_not_to_say")
WSK_MINIMUM = 2

SESSION_KINDS = ("recreational", "expedition")
VISIBILITIES = ("public", "invite_only")
STAGES = ("open", "didnt_form", "cancelled", "completed")
MEMBER_STATES = ("joined", "going", "out", "left", "removed", "dropped")
JOIN_ROUTES = ("listing", "link", "code", "past_kaki_invite")
CODE_STATUSES = ("current", "rescheduled")

# Session codes: SPORT-MMDD-HHMM-XXX. The last three come from digits and capitals that can't be mixed up: no 0, O, 1,
# I or L. 31 characters, so 29,791 codes per sport, date and time.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_PATTERN = r"^[A-Z]{2,12}-(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])-([01][0-9]|2[0-3])[0-5][0-9]-[" + CODE_ALPHABET + r"]{3}$"

OPERATOR_NAME = "PAssion Wave"
RECREATIONAL_SPOTS = (
    "pasir-ris-beach-carpark-e",
    "bedok-reservoir-car-park-a",
    "jurong-lake-gardens-north-car-park",
    "marina-reservoir-bay-east-car-park",
)
RECREATIONAL_RULE = {"min_size": 2, "max_size": 5}

PROTOTYPE_TABLES = ("checkins", "session_members", "activity_sessions")
NEW_TABLES = ("session_codes", "session_events", "session_invitations", "kaki_removals", "user_blocks",
              "email_outbox", "operator_rules")


def check_in(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


GENDER_CHECK = "gender IS NULL OR " + check_in("gender", GENDERS)
OLD_GENDER_CHECK = "gender IS NULL OR " + check_in("gender", OLD_GENDERS)
CLEAR_OTHER_GENDERS_SQL = "UPDATE users SET gender = NULL WHERE gender IS NOT NULL AND NOT (" + check_in("gender", GENDERS) + ")"


def code_ok(code):
    """True for a well-formed session code. Pure, so the app and the tests share it with the database check."""
    return re.fullmatch(CODE_PATTERN, code or "") is not None


def plan_prototype_drop(counts):
    """counts: {table: rows}. Raises, changing nothing, if any prototype table holds a row."""
    full = {t: n for t, n in counts.items() if n}
    if full:
        raise RuntimeError(f"These prototype tables hold rows: {full}. Nothing was changed. "
                           "They must be empty before they're replaced; back them up and look at them first.")
    return True


def rls_statements(tables):
    return [f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY' for t in tables]


def _count(bind, table):
    exists = bind.execute(sa.text("SELECT to_regclass(:t)"), {"t": f"public.{table}"}).scalar()
    return bind.execute(sa.text(f'SELECT count(*) FROM "{table}"')).scalar() if exists else 0


def _ts(name, **kw):
    return sa.Column(name, sa.DateTime(timezone=True), **kw)


def _uid(name, target=None, ondelete=None, **kw):
    args = [sa.ForeignKey(target, ondelete=ondelete)] if target else []
    return sa.Column(name, UUID(as_uuid=True), *args, **kw)


def _id():
    return sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def upgrade():
    bind = op.get_bind()
    plan_prototype_drop({t: _count(bind, t) for t in PROTOTYPE_TABLES})

    # 1. gender: woman or man, blank otherwise
    bind.execute(sa.text(CLEAR_OTHER_GENDERS_SQL))
    op.drop_constraint("ck_users_gender", "users", type_="check")
    op.create_check_constraint("ck_users_gender", "users", GENDER_CHECK)

    # 2. the prototype tables go
    for t in PROTOTYPE_TABLES:
        op.execute(f'DROP TABLE IF EXISTS "{t}"')

    # 3. sessions
    op.create_table(
        "activity_sessions",
        _id(),
        _uid("activity_id", "activities.id", "RESTRICT", nullable=False),
        _uid("spot_id", "spots.id", "RESTRICT", nullable=False),
        _uid("operator_id", "operators.id", "RESTRICT", nullable=True),
        _uid("created_by", "users.id", "SET NULL", nullable=True),
        _uid("organiser_id", "users.id", "SET NULL", nullable=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("route_slug", sa.String(60), nullable=True),
        _ts("starts_at", nullable=False),
        _ts("ends_at", nullable=False),
        sa.Column("visibility", sa.String(20), nullable=False, server_default="public"),
        sa.Column("women_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("min_size", sa.SmallInteger(), nullable=False),
        sa.Column("max_size", sa.SmallInteger(), nullable=False),
        sa.Column("level_required", sa.String(30), nullable=True),
        sa.Column("rules_snapshot", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("registration_open", sa.Boolean(), nullable=False, server_default=sa.true()),
        _ts("roster_locked_at", nullable=True),
        _ts("guide_booked_at", nullable=True),
        _uid("guide_booked_by", "users.id", "SET NULL", nullable=True),
        sa.Column("stage", sa.String(20), nullable=False, server_default="open"),
        _ts("cutoff_done_at", nullable=True),
        _ts("stage_changed_at", nullable=True),
        sa.Column("schedule_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("roster_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("invite_token", sa.String(64), nullable=False, unique=True),
        _ts("created_at", nullable=False, server_default=sa.func.now()),
        _ts("updated_at", nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(check_in("kind", SESSION_KINDS), name="ck_sessions_kind"),
        sa.CheckConstraint("(kind = 'expedition') = (route_slug IS NOT NULL)", name="ck_sessions_route"),
        sa.CheckConstraint(check_in("visibility", VISIBILITIES), name="ck_sessions_visibility"),
        sa.CheckConstraint(check_in("stage", STAGES), name="ck_sessions_stage"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_sessions_times"),
        sa.CheckConstraint(f"min_size >= {WSK_MINIMUM} AND max_size >= min_size", name="ck_sessions_size"),
        sa.CheckConstraint("roster_locked_at IS NULL OR registration_open = false", name="ck_sessions_lock_closes"),
    )
    op.create_index("ix_sessions_spot_start", "activity_sessions", ["spot_id", "starts_at"])
    op.create_index("ix_sessions_open_start", "activity_sessions", ["starts_at"], postgresql_where=sa.text("stage = 'open'"))

    op.create_table(
        "session_members",
        _id(),
        _uid("session_id", "activity_sessions.id", "CASCADE", nullable=False),
        _uid("user_id", "users.id", "CASCADE", nullable=False),
        sa.Column("state", sa.String(20), nullable=False, server_default="joined"),
        sa.Column("level_statement", sa.String(30), nullable=True),
        sa.Column("sit_on_top_ok", sa.Boolean(), nullable=True),
        _ts("level_stated_at", nullable=True),
        sa.Column("is_lead", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("checks_with_operator", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("join_route", sa.String(20), nullable=False, server_default="listing"),
        _uid("invited_by", "users.id", "SET NULL", nullable=True),
        _ts("joined_at", nullable=False, server_default=sa.func.now()),
        _ts("answered_at", nullable=True),
        _ts("left_at", nullable=True),
        sa.UniqueConstraint("session_id", "user_id", name="uq_session_members_once"),
        sa.CheckConstraint(check_in("state", MEMBER_STATES), name="ck_members_state"),
        sa.CheckConstraint(check_in("join_route", JOIN_ROUTES), name="ck_members_join_route"),
        sa.CheckConstraint("NOT is_lead OR state = 'going'", name="ck_members_lead_going"),
    )
    op.create_index("ix_session_members_user", "session_members", ["user_id"])
    op.create_index("uq_session_one_lead", "session_members", ["session_id"], unique=True,
                    postgresql_where=sa.text("is_lead"))
    op.create_index("uq_session_one_operator_contact", "session_members", ["session_id"], unique=True,
                    postgresql_where=sa.text("checks_with_operator"))

    op.create_table(
        "checkins",
        _id(),
        _uid("session_id", "activity_sessions.id", "CASCADE", nullable=False),
        _uid("user_id", "users.id", "CASCADE", nullable=False),
        _ts("checked_in_at", nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("session_id", "user_id", name="uq_checkins_once"),
    )
    op.create_index("ix_checkins_user", "checkins", ["user_id"])

    op.create_table(
        "session_codes",
        sa.Column("code", sa.String(30), primary_key=True),
        _uid("session_id", "activity_sessions.id", "CASCADE", nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="current"),
        sa.Column("replaced_by", sa.String(30), sa.ForeignKey("session_codes.code", ondelete="SET NULL"), nullable=True),
        _ts("starts_at", nullable=False),
        _ts("created_at", nullable=False, server_default=sa.func.now()),
        _ts("retired_at", nullable=True),
        sa.CheckConstraint(check_in("status", CODE_STATUSES), name="ck_codes_status"),
        sa.CheckConstraint(f"code ~ '{CODE_PATTERN}'", name="ck_codes_format"),
        sa.CheckConstraint("(status = 'current') = (replaced_by IS NULL AND retired_at IS NULL)", name="ck_codes_chain"),
    )
    op.create_index("uq_session_one_current_code", "session_codes", ["session_id"], unique=True,
                    postgresql_where=sa.text("status = 'current'"))

    op.create_table(
        "session_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        _uid("session_id", "activity_sessions.id", "CASCADE", nullable=False),
        _uid("actor_id", "users.id", "SET NULL", nullable=True),
        _uid("subject_id", "users.id", "SET NULL", nullable=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("detail", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        _ts("at", nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_session_events_session", "session_events", ["session_id", "at"])

    op.create_table(
        "session_invitations",
        _id(),
        _uid("session_id", "activity_sessions.id", "CASCADE", nullable=False),
        _uid("recipient_id", "users.id", "CASCADE", nullable=False),
        _uid("invited_by", "users.id", "SET NULL", nullable=True),
        _ts("expires_at", nullable=False),
        _ts("revoked_at", nullable=True),
        _ts("created_at", nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("session_id", "recipient_id", name="uq_invitations_once"),
    )

    for name, a, b in (("kaki_removals", "remover_id", "removed_id"), ("user_blocks", "blocker_id", "blocked_id")):
        op.create_table(
            name,
            _uid(a, "users.id", "CASCADE", primary_key=True),
            _uid(b, "users.id", "CASCADE", primary_key=True),
            _ts("created_at", nullable=False, server_default=sa.func.now()),
            sa.CheckConstraint(f"{a} <> {b}", name=f"ck_{name}_not_self"),
        )
        op.create_index(f"ix_{name}_{b}", name, [b])

    op.create_table(
        "email_outbox",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False),
        _uid("recipient_id", "users.id", "CASCADE", nullable=False),
        _uid("session_id", "activity_sessions.id", "CASCADE", nullable=True),
        sa.Column("dedupe_key", sa.String(200), nullable=False, unique=True),
        sa.Column("payload", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("attempts", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(500), nullable=True),
        _ts("send_after", nullable=False, server_default=sa.func.now()),
        _ts("sent_at", nullable=True),
        _ts("cancelled_at", nullable=True),
        _ts("created_at", nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_outbox_due", "email_outbox", ["send_after"],
                    postgresql_where=sa.text("sent_at IS NULL AND cancelled_at IS NULL"))

    op.create_table(
        "operator_rules",
        _id(),
        _uid("operator_id", "operators.id", "CASCADE", nullable=False),
        _uid("activity_id", "activities.id", "CASCADE", nullable=False),
        _uid("spot_id", "spots.id", "CASCADE", nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("min_size", sa.SmallInteger(), nullable=True),
        sa.Column("max_size", sa.SmallInteger(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("notes", sa.Text(), nullable=True),
        _ts("updated_at", nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("operator_id", "activity_id", "spot_id", "kind", name="uq_operator_rules_one"),
        sa.CheckConstraint(check_in("kind", SESSION_KINDS), name="ck_operator_rules_kind"),
        sa.CheckConstraint("min_size IS NULL OR min_size >= 1", name="ck_operator_rules_min"),
        sa.CheckConstraint(f"max_size >= {WSK_MINIMUM} AND (min_size IS NULL OR max_size >= min_size)",
                           name="ck_operator_rules_max"),
    )

    for stmt in rls_statements(PROTOTYPE_TABLES + NEW_TABLES):
        op.execute(stmt)

    # 4. PAssion Wave and its recreational kayak rule at the four spots
    kayak = bind.execute(sa.text("SELECT id FROM activities WHERE slug = 'kayak'")).scalar()
    if kayak is None:
        raise RuntimeError("The kayak activity was not found. Nothing was changed.")
    spots = dict(bind.execute(sa.text("SELECT slug, id FROM spots WHERE slug = ANY(:s)"),
                              {"s": list(RECREATIONAL_SPOTS)}).fetchall())
    missing = [s for s in RECREATIONAL_SPOTS if s not in spots]
    if missing:
        raise RuntimeError(f"These spots were not found: {missing}. Nothing was changed.")
    operator = bind.execute(sa.text("SELECT id FROM operators WHERE name = :n"), {"n": OPERATOR_NAME}).scalar()
    if operator is None:
        operator = bind.execute(sa.text(
            "INSERT INTO operators (name, sports, is_active) VALUES (:n, ARRAY['kayak']::varchar[], true) RETURNING id"),
            {"n": OPERATOR_NAME}).scalar()
    bind.execute(sa.text("INSERT INTO operator_activities (operator_id, activity_id) VALUES (:o, :a) "
                         "ON CONFLICT DO NOTHING"), {"o": operator, "a": kayak})
    for slug in RECREATIONAL_SPOTS:
        bind.execute(sa.text(
            "INSERT INTO operator_rules (operator_id, activity_id, spot_id, kind, min_size, max_size, notes) "
            "VALUES (:o, :a, :s, 'recreational', :mn, :mx, :note) ON CONFLICT DO NOTHING"),
            {"o": operator, "a": kayak, "s": spots[slug], "mn": RECREATIONAL_RULE["min_size"],
             "mx": RECREATIONAL_RULE["max_size"],
             "note": "Default from the founder, 24 Dec 2026. The day's real limit is the boats available."})


def downgrade():
    bind = op.get_bind()
    plan_prototype_drop({t: _count(bind, t) for t in PROTOTYPE_TABLES})
    for t in ("operator_rules", "email_outbox", "user_blocks", "kaki_removals", "session_invitations",
              "session_events", "session_codes", "checkins", "session_members", "activity_sessions"):
        op.execute(f'DROP TABLE IF EXISTS "{t}"')
    # the prototype tables, empty, as the earlier migrations left them
    op.create_table(
        "activity_sessions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("sport", sa.String(30), nullable=False),
        sa.Column("spot_id", UUID(as_uuid=True), sa.ForeignKey("spots.id", ondelete="SET NULL"), nullable=True),
        sa.Column("scheduled_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("kaki_leader_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("operator_id", UUID(as_uuid=True), sa.ForeignKey("operators.id", ondelete="SET NULL"), nullable=True),
        sa.Column("activity_id", UUID(as_uuid=True), sa.ForeignKey("activities.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("price_sgd", sa.Numeric(10, 2), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("booking_url", sa.String(500), nullable=True),
        sa.Column("referral_fee_sgd", sa.Numeric(10, 2), nullable=True),
        sa.Column("fee_status", sa.String(20), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "session_members",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("booked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "checkins",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("spot_id", UUID(as_uuid=True), sa.ForeignKey("spots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sport", sa.String(30), nullable=False),
        sa.Column("activity_id", UUID(as_uuid=True), sa.ForeignKey("activities.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("gps_lat", sa.Float(), nullable=False),
        sa.Column("gps_lng", sa.Float(), nullable=False),
        sa.Column("verification", sa.String(20), nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    for stmt in rls_statements(PROTOTYPE_TABLES):
        op.execute(stmt)
    op.drop_constraint("ck_users_gender", "users", type_="check")
    op.create_check_constraint("ck_users_gender", "users", OLD_GENDER_CHECK)
