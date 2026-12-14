"""Draft wind reference ranges for sailing, per boat and level, for testing

Data only. Four wind_speed_kmh rules, one for each boat at Pasir Ris (Pico, Laser) and each certified level (Dinghy
Level 1, Dinghy Level 2). No certification is a learner level with no conditions, so it has no rule.

The numbers are the site owner's draft calibration values, "engineering assumptions, not published boat-specific
limits", given on 14 Dec 2026 for internal testing and instructor review. Their table used Beginner, Intermediate and
Advanced; Dinghy Level 1 takes the Beginner row and Dinghy Level 2 the Intermediate row. The Advanced row (Pico 6 to 13
kn, Laser 6 to 13 kn, ceiling 16 kn) waits for a grade above Level 2.

                     preferred average   ceiling (forecast high at or above it is Not suitable)
  Pico,  Level 1     4 to 8 kn           10 kn
  Pico,  Level 2     5 to 11 kn          14 kn
  Laser, Level 1     4 to 7 kn           10 kn
  Laser, Level 2     5 to 10 kn          13 kn

Each rule's minimum is the bottom of the preferred average (below it is Marginal, "too light", because a dinghy needs
wind) and its maximum is the ceiling. The top of the preferred average is the Good line, in
backend/config/condition_ratings.json (wind_bands.sailing), not here. Values are stored in km/h, as every rule is.

reviewed_by and reviewed_at stay empty, so the site shows them as provisional, and sailing is in preview only.

The upgrade checks every row first. It stops with an error, changing nothing, if sailing is missing or a rule for that
boat and level already exists with other numbers. A rule already as intended is left alone. The downgrade removes only
these exact, unreviewed rows, and stops with an error if one has been reviewed.

Revision ID: c9e5a2b7d416
Revises: b8d4f1a6c935
"""
import math

import sqlalchemy as sa
from alembic import op

revision = "c9e5a2b7d416"
down_revision = "b8d4f1a6c935"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "sailing"
CONDITION_TYPE = "wind_speed_kmh"
RULE_VERSION = "sailing-draft-1"
KMH_PER_KN = 1.852
SOURCE_NOTE = ("Site owner's draft calibration values, 14 Dec 2026, for internal testing. Not published limits and not "
               "reviewed by an instructor.")

# (craft, level): (preferred average minimum, Good line, ceiling), in knots
DRAFT_KN = {
    ("pico", "dinghy_1"): (4.0, 8.0, 10.0),
    ("pico", "dinghy_2"): (5.0, 11.0, 14.0),
    ("laser", "dinghy_1"): (4.0, 7.0, 10.0),
    ("laser", "dinghy_2"): (5.0, 10.0, 13.0),
}


def kmh(kn: float) -> float:
    """Knots to km/h, rounded DOWN to two places, as kayak's 11 knots is 20.37: a forecast of exactly the ceiling still
    reaches it, and a forecast of exactly the minimum is not too light."""
    return math.floor(kn * KMH_PER_KN * 100) / 100


ROWS = [{"craft": c, "level": l, "min": kmh(lo), "max": kmh(ceil)} for (c, l), (lo, _good, ceil) in DRAFT_KN.items()]

SELECT_ACTIVITY_SQL = "SELECT id FROM activities WHERE slug = :slug"
SELECT_SQL = (
    "SELECT min_value, max_value, reviewed_by FROM activity_condition_rules WHERE activity_id = :aid "
    "AND level = :level AND condition_type = :ctype AND craft = :craft"
)
INSERT_SQL = (
    "INSERT INTO activity_condition_rules (activity_id, level, condition_type, min_value, max_value, rule_version, source_note, craft) "
    "VALUES (:aid, :level, :ctype, :min, :max, :version, :note, :craft)"
)
DELETE_SQL = (
    "DELETE FROM activity_condition_rules WHERE activity_id = :aid AND level = :level AND condition_type = :ctype "
    "AND craft = :craft AND rule_version = :version AND reviewed_by IS NULL"
)


def decide(row, existing):
    """'insert' or 'skip' for one row, or an error if a rule for that boat and level has other numbers."""
    if existing is None:
        return "insert"
    if existing[0] == row["min"] and existing[1] == row["max"]:
        return "skip"
    raise RuntimeError(f"A {row['craft']} rule for {row['level']} already exists with other numbers: {existing[:2]!r}. "
                       "Nothing was changed. Check it, then edit this migration.")


def upgrade():
    bind = op.get_bind()
    act = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    if act is None:
        raise RuntimeError("The sailing activity was not found. Nothing was changed. Run a7c3e5f9b214 first.")
    plan = []
    for row in ROWS:
        found = bind.execute(sa.text(SELECT_SQL), {"aid": act[0], "level": row["level"], "ctype": CONDITION_TYPE, "craft": row["craft"]}).first()
        plan.append((row, decide(row, found)))
    for row, what in plan:
        if what == "insert":
            bind.execute(sa.text(INSERT_SQL), {"aid": act[0], "level": row["level"], "ctype": CONDITION_TYPE, "min": row["min"],
                                              "max": row["max"], "version": RULE_VERSION, "note": SOURCE_NOTE, "craft": row["craft"]})


def downgrade():
    bind = op.get_bind()
    act = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    if act is None:
        return
    for row in ROWS:
        found = bind.execute(sa.text(SELECT_SQL), {"aid": act[0], "level": row["level"], "ctype": CONDITION_TYPE, "craft": row["craft"]}).first()
        if found is not None and found[2]:
            raise RuntimeError(f"The {row['craft']} rule for {row['level']} has been reviewed. Nothing was changed.")
    for row in ROWS:
        bind.execute(sa.text(DELETE_SQL), {"aid": act[0], "level": row["level"], "ctype": CONDITION_TYPE, "craft": row["craft"], "version": RULE_VERSION})
