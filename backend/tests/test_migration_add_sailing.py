import importlib.util
import unittest
from pathlib import Path

from services.levels import KNOWN_KEYS, level_hint_for, levels_for
from services.spot_config import activity_listed, clean_crafts, public_config

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("a7c3e5f9b214")
KEYS = [l["key"] for l in M.LEVELS]


class Activity(unittest.TestCase):
    def test_the_levels_are_the_federation_grades_and_pass_the_level_checks(self):
        self.assertEqual(levels_for(M.ACTIVITY_CONFIG), [
            {"key": "no_cert", "label": "No certification", "learner": True},
            {"key": "dinghy_1", "label": "Dinghy Level 1", "learner": False},
            {"key": "dinghy_2", "label": "Dinghy Level 2", "learner": False}])
        for k in KEYS:
            self.assertIn(k, KNOWN_KEYS)

    def test_the_hint_reaches_the_page_whole_and_says_it_is_not_a_limit(self):
        self.assertEqual(level_hint_for(M.ACTIVITY_CONFIG), M.LEVEL_HINT)
        for text in ("10 knots", "Singapore Sailing Federation, 2021", "not a rental limit"):
            self.assertIn(text, M.LEVEL_HINT)

    def test_listed_in_preview_only(self):
        self.assertFalse(activity_listed(M.ACTIVITY_CONFIG, include_private=False))
        self.assertTrue(activity_listed(M.ACTIVITY_CONFIG, include_private=True))
        self.assertNotIn("conditions_enabled", M.ACTIVITY_CONFIG)
        self.assertIs(M.ACTIVITY_CONFIG["wind_dependent"], True)


class Link(unittest.TestCase):
    def test_pasir_ris_offers_pico_then_laser_unreviewed(self):
        self.assertEqual(M.SPOT_SLUG, "pasir-ris-beach-carpark-e")
        self.assertEqual(public_config(M.SPOT_ACTIVITY_CONFIG, KEYS),
                         {"crafts": [{"key": "pico", "label": "Pico"}, {"key": "laser", "label": "Laser"}], "review_status": "unreviewed"})

    def test_no_tide_switch_no_expedition_no_level_limit(self):
        for k in ("show_tide", "expedition", "conditions_levels"):
            self.assertNotIn(k, M.SPOT_ACTIVITY_CONFIG)


class Guards(unittest.TestCase):
    def test_activity(self):
        self.assertEqual(M.decide_activity(False, None, None), "insert")
        self.assertEqual(M.decide_activity(True, "Sailing", M.ACTIVITY_CONFIG), "skip")
        for name, cfg in (("Sailing", {}), ("Dinghy", M.ACTIVITY_CONFIG), ("Sailing", {**M.ACTIVITY_CONFIG, "conditions_enabled": True})):
            with self.assertRaises(RuntimeError):
                M.decide_activity(True, name, cfg)

    def test_link(self):
        self.assertEqual(M.decide_link(True, False, None), "insert")
        self.assertEqual(M.decide_link(True, True, M.SPOT_ACTIVITY_CONFIG), "skip")
        with self.assertRaises(RuntimeError):
            M.decide_link(False, False, None)
        with self.assertRaises(RuntimeError):
            M.decide_link(True, True, {"crafts": []})

    def test_downgrade(self):
        self.assertEqual(M.decide_downgrade(False, None, 0), "skip")
        self.assertEqual(M.decide_downgrade(True, M.ACTIVITY_CONFIG, 0), "delete")
        with self.assertRaises(RuntimeError):
            M.decide_downgrade(True, {**M.ACTIVITY_CONFIG, "conditions_enabled": True}, 0)
        with self.assertRaises(RuntimeError):
            M.decide_downgrade(True, M.ACTIVITY_CONFIG, 2)

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("a7c3e5f9b214", "f6b2d9a4c718"))


class Crafts(unittest.TestCase):
    def test_a_good_list_is_kept_tidied(self):
        self.assertEqual(clean_crafts([{"key": "pico", "label": "  Pico "}, {"key": "ilca_7", "label": "ILCA 7"}]),
                         [{"key": "pico", "label": "Pico"}, {"key": "ilca_7", "label": "ILCA 7"}])

    def test_any_fault_drops_the_whole_list(self):
        good = {"key": "pico", "label": "Pico"}
        for bad in (None, "pico", {}, [], [good] * 2, [good, "laser"], [good, {"key": "Laser", "label": "L"}],
                    [good, {"key": "laser"}], [good, {"key": "laser", "label": ""}], [good, {"key": "laser", "label": "x" * 31}],
                    [good, {"key": "laser", "label": "a\x07b"}], [{"key": f"b{i}", "label": "B"} for i in range(7)]):
            self.assertIsNone(clean_crafts(bad), repr(bad)[:60])
            self.assertNotIn("crafts", public_config({"crafts": bad}))


if __name__ == "__main__":
    unittest.main()
