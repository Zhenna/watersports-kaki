"""Add Sembawang (Jalan Mempurong) as a private kayak spot, with a provisional launch point and shore sectors

Data only. The spot is added with is_public = false, so it stays off the public site until a later, separate step
makes it public. It is linked to kayak only.

The launch is a concrete pier at Sembawang: the point is where the pier meets the shore, at the base of the pier, found
by dropping a perpendicular from a point on the pier to the shore line. The shore line is fitted through four map points
along about 77 m of concrete shore (two east of the pier and two west of it), all within 2 m of the fitted line. A fifth
point, on the pier itself, is about 27 m seaward of that line and is not part of the fit. The shore runs at about 123
degrees (the fit gives 123.4), so the sea side is about 33 degrees (north-east).

Four bands of a quarter compass each, wind blowing FROM, centred on the sea bearing (onshore) and the land bearing
(offshore). Boundaries go to the more cautious class, as at Pasir Ris and the Changi spots: the offshore edges (168 and
258) are offshore, and the onshore edges (348 and 78) are cross-shore. Nothing is marked reviewed.

Wind station S104 (Woodlands Avenue 9) is mapped: it is about 6.8 km from the launch, the nearest NEA wind station, on
the same stretch of the Johor Strait. It is a reading for the area, not for the pier. The forecast region is north.

No rental rules are written in. They have not been confirmed with the outlet, so the note says only what was measured.
Tide is off, because there is no tide source to show. Which levels see conditions is every level, because it decides
who sees the card, not who may rent.

The upgrade stops with an error if the kayak activity is missing, or if another spot already has this name or sits within
100 m of the launch point (so the same place is never added twice by mistake). Other spots with Sembawang in their name,
such as a Sembawang Park spot, are different places and do not stop it. It leaves everything alone if a spot with this
slug already exists. The downgrade removes the spot only while it is still private and nothing about it has been reviewed,
and stops with an error otherwise.

Revision ID: a9d3c7e1b524
Revises: f4c1b7d2a986
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "a9d3c7e1b524"
down_revision = "f4c1b7d2a986"
branch_labels = None
depends_on = None

SLUG = "sembawang-jalan-mempurong"
NAME = "Sembawang (Jalan Mempurong)"
ACTIVITY_SLUG = "kayak"
SPOT_LAT = 1.459268          # the launch point: where the concrete pier meets the shore
SPOT_LNG = 103.844499
RADIUS_M = 300
FORECAST_REGION = "north"
NEA_STATION = "S104"
LAUNCH_NAME = "Sembawang pier launch"
SHORE_BEARING_DEG = 123.0    # the direction the shoreline runs along (fitted: 123.4)
SEA_BEARING_DEG = 33.0       # the direction you face to look at the sea

LAUNCH_NOTE = ("Provisional: concrete shore and pier. Shoreline about 123 degrees (give or take about 2), fitted through four "
               "map points along about 77 m of shore either side of the pier at Jalan Mempurong. Not reviewed.")
SECTOR_NOTE = ("Provisional: shoreline about 123 degrees, fitted through four map points either side of the pier at "
               "Jalan Mempurong. Quarter-compass bands. Not reviewed.")

SPOT_ACTIVITY_CONFIG = {
    "conditions_levels": ["no_cert", "star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "review_status": "unreviewed",
    "show_tide": False,
}


def _wrap(x):
    return x % 360


def sectors_for(sea):
    """(from, to, class) for wind blowing FROM these bearings, clockwise from -> to, no overlaps, every degree covered.
    Quarter-compass bands centred on the sea bearing (onshore) and on the land bearing (offshore). The offshore edges are
    offshore, and the onshore edges are cross-shore, as at the other spots."""
    land = _wrap(sea + 180)
    return [
        (_wrap(land - 45), _wrap(land + 45), "offshore"),
        (round(_wrap(land + 45) + 0.001, 3), _wrap(sea - 45), "cross_shore"),
        (round(_wrap(sea - 45) + 0.001, 3), round(_wrap(sea + 45) - 0.001, 3), "onshore"),     # runs through north
        (_wrap(sea + 45), round(_wrap(land - 45) - 0.001, 3), "cross_shore"),
    ]


SECTORS = sectors_for(SEA_BEARING_DEG)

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
SAME_PLACE_M = 100
# Another spot with this name, or within SAME_PLACE_M metres of the launch point (the haversine distance on the spherical earth).
SAME_PLACE_SQL = (
    "SELECT slug FROM spots WHERE slug <> :slug AND (lower(name) = lower(:name) OR "
    "2 * 6371000 * asin(least(1.0, sqrt(power(sin(radians(CAST(lat AS double precision) - CAST(:lat AS double precision)) / 2), 2) + "
    "cos(radians(CAST(:lat AS double precision))) * cos(radians(CAST(lat AS double precision))) * "
    "power(sin(radians(CAST(lng AS double precision) - CAST(:lng AS double precision)) / 2), 2)))) < :metres)"
)


def decide_upgrade(spot_found, same_place, activity_found):
    """'insert' or 'skip', or an error if the kayak activity is missing or another spot is already at this place."""
    if spot_found:
        return "skip"
    if same_place:
        raise RuntimeError(
            f"Another spot already has the name {NAME!r} or is within {SAME_PLACE_M} m of this launch point: "
            f"{', '.join(same_place)}. Nothing was changed. Check the spots table, then edit this migration to update that spot, "
            f"or change its slug.")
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
    same_place = [r[0] for r in bind.execute(sa.text(SAME_PLACE_SQL), {
        "slug": SLUG, "name": NAME, "lat": SPOT_LAT, "lng": SPOT_LNG, "metres": SAME_PLACE_M}).fetchall()]
    activity = bind.execute(sa.text("SELECT 1 FROM activities WHERE slug = :slug"), {"slug": ACTIVITY_SLUG}).first()
    if decide_upgrade(spot is not None, same_place, activity is not None) == "skip":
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
