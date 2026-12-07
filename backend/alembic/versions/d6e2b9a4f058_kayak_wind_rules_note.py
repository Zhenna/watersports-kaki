"""Say on the kayak wind rules that they are not official limits, and that Good means wind only

Data only. It replaces the source_note of the three kayak wind rules (1 Star, 2 Star, 3 Star and above) with wording
that says these are a conservative wind screen and not an official Singapore kayaking limit, that Good refers to wind
only and not overall paddling safety, and that they should be revised once the outlet confirms its operational limits.
The numbers do not change.

The upgrade only replaces a note that is still exactly the one c3a8d1f6b972 wrote, on a rule nobody has reviewed. If a
rule is missing it is skipped. If a note has been edited, or a rule has been reviewed, it stops with an error and changes
nothing, so other work is never overwritten. The downgrade puts the earlier note back, on the same terms.

Revision ID: d6e2b9a4f058
Revises: c3a8d1f6b972
"""
import sqlalchemy as sa
from alembic import op

revision = "d6e2b9a4f058"
down_revision = "c3a8d1f6b972"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
CONDITION_TYPE = "wind_speed_kmh"
LEVELS = ["star_1", "star_2", "star_3_plus"]

OLD_NOTE = ("Provisional. Set by the site owner in Dec 2026 from a conservative screening table: a forecast high "
            "of 11 knots or more is not suitable for recreational kayaking. Not reviewed by an instructor or the outlet.")
NEW_NOTE = ("Provisional. Set by the site owner in Dec 2026 as a conservative wind screen, not an official Singapore "
            "kayaking limit: a forecast high of 11 knots or more is not suitable for recreational kayaking. Good refers "
            "to wind only, not overall paddling safety. Not reviewed by an instructor or the outlet. Revise once the "
            "outlet confirms its operational limits.")

SELECT_SQL = (
    "SELECT r.source_note, r.reviewed_by FROM activity_condition_rules r JOIN activities a ON a.id = r.activity_id "
    "WHERE a.slug = :activity AND r.level = :level AND r.condition_type = :ctype"
)
UPDATE_SQL = (
    "UPDATE activity_condition_rules SET source_note = :to_note "
    "WHERE activity_id = (SELECT id FROM activities WHERE slug = :activity) AND level = :level "
    "AND condition_type = :ctype AND source_note = :from_note AND reviewed_by IS NULL"
)


def decide(row, from_note, to_note, level="the level"):
    """'update' or 'skip', or an error. row is (source_note, reviewed_by) or None."""
    if row is None:
        return "skip"
    note, reviewed_by = row
    if note == to_note:
        return "skip"
    if reviewed_by:
        raise RuntimeError(f"The {ACTIVITY_SLUG} {level} rule has been reviewed by {reviewed_by!r}. Nothing was changed. Reviewed work is not edited here.")
    if note != from_note:
        raise RuntimeError(f"The note on the {ACTIVITY_SLUG} {level} rule is not the one expected. Nothing was changed. Check it, then edit this migration.")
    return "update"


def _row(bind, level):
    row = bind.execute(sa.text(SELECT_SQL), {"activity": ACTIVITY_SLUG, "level": level, "ctype": CONDITION_TYPE}).first()
    return None if row is None else (row[0], row[1])


def _apply(from_note, to_note):
    bind = op.get_bind()
    todo = [lv for lv in LEVELS if decide(_row(bind, lv), from_note, to_note, lv) == "update"]   # decide all first
    for lv in todo:
        bind.execute(sa.text(UPDATE_SQL), {"activity": ACTIVITY_SLUG, "level": lv, "ctype": CONDITION_TYPE,
                                           "from_note": from_note, "to_note": to_note})


def upgrade():
    _apply(OLD_NOTE, NEW_NOTE)


def downgrade():
    _apply(NEW_NOTE, OLD_NOTE)
