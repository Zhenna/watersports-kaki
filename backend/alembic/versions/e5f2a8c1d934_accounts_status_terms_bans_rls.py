"""Accounts: status, 18+ and terms, bans; row-level security on every table

Phase 2 sign-in, step 1 (WSK Phase 2 Specification v1.0).

1. users gains:
   - account_status: active | suspended (default active). The backend checks it on every protected request.
   - status_changed_at: when the status last changed.
   - adult_confirmed_at, terms_accepted_at, terms_version: the first-time form's two ticks and which terms they were.
2. bans: one row per ban. code is a one-way code of the person's Google account id (services/accounts.ban_code), so a
   ban outlasts both the report behind it (deleted after 12 months) and the account. lifted_at ends it.
3. Row-level security is turned on for every table in the public schema, with no policies. Supabase publishes the public
   schema through its own web API to anyone with the project's anon key, which Phase 2's sign-in puts in the app. With
   RLS on and no policies, that API sees nothing. The backend connects as the tables' owner, which RLS doesn't restrict.

The downgrade removes the columns and bans (refusing if any ban exists) and leaves RLS on: turning it off again would
expose the tables.

Revision ID: e5f2a8c1d934
Revises: b9c2e7d4f150
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e5f2a8c1d934"
down_revision = "b9c2e7d4f150"
branch_labels = None
depends_on = None

STATUSES = ("active", "suspended")
STATUS_CHECK = "account_status IN (" + ", ".join(f"'{s}'" for s in STATUSES) + ")"
CODE_CHECK = "char_length(code) = 64"
PUBLIC_TABLES_SQL = "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
COUNT_BANS_SQL = "SELECT count(*) FROM bans"


def rls_statements(tables):
    """ENABLE ROW LEVEL SECURITY for each table, its name quoted. Pure, so a test can check it."""
    out = []
    for t in tables:
        if not t or '"' in t:
            raise RuntimeError(f"Unexpected table name {t!r}. Nothing was changed.")
        out.append(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY')
    return out


def downgrade_allowed(bans):
    if bans:
        raise RuntimeError(f"{bans} ban(s) exist; removing the table would lift them. Nothing was changed.")
    return True


def upgrade():
    op.add_column("users", sa.Column("account_status", sa.String(20), nullable=False, server_default="active"))
    op.add_column("users", sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("adult_confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("terms_version", sa.String(20), nullable=True))
    op.create_check_constraint("ck_users_account_status", "users", STATUS_CHECK)

    op.create_table(
        "bans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("banned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("lifted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(CODE_CHECK, name="ck_bans_code"),
        sa.UniqueConstraint("code", name="uq_bans_code"),
    )

    bind = op.get_bind()
    tables = [row[0] for row in bind.execute(sa.text(PUBLIC_TABLES_SQL))]
    for stmt in rls_statements(tables):
        bind.execute(sa.text(stmt))


def downgrade():
    bind = op.get_bind()
    downgrade_allowed(bind.execute(sa.text(COUNT_BANS_SQL)).scalar())
    op.drop_table("bans")
    op.drop_constraint("ck_users_account_status", "users", type_="check")
    for col in ("terms_version", "terms_accepted_at", "adult_confirmed_at", "status_changed_at", "account_status"):
        op.drop_column("users", col)
