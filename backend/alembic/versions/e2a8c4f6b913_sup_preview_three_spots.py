"""SUP in preview at Pasir Ris Beach (Carpark E), Sembawang (Jalan Mempurong) and East Coast (Carpark F3)

Data only. SUP ("Stand-Up Paddleboarding (SUP)") has existed since the generic activity layer (c4a9e17d3b68) with the
original four self-rated levels, Never tried (the learner card), Beginner, Intermediate and Advanced, and wind rules
copied from the first version of the app. There is no official Singapore SUP grading yet (the Singapore Canoe
Federation's SUP section is under construction), so the four levels stay.

1. conditions_preview = true lists SUP in preview mode only (WSK_SHOW_PRIVATE_SPOTS=1). conditions_enabled is not set.

2. The wind rules stay as they were, by the site owner's choice on 14 Dec 2026: from 0 up to 12 km/h (Beginner), 20 km/h
   (Intermediate) and 40 km/h (Advanced). Each maximum is the ceiling: a forecast high at or above it is Not suitable.
   The Good line, at 80% of each ceiling, is in backend/config/condition_ratings.json (wind_bands.sup). The upgrade
   checks the three rules are there with these numbers, adds any that is missing, and stops if one differs.

3. SUP is linked to the three spots, unreviewed, sharing each spot's launch point and shore sectors.

4. Placeholder SUP links from the early design, with empty settings, are removed from every other spot, so the SUP
   picker lists only the three spots set up for it. A SUP link with anything in its settings is left alone.

The downgrade takes the preview switch off and removes the three links, if they are still as this left them. It does
not put back the empty placeholder links, which listed spots nobody had set up, and it leaves the rules, which were
there before.

Revision ID: e2a8c4f6b913
Revises: d1f7b3c8e524
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "e2a8c4f6b913"
down_revision = "d1f7b3c8e524"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "sup"
SPOT_SLUGS = ("pasir-ris-beach-carpark-e", "sembawang-jalan-mempurong", "east-coast-carpark-f3")
LINK_CONFIG = {"review_status": "unreviewed"}
CONDITION_TYPE = "wind_speed_kmh"
RULES_KMH = {"beginner": (0.0, 12.0), "intermediate": (0.0, 20.0), "advanced": (0.0, 40.0)}
RULE_VERSION = "legacy-verdict"
SOURCE_NOTE = "From the first version of the app (services/verdict.py WIND_RANGES), kept by the site owner on 14 Dec 2026. Not reviewed by an instructor."

SELECT_ACTIVITY_SQL = "SELECT id, config FROM activities WHERE slug = :slug"
UPDATE_ACTIVITY_SQL = "UPDATE activities SET config = CAST(:config AS jsonb) WHERE slug = :slug"
SELECT_RULE_SQL = (
    "SELECT min_value, max_value FROM activity_condition_rules WHERE activity_id = :aid AND level = :level "
    "AND condition_type = :ctype AND craft IS NULL"
)
INSERT_RULE_SQL = (
    "INSERT INTO activity_condition_rules (activity_id, level, condition_type, min_value, max_value, rule_version, source_note) "
    "VALUES (:aid, :level, :ctype, :min, :max, :version, :note)"
)
SELECT_LINKS_SQL = (
    "SELECT s.slug, sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id WHERE sa.activity_id = :aid"
)
SELECT_SPOT_SQL = "SELECT 1 FROM spots WHERE slug = :slug"
INSERT_LINK_SQL = (
    "INSERT INTO spot_activities (spot_id, activity_id, config) SELECT s.id, :aid, CAST(:config AS jsonb) FROM spots s WHERE s.slug = :spot"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) WHERE activity_id = :aid AND spot_id = (SELECT id FROM spots WHERE slug = :spot)"
)
DELETE_LINK_SQL = "DELETE FROM spot_activities WHERE activity_id = :aid AND spot_id = (SELECT id FROM spots WHERE slug = :spot)"


def _json(x):
    return json.loads(x) if isinstance(x, str) else x


def activity_target(config):
    """The SUP settings with the preview switch on, or an error if SUP has gone public or has its own levels."""
    cfg = dict(config) if isinstance(config, dict) else {}
    if cfg.get("conditions_enabled") is True:
        raise RuntimeError("SUP is already public. Nothing was changed.")
    if "levels" in cfg:
        raise RuntimeError(f"SUP has its own levels {cfg['levels']!r}; this migration expects the original four. Nothing was changed.")
    return {**cfg, "conditions_preview": True}


def rule_plan(level, existing):
    """'insert' or 'skip' for one level's rule, or an error if it has other numbers."""
    want = RULES_KMH[level]
    if existing is None:
        return "insert"
    if (existing[0], existing[1]) == want:
        return "skip"
    raise RuntimeError(f"The SUP {level} rule is {existing!r}, not {want!r}. Nothing was changed.")


def link_plan(found, config):
    """'insert', 'update' (an empty placeholder) or 'skip' for one of the three spots, or an error."""
    if not found:
        return "insert"
    if config == LINK_CONFIG:
        return "skip"
    if config in ({}, None):
        return "update"
    raise RuntimeError(f"SUP is already set up at this spot: {config!r}. Nothing was changed.")


def placeholders(links):
    """The other spots whose SUP link is an empty placeholder, to be removed."""
    return sorted(slug for slug, cfg in links if slug not in SPOT_SLUGS and cfg in ({}, None))


def upgrade():
    bind = op.get_bind()
    act = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    if act is None:
        raise RuntimeError("The sup activity was not found. Nothing was changed.")
    aid, cfg = act[0], _json(act[1])
    new_cfg = activity_target(cfg)
    rules = {lv: rule_plan(lv, bind.execute(sa.text(SELECT_RULE_SQL), {"aid": aid, "level": lv, "ctype": CONDITION_TYPE}).first())
             for lv in RULES_KMH}
    links = [(r[0], _json(r[1])) for r in bind.execute(sa.text(SELECT_LINKS_SQL), {"aid": aid}).fetchall()]
    by_slug = dict(links)
    for slug in SPOT_SLUGS:
        if bind.execute(sa.text(SELECT_SPOT_SQL), {"slug": slug}).first() is None:
            raise RuntimeError(f"The spot {slug!r} was not found. Nothing was changed.")
    plans = {slug: link_plan(slug in by_slug, by_slug.get(slug)) for slug in SPOT_SLUGS}

    if new_cfg != cfg:
        bind.execute(sa.text(UPDATE_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG, "config": json.dumps(new_cfg)})
    for lv, what in rules.items():
        if what == "insert":
            lo, hi = RULES_KMH[lv]
            bind.execute(sa.text(INSERT_RULE_SQL), {"aid": aid, "level": lv, "ctype": CONDITION_TYPE, "min": lo, "max": hi,
                                                   "version": RULE_VERSION, "note": SOURCE_NOTE})
    for slug, what in plans.items():
        if what == "insert":
            bind.execute(sa.text(INSERT_LINK_SQL), {"aid": aid, "spot": slug, "config": json.dumps(LINK_CONFIG)})
        elif what == "update":
            bind.execute(sa.text(UPDATE_LINK_SQL), {"aid": aid, "spot": slug, "config": json.dumps(LINK_CONFIG)})
    for slug in placeholders(links):
        bind.execute(sa.text(DELETE_LINK_SQL), {"aid": aid, "spot": slug})


def downgrade():
    bind = op.get_bind()
    act = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    if act is None:
        return
    aid, cfg = act[0], _json(act[1])
    if isinstance(cfg, dict) and cfg.get("conditions_enabled") is True:
        raise RuntimeError("SUP is public. Nothing was changed. Hide it first.")
    links = dict((r[0], _json(r[1])) for r in bind.execute(sa.text(SELECT_LINKS_SQL), {"aid": aid}).fetchall())
    for slug in SPOT_SLUGS:
        if links.get(slug) == LINK_CONFIG:
            bind.execute(sa.text(DELETE_LINK_SQL), {"aid": aid, "spot": slug})
    if isinstance(cfg, dict) and "conditions_preview" in cfg:
        bind.execute(sa.text(UPDATE_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG, "config": json.dumps({k: v for k, v in cfg.items() if k != "conditions_preview"})})
