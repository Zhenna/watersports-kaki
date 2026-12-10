"""Add three more kayak expedition routes at Pasir Ris Beach (Carpark E)

Data only. The spot already offers one route, Pulau Ubin via Pulau Ketam. This adds three, for four in all:

  Changi Beach (out and back)             10.5 km, allow 5 hours, 2 Star and above, at least 3 paddlers
  Punggol Jetty via Coney Island          11.0 km, allow 5 hours, 2 Star and above, at least 3 paddlers
    (out and back)
  Round Pulau Ubin (loop)                 24.8 km, allow 8 hours, 3 Star and above, at least 5 paddlers

Every new route is marked pending operator verification with illustrative geometry, so the page says so. The
distances come from the schematics you supplied, which cite community GPS tracks for the last two, and the
planning times, levels and group sizes come from you. None of it is confirmed with the outlet.

Leg headings. The two out-and-back routes carry legs, with true bearings worked out from the coordinates of their
stops (see STOPS below), rounded to the degree. The straight-line distances agree with the stated ones (Changi
5.17 km each way against 10.5 km; Punggol 5.49 km each way against 11.0 km), so the legs follow the real
directions and not the schematics. The headings are the main direction of each leg: the paddled line follows
the coast and bends. Round Pulau Ubin has NO legs yet. Its path wraps an island, and a heading read off a
schematic could give a wrong head, tail or cross wind, so it is left out until there is a real track or waypoints.
The page then shows the route without its wind-by-leg section. All routes carry sea_bearing_deg = 42, the same as
the first route, so their pictures turn to the launch's shore.

It only changes the settings if they are still exactly what e8b4a0d6f713 left (or already have this change). If
the spot or its settings are missing it does nothing. If they have been edited it stops with an error and changes
nothing. The downgrade removes the three routes on the same terms.

Revision ID: f4c1b7d2a986
Revises: b3e7a1d9c452
"""
import copy
import json

import sqlalchemy as sa
from alembic import op

revision = "f4c1b7d2a986"
down_revision = "b3e7a1d9c452"
branch_labels = None
depends_on = None

ACTIVITY_SLUG = "kayak"
SPOT_SLUG = "pasir-ris-beach-carpark-e"

# Where each stop is, as (latitude, longitude). The tests work the headings out from these.
#   launch              the spot's launch point (migration a2d6f8b4c915)
#   changi_beach        Changi Beach Park, west part (Sygic point of interest). Approximate: other sources put the park
#                       a little further east, and MPA notices show working and restricted areas off Changi Point.
#   coney_island_jetty  the new jetty at the east end of Coney Island (MPA PMN 106 of 2024, middle of the three points)
#   punggol_point       Punggol Point Park, beside Punggol Jetty (Wikipedia)
STOPS = {
    "launch": (1.385721, 103.944589),
    "changi_beach": (1.39147, 103.99073),
    "coney_island_jetty": (1.4053, 103.9307),
    "punggol_point": (1.421139, 103.910833),
}

BASE_CONFIG = {
    "conditions_levels": ["no_cert", "star_1", "star_2", "star_3_plus"],
    "equipment_rental": True,
    "review_status": "unreviewed",
    "show_tide": False,
}

# The first route, exactly as e8b4a0d6f713 left it.
UBIN_VIA_KETAM = {
    "slug": "pulau-ubin-via-pulau-ketam",
    "name": "Pulau Ubin via Pulau Ketam",
    "distance_km": 11.1,
    "window_hours": 5,
    "min_paddlers": 3,
    "min_level": "star_2",
    "status": "pending_operator_verification",
    "geometry": "illustrative",
    "legs": [
        {"label": "A \u2192 B", "name": "Outbound crossing", "heading_deg": 322},
        {"label": "B \u2192 C", "name": "Island sector", "heading_deg": 107},
        {"label": "C \u2192 A", "name": "Return crossing", "heading_deg": 174},
    ],
    "sea_bearing_deg": 42,
}

CHANGI_BEACH = {
    "slug": "pasir-ris-to-changi-beach",
    "name": "Changi Beach (out and back)",
    "distance_km": 10.5,
    "window_hours": 5,
    "min_paddlers": 3,
    "min_level": "star_2",
    "status": "pending_operator_verification",
    "geometry": "illustrative",
    "legs": [
        {"label": "A \u2192 B", "name": "Outbound along the coast", "heading_deg": 83},
        {"label": "B \u2192 A", "name": "Return along the coast", "heading_deg": 263},
    ],
    "sea_bearing_deg": 42,
}

PUNGGOL_JETTY = {
    "slug": "pasir-ris-to-punggol-jetty",
    "name": "Punggol Jetty via Coney Island (out and back)",
    "distance_km": 11.0,
    "window_hours": 5,
    "min_paddlers": 3,
    "min_level": "star_2",
    "status": "pending_operator_verification",
    "geometry": "illustrative",
    "legs": [
        {"label": "A \u2192 B", "name": "Outbound to Coney Island", "heading_deg": 325},
        {"label": "B \u2192 C", "name": "Coney Island to Punggol Jetty", "heading_deg": 309},
        {"label": "C \u2192 B", "name": "Back to Coney Island", "heading_deg": 129},
        {"label": "B \u2192 A", "name": "Return to the launch", "heading_deg": 145},
    ],
    "sea_bearing_deg": 42,
}

# No legs: see the note at the top.
ROUND_PULAU_UBIN = {
    "slug": "pasir-ris-round-pulau-ubin",
    "name": "Round Pulau Ubin (loop)",
    "distance_km": 24.8,
    "window_hours": 8,
    "min_paddlers": 5,
    "min_level": "star_3_plus",
    "status": "pending_operator_verification",
    "geometry": "illustrative",
    "sea_bearing_deg": 42,
}

NEW_ROUTES = [CHANGI_BEACH, PUNGGOL_JETTY, ROUND_PULAU_UBIN]
NEW_SLUGS = [r["slug"] for r in NEW_ROUTES]

_REST = {
    "start": {"earliest": 9, "latest": 13, "step": 0.5, "default": 10},
    "closing_hours": [16, 17],
    "morning_ends_hour": 12,
}
FROM_CONFIG = {**BASE_CONFIG, "expedition": {"routes": [copy.deepcopy(UBIN_VIA_KETAM)], **copy.deepcopy(_REST)}}
TO_CONFIG = {**BASE_CONFIG, "expedition": {"routes": [copy.deepcopy(r) for r in [UBIN_VIA_KETAM, *NEW_ROUTES]], **copy.deepcopy(_REST)}}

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
