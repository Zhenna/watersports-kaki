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


M = load("f4c1b7d2a986")
D7 = load("d7a3f9c1e582")
E8 = load("e8b4a0d6f713")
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
    def test_the_expected_starting_settings_are_what_the_earlier_migrations_leave(self):
        self.assertEqual(E8.turned(D7.NEW_CONFIG), M.FROM_CONFIG)

    def test_the_first_route_is_unchanged(self):
        self.assertEqual(M.TO_CONFIG["expedition"]["routes"][0], M.FROM_CONFIG["expedition"]["routes"][0])


class Routes(unittest.TestCase):
    def setUp(self):
        self.cleaned = E.clean_expedition(M.TO_CONFIG["expedition"], KEYS)

    def test_four_routes_pass_the_page_cleaning_in_order(self):
        self.assertEqual([r["slug"] for r in self.cleaned["routes"]],
                         ["pulau-ubin-via-pulau-ketam", "pasir-ris-to-changi-beach", "pasir-ris-to-punggol-jetty", "pasir-ris-round-pulau-ubin"])
        self.assertLessEqual(len(self.cleaned["routes"]), E.MAX_ROUTES)

    def test_nothing_is_changed_besides_the_routes(self):
        self.assertEqual({k: v for k, v in M.TO_CONFIG["expedition"].items() if k != "routes"},
                         {k: v for k, v in M.FROM_CONFIG["expedition"].items() if k != "routes"})
        self.assertEqual({k: v for k, v in M.TO_CONFIG.items() if k != "expedition"}, {k: v for k, v in M.FROM_CONFIG.items() if k != "expedition"})

    def test_the_figures_are_as_given(self):
        got = {r["slug"]: (r["distance_km"], r["window_hours"], r["min_level"], r["min_paddlers"]) for r in self.cleaned["routes"]}
        self.assertEqual(got["pasir-ris-to-changi-beach"], (10.5, 5.0, "star_2", 3))
        self.assertEqual(got["pasir-ris-to-punggol-jetty"], (11.0, 5.0, "star_2", 3))
        self.assertEqual(got["pasir-ris-round-pulau-ubin"], (24.8, 8.0, "star_3_plus", 5))

    def test_every_new_route_says_it_is_unverified_and_illustrative(self):
        for r in self.cleaned["routes"]:
            self.assertEqual((r["status"], r["geometry"], r.get("sea_bearing_deg")), ("pending_operator_verification", "illustrative", 42.0), r["slug"])

    def test_the_legs_survive_cleaning_where_there_are_some_and_round_ubin_has_none(self):
        legs = {r["slug"]: r.get("legs") for r in self.cleaned["routes"]}
        self.assertEqual(len(legs["pasir-ris-to-changi-beach"]), 2)
        self.assertEqual(len(legs["pasir-ris-to-punggol-jetty"]), 4)
        self.assertIsNone(legs["pasir-ris-round-pulau-ubin"])

    def test_who_is_offered_what(self):
        n = lambda level: [r["slug"] for r in E.routes_for_level(self.cleaned, KEYS, level)]
        self.assertEqual(n("no_cert"), [])
        self.assertEqual(n("star_1"), [])
        self.assertEqual(len(n("star_2")), 3)
        self.assertNotIn("pasir-ris-round-pulau-ubin", n("star_2"))
        self.assertEqual(len(n("star_3_plus")), 4)


class Headings(unittest.TestCase):
    S = M.STOPS

    def check(self, route, pairs):
        legs = route["legs"]
        self.assertEqual(len(legs), len(pairs))
        for leg, (a, b) in zip(legs, pairs):
            want = bearing(self.S[a], self.S[b])
            self.assertLessEqual(gap(leg["heading_deg"], want), 1.0, f"{route['slug']} {leg['label']}: {leg['heading_deg']} vs {want:.1f}")

    def test_changi_legs_follow_the_stop_coordinates(self):
        self.check(M.CHANGI_BEACH, [("launch", "changi_beach"), ("changi_beach", "launch")])

    def test_punggol_legs_follow_the_stop_coordinates(self):
        self.check(M.PUNGGOL_JETTY, [("launch", "coney_island_jetty"), ("coney_island_jetty", "punggol_point"),
                                     ("punggol_point", "coney_island_jetty"), ("coney_island_jetty", "launch")])

    def test_the_straight_line_distances_agree_with_the_stated_ones(self):
        changi = 2 * km(self.S["launch"], self.S["changi_beach"])
        punggol = 2 * (km(self.S["launch"], self.S["coney_island_jetty"]) + km(self.S["coney_island_jetty"], self.S["punggol_point"]))
        self.assertAlmostEqual(changi, M.CHANGI_BEACH["distance_km"], delta=0.5)
        self.assertAlmostEqual(punggol, M.PUNGGOL_JETTY["distance_km"], delta=0.5)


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

    def test_downgrade_goes_back_exactly_and_only_removes_the_new_routes(self):
        self.assertEqual(M.decide(True, M.TO_CONFIG, M.TO_CONFIG, M.FROM_CONFIG), "update")
        left = [r["slug"] for r in M.TO_CONFIG["expedition"]["routes"] if r["slug"] not in M.NEW_SLUGS]
        self.assertEqual([r["slug"] for r in M.FROM_CONFIG["expedition"]["routes"]], left)

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("f4c1b7d2a986", "b3e7a1d9c452"))


if __name__ == "__main__":
    unittest.main()
