"""Pasir Ris kayak routes: leg headings from the real route lines

Data only. The route maps now draw each Pasir Ris route on the real coast through the owner's pins (frontend/route-geo.js),
out and back through the quickest gap in the floating barrier. Each leg's heading is set to the straight bearing from the
leg's start to its end on that line, so the wind-on-the-route wording matches the map. Distances and times are kept as
they were, at the owner's request. Round Pulau Ubin has no legs and is untouched.

Only a heading still at the value this migration expects is changed; anything else stops with an error and changes
nothing. The downgrade puts the old headings back on the same terms.

Revision ID: d9f5b3a8c216
Revises: c8e4a2f7b915
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "d9f5b3a8c216"
down_revision = "c8e4a2f7b915"
branch_labels = None
depends_on = None

SPOT_SLUG = "pasir-ris-beach-carpark-e"
ACTIVITY_SLUG = "kayak"
# slug -> leg label -> (old heading, new heading)
HEADINGS = {
    "pulau-ubin-via-pulau-ketam": {"A \u2192 B": (322, 35), "B \u2192 C": (107, 82), "C \u2192 A": (174, 240)},
    "pasir-ris-to-changi-beach": {"A \u2192 B": (83, 88), "B \u2192 A": (263, 268)},
    "pasir-ris-to-punggol-jetty": {"A \u2192 B": (325, 318), "B \u2192 C": (309, 314), "C \u2192 B": (129, 134), "B \u2192 A": (145, 138)},
}

SELECT_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
UPDATE_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def turn(config, forward=True):
    """The settings with the headings moved, or None when nothing needs changing. Errors if a heading is unexpected."""
    routes = (config or {}).get("expedition", {}).get("routes", []) if isinstance(config, dict) else []
    changed = False
    out = json.loads(json.dumps(config))
    for route in out.get("expedition", {}).get("routes", []) if routes else []:
        want = HEADINGS.get(route.get("slug"))
        if not want:
            continue
        for leg in route.get("legs", []):
            pair = want.get(leg.get("label"))
            if not pair:
                continue
            old, new = pair if forward else (pair[1], pair[0])
            if leg.get("heading_deg") == new:
                continue
            if leg.get("heading_deg") != old:
                raise RuntimeError(f"{route['slug']} {leg['label']}: heading is {leg.get('heading_deg')!r}, expected {old}. Nothing was changed.")
            leg["heading_deg"] = new
            changed = True
    return out if changed else None


def _apply(forward):
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    if row is None:
        return
    config = row[0] if isinstance(row[0], dict) else json.loads(row[0] or "{}")
    new = turn(config, forward)
    if new is not None:
        bind.execute(sa.text(UPDATE_SQL), {"config": json.dumps(new), "spot": SPOT_SLUG, "activity": ACTIVITY_SLUG})


def upgrade():
    _apply(True)


def downgrade():
    _apply(False)
