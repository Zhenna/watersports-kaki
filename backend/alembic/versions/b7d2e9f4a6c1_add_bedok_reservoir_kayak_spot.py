"""Add Bedok Reservoir (Car Park A) as a private kayak spot: a reservoir, so no tide and no shore sectors

Data only. The spot is added with is_public = false, so it stays off the public site until a later, separate step
makes it public. It is linked to kayak only. The launch is the water's edge beside the PAssion Wave pontoon,
1.340761, 103.932776, the middle of three points the owner placed on the satellite view.

A reservoir is small and enclosed, so an offshore wind cannot carry a paddler out to sea. The spot therefore has no
shore sectors and no launch-point row (that table needs a shore bearing): the wind card shows speed and direction
with no onshore or offshore label, and no offshore cautions are raised. Where to paddle is shown on the page's Water
zones card instead (frontend/water-zones.js), from PAssion Wave's paddling map for the reservoir.

No NEA wind station is mapped (nea_station_id is NULL): the readings come from the nearest stations, as the
conditions service already does for any spot without one. The tide is switched off for kayak here (show_tide =
false). Every kayak level sees conditions: without a certificate, PUB allows only a rented sit-on-top kayak from the
operator, which the note says. The note's outlet facts (hours, the sit-on-top rule) are marked unreviewed.

The upgrade stops with an error if the kayak activity is missing, and leaves everything alone if a spot with this
slug already exists. The downgrade removes the spot only while it is still private, and stops with an error otherwise.

Revision ID: b7d2e9f4a6c1
Revises: e8b3c5a1f207
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "b7d2e9f4a6c1"
down_revision = "e8b3c5a1f207"
branch_labels = None
depends_on = None

SLUG = "bedok-reservoir-car-park-a"
NAME = "Bedok Reservoir (Car Park A)"
ACTIVITY_SLUG = "kayak"
SPOT_LAT = 1.340761          # the water's edge beside the PAssion Wave pontoon
SPOT_LNG = 103.932776
RADIUS_M = 300
FORECAST_REGION = "east"

NOTE = ("Without a certificate, paddle only a rented sit-on-top kayak, inside the no-cert zone. "
        "Rentals Wed to Sun, 9am to 6pm, closed on public holidays. From PUB's and the outlet's published rules (Dec 2026), "
        "not yet confirmed.")
SPOT_ACTIVITY_CONFIG = {
    "conditions_levels": ["no_cert", "star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "show_tide": False,
    "note": NOTE,
    "review_status": "unreviewed",
}

INSERT_SPOT_SQL = (
    "INSERT INTO spots (id, name, lat, lng, radius_metres, sports, nea_station_id, forecast_region, slug, is_public) "
    "VALUES (gen_random_uuid(), :name, :lat, :lng, :radius, ARRAY['kayak']::text[], NULL, :region, :slug, false)"
)
INSERT_LINK_SQL = (
    "INSERT INTO spot_activities (spot_id, activity_id, config) "
    "SELECT s.id, a.id, CAST(:config AS jsonb) FROM spots s CROSS JOIN activities a "
    "WHERE s.slug = :slug AND a.slug = :activity"
)


def decide_upgrade(spot_found, activity_found):
    """'insert' or 'skip', or an error if the kayak activity is missing."""
    if spot_found:
        return "skip"
    if not activity_found:
        raise RuntimeError(
            f"The {ACTIVITY_SLUG!r} activity was not found, so {SLUG} cannot be linked to it. "
            "Nothing was changed. Check the activities table."
        )
    return "insert"


def decide_downgrade(found, is_public):
    """'delete' or 'skip', or an error if the spot has gone public."""
    if not found:
        return "skip"
    if is_public:
        raise RuntimeError(f"{SLUG} is public now. Nothing was changed. Make it private first if you mean to remove it.")
    return "delete"


def upgrade():
    bind = op.get_bind()
    spot = bind.execute(sa.text("SELECT 1 FROM spots WHERE slug = :slug"), {"slug": SLUG}).first()
    activity = bind.execute(sa.text("SELECT 1 FROM activities WHERE slug = :slug"), {"slug": ACTIVITY_SLUG}).first()
    if decide_upgrade(spot is not None, activity is not None) == "skip":
        return
    bind.execute(sa.text(INSERT_SPOT_SQL), {
        "name": NAME, "lat": SPOT_LAT, "lng": SPOT_LNG, "radius": RADIUS_M, "region": FORECAST_REGION, "slug": SLUG,
    })
    bind.execute(sa.text(INSERT_LINK_SQL), {"slug": SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(SPOT_ACTIVITY_CONFIG)})


def downgrade():
    bind = op.get_bind()
    row = bind.execute(sa.text("SELECT is_public FROM spots WHERE slug = :slug"), {"slug": SLUG}).first()
    if decide_downgrade(row is not None, bool(row[0]) if row is not None else False) == "skip":
        return
    bind.execute(sa.text("DELETE FROM spot_activities WHERE spot_id = (SELECT id FROM spots WHERE slug = :slug)"), {"slug": SLUG})
    bind.execute(sa.text("DELETE FROM spots WHERE slug = :slug AND is_public = false"), {"slug": SLUG})
