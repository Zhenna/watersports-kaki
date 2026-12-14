"""Add sailing, in preview only, at Pasir Ris Beach (Carpark E) with Pico and Laser

Data only. Three steps, each guarded:

1. A new activity, sailing ("Sailing"), with the Singapore Sailing Federation's dinghy grades as its levels:
   No certification (the learner level, shown the learner card instead of conditions), Dinghy Level 1 and Dinghy
   Level 2. SSF's ActiveSailing FAQ says Dinghy Level 1 lets a sailor rent or charter single-handed dinghies at its
   affiliate clubs, and its Level 2 course is the double-handed one. conditions_preview lists sailing in preview mode
   only (WSK_SHOW_PRIVATE_SPOTS=1 on a developer's machine). conditions_enabled is not set: that stays the one switch
   for going public, and it is a separate, later step. wind_dependent is true.

   level_hint quotes SSF's 2021 Level 1 assessment, which is sailed in winds of up to 10 knots, as a reference for
   skill. It is not a rental limit, and the line says so.

2. Pasir Ris Beach (Carpark E) is linked to sailing, with the two boats offered there, Pico first, and review_status
   unreviewed. The spot's launch point and shore sectors are not tied to one sport, so sailing shares kayaking's,
   still unreviewed.

3. Nothing else. There are no wind reference ranges for sailing yet, so the page shows the wind and says the
   assessment is unavailable, and Plan ahead does not rate. The ranges for each boat and level come later, once the
   outlet has given them. It never borrows another sport's numbers.

It does nothing for a step that is already as intended, and stops with an error, changing nothing, if sailing or the
link already exists in another form. The downgrade removes the link, then the activity, and stops if sailing has gone
public (conditions_enabled true) or has profiles of people attached.

Revision ID: a7c3e5f9b214
Revises: f6b2d9a4c718
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "a7c3e5f9b214"
down_revision = "f6b2d9a4c718"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "sailing"
ACTIVITY_NAME = "Sailing"
SPOT_SLUG = "pasir-ris-beach-carpark-e"

LEVELS = [
    {"key": "no_cert", "label": "No certification", "learner": True},
    {"key": "dinghy_1", "label": "Dinghy Level 1"},
    {"key": "dinghy_2", "label": "Dinghy Level 2"},
]
LEVEL_HINT = ("Dinghy Level 1 is assessed in winds of up to 10 knots (Singapore Sailing Federation, 2021). "
              "A reference for skill, not a rental limit.")
ACTIVITY_CONFIG = {"wind_dependent": True, "levels": LEVELS, "level_hint": LEVEL_HINT, "conditions_preview": True}

CRAFTS = [{"key": "pico", "label": "Pico"}, {"key": "laser", "label": "Laser"}]
SPOT_ACTIVITY_CONFIG = {"crafts": CRAFTS, "review_status": "unreviewed"}

SELECT_ACTIVITY_SQL = "SELECT name, config FROM activities WHERE slug = :slug"
INSERT_ACTIVITY_SQL = "INSERT INTO activities (slug, name, config) VALUES (:slug, :name, CAST(:config AS jsonb))"
DELETE_ACTIVITY_SQL = "DELETE FROM activities WHERE slug = :slug"
COUNT_PROFILES_SQL = (
    "SELECT count(*) FROM user_activity_profiles WHERE activity_id = (SELECT id FROM activities WHERE slug = :slug)"
)
SELECT_SPOT_SQL = "SELECT 1 FROM spots WHERE slug = :slug"
SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
INSERT_LINK_SQL = (
    "INSERT INTO spot_activities (spot_id, activity_id, config) "
    "SELECT s.id, a.id, CAST(:config AS jsonb) FROM spots s CROSS JOIN activities a "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
DELETE_LINK_SQL = (
    "DELETE FROM spot_activities WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) "
    "AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def _json(x):
    return json.loads(x) if isinstance(x, str) else x


def decide_activity(found, name, config):
    """'insert' or 'skip', or an error if sailing exists in another form."""
    if not found:
        return "insert"
    if name == ACTIVITY_NAME and config == ACTIVITY_CONFIG:
        return "skip"
    raise RuntimeError(f"A {ACTIVITY_SLUG!r} activity already exists, set up differently: {name!r} {config!r}. "
                       "Nothing was changed. Check it, then edit this migration.")


def decide_link(spot_found, link_found, config):
    """'insert' or 'skip', or an error if the spot is missing or the link exists in another form."""
    if not spot_found:
        raise RuntimeError(f"The spot {SPOT_SLUG!r} was not found. Nothing was changed.")
    if not link_found:
        return "insert"
    if config == SPOT_ACTIVITY_CONFIG:
        return "skip"
    raise RuntimeError(f"{SPOT_SLUG} is already linked to sailing, set up differently: {config!r}. Nothing was changed.")


def decide_downgrade(found, config, profiles):
    """'delete' or 'skip', or an error if sailing has gone public or people have profiles for it."""
    if not found:
        return "skip"
    if isinstance(config, dict) and config.get("conditions_enabled") is True:
        raise RuntimeError("Sailing is public (conditions_enabled is true). Nothing was changed. Hide it first.")
    if profiles:
        raise RuntimeError(f"{profiles} profile(s) are attached to sailing. Nothing was changed.")
    return "delete"


def upgrade():
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    act = decide_activity(row is not None, row[0] if row else None, _json(row[1]) if row else None)
    spot = bind.execute(sa.text(SELECT_SPOT_SQL), {"slug": SPOT_SLUG}).first()
    link = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first() if row else None
    lnk = decide_link(spot is not None, link is not None, _json(link[0]) if link else None)
    if act == "insert":
        bind.execute(sa.text(INSERT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG, "name": ACTIVITY_NAME, "config": json.dumps(ACTIVITY_CONFIG)})
    if lnk == "insert":
        bind.execute(sa.text(INSERT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(SPOT_ACTIVITY_CONFIG)})


def downgrade():
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    profiles = bind.execute(sa.text(COUNT_PROFILES_SQL), {"slug": ACTIVITY_SLUG}).scalar() if row else 0
    if decide_downgrade(row is not None, _json(row[1]) if row else None, profiles) == "delete":
        bind.execute(sa.text(DELETE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG})
        bind.execute(sa.text(DELETE_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG})
