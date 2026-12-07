"""Provisional wind rules for kayak: recreational ceiling of 11 knots for 1 Star, 2 Star and 3 Star and above

Data only. One wind_speed_kmh rule per star level, from 0 up to 20.37 km/h (11 knots). For kayak the rule's maximum is
the ceiling: a forecast high at or above it is Not suitable (services/ratings.py), and the Right now wind card reads
"Above provisional range". There is no minimum that matters, because light wind is fine for a paddler, so it is 0.

All three star levels share the 1 Star recreational ceiling, because recreational slots use the 1 Star column for every
level. A higher ceiling for expeditions (17 knots for 3 Star and above) comes with the expedition slot, which is not
rated yet. No certificate is a learner level with no conditions, so it has no rule.

Set by the site owner from a conservative screening table, not reviewed by an instructor or the outlet, so
reviewed_by and reviewed_at stay empty and the site shows the range as provisional.

The upgrade checks every level first. It stops with an error, changing nothing, if kayak is missing or if a rule for
that level already exists with different numbers, so nothing is overwritten. A rule already as intended is left alone.
The downgrade removes only these exact, unreviewed rows, and stops with an error if one has been reviewed.

Revision ID: c3a8d1f6b972
Revises: b5c9e2f7a143
"""
import sqlalchemy as sa
from alembic import op

revision = "c3a8d1f6b972"
down_revision = "b5c9e2f7a143"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
CONDITION_TYPE = "wind_speed_kmh"
RULE_VERSION = "draft-1"
LEVELS = ["star_1", "star_2", "star_3_plus"]
MIN_KMH = 0.0
MAX_KMH = 20.37          # 11 knots
SOURCE_NOTE = ("Provisional. Set by the site owner in Dec 2026 from a conservative screening table: a forecast high "
               "of 11 knots or more is not suitable for recreational kayaking. Not reviewed by an instructor or the outlet.")

SELECT_SQL = (
    "SELECT r.min_value, r.max_value, r.reviewed_by FROM activity_condition_rules r "
    "JOIN activities a ON a.id = r.activity_id "
    "WHERE a.slug = :activity AND r.level = :level AND r.condition_type = :ctype"
)
INSERT_SQL = (
    "INSERT INTO activity_condition_rules (activity_id, level, condition_type, min_value, max_value, rule_version, source_note) "
    "SELECT a.id, :level, :ctype, :min, :max, :version, :note FROM activities a WHERE a.slug = :activity"
)
DELETE_SQL = (
    "DELETE FROM activity_condition_rules WHERE activity_id = (SELECT id FROM activities WHERE slug = :activity) "
    "AND level = :level AND condition_type = :ctype AND rule_version = :version AND reviewed_by IS NULL "
    "AND min_value = :min AND max_value = :max"
)


def _same(row):
    return row is not None and row[0] == MIN_KMH and row[1] == MAX_KMH


def decide_upgrade(kayak_found, row, level="the level"):
    """'insert' or 'skip', or an error. row is (min_value, max_value, reviewed_by) or None."""
    if not kayak_found:
        raise RuntimeError(f"The {ACTIVITY_SLUG!r} activity was not found. Nothing was changed. Check the activities table.")
    if row is None:
        return "insert"
    if _same(row):
        return "skip"
    raise RuntimeError(
        f"A {CONDITION_TYPE} rule for {ACTIVITY_SLUG} {level} already exists with different numbers "
        f"(min {row[0]!r}, max {row[1]!r}). Nothing was changed. Check it, then edit this migration."
    )


def decide_downgrade(row, level="the level"):
    """'delete' or 'skip', or an error if the rule has been reviewed."""
    if row is None or not _same(row):
        return "skip"
    if row[2]:
        raise RuntimeError(f"The {ACTIVITY_SLUG} {level} rule has been reviewed by {row[2]!r}. Nothing was changed. Reviewed work is not removed here.")
    return "delete"


def _params(level):
    return {"activity": ACTIVITY_SLUG, "level": level, "ctype": CONDITION_TYPE, "min": MIN_KMH, "max": MAX_KMH,
            "version": RULE_VERSION, "note": SOURCE_NOTE}


def _row(bind, level):
    row = bind.execute(sa.text(SELECT_SQL), {"activity": ACTIVITY_SLUG, "level": level, "ctype": CONDITION_TYPE}).first()
    return None if row is None else (row[0], row[1], row[2])


def upgrade():
    bind = op.get_bind()
    kayak = bind.execute(sa.text("SELECT 1 FROM activities WHERE slug = :slug"), {"slug": ACTIVITY_SLUG}).first() is not None
    todo = [lv for lv in LEVELS if decide_upgrade(kayak, _row(bind, lv), lv) == "insert"]   # decide all first
    for lv in todo:
        bind.execute(sa.text(INSERT_SQL), _params(lv))


def downgrade():
    bind = op.get_bind()
    todo = [lv for lv in LEVELS if decide_downgrade(_row(bind, lv), lv) == "delete"]
    for lv in todo:
        bind.execute(sa.text(DELETE_SQL), _params(lv))
