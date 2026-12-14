"""Sailing goes public at Pasir Ris Beach (Carpark E), labelled as a draft

Data only. Two changes, each guarded:

1. Sailing gets conditions_enabled = true, so the catalog lists it on the public site. conditions_preview stays, as
   kayak's did. Nothing else in the activity changes.

2. Sailing at Pasir Ris gets a note, shown as a banner above the conditions on Right now: "Draft: the sailing wind
   ratings here are for testing." Its review_status stays unreviewed, so the page adds "Provisional: not yet reviewed
   by an instructor." under it. Plan ahead already says "Draft wind values for testing" and "Not reviewed by an
   instructor" (wind_bands notes in backend/config/condition_ratings.json).

The wind limits stay unreviewed (c9e5a2b7d416). They show on the public site only while WSK_PROVISIONAL_GUIDANCE is on
in Render, as kayaking's do, and then the page says "provisional" wherever it shows a range. When an instructor has
reviewed them, a later migration records it and removes the note.

It only changes settings that are still exactly what a7c3e5f9b214 left (or already have this change), and stops with
an error, changing nothing, otherwise. The downgrade hides sailing again and removes the note, on the same terms.

Revision ID: d1f7b3c8e524
Revises: c9e5a2b7d416
"""
import copy
import importlib.util
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "d1f7b3c8e524"
down_revision = "c9e5a2b7d416"
branch_labels = None
depends_on = None

NOTE = "Draft: the sailing wind ratings here are for testing."


def _sailing_migration():
    path = next(Path(__file__).resolve().parent.glob("a7c3e5f9b214_*.py"))
    spec = importlib.util.spec_from_file_location("mig_a7c3e5f9b214", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_S = _sailing_migration()
ACTIVITY_SLUG, SPOT_SLUG = _S.ACTIVITY_SLUG, _S.SPOT_SLUG
ACTIVITY_FROM = copy.deepcopy(_S.ACTIVITY_CONFIG)
ACTIVITY_TO = {**copy.deepcopy(_S.ACTIVITY_CONFIG), "conditions_enabled": True}
LINK_FROM = copy.deepcopy(_S.SPOT_ACTIVITY_CONFIG)
LINK_TO = {**copy.deepcopy(_S.SPOT_ACTIVITY_CONFIG), "note": NOTE}

SELECT_ACTIVITY_SQL = "SELECT config FROM activities WHERE slug = :slug"
UPDATE_ACTIVITY_SQL = "UPDATE activities SET config = CAST(:config AS jsonb) WHERE slug = :slug"
SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def _json(x):
    return json.loads(x) if isinstance(x, str) else x


def decide(what, found, config, from_config, to_config):
    """'update' or 'skip', or an error naming what is missing or has been edited."""
    if not found:
        raise RuntimeError(f"{what} was not found. Nothing was changed. Run a7c3e5f9b214 first.")
    if config == to_config:
        return "skip"
    if config == from_config:
        return "update"
    raise RuntimeError(f"{what} is not what this migration expects: {config!r}. Nothing was changed.")


def _move(activity_from, activity_to, link_from, link_to):
    bind = op.get_bind()
    a = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    link = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    act_plan = decide("The sailing activity", a is not None, _json(a[0]) if a else None, activity_from, activity_to)
    link_plan = decide(f"Sailing at {SPOT_SLUG}", link is not None, _json(link[0]) if link else None, link_from, link_to)
    if act_plan == "update":
        bind.execute(sa.text(UPDATE_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG, "config": json.dumps(activity_to)})
    if link_plan == "update":
        bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(link_to)})


def upgrade():
    _move(ACTIVITY_FROM, ACTIVITY_TO, LINK_FROM, LINK_TO)


def downgrade():
    _move(ACTIVITY_TO, ACTIVITY_FROM, LINK_TO, LINK_FROM)
