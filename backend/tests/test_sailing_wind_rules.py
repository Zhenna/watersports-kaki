import importlib.util
import unittest
from pathlib import Path

from services import ratings
from services.spot_config import resolve_craft, rules_for_craft
from services.conditions_rules import Rule

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RULES = load("c9e5a2b7d416")
SCHEMA = load("b8d4f1a6c935")
KN = ratings.KMH_PER_KN
CFG = ratings.load_config()

# The site owner's table, 14 Dec 2026: (preferred average low, high, ceiling) in knots. Level 1 = Beginner, Level 2 = Intermediate.
TABLE = {
    ("pico", "dinghy_1"): (4, 8, 10), ("pico", "dinghy_2"): (5, 11, 14),
    ("laser", "dinghy_1"): (4, 7, 10), ("laser", "dinghy_2"): (5, 10, 13),
}


def rule(craft, level):
    row = next(r for r in RULES.ROWS if r["craft"] == craft and r["level"] == level)
    return Rule(activity_slug="sailing", level=level, condition_type="wind_speed_kmh", min_value=row["min"],
                max_value=row["max"], rule_version=RULES.RULE_VERSION, craft=craft)


def rate(craft, level, low_kn, high_kn, text="Fair"):
    r = rule(craft, level)
    return ratings.rate_slot(kmh_low=low_kn * KN, kmh_high=high_kn * KN, text=text, rule=r, cfg=CFG,
                             bands=ratings.bands_for(CFG, "sailing", level, r.craft))


class TheNumbers(unittest.TestCase):
    def test_the_migration_holds_exactly_the_table(self):
        self.assertEqual({k: tuple(int(x) for x in v) for k, v in RULES.DRAFT_KN.items()}, TABLE)
        for (craft, level), (lo, _good, ceil) in TABLE.items():
            r = rule(craft, level)
            self.assertAlmostEqual(r.min_value / KN, lo, places=2)
            self.assertAlmostEqual(r.max_value / KN, ceil, places=2)
            self.assertLessEqual(r.max_value, ceil * KN)          # rounded down: exactly the ceiling reaches it
            self.assertLessEqual(r.min_value, lo * KN)            # rounded down: exactly the minimum is not too light

    def test_the_good_line_in_the_ratings_config_is_the_top_of_the_preferred_average(self):
        self.assertEqual(ratings.validate_config(CFG), [])
        for (craft, level), (_lo, good, _ceil) in TABLE.items():
            self.assertEqual(ratings.bands_for(CFG, "sailing", level, craft), {"good_avg_below_kn": float(good), "too_light": True})

    def test_unreviewed_and_dated(self):
        self.assertEqual(RULES.RULE_VERSION, "sailing-draft-1")
        self.assertIn("Not published limits", RULES.SOURCE_NOTE)
        self.assertIn("not reviewed by an instructor", RULES.SOURCE_NOTE)


class TheBands(unittest.TestCase):
    def test_every_boat_and_level_through_the_real_rating(self):
        for (craft, level), (lo, good, ceil) in TABLE.items():
            name = f"{craft} {level}"
            self.assertEqual(rate(craft, level, lo - 2, lo - 1)["band"], "marginal", name)                 # too light
            self.assertEqual(rate(craft, level, lo - 2, lo - 1)["reason"], CFG["reasons"]["too_light"], name)
            self.assertEqual(rate(craft, level, lo, good - 0.5)["band"], "good", name)                     # in the preferred range
            self.assertEqual(rate(craft, level, lo, lo)["band"], "good", name)                             # exactly the minimum
            self.assertEqual(rate(craft, level, good, ceil - 0.5)["band"], "marginal", name)               # above the Good line
            self.assertEqual(rate(craft, level, good, ceil - 0.5)["reason"], CFG["reasons"]["moderate_wind"], name)
            self.assertEqual(rate(craft, level, good, ceil)["band"], "not_suitable", name)                 # the high reaches the ceiling
            self.assertEqual(rate(craft, level, lo, good, "Thundery Showers")["band"], "not_suitable", name)

    def test_the_boats_differ_where_the_table_does(self):
        # 7.5 kn average: Good in a Pico at Level 1 (line 8), Marginal in a Laser (line 7).
        self.assertEqual(rate("pico", "dinghy_1", 7, 8)["band"], "good")
        self.assertEqual(rate("laser", "dinghy_1", 7, 8)["band"], "marginal")
        # a 13 kn high: Marginal for a Pico at Level 2 (ceiling 14), Not suitable for a Laser (ceiling 13)
        self.assertEqual(rate("pico", "dinghy_2", 9, 13)["band"], "marginal")
        self.assertEqual(rate("laser", "dinghy_2", 9, 13)["band"], "not_suitable")

    def test_kayak_is_unchanged_light_wind_is_still_good_for_a_paddler(self):
        bands = ratings.bands_for(CFG, "kayak", "star_2")
        self.assertEqual(bands, {"good_avg_below_kn": 7.0})
        kayak = Rule(activity_slug="kayak", level="star_2", condition_type="wind_speed_kmh", min_value=0.0, max_value=20.37)
        self.assertEqual(ratings.rate_slot(kmh_low=0, kmh_high=2, text="Fair", rule=kayak, cfg=CFG, bands=bands)["band"], "good")


class PickingTheBoat(unittest.TestCase):
    CRAFTS = [{"key": "pico", "label": "Pico"}, {"key": "laser", "label": "Laser"}]

    def test_the_asked_boat_if_offered_else_the_first_else_none(self):
        self.assertEqual(resolve_craft("laser", self.CRAFTS), "laser")
        self.assertEqual(resolve_craft("opti", self.CRAFTS), "pico")
        self.assertEqual(resolve_craft(None, self.CRAFTS), "pico")
        self.assertIsNone(resolve_craft("laser", None))
        self.assertIsNone(resolve_craft("laser", []))

    def test_the_boats_rows_else_the_rows_for_any_boat(self):
        class R:
            def __init__(self, craft): self.craft = craft
        pico, laser, anyb = R("pico"), R("laser"), R(None)
        self.assertEqual(rules_for_craft([pico, laser, anyb], "laser"), [laser])
        self.assertEqual(rules_for_craft([pico, anyb], "laser"), [anyb])
        self.assertEqual(rules_for_craft([anyb], None), [anyb])
        self.assertEqual(rules_for_craft([pico, laser], None), [])


class Migrations(unittest.TestCase):
    def test_rules_guard(self):
        row = RULES.ROWS[0]
        self.assertEqual(RULES.decide(row, None), "insert")
        self.assertEqual(RULES.decide(row, (row["min"], row["max"], None)), "skip")
        with self.assertRaises(RuntimeError):
            RULES.decide(row, (row["min"], row["max"] + 1, None))

    def test_schema_downgrade_stops_while_rules_are_set_for_a_boat(self):
        SCHEMA.check_downgrade(0)
        with self.assertRaises(RuntimeError):
            SCHEMA.check_downgrade(4)

    def test_the_chain(self):
        self.assertEqual((SCHEMA.revision, SCHEMA.down_revision), ("b8d4f1a6c935", "a7c3e5f9b214"))
        self.assertEqual((RULES.revision, RULES.down_revision), ("c9e5a2b7d416", "b8d4f1a6c935"))


if __name__ == "__main__":
    unittest.main()


class TheOutlookBar(unittest.TestCase):
    """The Right now outlook bar needs a rated window. Sailing had none without limits; with them it gets one, and the
    window follows the boat."""

    def setUp(self):
        import tests.test_outlook as T
        self.T = T

    def build(self, craft, kn):
        T = self.T
        from services import outlook as o
        return o.build_outlook(now=T.at(8), met=T.met_from(kn), fetched_at=T.at(8) - __import__("datetime").timedelta(minutes=5),
                               thunder=None, nowcast=None, rules=[rule(craft, "dinghy_1")], activity_slug="sailing",
                               level="dinghy_1", publish=True, cfg=CFG)

    def test_a_rated_window_for_each_boat(self):
        kn = {h: 6.0 for h in range(9, 18)}
        for craft in ("pico", "laser"):
            out = self.build(craft, kn)
            self.assertTrue(out["available"], craft)
            self.assertIsNotNone(out["window"], f"{craft}: {out.get('window_reason')}")
            self.assertEqual(out["window"]["rating"]["band"], "good", craft)

    def test_the_same_wind_is_rated_differently_by_boat(self):
        kn = {h: 7.5 for h in range(9, 18)}                   # Good in a Pico at Level 1 (line 8), Marginal in a Laser (line 7)
        self.assertEqual(self.build("pico", kn)["window"]["rating"]["band"], "good")
        self.assertEqual(self.build("laser", kn)["window"]["rating"]["band"], "marginal")
