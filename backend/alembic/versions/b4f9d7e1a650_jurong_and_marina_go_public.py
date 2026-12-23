"""Jurong Lake Gardens (North Car Park) and Marina Reservoir (Bay East Car Park) go public, for kayaking

One switch per spot: is_public = true. Kayaking is already public, so the activity is not touched. Everything about
the spots stays as it is: their levels, their hidden tide (neither has one), and their water zones, which live in the
app (water-zones.js).

BEFORE YOU RUN IT. The development and production servers share one database, so this takes effect on the live API as
soon as it runs. The published app must already have both spots' water zones (app/water-zones.js in the landing repo),
or the public would see the spots without where to paddle.

It stops with an error, and changes nothing for either spot, if either spot is missing, if either is not linked to
kayaking, if the kayak activity is missing or not public (conditions_enabled is not true), or if either link would show
a tide (show_tide is not false). A spot that is already public is left alone.

The downgrade hides both again. It does not touch the kayak activity.

Revision ID: b4f9d7e1a650
Revises: a3e8c6d0f549
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "b4f9d7e1a650"
down_revision = "a3e8c6d0f549"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUGS = ("jurong-lake-gardens-north-car-park", "marina-reservoir-bay-east-car-park")

SELECT_ACTIVITY_SQL = "SELECT config FROM activities WHERE slug = :slug"
SELECT_SPOT_SQL = "SELECT is_public FROM spots WHERE slug = :slug"
SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
PUBLISH_SQL = "UPDATE spots SET is_public = true WHERE slug = :slug"
HIDE_SQL = "UPDATE spots SET is_public = false WHERE slug = :slug"


def _json(x):
    return json.loads(x) if isinstance(x, str) else x


def plan_spot(slug, activity_found, activity_config, spot_found, is_public, link_found, link_config):
    """'update' or 'skip' for one spot. Raises, and so changes nothing, if anything is not as expected."""
    if not spot_found:
        raise RuntimeError(f"The spot {slug!r} was not found. Nothing was changed. Run its own migration first.")
    if not activity_found:
        raise RuntimeError(f"The {ACTIVITY_SLUG!r} activity was not found. Nothing was changed. Check the activities table.")
    if not link_found:
        raise RuntimeError(f"The spot {slug!r} is not linked to {ACTIVITY_SLUG}. Nothing was changed.")
    cfg = activity_config if isinstance(activity_config, dict) else {}
    if cfg.get("conditions_enabled") is not True:
        raise RuntimeError(f"{ACTIVITY_SLUG} is not public (conditions_enabled is {cfg.get('conditions_enabled')!r}). "
                           "Nothing was changed. Making the spots public would not list them.")
    link = link_config if isinstance(link_config, dict) else {}
    if link.get("show_tide") is not False:
        raise RuntimeError(f"The spot {slug!r} would show a tide (show_tide is {link.get('show_tide')!r}). "
                           "Nothing was changed. A reservoir or lake has no tide.")
    return "skip" if is_public is True else "update"


def plan_upgrade(readings):
    """{slug: 'update' or 'skip'}, checking every spot before any is changed."""
    return {slug: plan_spot(slug, *readings[slug]) for slug in SPOT_SLUGS}


def plan_downgrade(spot_found, is_public):
    return "update" if spot_found and is_public is True else "skip"


def _read(bind, slug):
    a = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    s = bind.execute(sa.text(SELECT_SPOT_SQL), {"slug": slug}).first()
    link = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": slug, "activity": ACTIVITY_SLUG}).first()
    return (a is not None, _json(a[0]) if a is not None else None, s is not None, s[0] if s is not None else None,
            link is not None, _json(link[0]) if link is not None else None)


def upgrade():
    bind = op.get_bind()
    plan = plan_upgrade({slug: _read(bind, slug) for slug in SPOT_SLUGS})
    for slug in SPOT_SLUGS:
        if plan[slug] == "update":
            bind.execute(sa.text(PUBLISH_SQL), {"slug": slug})


def downgrade():
    bind = op.get_bind()
    for slug in SPOT_SLUGS:
        _af, _ac, spot_found, is_public, _lf, _lc = _read(bind, slug)
        if plan_downgrade(spot_found, is_public) == "update":
            bind.execute(sa.text(HIDE_SQL), {"slug": slug})
