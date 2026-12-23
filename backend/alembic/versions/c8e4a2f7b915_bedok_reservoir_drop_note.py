"""Bedok Reservoir (Car Park A): drop the kayak note, as other spots show none

Data only. The note duplicated what the Water zones card already says (no cert means a rented sit-on-top, inside the
no-cert zone), and no other spot shows a note box. The note key is removed from the spot's kayak settings, and only
while it is still exactly the text b7d2e9f4a6c1 wrote; anything else stops with an error and changes nothing.
review_status and the other keys are left alone. The downgrade puts the note back on the same terms.

Revision ID: c8e4a2f7b915
Revises: b7d2e9f4a6c1
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "c8e4a2f7b915"
down_revision = "b7d2e9f4a6c1"
branch_labels = None
depends_on = None

SLUG = "bedok-reservoir-car-park-a"
ACTIVITY_SLUG = "kayak"
NOTE = ("Without a certificate, paddle only a rented sit-on-top kayak, inside the no-cert zone. "
        "Rentals Wed to Sun, 9am to 6pm, closed on public holidays. From PUB's and the outlet's published rules (Dec 2026), "
        "not yet confirmed.")

SELECT_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :slug AND a.slug = :activity"
)
UPDATE_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :slug) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def without_note(config):
    """The settings with the note removed, None if there is no note, or an error if the note is not ours."""
    if not isinstance(config, dict) or "note" not in config:
        return None
    if config["note"] != NOTE:
        raise RuntimeError(f"The kayak note at {SLUG} has been changed since it was added. Nothing was changed.")
    return {k: v for k, v in config.items() if k != "note"}


def with_note(config):
    """The settings with the note back, None if a note is already there."""
    if not isinstance(config, dict) or "note" in config:
        return None
    return {**config, "note": NOTE}


def _apply(change):
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_SQL), {"slug": SLUG, "activity": ACTIVITY_SLUG}).first()
    if row is None:
        return
    config = row[0] if isinstance(row[0], dict) else json.loads(row[0] or "{}")
    new = change(config)
    if new is not None:
        bind.execute(sa.text(UPDATE_SQL), {"config": json.dumps(new), "slug": SLUG, "activity": ACTIVITY_SLUG})


def upgrade():
    _apply(without_note)


def downgrade():
    _apply(with_note)
