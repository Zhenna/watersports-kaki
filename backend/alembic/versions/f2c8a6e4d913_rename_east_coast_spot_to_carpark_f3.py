"""Rename the East Coast windsurf spot to "East Coast Carpark F3"

Data only. The spot was stored as "East Coast Parkway (Carpark E5)", and there is no Carpark E5. This changes the name
to "East Coast Carpark F3" and the slug to east-coast-carpark-f3, so the two agree, and replaces the old name in this
spot's launch point and wind sector notes (the full name first, then the bare "Carpark E5").

The spot is public, so this is live. Everything refers to it by id (launch points, sectors, settings, check-ins), so the
data follows. Links that carry the old slug keep working because the page accepts either slug (lib.js, pickSpotOption).
Publish that page change BEFORE running this migration, then reload any open page afterwards.

The upgrade only renames a spot that still has exactly the old name. If the spot is missing, or already renamed, it does
nothing. If both slugs exist, or the name has been edited, it stops with an error and changes nothing. The downgrade
renames it back on the same terms.

Revision ID: f2c8a6e4d913
Revises: e7f3a1c5d286
"""
import sqlalchemy as sa
from alembic import op

revision = "f2c8a6e4d913"
down_revision = "e7f3a1c5d286"
branch_labels = None
depends_on = None

OLD_SLUG = "east-coast-parkway-carpark-e5"
OLD_NAME = "East Coast Parkway (Carpark E5)"
OLD_SHORT = "Carpark E5"
NEW_SLUG = "east-coast-carpark-f3"
NEW_NAME = "East Coast Carpark F3"
NEW_SHORT = "Carpark F3"

SELECT_SQL = "SELECT name, is_public FROM spots WHERE slug = :slug"
UPDATE_SPOT_SQL = "UPDATE spots SET name = :to_name, slug = :to_slug WHERE slug = :from_slug AND name = :from_name"
UPDATE_LAUNCH_SQL = (
    "UPDATE spot_launch_points SET "
    "name = replace(replace(name, :from_name, :to_name), :from_short, :to_short), "
    "note = replace(replace(note, :from_name, :to_name), :from_short, :to_short) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :slug) AND (name LIKE :like OR note LIKE :like)"
)
UPDATE_SECTOR_SQL = (
    "UPDATE spot_wind_sectors SET note = replace(replace(note, :from_name, :to_name), :from_short, :to_short) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :slug) AND note LIKE :like"
)


def decide(from_row, to_row, from_name):
    """'rename' or 'skip', or an error. Each row is (name, is_public) or None."""
    if from_row is None:
        return "skip"                  # not in this database, or already renamed
    if to_row is not None:
        raise RuntimeError("Both the old and the new slug exist. Nothing was changed. Check the spots table.")
    name = from_row[0]
    if name != from_name:
        raise RuntimeError(f"The spot's name is {name!r}, not the expected {from_name!r}. Nothing was changed. Check it, then edit this migration.")
    return "rename"


def _row(bind, slug):
    row = bind.execute(sa.text(SELECT_SQL), {"slug": slug}).first()
    return None if row is None else (row[0], bool(row[1]))


def _move(from_slug, from_name, from_short, to_slug, to_name, to_short):
    bind = op.get_bind()
    if decide(_row(bind, from_slug), _row(bind, to_slug), from_name) != "rename":
        return
    bind.execute(sa.text(UPDATE_SPOT_SQL), {"from_slug": from_slug, "from_name": from_name, "to_slug": to_slug, "to_name": to_name})
    text = {"slug": to_slug, "from_name": from_name, "to_name": to_name, "from_short": from_short, "to_short": to_short,
            "like": f"%{from_short}%"}
    bind.execute(sa.text(UPDATE_LAUNCH_SQL), text)
    bind.execute(sa.text(UPDATE_SECTOR_SQL), text)


def upgrade():
    _move(OLD_SLUG, OLD_NAME, OLD_SHORT, NEW_SLUG, NEW_NAME, NEW_SHORT)


def downgrade():
    _move(NEW_SLUG, NEW_NAME, NEW_SHORT, OLD_SLUG, OLD_NAME, OLD_SHORT)
