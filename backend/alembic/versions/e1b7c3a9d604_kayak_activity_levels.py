"""Kayak sets its own skill levels, and is listed in preview mode only

Data only. Kayaking is certified, not self-rated, so its levels are the Singapore Canoe Federation star awards:
No certificate (the learner level, which gets the learner card instead of conditions), 1 Star, 2 Star, and 3 Star
and above. They are stored in activities.config.levels, which services/levels.py reads. An activity with no
"levels" keeps the four it always had, so no other activity changes.

conditions_preview lists kayaking in the catalog in preview mode only (WSK_SHOW_PRIVATE_SPOTS=1 on a developer's
machine), so it can be tried on private spots without appearing on the public site. conditions_enabled is not set
here: that stays the one switch for going public, and it is a separate, later step.

The upgrade merges into the existing config and keeps everything else in it (wind_dependent stays). It stops with an
error if kayak already has different levels, so a surprise is seen and not overwritten, and does nothing if it is
already as intended. The downgrade removes only these two keys, and only while the levels are still these, and it
stops with an error if kayak has gone public.

Revision ID: e1b7c3a9d604
Revises: c7e1a9d5b402
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "e1b7c3a9d604"
down_revision = "c7e1a9d5b402"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
LEVELS = [
    {"key": "no_cert", "label": "No certificate", "learner": True},
    {"key": "star_1", "label": "1 Star"},
    {"key": "star_2", "label": "2 Star"},
    {"key": "star_3_plus", "label": "3 Star and above"},
]
PATCH = {"levels": LEVELS, "conditions_preview": True}


def decide_upgrade(found, config):
    """'update' or 'skip', or an error if kayak is missing or already set up differently."""
    if not found:
        raise RuntimeError(
            f"The {ACTIVITY_SLUG!r} activity was not found. Nothing was changed. Check the activities table."
        )
    config = config if isinstance(config, dict) else {}
    if config.get("levels") == LEVELS and config.get("conditions_preview") is True:
        return "skip"
    if "levels" in config and config["levels"] != LEVELS:
        raise RuntimeError(
            f"{ACTIVITY_SLUG} already has different levels: {config['levels']!r}. Nothing was changed. "
            "Check them, then edit this migration."
        )
    if "conditions_preview" in config and config["conditions_preview"] is not True:
        raise RuntimeError(
            f"{ACTIVITY_SLUG} has conditions_preview set to {config['conditions_preview']!r}. Nothing was changed."
        )
    return "update"


def decide_downgrade(found, config):
    """'update' or 'skip', or an error if kayak has gone public."""
    if not found:
        return "skip"
    config = config if isinstance(config, dict) else {}
    if config.get("levels") != LEVELS:
        return "skip"
    if config.get("conditions_enabled") is True:
        raise RuntimeError(
            f"{ACTIVITY_SLUG} is public now. Nothing was changed. Turn conditions_enabled off first if you mean to undo this."
        )
    return "update"


def _config(bind):
    row = bind.execute(sa.text("SELECT config FROM activities WHERE slug = :slug"), {"slug": ACTIVITY_SLUG}).first()
    if row is None:
        return False, None
    value = row[0]
    if isinstance(value, str):
        value = json.loads(value)
    return True, value


def upgrade():
    bind = op.get_bind()
    found, config = _config(bind)
    if decide_upgrade(found, config) == "update":
        bind.execute(
            sa.text("UPDATE activities SET config = COALESCE(config, '{}'::jsonb) || CAST(:patch AS jsonb) WHERE slug = :slug"),
            {"patch": json.dumps(PATCH), "slug": ACTIVITY_SLUG},
        )


def downgrade():
    bind = op.get_bind()
    found, config = _config(bind)
    if decide_downgrade(found, config) == "update":
        bind.execute(
            sa.text("UPDATE activities SET config = config - 'levels' - 'conditions_preview' WHERE slug = :slug"),
            {"slug": ACTIVITY_SLUG},
        )
