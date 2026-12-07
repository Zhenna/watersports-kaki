"""Kayak: the first level is "No certification" and shows conditions, and the Pasir Ris rental note is dropped

Data only. Open-deck kayaks can be rented without a certificate (other operators at Pasir Ris do), while closed-deck
kayaks need at least a 1 Star. So the first kayak level, key no_cert, is now labelled "No certification" and is no longer
the learner level: it is shown conditions like the star levels, and no learner card is drawn for it. A line under the
level picker says what it means (open-deck kayaks only). The key stays no_cert, so nothing that refers to it breaks.

Three changes, decided together and applied together:
  1. activities.config for kayak: the first level's label becomes "No certification" and it stops being a learner, and
     a level_hint line is added for the page to show under the picker.
  2. The Pasir Ris Beach (Carpark E) kayak settings: the level list that sees conditions now includes no_cert, and the
     rental note (which described one operator's rules) is dropped.
  3. A provisional wind rule for no_cert: 0 up to 20.37 km/h (11 knots), the same numbers as the star levels, because
     there is no evidence yet for different ceilings. Not reviewed.

Each part only changes what is still exactly as the earlier migrations left it, and each stops with an error, changing
nothing, if it finds anything else, so other work is never overwritten. The downgrade puts it all back on the same
terms. The numbers are a conservative wind screen, not an official limit.

Revision ID: a9d4c7e2b351
Revises: f2c8a6e4d913
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "a9d4c7e2b351"
down_revision = "f2c8a6e4d913"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "pasir-ris-beach-carpark-e"

OLD_LEVELS = [
    {"key": "no_cert", "label": "No certificate", "learner": True},
    {"key": "star_1", "label": "1 Star"},
    {"key": "star_2", "label": "2 Star"},
    {"key": "star_3_plus", "label": "3 Star and above"},
]
NEW_LEVELS = [
    {"key": "no_cert", "label": "No certification"},
    {"key": "star_1", "label": "1 Star"},
    {"key": "star_2", "label": "2 Star"},
    {"key": "star_3_plus", "label": "3 Star and above"},
]

NEW_HINT = "No certification means open-deck kayaks. Closed-deck kayaks need a 1 Star or above."

OLD_SPOT_CONFIG = {
    "conditions_levels": ["star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "note": ("Rentals need an SCF 1 Star award and 2 or more people. 1 Star renters stay in the marked area. "
             "Sessions 9-11am, 2-4pm or 9am-4pm, Wed to Sun. From the outlet's published rules (Nov 2026), not yet confirmed."),
    "review_status": "unreviewed",
}
NEW_SPOT_CONFIG = {
    "conditions_levels": ["no_cert", "star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "review_status": "unreviewed",
}

CONDITION_TYPE = "wind_speed_kmh"
RULE_LEVEL = "no_cert"
RULE_VERSION = "draft-1"
MIN_KMH = 0.0
MAX_KMH = 20.37          # 11 knots, the same ceiling as the star levels
SOURCE_NOTE = ("Provisional. Set by the site owner in Dec 2026 as a conservative wind screen, not an official Singapore "
               "kayaking limit, with the same numbers as the star levels: a forecast high of 11 knots or more is not "
               "suitable for recreational kayaking. Good refers to wind only, not overall paddling safety. Not reviewed "
               "by an instructor or the outlet. Revise once the outlets confirm their operational limits.")

SELECT_ACTIVITY_SQL = "SELECT config FROM activities WHERE slug = :slug"
UPDATE_LEVELS_SQL = "UPDATE activities SET config = config || CAST(:patch AS jsonb) WHERE slug = :slug"
REMOVE_HINT_SQL = "UPDATE activities SET config = config - 'level_hint' WHERE slug = :slug"
SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)
SELECT_RULE_SQL = (
    "SELECT r.min_value, r.max_value, r.reviewed_by FROM activity_condition_rules r JOIN activities a ON a.id = r.activity_id "
    "WHERE a.slug = :activity AND r.level = :level AND r.condition_type = :ctype"
)
INSERT_RULE_SQL = (
    "INSERT INTO activity_condition_rules (activity_id, level, condition_type, min_value, max_value, rule_version, source_note) "
    "SELECT a.id, :level, :ctype, :min, :max, :version, :note FROM activities a WHERE a.slug = :activity"
)
DELETE_RULE_SQL = (
    "DELETE FROM activity_condition_rules WHERE activity_id = (SELECT id FROM activities WHERE slug = :activity) "
    "AND level = :level AND condition_type = :ctype AND rule_version = :version AND reviewed_by IS NULL "
    "AND min_value = :min AND max_value = :max"
)


def decide_levels(found, config, from_levels, to_levels, from_hint, to_hint):
    """'update' or 'skip', or an error. The levels must be exactly one of the two lists, and the hint absent or the
    expected one for that side."""
    if not found:
        raise RuntimeError(f"The {ACTIVITY_SLUG!r} activity was not found. Nothing was changed. Check the activities table.")
    cfg = config if isinstance(config, dict) else {}
    levels, hint = cfg.get("levels"), cfg.get("level_hint")
    if levels == to_levels and hint == to_hint:
        return "skip"
    if levels == from_levels and hint == from_hint:
        return "update"
    raise RuntimeError(
        f"{ACTIVITY_SLUG} has levels or a level hint this migration does not expect: {levels!r}, {hint!r}. "
        "Nothing was changed. Check them, then edit this migration.")


def decide_link(found, config, from_config, to_config):
    """'update' or 'skip', or an error. A missing link (the spot is not in this database) is skipped."""
    if not found:
        return "skip"
    if config == to_config:
        return "skip"
    if config == from_config:
        return "update"
    raise RuntimeError(f"The kayak settings for {SPOT_SLUG} are not what this migration expects: {config!r}. Nothing was changed. Check them, then edit this migration.")


def _same_rule(row):
    return row is not None and row[0] == MIN_KMH and row[1] == MAX_KMH


def decide_rule_upgrade(kayak_found, row):
    if not kayak_found:
        raise RuntimeError(f"The {ACTIVITY_SLUG!r} activity was not found. Nothing was changed. Check the activities table.")
    if row is None:
        return "insert"
    if _same_rule(row):
        return "skip"
    raise RuntimeError(f"A {CONDITION_TYPE} rule for {ACTIVITY_SLUG} {RULE_LEVEL} already exists with different numbers (min {row[0]!r}, max {row[1]!r}). Nothing was changed.")


def decide_rule_downgrade(row):
    if row is None or not _same_rule(row):
        return "skip"
    if row[2]:
        raise RuntimeError(f"The {ACTIVITY_SLUG} {RULE_LEVEL} rule has been reviewed by {row[2]!r}. Nothing was changed. Reviewed work is not removed here.")
    return "delete"


def _json(value):
    return json.loads(value) if isinstance(value, str) else value


def _read(bind):
    act = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    link = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    rule = bind.execute(sa.text(SELECT_RULE_SQL), {"activity": ACTIVITY_SLUG, "level": RULE_LEVEL, "ctype": CONDITION_TYPE}).first()
    return (act is not None, _json(act[0]) if act else None,
            link is not None, _json(link[0]) if link else None,
            None if rule is None else (rule[0], rule[1], rule[2]))


def _rule_params():
    return {"activity": ACTIVITY_SLUG, "level": RULE_LEVEL, "ctype": CONDITION_TYPE, "min": MIN_KMH, "max": MAX_KMH,
            "version": RULE_VERSION, "note": SOURCE_NOTE}


def upgrade():
    bind = op.get_bind()
    act_found, act_cfg, link_found, link_cfg, rule = _read(bind)
    do_levels = decide_levels(act_found, act_cfg, OLD_LEVELS, NEW_LEVELS, None, NEW_HINT)        # decide everything first
    do_link = decide_link(link_found, link_cfg, OLD_SPOT_CONFIG, NEW_SPOT_CONFIG)
    do_rule = decide_rule_upgrade(act_found, rule)
    if do_levels == "update":
        bind.execute(sa.text(UPDATE_LEVELS_SQL), {"slug": ACTIVITY_SLUG, "patch": json.dumps({"levels": NEW_LEVELS, "level_hint": NEW_HINT})})
    if do_link == "update":
        bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(NEW_SPOT_CONFIG)})
    if do_rule == "insert":
        bind.execute(sa.text(INSERT_RULE_SQL), _rule_params())


def downgrade():
    bind = op.get_bind()
    act_found, act_cfg, link_found, link_cfg, rule = _read(bind)
    do_levels = decide_levels(act_found, act_cfg, NEW_LEVELS, OLD_LEVELS, NEW_HINT, None)
    do_link = decide_link(link_found, link_cfg, NEW_SPOT_CONFIG, OLD_SPOT_CONFIG)
    do_rule = decide_rule_downgrade(rule)
    if do_rule == "delete":
        bind.execute(sa.text(DELETE_RULE_SQL), _rule_params())
    if do_link == "update":
        bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(OLD_SPOT_CONFIG)})
    if do_levels == "update":
        bind.execute(sa.text(UPDATE_LEVELS_SQL), {"slug": ACTIVITY_SLUG, "patch": json.dumps({"levels": OLD_LEVELS})})
        bind.execute(sa.text(REMOVE_HINT_SQL), {"slug": ACTIVITY_SLUG})
