"""Turn the Pulau Ubin route's picture to the launch's real bearing, and correct its leg headings to match

Data only. The route's picture was drawn with the coast flat and the sea to the north. The launch data (and the Wind
direction card) put the sea to the north-east, at 42 degrees, with the shoreline at about 132 degrees. So the route now
records sea_bearing_deg = 42, and the page turns the picture by that much. The leg headings were read off the flat
picture, so each gains the same 42 degrees: A to B 280 -> 322, B to C 65 -> 107, C to A 132 -> 174. They are still
approximate, from a conceptual picture, and the route stays marked pending operator verification.

It only changes the settings if they are still exactly what d7a3f9c1e582 left (or already have this change). If the spot
or its settings are missing it does nothing. If they have been edited it stops with an error and changes nothing. The
downgrade puts the old headings back and removes sea_bearing_deg, on the same terms.

Revision ID: e8b4a0d6f713
Revises: d7a3f9c1e582
"""
import copy
import json

import sqlalchemy as sa
from alembic import op

revision = "e8b4a0d6f713"
down_revision = "d7a3f9c1e582"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "pasir-ris-beach-carpark-e"
ROUTE_SLUG = "pulau-ubin-via-pulau-ketam"
SEA_BEARING = 42
OLD_HEADINGS = {"A \u2192 B": 280, "B \u2192 C": 65, "C \u2192 A": 132}
NEW_HEADINGS = {"A \u2192 B": 322, "B \u2192 C": 107, "C \u2192 A": 174}

SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def _route(config):
    routes = ((config or {}).get("expedition") or {}).get("routes") or []
    return next((r for r in routes if isinstance(r, dict) and r.get("slug") == ROUTE_SLUG), None)


def turned(config):
    """The settings with the route's picture turned and its headings corrected, or None if they are not as expected."""
    out = copy.deepcopy(config)
    r = _route(out)
    if r is None or not isinstance(r.get("legs"), list):
        return None
    for leg in r["legs"]:
        if not isinstance(leg, dict) or OLD_HEADINGS.get(leg.get("label")) != leg.get("heading_deg"):
            return None
        leg["heading_deg"] = NEW_HEADINGS[leg["label"]]
    r["sea_bearing_deg"] = SEA_BEARING
    return out


def unturned(config):
    """The reverse, or None if they are not as expected."""
    out = copy.deepcopy(config)
    r = _route(out)
    if r is None or not isinstance(r.get("legs"), list) or r.get("sea_bearing_deg") != SEA_BEARING:
        return None
    for leg in r["legs"]:
        if not isinstance(leg, dict) or NEW_HEADINGS.get(leg.get("label")) != leg.get("heading_deg"):
            return None
        leg["heading_deg"] = OLD_HEADINGS[leg["label"]]
    del r["sea_bearing_deg"]
    return out


def decide(found, config, change, already):
    """'update' or 'skip', or an error. change(config) gives the new settings, or None if they are not as expected.
    already(config) says whether the change is already there."""
    if not found:
        return "skip"
    if already(config):
        return "skip"
    if change(config) is None:
        raise RuntimeError(f"The kayak settings for {SPOT_SLUG} are not what this migration expects. Nothing was changed. Check them, then edit this migration.")
    return "update"


def _is_turned(config):
    r = _route(config)
    return bool(r) and r.get("sea_bearing_deg") == SEA_BEARING and all(NEW_HEADINGS.get(leg.get("label")) == leg.get("heading_deg") for leg in (r.get("legs") or []))


def _is_flat(config):
    r = _route(config)
    return bool(r) and "sea_bearing_deg" not in r and all(OLD_HEADINGS.get(leg.get("label")) == leg.get("heading_deg") for leg in (r.get("legs") or []))


def _move(change, already):
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    current = None
    if row is not None:
        current = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    if decide(row is not None, current, change, already) == "update":
        bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(change(current))})


def upgrade():
    _move(turned, _is_turned)


def downgrade():
    _move(unturned, _is_flat)
