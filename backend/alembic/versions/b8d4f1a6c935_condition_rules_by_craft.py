"""Wind reference ranges can be set per boat (craft)

Schema only. activity_condition_rules gets a craft column, empty by default. A rule with no craft is for any boat, which
is every rule today, so nothing about kayaking or windsurfing changes. A rule with a craft is for that boat only: sailing
uses it, because a Pico and a Laser have different limits at the same level (services/conditions_repo.py picks the
boat's rules, and falls back to the rules for any boat when a boat has none).

The old unique constraint (activity, level, condition type) is replaced by two unique indexes: one for the rules with no
boat, which keeps exactly the old rule for them, and one per boat for the rest. Two indexes, rather than one constraint
over the four columns, because an empty craft would otherwise never clash with another empty craft.

The downgrade puts the old constraint back and drops the column. It stops with an error, changing nothing, if any rule
is set for a boat, because those rows could not fit the old constraint.

Revision ID: b8d4f1a6c935
Revises: a7c3e5f9b214
"""
import sqlalchemy as sa
from alembic import op

revision = "b8d4f1a6c935"
down_revision = "a7c3e5f9b214"
branch_labels = None
depends_on = None

TABLE = "activity_condition_rules"
OLD_CONSTRAINT = "uq_activity_condition_rule"
ANY_CRAFT_INDEX = "uq_activity_condition_rule_any_craft"
CRAFT_INDEX = "uq_activity_condition_rule_craft"
KEY_COLUMNS = ["activity_id", "level", "condition_type"]
COUNT_BY_CRAFT_SQL = "SELECT count(*) FROM activity_condition_rules WHERE craft IS NOT NULL"


def upgrade():
    op.add_column(TABLE, sa.Column("craft", sa.String(20), nullable=True))
    op.drop_constraint(OLD_CONSTRAINT, TABLE, type_="unique")
    op.create_index(ANY_CRAFT_INDEX, TABLE, KEY_COLUMNS, unique=True, postgresql_where=sa.text("craft IS NULL"))
    op.create_index(CRAFT_INDEX, TABLE, KEY_COLUMNS + ["craft"], unique=True, postgresql_where=sa.text("craft IS NOT NULL"))


def check_downgrade(rules_by_craft: int) -> None:
    if rules_by_craft:
        raise RuntimeError(f"{rules_by_craft} rule(s) are set for a boat. Nothing was changed. Remove them first "
                           "(the sailing rules migration's downgrade does).")


def downgrade():
    check_downgrade(op.get_bind().execute(sa.text(COUNT_BY_CRAFT_SQL)).scalar() or 0)
    op.drop_index(CRAFT_INDEX, table_name=TABLE)
    op.drop_index(ANY_CRAFT_INDEX, table_name=TABLE)
    op.create_unique_constraint(OLD_CONSTRAINT, TABLE, KEY_COLUMNS)
    op.drop_column(TABLE, "craft")
