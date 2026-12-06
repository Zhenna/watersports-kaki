"""spot_activities.config: what is true of one sport at one spot, and the Changi Beach self-launch facts

Additive and data only. A sport has settings that hold everywhere (activities.config). A place has facts for every
sport (spots). What differs between windsurfing at East Coast and windsurfing at Changi Beach belongs to the pairing
of the two, which is the spot_activities row. This adds a config column there, empty by default, so every existing
row behaves exactly as before. Nothing reads it yet, so applying this changes nothing on the site.

Keys used here (a missing key means no restriction or no claim):
  lessons_here      true if lessons are run at this spot for this sport
  equipment_rental  true if equipment can be rented at this spot for this sport
  self_launch       true if people launch here on their own, bringing their own equipment and transport
  conditions_levels the skill levels that are shown conditions here, by level name; missing means every level
  note              one line shown under the spot name
  review_status     "unreviewed" until an instructor has signed the wording off, so it is shown as provisional

Windsurfing at East Coast: lessons and rental are offered there. Windsurfing at Changi Beach (Carpark 2): none of
those, a self-launch spot for windsurfers with their own equipment and transport who do not need a rescue service.
The wording is provisional. It describes the spot and who the conditions are for, and gives no verdict on anyone.

Each row is only written while its config is still empty, so a value set by hand is never overwritten. A spot or
link that is not in this database is left alone. The downgrade drops the column.

Revision ID: f6a3d1c8b207
Revises: d3e8a6b4f915
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "f6a3d1c8b207"
down_revision = "d3e8a6b4f915"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "windsurf"
LEVELS = ("never_tried", "beginner", "intermediate", "advanced")

CHANGI_NOTE = ("Self-launch: no lessons, equipment rental or staff here. For windsurfers with their own equipment "
               "and transport. They should not need a rescue service.")

# slug -> config for windsurf at that spot
CONFIGS = {
    "east-coast-parkway-carpark-e5": {
        "lessons_here": True,
        "equipment_rental": True,
        "review_status": "unreviewed",
    },
    "changi-beach-carpark-2": {
        "lessons_here": False,
        "equipment_rental": False,
        "self_launch": True,
        "conditions_levels": ["advanced"],
        "note": CHANGI_NOTE,
        "review_status": "unreviewed",
    },
}

ADD_COLUMN_SQL = "ALTER TABLE spot_activities ADD COLUMN IF NOT EXISTS config jsonb NOT NULL DEFAULT '{}'::jsonb"
UPDATE_SQL = (
    "UPDATE spot_activities sa SET config = CAST(:cfg AS jsonb) "
    "FROM spots s, activities a "
    "WHERE sa.spot_id = s.id AND sa.activity_id = a.id AND s.slug = :slug AND a.slug = :activity "
    "AND sa.config = '{}'::jsonb"
)
DROP_COLUMN_SQL = "ALTER TABLE spot_activities DROP COLUMN IF EXISTS config"


def upgrade():
    bind = op.get_bind()
    bind.execute(sa.text(ADD_COLUMN_SQL))
    for slug, cfg in CONFIGS.items():
        bind.execute(sa.text(UPDATE_SQL), {"cfg": json.dumps(cfg), "slug": slug, "activity": ACTIVITY_SLUG})


def downgrade():
    op.get_bind().execute(sa.text(DROP_COLUMN_SQL))
