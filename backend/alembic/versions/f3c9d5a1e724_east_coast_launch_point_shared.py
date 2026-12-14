"""East Coast's launch point is shared by every sport there

Data only. The launch point at East Coast (Carpark F3), "PAssion WaVe @ East Coast launch" with the shoreline at about
75 degrees, was added for windsurfing alone (b3e7f90a2d54), when windsurfing was the only sport there. Every later
launch point (Pasir Ris, Sembawang, Changi) is shared by every sport at its spot, and East Coast's shore sectors are too.
SUP now launches from the same beach, and without a launch point of its own the wind-direction card drew no shoreline
for it. This makes the row shared (activity_id empty). Nothing else about it changes, and it stays unreviewed.

Only that one row is touched, and only while it is still windsurfing's. If it is already shared it does nothing; if it
is missing, or belongs to another sport, it stops with an error and changes nothing. The downgrade gives it back to
windsurfing.

Revision ID: f3c9d5a1e724
Revises: e2a8c4f6b913
"""
import sqlalchemy as sa
from alembic import op

revision = "f3c9d5a1e724"
down_revision = "e2a8c4f6b913"
branch_labels = None
depends_on = None

SPOT_SLUG = "east-coast-carpark-f3"
NAME = "PAssion WaVe @ East Coast launch"
ACTIVITY_SLUG = "windsurf"

SELECT_SQL = (
    "SELECT lp.id, a.slug FROM spot_launch_points lp JOIN spots s ON s.id = lp.spot_id "
    "LEFT JOIN activities a ON a.id = lp.activity_id WHERE s.slug = :spot AND lp.name = :name"
)
SHARE_SQL = "UPDATE spot_launch_points SET activity_id = NULL WHERE id = :id"
GIVE_BACK_SQL = "UPDATE spot_launch_points SET activity_id = (SELECT id FROM activities WHERE slug = :activity) WHERE id = :id"


def decide(rows, want_owner):
    """('update', id) or ('skip', None) for moving the row to want_owner (None = shared), or an error."""
    if len(rows) != 1:
        raise RuntimeError(f"Expected one launch point named {NAME!r} at {SPOT_SLUG}, found {len(rows)}. Nothing was changed.")
    row_id, owner = rows[0]
    if owner == want_owner:
        return "skip", None
    expected_from = ACTIVITY_SLUG if want_owner is None else None
    if owner != expected_from:
        raise RuntimeError(f"The launch point belongs to {owner!r}, not {expected_from!r}. Nothing was changed.")
    return "update", row_id


def upgrade():
    bind = op.get_bind()
    what, row_id = decide(bind.execute(sa.text(SELECT_SQL), {"spot": SPOT_SLUG, "name": NAME}).fetchall(), None)
    if what == "update":
        bind.execute(sa.text(SHARE_SQL), {"id": row_id})


def downgrade():
    bind = op.get_bind()
    what, row_id = decide(bind.execute(sa.text(SELECT_SQL), {"spot": SPOT_SLUG, "name": NAME}).fetchall(), ACTIVITY_SLUG)
    if what == "update":
        bind.execute(sa.text(GIVE_BACK_SQL), {"activity": ACTIVITY_SLUG, "id": row_id})
