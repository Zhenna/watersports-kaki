import copy
import glob
import importlib.util
import os
import re
import unittest

from services.expedition import clean_expedition
from services.levels import EXTRA_KEYS

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load(prefix, name):
    path = glob.glob(os.path.join(VERSIONS, f"{prefix}_*.py"))
    assert len(path) == 1, f"the {name} migration file was not found"
    spec = importlib.util.spec_from_file_location(name, path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load("e8b4a0d6f713", "turned_migration")
PREV = load("d7a3f9c1e582", "expedition_settings_migration")
FLAT = PREV.NEW_CONFIG


class Numbers(unittest.TestCase):
    def test_the_old_headings_are_what_the_previous_migration_wrote(self):
        legs = FLAT["expedition"]["routes"][0]["legs"]
        self.assertEqual({l["label"]: l["heading_deg"] for l in legs}, M.OLD_HEADINGS)
        self.assertEqual(FLAT["expedition"]["routes"][0]["slug"], M.ROUTE_SLUG)
        self.assertEqual((M.SPOT_SLUG, M.ACTIVITY_SLUG), (PREV.SPOT_SLUG, PREV.ACTIVITY_SLUG))

    def test_each_new_heading_is_the_old_one_turned_by_the_sea_bearing(self):
        for label, old in M.OLD_HEADINGS.items():
            self.assertEqual(M.NEW_HEADINGS[label], (old + M.SEA_BEARING) % 360, label)
        self.assertEqual(M.SEA_BEARING, 42)             # the launch's sea bearing, as the Wind direction card has it
        self.assertEqual(M.NEW_HEADINGS, {"A \u2192 B": 322, "B \u2192 C": 107, "C \u2192 A": 174})


class Change(unittest.TestCase):
    def test_it_turns_only_the_headings_and_adds_the_bearing(self):
        new = M.turned(FLAT)
        self.assertIsNotNone(new)
        r = new["expedition"]["routes"][0]
        self.assertEqual(r["sea_bearing_deg"], 42)
        self.assertEqual([l["heading_deg"] for l in r["legs"]], [322, 107, 174])
        back = copy.deepcopy(new)
        del back["expedition"]["routes"][0]["sea_bearing_deg"]
        for leg, old in zip(back["expedition"]["routes"][0]["legs"], M.OLD_HEADINGS.values()):
            leg["heading_deg"] = old
        self.assertEqual(back, FLAT)                      # nothing else moved

    def test_it_does_not_change_what_it_was_given(self):
        before = copy.deepcopy(FLAT)
        M.turned(FLAT)
        self.assertEqual(FLAT, before)

    def test_the_result_passes_the_cleaner_with_the_bearing_and_the_legs(self):
        cleaned = clean_expedition(M.turned(FLAT)["expedition"], list(EXTRA_KEYS))["routes"][0]
        self.assertEqual(cleaned["sea_bearing_deg"], 42.0)
        self.assertEqual([l["heading_deg"] for l in cleaned["legs"]], [322.0, 107.0, 174.0])

    def test_the_downgrade_is_the_exact_reverse(self):
        self.assertEqual(M.unturned(M.turned(FLAT)), FLAT)

    def test_settings_that_are_not_as_expected_are_refused_not_guessed(self):
        edited = copy.deepcopy(FLAT)
        edited["expedition"]["routes"][0]["legs"][0]["heading_deg"] = 281
        nolegs = copy.deepcopy(FLAT)
        del nolegs["expedition"]["routes"][0]["legs"]
        other = copy.deepcopy(FLAT)
        other["expedition"]["routes"][0]["slug"] = "somewhere-else"
        for cfg in (edited, nolegs, other, {}, {"expedition": {}}, {"expedition": {"routes": "x"}}, {"expedition": {"routes": [None, 5]}}):
            self.assertIsNone(M.turned(cfg), repr(cfg)[:60])
        self.assertIsNone(M.unturned(FLAT))               # not turned yet


class Decisions(unittest.TestCase):
    def test_flat_settings_are_updated_and_turned_ones_left_alone(self):
        self.assertEqual(M.decide(True, FLAT, M.turned, M._is_turned), "update")
        self.assertEqual(M.decide(True, M.turned(FLAT), M.turned, M._is_turned), "skip")

    def test_a_missing_spot_is_skipped(self):
        self.assertEqual(M.decide(False, None, M.turned, M._is_turned), "skip")

    def test_edited_settings_stop_everything(self):
        edited = copy.deepcopy(FLAT)
        edited["expedition"]["routes"][0]["legs"][1]["heading_deg"] = 99
        with self.assertRaises(RuntimeError) as cm:
            M.decide(True, edited, M.turned, M._is_turned)
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_the_downgrade_direction(self):
        self.assertEqual(M.decide(True, M.turned(FLAT), M.unturned, M._is_flat), "update")
        self.assertEqual(M.decide(True, FLAT, M.unturned, M._is_flat), "skip")


class Chain(unittest.TestCase):
    def test_it_follows_the_expedition_settings_migration_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "d7a3f9c1e582")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"d7a3f9c1e582"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow d7a3f9c1e582")

    def test_it_never_publishes_or_enables_anything(self):
        text = open(glob.glob(os.path.join(VERSIONS, "e8b4a0d6f713_*.py"))[0]).read()
        self.assertNotIn("conditions_enabled", text.split("revision =")[1])
        self.assertNotRegex(text, r"(?i)is_public\s*=")


if __name__ == "__main__":
    unittest.main()
