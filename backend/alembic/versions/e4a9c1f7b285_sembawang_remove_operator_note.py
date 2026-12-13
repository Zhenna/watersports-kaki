"""Sembawang (Jalan Mempurong): remove its own expedition rental note

Data only. d2b7e4c9a316 gave Sembawang an operator_note naming PAssion WaVe Sembawang. The same advice now applies to
every expedition at every location, and the app shows it on all of them without naming an operator
(EXPEDITION_RENTAL_NOTE in frontend/expedition.js). Keeping Sembawang's own copy would show the advice twice, so this
removes it. operator_note stays available for anything a location's outlet asks on top of the general note.

It only changes the settings if they are still exactly what d2b7e4c9a316 left (or already have the note removed). If the
spot or its link to kayak is missing it does nothing. If the settings have been edited it stops with an error and changes
nothing. The downgrade puts the note back on the same terms.

Revision ID: e4a9c1f7b285
Revises: d2b7e4c9a316
"""
import copy
import importlib.util
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "e4a9c1f7b285"
down_revision = "d2b7e4c9a316"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "sembawang-jalan-mempurong"


def _note_migration():
    path = next((Path(__file__).resolve().parent).glob("d2b7e4c9a316_*.py"))
    spec = importlib.util.spec_from_file_location("mig_d2b7e4c9a316", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_NOTE = _note_migration()
FROM_CONFIG = copy.deepcopy(_NOTE.TO_CONFIG)       # with the Sembawang note
TO_CONFIG = copy.deepcopy(_NOTE.FROM_CONFIG)       # without it: the routes as b6e2d8f4a173 left them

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
