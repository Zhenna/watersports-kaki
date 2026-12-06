"""Map the East Coast spot to wind station S910

S910 is an NEA wind station that the feed gives a position but no name. It is about 0.2 km from the
PAssion WaVe @ East Coast launch point and about 4.7 km from the spot's coordinates near Carpark E5.
The spot was mapped to S107 (East Coast Parkway), which is not in the wind feed, so the page chose
stations only by their distance from Carpark E5.

A mapped station comes first and gives the headline reading and the direction. The other nearby stations
still count towards the range and the wording, so a disagreement still shows as inconclusive.

Data only. The upgrade checks the spot's current station first. It expects S107 or nothing, and stops with
an error for anything else, so a surprise is seen and not overwritten. A spot that is not in this database
is left alone, and so is a spot that is already mapped to S910. The downgrade puts S107 back, but only while
the station is still S910.

Revision ID: c8a1d4e7f203
Revises: b3e7f90a2d54
"""
import sqlalchemy as sa
from alembic import op

revision = "c8a1d4e7f203"
down_revision = "b3e7f90a2d54"
branch_labels = None
depends_on = None

SPOT_SLUG = "east-coast-parkway-carpark-e5"
OLD_STATION = "S107"
NEW_STATION = "S910"


def decide_upgrade(found, current):
    """'update' or 'skip', or an error if the spot is mapped to something unexpected."""
    if not found:
        return "skip"
    if current == NEW_STATION:
        return "skip"
    if current is None or current == OLD_STATION:
        return "update"
    raise RuntimeError(
        f"Expected {SPOT_SLUG} to be mapped to {OLD_STATION} or to nothing, but it is mapped to {current!r}. "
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
        bind.execute(sa.text("UPDATE spots SET nea_station_id = :station WHERE slug = :slug"),
                     {"station": OLD_STATION, "slug": SPOT_SLUG})
