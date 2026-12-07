import glob
import importlib.util
import os
import re
import unittest

from services.expedition import clean_expedition
from services.levels import EXTRA_KEYS
from services.spot_config import public_config

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load(prefix, name):
    path = glob.glob(os.path.join(VERSIONS, f"{prefix}_*.py"))
    assert len(path) == 1, f"the {name} migration file was not found"
    spec = importlib.util.spec_from_file_location(name, path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load("d7a3f9c1e582", "expedition_settings_migration")
HT = load("c4f8a2d6e913", "hide_tide_migration")


class Settings(unittest.TestCase):
    def test_the_starting_point_is_exactly_what_the_previous_migration_left(self):
        self.assertEqual(M.BASE_CONFIG, HT.HIDDEN_CONFIG)
        self.assertEqual((M.SPOT_SLUG, M.ACTIVITY_SLUG), (HT.SPOT_SLUG, HT.ACTIVITY_SLUG))

    def test_the_only_difference_is_the_expedition_block(self):
        self.assertEqual({k: v for k, v in M.NEW_CONFIG.items() if k != "expedition"}, M.BASE_CONFIG)
        self.assertIn("expedition", M.NEW_CONFIG)

    def test_the_block_passes_the_cleaner_whole_and_reaches_the_page(self):
        cleaned = clean_expedition(M.EXPEDITION, list(EXTRA_KEYS))
        self.assertIsNotNone(cleaned)
        self.assertEqual(public_config(M.NEW_CONFIG, list(EXTRA_KEYS))["expedition"], cleaned)

    def test_what_it_says_is_what_was_decided(self):
        r = M.EXPEDITION["routes"][0]
        self.assertEqual((r["name"], r["distance_km"], r["window_hours"], r["min_paddlers"], r["min_level"]), ("Pulau Ubin via Pulau Ketam", 11.1, 5, 3, "star_2"))
        self.assertEqual((r["status"], r["geometry"]), ("pending_operator_verification", "illustrative"))
        self.assertEqual(M.EXPEDITION["start"], {"earliest": 9, "latest": 13, "step": 0.5, "default": 10})
        self.assertEqual(M.EXPEDITION["closing_hours"], [16, 17])
        self.assertEqual(M.EXPEDITION["morning_ends_hour"], 12)

    def test_every_leg_survives_the_cleaner(self):
        cleaned = clean_expedition(M.EXPEDITION, list(EXTRA_KEYS))["routes"][0]
        self.assertEqual(len(cleaned["legs"]), 3)

    def test_nothing_is_claimed_as_verified(self):
        r = clean_expedition(M.EXPEDITION, list(EXTRA_KEYS))["routes"][0]
        self.assertNotEqual(r["status"], "verified")
        self.assertNotEqual(r["geometry"], "verified")


class Decisions(unittest.TestCase):
    def test_the_base_settings_are_updated_and_the_new_ones_left_alone(self):
        self.assertEqual(M.decide(True, M.BASE_CONFIG, M.BASE_CONFIG, M.NEW_CONFIG), "update")
        self.assertEqual(M.decide(True, M.NEW_CONFIG, M.BASE_CONFIG, M.NEW_CONFIG), "skip")

    def test_a_missing_link_is_skipped(self):
        self.assertEqual(M.decide(False, None, M.BASE_CONFIG, M.NEW_CONFIG), "skip")

    def test_edited_settings_stop_everything(self):
        for cfg in ({**M.BASE_CONFIG, "note": "x"}, {**M.NEW_CONFIG, "expedition": {}}, {}, None, {"show_tide": False}):
            with self.assertRaises(RuntimeError) as cm:
                M.decide(True, cfg, M.BASE_CONFIG, M.NEW_CONFIG)
            self.assertIn("Nothing was changed", str(cm.exception))

    def test_the_downgrade_direction(self):
        self.assertEqual(M.decide(True, M.NEW_CONFIG, M.NEW_CONFIG, M.BASE_CONFIG), "update")
        self.assertEqual(M.decide(True, M.BASE_CONFIG, M.NEW_CONFIG, M.BASE_CONFIG), "skip")


class Sql(unittest.TestCase):
    def test_it_writes_one_link_only_and_never_publishes(self):
        self.assertEqual(set(re.findall(r"UPDATE (\w+)", M.UPDATE_LINK_SQL)), {"spot_activities"})
        text = open(glob.glob(os.path.join(VERSIONS, "d7a3f9c1e582_*.py"))[0]).read()
        self.assertNotIn("conditions_enabled", text.split("revision =")[1])
        self.assertNotRegex(text, r"(?i)is_public\s*=")


class Chain(unittest.TestCase):
    def test_it_follows_the_hide_tide_migration_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "c4f8a2d6e913")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"c4f8a2d6e913"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow c4f8a2d6e913")


if __name__ == "__main__":
    unittest.main()
