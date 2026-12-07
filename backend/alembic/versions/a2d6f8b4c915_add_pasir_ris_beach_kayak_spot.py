"""Add Pasir Ris Beach (Carpark C) as a private kayak spot, with a provisional launch point and shore sectors

Data only. The spot is added with is_public = false, so it stays off the public site until a later, separate step
makes it public. It is linked to kayak only. Wind station S106 (Jalan Noordin, Pulau Ubin) is mapped: it is about
4.3 km from the launch point on a bearing of 36 degrees, close to the direction the beach faces, so it reads wind
over the water. It is a reading for the area, not for the beach itself.

Shoreline: fitted through six map points along about 76 m of shore at the launch point, all within 0.5 m of the
fitted line. The shore runs at about 131.5 degrees (given here as 132, give or take about 2), so the sea side is about 42
degrees (north-east). Four bands of a quarter compass each, wind blowing FROM, centred on the sea bearing (onshore)
and the land bearing (offshore). Boundaries go to the more cautious class, as at the Changi spots: the offshore edges
(177 and 267) are offshore, and the onshore edges (357 and 87) are cross-shore. Nothing is marked reviewed.

The spot's facts for kayaking come from the outlet's published rental rules (Nov 2026): rentals need at least a
1 Star award and at least 2 people, 1 Star renters stay in the marked area, and the session times and days. They are
kept in one line of note and marked unreviewed, because they have not been confirmed with the outlet. Which levels
see conditions follows the same rules: No certificate is a learner here, so it gets the learner card.

The upgrade stops with an error if the kayak activity is missing, and leaves everything alone if a spot with this
slug already exists. The downgrade removes the spot only while it is still private and nothing about it has been
reviewed, and stops with an error otherwise.

Revision ID: a2d6f8b4c915
Revises: e1b7c3a9d604
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "a2d6f8b4c915"
down_revision = "e1b7c3a9d604"
branch_labels = None
depends_on = None

SLUG = "pasir-ris-beach-carpark-c"
NAME = "Pasir Ris Beach (Carpark C)"
ACTIVITY_SLUG = "kayak"
SPOT_LAT = 1.385721          # the launch point, at the north-west end of the six measured points, by the ramp
SPOT_LNG = 103.944589
RADIUS_M = 300
FORECAST_REGION = "east"
NEA_STATION = "S106"
LAUNCH_NAME = "Pasir Ris Beach launch"
SHORE_BEARING_DEG = 132.0    # the direction the shoreline runs along (fitted: 131.5)
SEA_BEARING_DEG = 42.0       # the direction you face to look at the sea

LAUNCH_NOTE = ("Provisional: shoreline about 132 degrees (give or take about 2), fitted through six map points "
               "along about 76 m of shore at the Pasir Ris Beach launch point. Not reviewed.")
SECTOR_NOTE = ("Provisional: shoreline about 132 degrees, fitted through six map points at the Pasir Ris Beach "
               "launch point. Quarter-compass bands. Not reviewed.")

# (from, to, class): wind blowing FROM these bearings, clockwise from -> to, no overlaps, every degree covered
SECTORS = [
    (177, 267, "offshore"),
    (267.001, 357, "cross_shore"),
    (357.001, 86.999, "onshore"),     # runs through north
    (87, 176.999, "cross_shore"),
]

NOTE = ("Rentals need an SCF 1 Star award and 2 or more people. 1 Star renters stay in the marked area. "
        "Sessions 9-11am, 2-4pm or 9am-4pm, Wed to Sun. From the outlet's published rules (Nov 2026), not yet confirmed.")
SPOT_ACTIVITY_CONFIG = {
    "conditions_levels": ["star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "note": NOTE,
    "review_status": "unreviewed",
}

IS_PUBLIC = False
INSERT_SPOT_SQL = (
    "INSERT INTO spots (id, name, lat, lng, radius_metres, sports, nea_station_id, forecast_region, slug, is_public) "
    "VALUES (gen_random_uuid(), :name, :lat, :lng, :radius, ARRAY['kayak']::text[], :station, :region, :slug, false)"
)
INSERT_LINK_SQL = (
    "INSERT INTO spot_activities (spot_id, activity_id, config) "
    "SELECT s.id, a.id, CAST(:config AS jsonb) FROM spots s CROSS JOIN activities a "
    "WHERE s.slug = :slug AND a.slug = :activity"
)
INSERT_LAUNCH_SQL = (
    "INSERT INTO spot_launch_points (spot_id, activity_id, name, lat, lng, shore_bearing_deg, sea_bearing_deg, note) "
    "SELECT id, NULL, :name, :lat, :lng, :shore, :sea, :note FROM spots WHERE slug = :slug"
)
INSERT_SECTOR_SQL = (
    "INSERT INTO spot_wind_sectors (spot_id, activity_id, from_deg, to_deg, direction_class, note) "
    "SELECT id, NULL, :lo, :hi, :cls, :note FROM spots WHERE slug = :slug"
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


def decide_downgrade(found, is_public, reviewed_rows):
    """'delete' or 'skip', or an error if the spot has gone public or has reviewed rows."""
    if not found:
        return "skip"
    if is_public:
        raise RuntimeError(f"{SLUG} is public now. Nothing was changed. Make it private first if you mean to remove it.")
    if reviewed_rows:
        raise RuntimeError(f"{SLUG} has {reviewed_rows} reviewed row(s). Nothing was changed. Reviewed work is not removed here.")
    return "delete"


def upgrade():
    bind = op.get_bind()
    spot = bind.execute(sa.text("SELECT 1 FROM spots WHERE slug = :slug"), {"slug": SLUG}).first()
    activity = bind.execute(sa.text("SELECT 1 FROM activities WHERE slug = :slug"), {"slug": ACTIVITY_SLUG}).first()
    if decide_upgrade(spot is not None, activity is not None) == "skip":
        return
    bind.execute(sa.text(INSERT_SPOT_SQL), {
        "name": NAME, "lat": SPOT_LAT, "lng": SPOT_LNG, "radius": RADIUS_M, "station": NEA_STATION,
        "region": FORECAST_REGION, "slug": SLUG,
    })
    bind.execute(sa.text(INSERT_LINK_SQL), {
        "slug": SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(SPOT_ACTIVITY_CONFIG),
    })
    bind.execute(sa.text(INSERT_LAUNCH_SQL), {
        "name": LAUNCH_NAME, "lat": SPOT_LAT, "lng": SPOT_LNG,
        "shore": SHORE_BEARING_DEG, "sea": SEA_BEARING_DEG, "note": LAUNCH_NOTE, "slug": SLUG,
    })
    for lo, hi, cls in SECTORS:
        bind.execute(sa.text(INSERT_SECTOR_SQL), {"lo": lo, "hi": hi, "cls": cls, "note": SECTOR_NOTE, "slug": SLUG})


def downgrade():
    bind = op.get_bind()
    row = bind.execute(sa.text("SELECT is_public FROM spots WHERE slug = :slug"), {"slug": SLUG}).first()
    reviewed = 0
    if row is not None:
        for table in ("spot_wind_sectors", "spot_launch_points"):
            reviewed += bind.execute(sa.text(
                f"SELECT count(*) FROM {table} WHERE reviewed_by IS NOT NULL "
                "AND spot_id = (SELECT id FROM spots WHERE slug = :slug)"), {"slug": SLUG}).scalar() or 0
    if decide_downgrade(row is not None, bool(row[0]) if row is not None else False, reviewed) == "skip":
        return
    for table in ("spot_wind_sectors", "spot_launch_points", "spot_activities"):
        bind.execute(sa.text(f"DELETE FROM {table} WHERE spot_id = (SELECT id FROM spots WHERE slug = :slug)"), {"slug": SLUG})
    bind.execute(sa.text("DELETE FROM spots WHERE slug = :slug AND is_public = false"), {"slug": SLUG})
