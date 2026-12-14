"""users: year of birth in place of date of birth, and a fixed list of gender values

Phase 2 asks for less: an optional year of birth (for age-range groups; others see only an age band) instead of a full
date of birth, and an optional gender from a fixed list (for women-only groups and a group's counts).

1. users.birth_year (smallint) is added and filled from date_of_birth's year, then date_of_birth is dropped.
2. Existing gender values are mapped to woman, man, non_binary or prefer_not_to_say (services/profile.py). A value it
   can't map stops the migration with an error, changing nothing, so a person can look at it.
3. Two checks: ck_users_gender (one of the four, or empty) and ck_users_birth_year (1900 to 2100). Being 18 or older is
   a separate confirmation at sign-up.

The downgrade drops the checks and puts back an empty date_of_birth. A year can't become a date, so it stops with an
error if any user has a year of birth, rather than inventing one.

Revision ID: b9c2e7d4f150
Revises: a4b8e2f6c357
"""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "b9c2e7d4f150"
down_revision = "a4b8e2f6c357"
branch_labels = None
depends_on = None


def _profile():
    path = Path(__file__).resolve().parents[2] / "services" / "profile.py"
    spec = importlib.util.spec_from_file_location("wsk_profile_for_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_P = _profile()
GENDERS = _P.GENDERS
GENDER_CHECK = "gender IS NULL OR gender IN (" + ", ".join(f"'{g}'" for g in GENDERS) + ")"
BIRTH_YEAR_CHECK = f"birth_year IS NULL OR birth_year BETWEEN {_P.BIRTH_YEAR_MIN} AND {_P.BIRTH_YEAR_MAX}"

SELECT_GENDERS_SQL = "SELECT DISTINCT gender FROM users WHERE gender IS NOT NULL"
UPDATE_GENDER_SQL = "UPDATE users SET gender = :new WHERE gender = :old"
CLEAR_GENDER_SQL = "UPDATE users SET gender = NULL WHERE gender = :old"
FILL_YEAR_SQL = ("UPDATE users SET birth_year = CAST(EXTRACT(YEAR FROM date_of_birth) AS smallint) "
                 "WHERE date_of_birth IS NOT NULL")
COUNT_YEARS_SQL = "SELECT count(*) FROM users WHERE birth_year IS NOT NULL"


def gender_plan(values):
    """{old: new} for each stored value that changes (new None = empty it). Raises if any value can't be mapped."""
    plan, unknown = {}, []
    for old in values:
        try:
            new = _P.normalise_gender(old)
        except ValueError:
            unknown.append(old)
            continue
        if new != old:
            plan[old] = new
    if unknown:
        raise RuntimeError(f"users.gender has values this migration can't map: {sorted(unknown)!r}. Nothing was changed.")
    return plan


def downgrade_allowed(users_with_year):
    if users_with_year:
        raise RuntimeError(f"{users_with_year} user(s) have a year of birth, which can't be turned back into a date. "
                           "Nothing was changed.")
    return True


def upgrade():
    bind = op.get_bind()
    plan = gender_plan([row[0] for row in bind.execute(sa.text(SELECT_GENDERS_SQL))])
    for old, new in plan.items():
        if new is None:
            bind.execute(sa.text(CLEAR_GENDER_SQL), {"old": old})
        else:
            bind.execute(sa.text(UPDATE_GENDER_SQL), {"old": old, "new": new})
    op.alter_column("users", "gender", type_=sa.String(20), existing_type=sa.String(50), existing_nullable=True)
    op.create_check_constraint("ck_users_gender", "users", GENDER_CHECK)

    op.add_column("users", sa.Column("birth_year", sa.SmallInteger(), nullable=True))
    bind.execute(sa.text(FILL_YEAR_SQL))
    op.drop_column("users", "date_of_birth")
    op.create_check_constraint("ck_users_birth_year", "users", BIRTH_YEAR_CHECK)


def downgrade():
    bind = op.get_bind()
    downgrade_allowed(bind.execute(sa.text(COUNT_YEARS_SQL)).scalar())
    op.drop_constraint("ck_users_birth_year", "users", type_="check")
    op.add_column("users", sa.Column("date_of_birth", sa.Date(), nullable=True))
    op.drop_column("users", "birth_year")
    op.drop_constraint("ck_users_gender", "users", type_="check")
    op.alter_column("users", "gender", type_=sa.String(50), existing_type=sa.String(20), existing_nullable=True)
