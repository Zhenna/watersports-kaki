"""Add Changi Beach (Carpark 2) as a private windsurf spot, with a provisional launch point and shore sectors

Data only. The spot is added with is_public = false, so it stays off the public site until a later, separate
migration (or a manual update) makes it public. It is linked to windsurf only, so no other sport is offered there.

Shoreline: measured from six map points along about 170 m of shore at the Changi Beach Carpark 2 launch point.
The shoreline runs at about 111 degrees, so the sea side is about 21 degrees (north-north-east), the opposite
way round from East Coast. Four bands of a quarter compass each, wind blowing FROM, centred on the sea
bearing (onshore) and the land bearing (offshore). Boundaries go to the more cautious class, as at East Coast:
the offshore edges (156 and 246) are offshore, and the onshore edges (336 and 66) are cross-shore.
reviewed_by stays empty, so the site shows the launch point and sectors only when provisional guidance is on
(WSK_PROVISIONAL_GUIDANCE=1), and always labelled provisional.

The spot's coordinates are the launch point, so nearby stations are measured from where people launch. No wind
station is mapped yet (nea_station_id stays empty): the page uses the nearest stations until a later migration
maps one, as c8a1d4e7f203 did for East Coast.

The upgrade stops with an error if the windsurf activity is missing, and leaves everything alone if a spot with
this slug already exists. The downgrade removes the spot only while it is still private and nothing about it has
been reviewed, and stops with an error otherwise, so reviewed work is never deleted by accident. If check-ins or
saved readings already point at the spot, the database refuses the delete and the whole step is rolled back.

Revision ID: a4f9c2d17e63
Revises: c8a1d4e7f203
"""
import sqlalchemy as sa
from alembic import op

revision = "a4f9c2d17e63"
down_revision = "c8a1d4e7f203"
branch_labels = None
depends_on = None

SLUG = "changi-beach-carpark-2"
NAME = "Changi Beach (Carpark 2)"
ACTIVITY_SLUG = "windsurf"
SPOT_LAT = 1.391819          # the launch point, the middle of the six measured points
SPOT_LNG = 103.990906
RADIUS_M = 300
FORECAST_REGION = "east"
LAUNCH_NAME = "Changi Beach Carpark 2 launch"
SHORE_BEARING_DEG = 111.0    # the direction the shoreline runs along
SEA_BEARING_DEG = 21.0       # the direction you face to look at the sea

LAUNCH_NOTE = ("Provisional: shoreline about 111 degrees (give or take about 5), measured from six map points "
               "along about 170 m of shore at the Changi Beach Carpark 2 launch point. Not reviewed.")
SECTOR_NOTE = ("Provisional: shoreline about 111 degrees, measured from six map points at the Changi Beach "
               "Carpark 2 launch point. Quarter-compass bands. Not reviewed.")

# (from, to, class): wind blowing FROM these bearings, clockwise from -> to, no overlaps, every degree covered
SECTORS = [
    (156, 246, "offshore"),
    (246.001, 336, "cross_shore"),
    (336.001, 65.999, "onshore"),     # runs through north
    (66, 155.999, "cross_shore"),
]

IS_PUBLIC = False
INSERT_SPOT_SQL = (
    "INSERT INTO spots (id, name, lat, lng, radius_metres, sports, nea_station_id, forecast_region, slug, is_public) "
    "VALUES (gen_random_uuid(), :name, :lat, :lng, :radius, ARRAY['windsurf']::text[], NULL, :region, :slug, false)"
)
INSERT_LINK_SQL = (
    "INSERT INTO spot_activities (spot_id, activity_id) "
    "SELECT s.id, a.id FROM spots s CROSS JOIN activities a WHERE s.slug = :slug AND a.slug = :activity"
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
    })
    bind.execute(sa.text(INSERT_LINK_SQL), {"slug": SLUG, "activity": ACTIVITY_SLUG})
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
