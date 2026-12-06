"""Changi Coast Walk: say that launching from the beach is arranged through the sea sports centre

Data only. Windsurfing at this spot has lessons and equipment rental, and launching from this beach goes through the
sea sports centre there. The page shows a spot's note as one line under its name, so this adds that line to the
windsurf link's config, next to the facts already there. It names nobody: "sea sports centre" is a kind of place, not
a business.

The wording claims only what holds either way. Whether visitors who are not the centre's customers may launch if they
register and pay a fee is not confirmed, so the note says neither "customers only" nor that a fee is charged. Once the
centre confirms its terms, a later migration can say more.

The upgrade only adds the note while the link has none, so a note written by hand is never overwritten. A spot or link
that is not in this database is left alone. The downgrade removes the note only while it is still exactly this text.

Revision ID: c7e1a9d5b402
Revises: b8d4f2a6c391
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "c7e1a9d5b402"
down_revision = "b8d4f2a6c391"
branch_labels = None
depends_on = None

SLUG = "changi-coast-walk"
ACTIVITY_SLUG = "windsurf"
NOTE = "Launching from this beach is arranged through the sea sports centre."

SELECT_NOTE_SQL = (
    "SELECT sa.config ->> 'note' FROM spot_activities sa "
    "JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :slug AND a.slug = :activity"
)
ADD_NOTE_SQL = (
    "UPDATE spot_activities sa SET config = sa.config || CAST(:patch AS jsonb) FROM spots s, activities a "
    "WHERE sa.spot_id = s.id AND sa.activity_id = a.id AND s.slug = :slug AND a.slug = :activity "
    "AND sa.config ->> 'note' IS NULL"
)
REMOVE_NOTE_SQL = (
    "UPDATE spot_activities sa SET config = sa.config - 'note' FROM spots s, activities a "
    "WHERE sa.spot_id = s.id AND sa.activity_id = a.id AND s.slug = :slug AND a.slug = :activity "
    "AND sa.config ->> 'note' = :note"
)


def decide_upgrade(found, current_note):
    """'update' when the link exists and has no note. Anything else is left alone, a note by hand included."""
    return "update" if found and current_note is None else "skip"


def decide_downgrade(found, current_note):
    return "update" if found and current_note == NOTE else "skip"


def _current(bind):
    row = bind.execute(sa.text(SELECT_NOTE_SQL), {"slug": SLUG, "activity": ACTIVITY_SLUG}).first()
    return (row is not None, row[0] if row is not None else None)


def upgrade():
    bind = op.get_bind()
    found, note = _current(bind)
    if decide_upgrade(found, note) == "update":
        bind.execute(sa.text(ADD_NOTE_SQL), {"patch": json.dumps({"note": NOTE}), "slug": SLUG, "activity": ACTIVITY_SLUG})


def downgrade():
    bind = op.get_bind()
    found, note = _current(bind)
    if decide_downgrade(found, note) == "update":
        bind.execute(sa.text(REMOVE_NOTE_SQL), {"note": NOTE, "slug": SLUG, "activity": ACTIVITY_SLUG})
