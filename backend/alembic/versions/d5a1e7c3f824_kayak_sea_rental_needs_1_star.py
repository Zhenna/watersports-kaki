"""Kayak at Pasir Ris Beach and Sembawang: the rental there needs a 1 Star or above

Data only. PAssion WaVe, which rents kayaks at both sea spots, rents only to paddlers with a 1 Star or above. The page
warns anyone who picks a lower level there (No cert), and says so on groups at those spots. Expeditions already need
2 Star or above (their own min_level).

spot_activities.config gets rental_min_level "star_1" and rental_operator "PAssion WaVe". Missing spots are skipped.
The Paddle and beach clean-up idea (at Pasir Ris) said All levels; it now says 1 Star or above.
The downgrade removes both keys and puts the idea's label back.

Revision ID: d5a1e7c3f824
Revises: c4f8a2e6d913
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "d5a1e7c3f824"
down_revision = "c4f8a2e6d913"
branch_labels = None
depends_on = None

SPOTS = ("pasir-ris-beach-carpark-e", "sembawang-jalan-mempurong")
PATCH = {"rental_min_level": "star_1", "rental_operator": "PAssion WaVe"}
WHERE = ("spot_id = (SELECT id FROM spots WHERE slug = :spot) "
         "AND activity_id = (SELECT id FROM activities WHERE slug = 'kayak')")


def upgrade():
    for spot in SPOTS:
        op.get_bind().execute(sa.text(
            f"UPDATE spot_activities SET config = COALESCE(config, '{{}}'::jsonb) || CAST(:patch AS jsonb) WHERE {WHERE}"),
            {"spot": spot, "patch": json.dumps(PATCH)})
    op.execute("UPDATE ideas SET level_tag = '1 Star or above' WHERE slug = 'paddle-clean-up' AND level_tag = 'All levels'")


def downgrade():
    for spot in SPOTS:
        op.get_bind().execute(sa.text(
            f"UPDATE spot_activities SET config = config - 'rental_min_level' - 'rental_operator' WHERE {WHERE}"),
            {"spot": spot})
    op.execute("UPDATE ideas SET level_tag = 'All levels' WHERE slug = 'paddle-clean-up' AND level_tag = '1 Star or above'")
