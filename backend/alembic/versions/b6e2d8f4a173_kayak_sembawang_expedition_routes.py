"""Add two kayak expedition routes at Sembawang (Jalan Mempurong)

Data only. The spot had no expedition settings (migration a9d3c7e1b524). This gives it two routes, for Stage 1:

  Round Pulau Seletar (loop)              9.8 km, allow 5 hours, 2 Star and above, at least 3 paddlers
  Sungei Khatib Bongsu (out and back)     9.3 km, allow 5 hours, 2 Star and above, at least 3 paddlers

Both fit inside a seven-hour rental window, and both are longer than the 8 km distance part of the 3 Star journey
requirement. The distances, planning times, levels and group sizes come from you and are provisional. Both routes are
marked pending operator verification with illustrative geometry, so the page says so.

Not yet confirmed: independent access to the Khatib Bongsu mangroves (guided trips run there; whether a group may paddle
in on its own is to be checked). Confirm it before anything matches people into sessions on this route. A route from
Sembawang to Punggol Jetty is deferred until longer rentals are available.

Stops (see STOPS below), as (latitude, longitude):
  launch              the spot's launch point, where the pier meets the shore (migration a9d3c7e1b524)
  pulau_seletar       the island (Wikipedia, 1 26 33 N, 103 51 45 E). It sits in a bay south-east of the launch.
  khatib_bongsu_mouth APPROXIMATE. Where Sungei Khatib Bongsu meets the channel on the mainland side of Pulau Seletar,
                      south-west of the island. Trip logs put it there; no surveyed point was found. Check it on a map.

Leg headings. Sungei Khatib Bongsu carries two legs, with true bearings worked out from the coordinates, rounded to the
degree: out along the coast to the river mouth and back. The paddle inside the river is sheltered by mangrove and has no
leg. The straight line to the mouth is about 2.6 km each way; the rest of the 9.3 km is inside the river. Round Pulau
Seletar has NO legs, as with Round Pulau Ubin at Pasir Ris: its path wraps an island, and a heading read off a sketch
could give a wrong head, tail or cross wind. Both routes carry sea_bearing_deg = 33, the launch's sea bearing, so their
pictures turn to the launch's shore.

Start times copy Pasir Ris (9am to 1pm, half-hour steps, 10am by default). Closing hours are left empty, so the page
gives no closing warning, until the outlet's hours are confirmed.

It only changes the settings if they are still exactly what a9d3c7e1b524 left (or already have this change). If the spot
or its link to kayak is missing it does nothing. If the settings have been edited it stops with an error and changes
nothing. The downgrade removes the expedition settings on the same terms.

Revision ID: b6e2d8f4a173
Revises: a9d3c7e1b524
"""
import copy
import json

import sqlalchemy as sa
from alembic import op

revision = "b6e2d8f4a173"
down_revision = "a9d3c7e1b524"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "sembawang-jalan-mempurong"

STOPS = {
    "launch": (1.459268, 103.844499),
    "pulau_seletar": (1.44255, 103.86259),
    "khatib_bongsu_mouth": (1.4390, 103.8555),
}

SEA_BEARING_DEG = 33

# The settings exactly as a9d3c7e1b524 left them.
BASE_CONFIG = {
    "conditions_levels": ["no_cert", "star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "review_status": "unreviewed",
    "show_tide": False,
}

# No legs: see the note at the top.
ROUND_PULAU_SELETAR = {
    "slug": "sembawang-round-pulau-seletar",
    "name": "Round Pulau Seletar (loop)",
    "distance_km": 9.8,
    "window_hours": 5,
    "min_paddlers": 3,
    "min_level": "star_2",
    "status": "pending_operator_verification",
    "geometry": "illustrative",
    "sea_bearing_deg": SEA_BEARING_DEG,
}

KHATIB_BONGSU = {
    "slug": "sembawang-sungei-khatib-bongsu",
    "name": "Sungei Khatib Bongsu (out and back)",
    "distance_km": 9.3,
    "window_hours": 5,
    "min_paddlers": 3,
    "min_level": "star_2",
    "status": "pending_operator_verification",
    "geometry": "illustrative",
    "legs": [
        {"label": "A → B", "name": "Out along the coast to the river", "heading_deg": 152},
        {"label": "B → A", "name": "Back along the coast", "heading_deg": 332},
    ],
    "sea_bearing_deg": SEA_BEARING_DEG,
}

ROUTES = [ROUND_PULAU_SELETAR, KHATIB_BONGSU]

EXPEDITION = {
    "routes": [copy.deepcopy(r) for r in ROUTES],
    "start": {"earliest": 9, "latest": 13, "step": 0.5, "default": 10},
    "closing_hours": [],
    "morning_ends_hour": 12,
}

FROM_CONFIG = copy.deepcopy(BASE_CONFIG)
TO_CONFIG = {**copy.deepcopy(BASE_CONFIG), "expedition": EXPEDITION}

SELECT_LINK_SQL = (
    "SELECT sa.config FROM spot_activities sa JOIN spots s ON s.id = sa.spot_id JOIN activities a ON a.id = sa.activity_id "
    "WHERE s.slug = :spot AND a.slug = :activity"
)
UPDATE_LINK_SQL = (
    "UPDATE spot_activities SET config = CAST(:config AS jsonb) "
    "WHERE spot_id = (SELECT id FROM spots WHERE slug = :spot) AND activity_id = (SELECT id FROM activities WHERE slug = :activity)"
)


def decide(found, config, from_config, to_config):
    """'update' or 'skip', or an error. A missing link (the spot is not in this database) is skipped."""
    if not found:
        return "skip"
    if config == to_config:
        return "skip"
    if config == from_config:
        return "update"
    raise RuntimeError(f"The kayak settings for {SPOT_SLUG} are not what this migration expects: {config!r}. Nothing was changed. Check them, then edit this migration.")


def _move(from_config, to_config):
    bind = op.get_bind()
    row = bind.execute(sa.text(SELECT_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG}).first()
    current = None
    if row is not None:
        current = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    if decide(row is not None, current, from_config, to_config) == "update":
        bind.execute(sa.text(UPDATE_LINK_SQL), {"spot": SPOT_SLUG, "activity": ACTIVITY_SLUG, "config": json.dumps(to_config)})


def upgrade():
    _move(FROM_CONFIG, TO_CONFIG)


def downgrade():
    _move(TO_CONFIG, FROM_CONFIG)
