"""Add Changi Coast Walk as a private windsurf spot, with a provisional launch point and shore sectors

Data only. The spot is added with is_public = false, so it stays off the public site until a later, separate
migration (or a manual update) makes it public. It is linked to windsurf only, so no other sport is offered there.

Shoreline: measured from five map points along about 76 m of the beach at this launch point. The shoreline runs at
about 74 degrees, so the sea side is about 164 degrees (south-south-east), the same way round as East Coast and the
opposite way round from Changi Beach (Carpark 2), which is about 8.5 km away. Four bands of a quarter compass each,
wind blowing FROM, centred on the sea bearing (onshore) and the land bearing (offshore). Boundaries go to the more
cautious class, as at East Coast: the offshore edges (299 and 29) are offshore, and the onshore edges (119 and 209)
are cross-shore. reviewed_by stays empty, so the site shows the launch point and sectors only when provisional
guidance is on (WSK_PROVISIONAL_GUIDANCE=1), and always labelled provisional.

The spot's coordinates are the launch point, so nearby stations are measured from where people launch. The nearest
reporting station is S910 (about 2.7 km), the same station East Coast uses, so it is mapped now. Lessons and
equipment rental are run at this launch, as at East Coast, so the windsurf link carries the same facts. No level
limit is set, so every level is shown conditions, and Never tried gets the learner card.

The upgrade stops with an error if the windsurf activity is missing, and leaves everything alone if a spot with
this slug already exists. The downgrade removes the spot only while it is still private and nothing about it has
been reviewed, and stops with an error otherwise, so reviewed work is never deleted by accident. If check-ins or
saved readings already point at the spot, the database refuses the delete and the whole step is rolled back.

Revision ID: b8d4f2a6c391
Revises: f6a3d1c8b207
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "b8d4f2a6c391"
down_revision = "f6a3d1c8b207"
branch_labels = None
depends_on = None

SLUG = "changi-coast-walk"
NAME = "Changi Coast Walk"
ACTIVITY_SLUG = "windsurf"
SPOT_LAT = 1.316073          # the launch point, the middle of the five measured points
SPOT_LNG = 103.977856
RADIUS_M = 300
FORECAST_REGION = "east"
LAUNCH_NAME = "Changi Coast Walk launch"
NEA_STATION_ID = "S910"      # the nearest reporting station, about 2.7 km from the launch point
SHORE_BEARING_DEG = 74.0     # the direction the shoreline runs along
SEA_BEARING_DEG = 164.0      # the direction you face to look at the sea

LAUNCH_NOTE = ("Provisional: shoreline about 74 degrees (give or take about 5), measured from five map points "
               "along about 76 m of shore at the Changi Coast Walk launch point. Not reviewed.")
SECTOR_NOTE = ("Provisional: shoreline about 74 degrees, measured from five map points at the Changi Coast Walk "
               "launch point. Quarter-compass bands. Not reviewed.")

# Activity facts for windsurf at this spot, written only while the link's config is still empty.
LINK_CONFIG = {"lessons_here": True, "equipment_rental": True, "review_status": "unreviewed"}

# (from, to, class): wind blowing FROM these bearings, clockwise from -> to, no overlaps, every degree covered
SECTORS = [
    (299, 29, "offshore"),            # runs through north
    (29.001, 119, "cross_shore"),
    (119.001, 208.999, "onshore"),
    (209, 298.999, "cross_shore"),
]

IS_PUBLIC = False
INSERT_SPOT_SQL = (
    "INSERT INTO spots (id, name, lat, lng, radius_metres, sports, nea_station_id, forecast_region, slug, is_public) "
    "VALUES (gen_random_uuid(), :name, :lat, :lng, :radius, ARRAY['windsurf']::text[], :station, :region, :slug, false)"
)
INSERT_LINK_SQL = (
    "INSERT INTO spot_activities (spot_id, activity_id) "
    "SELECT s.id, a.id FROM spots s CROSS JOIN activities a WHERE s.slug = :slug AND a.slug = :activity"
)
UPDATE_LINK_CONFIG_SQL = (
    "UPDATE spot_activities sa SET config = CAST(:cfg AS jsonb) FROM spots s, activities a "
    "WHERE sa.spot_id = s.id AND sa.activity_id = a.id AND s.slug = :slug AND a.slug = :activity "
    "AND sa.config = '{}'::jsonb"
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
    """'insert' or 'skip', or an error if the windsurf activity is missing."""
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
        "name": NAME, "lat": SPOT_LAT, "lng": SPOT_LNG, "radius": RADIUS_M, "region": FORECAST_REGION, "slug": SLUG,
        "station": NEA_STATION_ID,
    })
    bind.execute(sa.text(INSERT_LINK_SQL), {"slug": SLUG, "activity": ACTIVITY_SLUG})
    bind.execute(sa.text(UPDATE_LINK_CONFIG_SQL), {"cfg": json.dumps(LINK_CONFIG), "slug": SLUG, "activity": ACTIVITY_SLUG})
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
