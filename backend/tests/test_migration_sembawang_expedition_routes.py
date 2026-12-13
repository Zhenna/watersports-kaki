import importlib.util
import math
import unittest
from pathlib import Path

from services import expedition as E

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("b6e2d8f4a173")
SPOT = load("a9d3c7e1b524")
KEYS = M.BASE_CONFIG["conditions_levels"]


def bearing(p, q):
    la1, lo1, la2, lo2 = map(math.radians, (*p, *q))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def km(p, q):
    la1, lo1, la2, lo2 = map(math.radians, (*p, *q))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def gap(a, b):
    return abs((a - b + 180) % 360 - 180)


class StartingPoint(unittest.TestCase):
    def test_the_expected_starting_settings_are_what_the_spot_migration_left(self):
        self.assertEqual(M.FROM_CONFIG, SPOT.SPOT_ACTIVITY_CONFIG)

    def test_same_spot_and_launch(self):
        self.assertEqual(M.SPOT_SLUG, SPOT.SLUG)
        self.assertEqual(M.STOPS["launch"], (SPOT.SPOT_LAT, SPOT.SPOT_LNG))
        self.assertEqual(M.SEA_BEARING_DEG, SPOT.SEA_BEARING_DEG)

    def test_nothing_is_changed_besides_adding_the_expedition(self):
        self.assertEqual({k: v for k, v in M.TO_CONFIG.items() if k != "expedition"}, M.FROM_CONFIG)
        self.assertNotIn("expedition", M.FROM_CONFIG)


class Routes(unittest.TestCase):
    def setUp(self):
        self.cleaned = E.clean_expedition(M.TO_CONFIG["expedition"], KEYS)

    def test_both_routes_pass_the_page_cleaning_in_order(self):
        self.assertIsNotNone(self.cleaned)
        self.assertEqual([r["slug"] for r in self.cleaned["routes"]],
                         ["sembawang-round-pulau-seletar", "sembawang-sungei-khatib-bongsu"])

    def test_the_slugs_differ_from_the_pasir_ris_ones(self):
        pasir = load("f4c1b7d2a986").TO_CONFIG["expedition"]["routes"]
        self.assertFalse({r["slug"] for r in pasir} & {r["slug"] for r in M.ROUTES})

    def test_the_figures_are_as_given(self):
        got = {r["slug"]: (r["distance_km"], r["window_hours"], r["min_level"], r["min_paddlers"]) for r in self.cleaned["routes"]}
        self.assertEqual(got["sembawang-round-pulau-seletar"], (9.8, 5.0, "star_2", 3))
        self.assertEqual(got["sembawang-sungei-khatib-bongsu"], (9.3, 5.0, "star_2", 3))

    def test_both_are_longer_than_the_3_star_journey_distance(self):
        for r in self.cleaned["routes"]:
            self.assertGreater(r["distance_km"], 8.0, r["slug"])

    def test_every_route_says_it_is_unverified_and_illustrative(self):
        for r in self.cleaned["routes"]:
            self.assertEqual((r["status"], r["geometry"], r.get("sea_bearing_deg")), ("pending_operator_verification", "illustrative", 33.0), r["slug"])

    def test_khatib_bongsu_keeps_its_legs_and_the_loop_has_none(self):
        legs = {r["slug"]: r.get("legs") for r in self.cleaned["routes"]}
        self.assertEqual(len(legs["sembawang-sungei-khatib-bongsu"]), 2)
        self.assertIsNone(legs["sembawang-round-pulau-seletar"])

    def test_start_times_and_no_closing_hours(self):
        self.assertEqual(self.cleaned["start"], {"earliest": 9.0, "latest": 13.0, "step": 0.5, "default": 10.0})
        self.assertEqual(self.cleaned["closing_hours"], [])

    def test_who_is_offered_what(self):
        n = lambda level: [r["slug"] for r in E.routes_for_level(self.cleaned, KEYS, level)]
        self.assertEqual(n("no_cert"), [])
        self.assertEqual(n("star_1"), [])
        self.assertEqual(len(n("star_2")), 2)
        self.assertEqual(len(n("star_3_plus")), 2)


class Headings(unittest.TestCase):
    S = M.STOPS

    def test_khatib_bongsu_legs_follow_the_stop_coordinates(self):
        legs = M.KHATIB_BONGSU["legs"]
        pairs = [("launch", "khatib_bongsu_mouth"), ("khatib_bongsu_mouth", "launch")]
        self.assertEqual(len(legs), len(pairs))
        for leg, (a, b) in zip(legs, pairs):
            want = bearing(self.S[a], self.S[b])
            self.assertLessEqual(gap(leg["heading_deg"], want), 1.0, f"{leg['label']}: {leg['heading_deg']} vs {want:.1f}")

    def test_the_stops_sit_where_the_routes_say(self):
        # Pulau Seletar lies south-east of the launch, and the river mouth south-west of the island.
        self.assertLessEqual(gap(bearing(self.S["launch"], self.S["pulau_seletar"]), 133), 5)
        self.assertLessEqual(gap(bearing(self.S["pulau_seletar"], self.S["khatib_bongsu_mouth"]), 243), 30)

    def test_the_stated_distances_leave_room_for_the_island_and_the_river(self):
        to_island = 2 * km(self.S["launch"], self.S["pulau_seletar"])
        to_mouth = 2 * km(self.S["launch"], self.S["khatib_bongsu_mouth"])
        # the straight lines are only part of each route: the rest goes round the island, or up the river
        self.assertTrue(0.5 * M.ROUND_PULAU_SELETAR["distance_km"] <= to_island <= M.ROUND_PULAU_SELETAR["distance_km"], to_island)
        self.assertTrue(0.5 * M.KHATIB_BONGSU["distance_km"] <= to_mouth <= M.KHATIB_BONGSU["distance_km"], to_mouth)


class Guard(unittest.TestCase):
    def test_updates_only_from_the_expected_settings(self):
        self.assertEqual(M.decide(True, M.FROM_CONFIG, M.FROM_CONFIG, M.TO_CONFIG), "update")

    def test_skips_when_the_routes_are_already_there_or_the_spot_is_missing(self):
        self.assertEqual(M.decide(True, M.TO_CONFIG, M.FROM_CONFIG, M.TO_CONFIG), "skip")
        self.assertEqual(M.decide(False, None, M.FROM_CONFIG, M.TO_CONFIG), "skip")

    def test_stops_with_an_error_when_the_settings_were_edited(self):
        edited = {**M.FROM_CONFIG, "show_tide": True}
        with self.assertRaises(RuntimeError):
            M.decide(True, edited, M.FROM_CONFIG, M.TO_CONFIG)

    def test_downgrade_goes_back_exactly(self):
        self.assertEqual(M.decide(True, M.TO_CONFIG, M.TO_CONFIG, M.FROM_CONFIG), "update")

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("b6e2d8f4a173", "a9d3c7e1b524"))


if __name__ == "__main__":
    unittest.main()
