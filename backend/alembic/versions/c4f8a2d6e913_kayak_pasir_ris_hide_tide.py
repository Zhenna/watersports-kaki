"""Hide the tide for recreational kayaking at Pasir Ris Beach (Carpark E)

Data only. Adds show_tide = false to the kayak settings at Pasir Ris Beach (Carpark E), so the page leaves out the tide
card on Right now and the Tide row on the AM and PM cards for kayaking there. Windsurfing, and every other spot, are
unchanged, because a missing show_tide means the tide is shown. A later expedition view can show its own tide.

It only changes the settings if they are still exactly what a9d4c7e2b351 left (or already have show_tide false). If the
spot or its kayak settings are missing it does nothing. If the settings have been edited it stops with an error and
changes nothing, so other work is never overwritten. The downgrade removes show_tide on the same terms.

Revision ID: c4f8a2d6e913
Revises: a9d4c7e2b351
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "c4f8a2d6e913"
down_revision = "a9d4c7e2b351"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "pasir-ris-beach-carpark-e"

BASE_CONFIG = {
    "conditions_levels": ["no_cert", "star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "review_status": "unreviewed",
}
HIDDEN_CONFIG = {**BASE_CONFIG, "show_tide": False}

SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def decide(found, config, from_config, to_config):
    """'update' or 'skip', or an error. A missing link (the spot is not in this database) is skipped."""
    if not found:
        return "skip"
    if config == to_config:
        return "skip"
    if config == from_config:
        return "update"
    raise RuntimeError(f"The kayak settings for {SPOT_SLUG} are not what this migration expects: {config!r}. Nothing was changed. Check them, then edit this migration.")


def _move(from_config, to_config):
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    current = None
    if row is not None:
        current = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    if decide(row is not None, current, from_config, to_config) == "update":
        bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(to_config)})


def upgrade():
    _move(BASE_CONFIG, HIDDEN_CONFIG)


def downgrade():
    _move(HIDDEN_CONFIG, BASE_CONFIG)
