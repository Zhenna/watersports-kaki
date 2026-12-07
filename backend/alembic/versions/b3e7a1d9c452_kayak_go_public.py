"""Kayaking goes public, at Pasir Ris Beach (Carpark E) only

Two switches, and nothing else. The kayak activity gets conditions_enabled = true, which is what lists kayaking in the
public catalog (until now it has only been listed in preview mode, by conditions_preview). And the Pasir Ris spot gets
is_public = true. Everything else about kayaking stays as it is: its levels, its wind rules, its hidden tide, and the
expedition settings, which stay visible with the labels they already carry.

BEFORE YOU RUN IT. The development and production servers share one database, so this takes effect on the live API as
soon as it runs. The deployed backend and the published app must already be the ones that know about kayaking (the
expedition settings, show_tide, the turned route), or the public would see an older version of it.

It does both or neither: they run in one transaction. It stops with an error, and changes nothing, if the kayak activity
or the Pasir Ris spot is missing, if the spot is not linked to kayaking, if kayak has no skill levels, or if
conditions_enabled holds something other than true or false. It does nothing for a switch that is already on.

The downgrade is the exact reverse: it hides the spot again and removes conditions_enabled from the activity, which puts
the activity back to the preview-only state it had before. Run it with
    bash scripts/migrate.sh --live downgrade -1

Revision ID: b3e7a1d9c452
Revises: e8b4a0d6f713
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "b3e7a1d9c452"
down_revision = "e8b4a0d6f713"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "pasir-ris-beach-carpark-e"
PATCH = {"conditions_enabled": True}

SELECT_ACTIVITY_SQL = "SELECT config FROM activities WHERE slug = :slug"
SELECT_SPOT_SQL = "SELECT is_public FROM spots WHERE slug = :slug"
SELECT_LINK_SQL = (
    "SELECT 1 FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
ENABLE_SQL = "UPDATE activities SET config = COALESCE(config, '{}'::jsonb) || CAST(:patch AS jsonb) WHERE slug = :slug"
DISABLE_SQL = "UPDATE activities SET config = config - 'conditions_enabled' WHERE slug = :slug"
PUBLISH_SQL = "UPDATE spots SET is_public = true WHERE slug = :slug"
HIDE_SQL = "UPDATE spots SET is_public = false WHERE slug = :slug"


def plan_upgrade(activity_found, config, spot_found, is_public, linked):
    """What to do for each switch: 'update' or 'skip'. Raises, and so changes nothing, if anything is not as expected."""
    if not activity_found:
        raise RuntimeError(f"The {ACTIVITY_SLUG!r} activity was not found. Nothing was changed. Check the activities table.")
    if not spot_found:
        raise RuntimeError(f"The spot {SPOT_SLUG!r} was not found. Nothing was changed. Check the spots table.")
    if not linked:
        raise RuntimeError(f"The spot {SPOT_SLUG!r} is not linked to {ACTIVITY_SLUG}. Nothing was changed.")
    config = config if isinstance(config, dict) else {}
    levels = config.get("levels")
    if not (isinstance(levels, list) and levels):
        raise RuntimeError(f"{ACTIVITY_SLUG} has no skill levels set up. Nothing was changed. Going public needs them.")
    enabled = config.get("conditions_enabled")
    if enabled is not None and not isinstance(enabled, bool):
        raise RuntimeError(f"{ACTIVITY_SLUG} has conditions_enabled set to {enabled!r}. Nothing was changed. Check it.")
    return {"activity": "skip" if enabled is True else "update", "spot": "skip" if is_public is True else "update"}


def plan_downgrade(activity_found, config, spot_found, is_public):
    """The reverse. A missing row is simply skipped: there is nothing there to put back."""
    config = config if isinstance(config, dict) else {}
    return {
        "activity": "update" if activity_found and config.get("conditions_enabled") is True else "skip",
        "spot": "update" if spot_found and is_public is True else "skip",
    }


def _read(bind):
    a = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    config = a[0] if a is not None else None
    if isinstance(config, str):
        config = json.loads(config)
    s = bind.execute(sa.text(SELECT_SPOT_SQL), {"slug": SPOT_SLUG}).first()
    linked = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first() is not None
    return a is not None, config, s is not None, (s[0] if s is not None else None), linked


def upgrade():
    bind = op.get_bind()
    activity_found, config, spot_found, is_public, linked = _read(bind)
    plan = plan_upgrade(activity_found, config, spot_found, is_public, linked)
    if plan["activity"] == "update":
        bind.execute(sa.text(ENABLE_SQL), {"patch": json.dumps(PATCH), "slug": ACTIVITY_SLUG})
    if plan["spot"] == "update":
        bind.execute(sa.text(PUBLISH_SQL), {"slug": SPOT_SLUG})


def downgrade():
    bind = op.get_bind()
    activity_found, config, spot_found, is_public, _linked = _read(bind)
    plan = plan_downgrade(activity_found, config, spot_found, is_public)
    if plan["spot"] == "update":                 # the spot first, so the activity is never public with a spot still showing it
        bind.execute(sa.text(HIDE_SQL), {"slug": SPOT_SLUG})
    if plan["activity"] == "update":
        bind.execute(sa.text(DISABLE_SQL), {"slug": ACTIVITY_SLUG})
