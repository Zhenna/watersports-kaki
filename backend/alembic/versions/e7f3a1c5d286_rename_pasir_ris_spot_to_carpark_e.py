"""Rename the Pasir Ris kayak spot from Carpark C to Carpark E

Data only. The spot was named from a map label next to the launch points, and the right carpark is E. This changes the
name to "Pasir Ris Beach (Carpark E)" and the slug to match, so the two never disagree. The spot is private and new,
and nothing refers to it by slug (launch points, sectors and links use its id), so the rename is safe.

The upgrade only renames a spot that is still private and still has exactly the old name. If the spot is missing, or
already renamed, it does nothing. If both slugs exist, if the spot has gone public, or if its name has been edited, it
stops with an error and changes nothing. The downgrade renames it back on the same terms.

Revision ID: e7f3a1c5d286
Revises: d6e2b9a4f058
"""
import sqlalchemy as sa
from alembic import op

revision = "e7f3a1c5d286"
down_revision = "d6e2b9a4f058"
branch_labels = None
depends_on = None

OLD_SLUG = "pasir-ris-beach-carpark-c"
OLD_NAME = "Pasir Ris Beach (Carpark C)"
NEW_SLUG = "pasir-ris-beach-carpark-e"
NEW_NAME = "Pasir Ris Beach (Carpark E)"

SELECT_SQL = "SELECT name, is_public FROM spots WHERE slug = :slug"
UPDATE_SQL = (
    "UPDATE spots SET name = :to_name, slug = :to_slug "
    "WHERE slug = :from_slug AND name = :from_name AND is_public = false"
)


def decide(from_row, to_row, from_name):
    """'rename' or 'skip', or an error. Each row is (name, is_public) or None."""
    if from_row is None:
        return "skip"                  # not in this database, or already renamed
    if to_row is not None:
        raise RuntimeError("Both the old and the new slug exist. Nothing was changed. Check the spots table.")
    name, is_public = from_row
    if is_public:
        raise RuntimeError("The spot is public now. Nothing was changed. Make it private first if you mean to rename it.")
    if name != from_name:
        raise RuntimeError(f"The spot's name is {name!r}, not the expected {from_name!r}. Nothing was changed. Check it, then edit this migration.")
    return "rename"


def _row(bind, slug):
    row = bind.execute(sa.text(SELECT_SQL), {"slug": slug}).first()
    return None if row is None else (row[0], bool(row[1]))


def _move(from_slug, from_name, to_slug, to_name):
    bind = op.get_bind()
    if decide(_row(bind, from_slug), _row(bind, to_slug), from_name) == "rename":
        bind.execute(sa.text(UPDATE_SQL), {"from_slug": from_slug, "from_name": from_name, "to_slug": to_slug, "to_name": to_name})


def upgrade():
    _move(OLD_SLUG, OLD_NAME, NEW_SLUG, NEW_NAME)


def downgrade():
    _move(NEW_SLUG, NEW_NAME, OLD_SLUG, OLD_NAME)
