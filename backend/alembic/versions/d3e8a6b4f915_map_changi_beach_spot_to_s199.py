"""Map the Changi Beach (Carpark 2) spot to wind station S199

S199 is an NEA wind station that the feed gives a position but no name. It is the nearest reporting station
to the Changi Beach Carpark 2 launch point, about 2.8 km away. The next nearest are S910 at about 9.8 km and
Paya Lebar at about 10.4 km. S199 is a reading for the area, not for the beach itself: it is not at the water.

A mapped station comes first and gives the headline reading and the direction. The other nearby stations
still count towards the range and the wording, so a disagreement still shows as inconclusive. If S199 stops
reporting, the wind note says the station set for this spot is not reporting, instead of quietly using stations
far away.

Data only. The upgrade checks the spot's current station first. It expects nothing, and stops with an error
for anything else, so a surprise is seen and not overwritten. A spot that is not in this database is left alone,
and so is a spot that is already mapped to S199. The downgrade clears the station, but only while it is still S199.

Revision ID: d3e8a6b4f915
Revises: a4f9c2d17e63
"""
import sqlalchemy as sa
from alembic import op

revision = "d3e8a6b4f915"
down_revision = "a4f9c2d17e63"
branch_labels = None
depends_on = None

SPOT_SLUG = "changi-beach-carpark-2"
NEW_STATION = "S199"


def decide_upgrade(found, current):
    """'update' or 'skip', or an error if the spot is mapped to something unexpected."""
    if not found:
        return "skip"
    if current == NEW_STATION:
        return "skip"
    if current is None:
        return "update"
    raise RuntimeError(
        f"Expected {SPOT_SLUG} to have no mapped station, but it is mapped to {current!r}. "
        "Nothing was changed. Check which station it should use, then edit this migration."
    )


def decide_downgrade(found, current):
    return "update" if found and current == NEW_STATION else "skip"


def _current(bind):
    row = bind.execute(sa.text("SELECT nea_station_id FROM spots WHERE slug = :slug"), {"slug": SPOT_SLUG}).first()
    return (row is not None, row[0] if row is not None else None)


def upgrade():
    bind = op.get_bind()
    found, current = _current(bind)
    if decide_upgrade(found, current) == "update":
        bind.execute(sa.text("UPDATE spots SET nea_station_id = :station WHERE slug = :slug"),
                     {"station": NEW_STATION, "slug": SPOT_SLUG})


def downgrade():
    bind = op.get_bind()
    found, current = _current(bind)
    if decide_downgrade(found, current) == "update":
        bind.execute(sa.text("UPDATE spots SET nea_station_id = NULL WHERE slug = :slug"), {"slug": SPOT_SLUG})
