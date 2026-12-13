"""Sembawang (Jalan Mempurong) goes public, for kayaking

One switch: the spot gets is_public = true. Kayaking is already public (b3e7a1d9c452 turned conditions_enabled on for
Pasir Ris), so the activity is not touched. Everything about the spot stays as it is: its levels, its hidden tide, its
unreviewed launch point and shore sectors (shown only where provisional guidance is on, and labelled as draft), and the
two expedition routes from b6e2d8f4a173, which keep their "pending operator verification" label.

BEFORE YOU RUN IT. The development and production servers share one database, so this takes effect on the live API as
soon as it runs. The deployed backend must already include b6e2d8f4a173's routes, and the published app must already
have their route maps (app/route-maps.js in the landing repo), or the public would see routes without pictures.

It stops with an error, and changes nothing, if the spot is missing, if it is not linked to kayaking, if the kayak
activity is missing or not public (conditions_enabled is not true), or if the spot has no expedition settings yet. It
does nothing if the spot is already public.

The downgrade hides the spot again. It does not touch the kayak activity, so Pasir Ris stays public.

Revision ID: c5f1a8e3d297
Revises: b6e2d8f4a173
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "c5f1a8e3d297"
down_revision = "b6e2d8f4a173"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "sembawang-jalan-mempurong"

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


def plan_upgrade(activity_found, activity_config, spot_found, is_public, link_found, link_config):
    """'update' or 'skip'. Raises, and so changes nothing, if anything is not as expected."""
    if not spot_found:
        raise RuntimeError(f"The spot {SPOT_SLUG!r} was not found. Nothing was changed. Check the spots table.")
    if not activity_found:
        raise RuntimeError(f"The {ACTIVITY_SLUG!r} activity was not found. Nothing was changed. Check the activities table.")
    if not link_found:
        raise RuntimeError(f"The spot {SPOT_SLUG!r} is not linked to {ACTIVITY_SLUG}. Nothing was changed.")
    cfg = activity_config if isinstance(activity_config, dict) else {}
    if cfg.get("conditions_enabled") is not True:
        raise RuntimeError(f"{ACTIVITY_SLUG} is not public (conditions_enabled is {cfg.get('conditions_enabled')!r}). "
                           "Nothing was changed. Making the spot public would not list it.")
    link = link_config if isinstance(link_config, dict) else {}
    if not isinstance(link.get("expedition"), dict):
        raise RuntimeError(f"The spot {SPOT_SLUG!r} has no expedition settings yet. Nothing was changed. Run b6e2d8f4a173 first.")
    return "skip" if is_public is True else "update"


def plan_downgrade(spot_found, is_public):
    return "update" if spot_found and is_public is True else "skip"


def _read(bind):
    a = bind.execute(sa.text(SELECT_ACTIVITY_SQL), {"slug": ACTIVITY_SLUG}).first()
    s = bind.execute(sa.text(SELECT_SPOT_SQL), {"slug": SPOT_SLUG}).first()
    link = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    return (a is not None, _json(a[0]) if a is not None else None, s is not None, s[0] if s is not None else None,
            link is not None, _json(link[0]) if link is not None else None)


def upgrade():
    bind = op.get_bind()
    if plan_upgrade(*_read(bind)) == "update":
        bind.execute(sa.text(PUBLISH_SQL), {"slug": SPOT_SLUG})


def downgrade():
    bind = op.get_bind()
    _af, _ac, spot_found, is_public, _lf, _lc = _read(bind)
    if plan_downgrade(spot_found, is_public) == "update":
        bind.execute(sa.text(HIDE_SQL), {"slug": SPOT_SLUG})
