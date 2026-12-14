import importlib.util
import unittest
from pathlib import Path

from services import ratings
from services.conditions_rules import Rule
from services.levels import levels_for
from services.spot_config import activity_listed, public_config

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("e2a8c4f6b913")
LAYER = load("c4a9e17d3b68")
CFG = ratings.load_config()
KN = ratings.KMH_PER_KN


def rate(level, low_kn, high_kn, text="Fair"):
    lo, hi = M.RULES_KMH[level]
    rule = Rule(activity_slug="sup", level=level, condition_type="wind_speed_kmh", min_value=lo, max_value=hi)
    return ratings.rate_slot(kmh_low=low_kn * KN, kmh_high=high_kn * KN, text=text, rule=rule, cfg=CFG,
                             bands=ratings.bands_for(CFG, "sup", level))


class Activity(unittest.TestCase):
    def test_preview_only_with_the_original_four_levels(self):
        cfg = M.activity_target({"wind_dependent": True})
        self.assertEqual(cfg, {"wind_dependent": True, "conditions_preview": True})
        self.assertFalse(activity_listed(cfg, include_private=False))
        self.assertTrue(activity_listed(cfg, include_private=True))
        self.assertEqual([l["key"] for l in levels_for(cfg)], ["never_tried", "beginner", "intermediate", "advanced"])
        self.assertTrue(levels_for(cfg)[0]["learner"])                    # Never tried gets the learner card

    def test_stops_if_sup_is_public_or_has_its_own_levels(self):
        for cfg in ({"conditions_enabled": True}, {"levels": []}):
            with self.assertRaises(RuntimeError):
                M.activity_target(cfg)


class Rules(unittest.TestCase):
    def test_the_old_ceilings_are_the_first_versions_numbers(self):
        for level, (lo, hi) in LAYER.WIND_RULES["sup"].items():
            self.assertEqual(M.RULES_KMH[level], (float(lo), float(hi)))

    def test_guard(self):
        self.assertEqual(M.rule_plan("beginner", None), "insert")
        self.assertEqual(M.rule_plan("beginner", (0.0, 12.0)), "skip")
        with self.assertRaises(RuntimeError):
            M.rule_plan("beginner", (0.0, 15.0))

    def test_good_lines_are_80_percent_of_each_ceiling(self):
        self.assertEqual(ratings.validate_config(CFG), [])
        for level, (_lo, hi) in M.RULES_KMH.items():
            line = ratings.bands_for(CFG, "sup", level)["good_avg_below_kn"]
            self.assertAlmostEqual(line, round(0.8 * hi / KN, 1), places=1, msg=level)
            self.assertNotIn("too_light", ratings.bands_for(CFG, "sup", level))      # calm water is fine for a paddler

    def test_the_bands(self):
        self.assertEqual(rate("beginner", 0, 2)["band"], "good")
        self.assertEqual(rate("beginner", 5, 6)["band"], "marginal")         # average at or above 5.2 kn
        self.assertEqual(rate("beginner", 4, 6.5)["band"], "not_suitable")   # the high reaches 12 km/h
        self.assertEqual(rate("intermediate", 6, 9)["band"], "good")
        self.assertEqual(rate("intermediate", 6, 11)["band"], "not_suitable")
        self.assertEqual(rate("advanced", 12, 16)["band"], "good")
        self.assertEqual(rate("advanced", 15, 20)["band"], "marginal")
        self.assertEqual(rate("beginner", 0, 2, "Thundery Showers")["band"], "not_suitable")

    def test_plan_ahead_says_draft(self):
        self.assertIn("Draft wind values for testing", CFG["activity_notes"]["sup"])
        self.assertIn("Not reviewed by an instructor", CFG["activity_notes"]["sup"])


class Links(unittest.TestCase):
    def test_three_spots_unreviewed(self):
        self.assertEqual(set(M.SPOT_SLUGS), {"pasir-ris-beach-carpark-e", "sembawang-jalan-mempurong", "east-coast-carpark-f3"})
        self.assertEqual(public_config(M.LINK_CONFIG), {"review_status": "unreviewed"})

    def test_guard(self):
        self.assertEqual(M.link_plan(False, None), "insert")
        self.assertEqual(M.link_plan(True, {}), "update")
        self.assertEqual(M.link_plan(True, M.LINK_CONFIG), "skip")
        with self.assertRaises(RuntimeError):
            M.link_plan(True, {"note": "someone set this up"})

    def test_only_empty_placeholders_elsewhere_are_removed(self):
        links = [("sembawang-park", {}), ("marina-barrage", None), ("bedok-reservoir", {"note": "kept"}),
                 ("pasir-ris-beach-carpark-e", {})]
        self.assertEqual(M.placeholders(links), ["marina-barrage", "sembawang-park"])

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("e2a8c4f6b913", "d1f7b3c8e524"))


if __name__ == "__main__":
    unittest.main()
