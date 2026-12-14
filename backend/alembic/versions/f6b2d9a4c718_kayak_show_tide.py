"""Show the tide for kayaking everywhere

Data only. Two migrations hid the tide for kayaking: c4f8a2d6e913 at Pasir Ris Beach (Carpark E), and a9d3c7e1b524
when it added Sembawang (Jalan Mempurong). Both set show_tide = false in the spot's kayak settings, so the page left out
the tide card on Right now and the Tide row on the Plan ahead cards. Kayakers should see the tide, so this removes
show_tide wherever kayaking has it set to false. A missing show_tide means the tide is shown. Expeditions showed their
own tide all along and are unchanged.

It changes only the show_tide key, and only where it is false: nothing else in a spot's settings is touched, so later
edits to routes, levels or notes are safe. A spot where show_tide is missing or true is left alone. The switch itself
stays, so a spot can still hide the tide for a sport if there is ever a reason to.

The downgrade hides the tide again at the two spots that had it hidden, and only where show_tide is now missing.

Revision ID: f6b2d9a4c718
Revises: e4a9c1f7b285
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "f6b2d9a4c718"
down_revision = "e4a9c1f7b285"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
# The spots that had the tide hidden for kayaking, for the downgrade.
HIDDEN_BEFORE = ("pasir-ris-beach-carpark-e", "sembawang-jalan-mempurong")

SELECT_LINKS_SQL = (
    "SELECT s.slug, sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE a.slug = :activity"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def _json(x):
    return json.loads(x) if isinstance(x, str) else x


def shown(config):
    """The settings with the tide shown, or None if they need no change."""
    if isinstance(config, dict) and config.get("show_tide") is False:
        return {k: v for k, v in config.items() if k != "show_tide"}
    return None


def hidden(config):
    """The settings with the tide hidden again, or None if they need no change."""
    if isinstance(config, dict) and "show_tide" not in config:
        return {**config, "show_tide": False}
    return None


def _apply(change, only=None):
    bind = op.get_bind()
    for slug, raw in bind.execute(sa.text(SELECT_LINKS_SQL), {"activity": ACTIVITY_SLUG}).fetchall():
        if only is not None and slug not in only:
            continue
        new = change(_json(raw))
        if new is not None:
            bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": slug, "activity": ACTIVITY_SLUG, "config": json.dumps(new)})


def upgrade():
    _apply(shown)


def downgrade():
    _apply(hidden, only=HIDDEN_BEFORE)
