"""Sembawang (Jalan Mempurong): a note from the rental operator for expedition groups

Data only. The location and the operator are separate: the spot is a place, and PAssion WaVe Sembawang is the outlet
that rents kayaks there. The outlet may not rent to a group for an expedition if it is not confident in the group's
ability, so the expedition settings get an operator_note, shown under "Before you go" to everyone planning one (2 Star
and above, the only levels offered these routes). It asks the group to contact the outlet first with who is going and
their experience.

It only changes the settings if they are still exactly what b6e2d8f4a173 left (or already have this note). If the spot
or its link to kayak is missing it does nothing. If the settings have been edited it stops with an error and changes
nothing. The downgrade removes the note on the same terms. To reword the note later, write a new migration like this one.

Revision ID: d2b7e4c9a316
Revises: c5f1a8e3d297
"""
import copy
import importlib.util
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "d2b7e4c9a316"
down_revision = "c5f1a8e3d297"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "sembawang-jalan-mempurong"

OPERATOR_NOTE = (
    "Renting for an expedition: PAssion WaVe Sembawang, the outlet that rents kayaks here, may not rent to a group it "
    "isn't confident in. Contact them before the day with your group: who is going, who is leading, your most "
    "experienced paddlers, and ideally everyone's certification and where it was obtained."
)


def _routes_migration():
    path = next((Path(__file__).resolve().parent).glob("b6e2d8f4a173_*.py"))
    spec = importlib.util.spec_from_file_location("mig_b6e2d8f4a173", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FROM_CONFIG = copy.deepcopy(_routes_migration().TO_CONFIG)
TO_CONFIG = copy.deepcopy(FROM_CONFIG)
TO_CONFIG["expedition"]["operator_note"] = OPERATOR_NOTE

SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def decide(found, config, from_config, to_config):
    """'update' or 'skip', or an error. A missing link (the spot is not in this database) is skipped."""
    if not found:
        return "skip"
    if config == to_config:
        return "skip"
    if config == from_config:
        return "update"
    raise RuntimeError(f"The kayak settings for {SPOT_SLUG} are not what this migration expects: {config!r}. Nothing was changed. Check them, then edit this migration.")


def _move(from_config, to_config):
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    current = None
    if row is not None:
        current = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    if decide(row is not None, current, from_config, to_config) == "update":
        bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(to_config)})


def upgrade():
    _move(FROM_CONFIG, TO_CONFIG)


def downgrade():
    _move(TO_CONFIG, FROM_CONFIG)
