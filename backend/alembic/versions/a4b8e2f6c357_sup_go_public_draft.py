"""SUP goes public at its three spots, labelled as a draft

Data only, as sailing's d1f7b3c8e524:

1. SUP gets conditions_enabled = true, so the catalog lists it on the public site. conditions_preview stays.

2. At each of its three spots (Pasir Ris Beach (Carpark E), Sembawang (Jalan Mempurong), East Coast (Carpark F3)) SUP gets
   a note, shown as a banner above the conditions on Right now: "Draft: the SUP wind ratings here are for testing." Each
   stays unreviewed, so the page adds "Provisional: not yet reviewed by an instructor." Plan ahead already says "Draft
   wind values for testing" and "Not reviewed by an instructor" (activity_notes.sup in condition_ratings.json).

The ratings need backend/config/condition_ratings.json with wind_bands.sup on the server (e2a8c4f6b913's commit), and
show only while WSK_PROVISIONAL_GUIDANCE is on in Render, as kayaking's and sailing's do.

It only changes settings that are still exactly what e2a8c4f6b913 left (or already have this change), and stops with an
error, changing nothing, otherwise. The downgrade hides SUP again and removes the notes, on the same terms.

Revision ID: a4b8e2f6c357
Revises: f3c9d5a1e724
"""
import importlib.util
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "a4b8e2f6c357"
down_revision = "f3c9d5a1e724"
branch_labels = None
depends_on = None

NOTE = "Draft: the SUP wind ratings here are for testing."


def _preview_migration():
    path = next(Path(__file__).resolve().parent.glob("e2a8c4f6b913_*.py"))
    spec = importlib.util.spec_from_file_location("mig_e2a8c4f6b913", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_P = _preview_migration()
ACTIVITY_SLUG, SPOT_SLUGS = _P.ACTIVITY_SLUG, _P.SPOT_SLUGS
ACTIVITY_FROM = _P.activity_target({"wind_dependent": True})          # what the preview migration left
ACTIVITY_TO = {**ACTIVITY_FROM, "conditions_enabled": True}
LINK_FROM = dict(_P.LINK_CONFIG)
LINK_TO = {**_P.LINK_CONFIG, "note": NOTE}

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
        raise RuntimeError(f"{what} was not found. Nothing was changed. Run e2a8c4f6b913 first.")
    if config == to_config:
        return "skip"
    if config == from_config:
        return "update"
    raise RuntimeError(f"{what} is not what this migration expects: {config!r}. Nothing was changed.")


def _move(activity_from, activity_to, link_from, link_to):
    bind = op.get_bind()
    a = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    plans = [("activity", decide("The SUP activity", a is not None, _json(a[0]) if a else None, activity_from, activity_to))]
    for slug in SPOT_SLUGS:
        link = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": slug, "activity": ACTIVITY_SLUG}).first()
        plans.append((slug, decide(f"SUP at {slug}", link is not None, _json(link[0]) if link else None, link_from, link_to)))
    for target, what in plans:
        if what != "update":
            continue
        if target == "activity":
            bind.execute(sa.text(UPDATE_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG, "config": json.dumps(activity_to)})
        else:
            bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": target, "activity": ACTIVITY_SLUG, "config": json.dumps(link_to)})


def upgrade():
    _move(ACTIVITY_FROM, ACTIVITY_TO, LINK_FROM, LINK_TO)


def downgrade():
    _move(ACTIVITY_TO, ACTIVITY_FROM, LINK_TO, LINK_FROM)
