"""Unlink kayak from seven spots that are not set up for it

Data only. Seven spots carry a kayak link from the early design, each with an empty config: no levels, no shoreline,
no rental facts, no kayak rules. The catalog lists a spot for an activity when it is linked, so they showed up in the
kayak picker, and East Coast Parkway, which is public, would have been listed publicly the day kayak is switched on.
This removes those seven links. Pasir Ris Beach (Carpark C), the one spot set up for kayak, keeps its link.

Only the kayak link is touched, and only when its config is empty. The spots, their other sports (sup, diving,
windsurf) and the spots.sports column are left alone. If a link has anything in its config, the upgrade stops with
an error and changes nothing, so work done since is never removed. A spot that is not in this database, or already
has no kayak link, is skipped.

The downgrade puts the empty links back, for those spots that exist and have no kayak link. Each spot comes back
properly when it is set up for kayak: its own shoreline, station, levels and rental facts.

Revision ID: b5c9e2f7a143
Revises: a2d6f8b4c915
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "b5c9e2f7a143"
down_revision = "a2d6f8b4c915"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUGS = [
    "bedok-reservoir",
    "east-coast-parkway-carpark-e5",
    "lazarus-island",
    "marina-barrage",
    "pasir-ris-park",
    "sembawang-park",
    "st-john-s-island",
]

SELECT_CONFIG_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :slug AND a.slug = :activity"
)
DELETE_LINK_SQL = (
    "DELETE FROM spot_activities WHERE spot_id = (SELECT id FROM spots WHERE slug = :slug) "
    "AND activity_id = (SELECT id FROM activities WHERE slug = :activity) AND config = '{}'::jsonb"
)
INSERT_LINK_SQL = (
    "INSERT INTO spot_activities (spot_id, activity_id, config) "
    "SELECT s.id, a.id, '{}'::jsonb FROM spots s CROSS JOIN activities a WHERE s.slug = :slug AND a.slug = :activity "
    "AND NOT EXISTS (SELECT 1 FROM spot_activities x WHERE x.spot_id = s.id AND x.activity_id = a.id)"
)


def decide_unlink(link_found, config, slug="the spot"):
    """'delete' or 'skip', or an error if the link has anything in its config."""
    if not link_found:
        return "skip"
    if config in (None, {}, "{}"):
        return "delete"
    raise RuntimeError(
        f"The kayak link for {slug} has settings in it: {config!r}. Nothing was changed. "
        "Check them, then take this spot out of the list in this migration."
    )


def _config(bind, slug):
    row = bind.execute(sa.text(SELECT_CONFIG_SQL), {"slug": slug, "activity": ACTIVITY_SLUG}).first()
    if row is None:
        return False, None
    value = row[0]
    if isinstance(value, str):
        value = json.loads(value)
    return True, value


def upgrade():
    bind = op.get_bind()
    # Decide for every spot first, so a surprise stops everything before anything is removed.
    todo = []
    for slug in SPOT_SLUGS:
        found, config = _config(bind, slug)
        if decide_unlink(found, config, slug) == "delete":
            todo.append(slug)
    for slug in todo:
        bind.execute(sa.text(DELETE_LINK_SQL), {"slug": slug, "activity": ACTIVITY_SLUG})


def downgrade():
    bind = op.get_bind()
    for slug in SPOT_SLUGS:
        bind.execute(sa.text(INSERT_LINK_SQL), {"slug": slug, "activity": ACTIVITY_SLUG})
