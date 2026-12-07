"""Add the expedition settings for kayaking at Pasir Ris Beach (Carpark E)

Data only. Adds an "expedition" block to the kayak settings at Pasir Ris Beach (Carpark E): one route, Pulau Ubin via
Pulau Ketam, for 2 Star and above, with the start times, the closing hours we know of, and when the morning ends.

The route is marked pending operator verification and its geometry illustrative, so the page says so. The leg
headings are rough, taken from a schematic, and are there only to show how the wind meets each leg. Replace them, and
the status, once the route is confirmed. Nothing here makes the spot or the activity public.

It only changes the settings if they are still exactly what c4f8a2d6e913 left (or already have this block). If the spot
or its kayak settings are missing it does nothing. If they have been edited it stops with an error and changes nothing.
The downgrade removes the block on the same terms.

Revision ID: d7a3f9c1e582
Revises: c4f8a2d6e913
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "d7a3f9c1e582"
down_revision = "c4f8a2d6e913"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "pasir-ris-beach-carpark-e"

BASE_CONFIG = {
    "conditions_levels": ["no_cert", "star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "review_status": "unreviewed",
    "show_tide": False,
}
EXPEDITION = {
    "routes": [
        {
            "slug": "pulau-ubin-via-pulau-ketam",
            "name": "Pulau Ubin via Pulau Ketam",
            "distance_km": 11.1,
            "window_hours": 5,
            "min_paddlers": 3,
            "min_level": "star_2",
            "status": "pending_operator_verification",
            "geometry": "illustrative",
            "legs": [
                {"label": "A \u2192 B", "name": "Outbound crossing", "heading_deg": 280},
                {"label": "B \u2192 C", "name": "Island sector", "heading_deg": 65},
                {"label": "C \u2192 A", "name": "Return crossing", "heading_deg": 132},
            ],
        }
    ],
    "start": {"earliest": 9, "latest": 13, "step": 0.5, "default": 10},
    "closing_hours": [16, 17],
    "morning_ends_hour": 12,
}
NEW_CONFIG = {**BASE_CONFIG, "expedition": EXPEDITION}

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
    _move(BASE_CONFIG, NEW_CONFIG)


def downgrade():
    _move(NEW_CONFIG, BASE_CONFIG)
