import glob
import importlib.util
import os
import re
import unittest

from services.conditions_rules import Rule
from services.ratings import KMH_PER_KN, load_config, rate_slot

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load(prefix, name):
    path = glob.glob(os.path.join(VERSIONS, f"{prefix}_*.py"))
    assert len(path) == 1, f"the {name} migration file was not found"
    spec = importlib.util.spec_from_file_location(name, path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load("c3a8d1f6b972", "kayak_rules_migration")
LV = load("e1b7c3a9d604", "kayak_levels_migration")
CFG = load_config()
BANDS = CFG["wind_bands"]["kayak"]


class TheRule(unittest.TestCase):
    def test_the_ceiling_is_eleven_knots(self):
        self.assertAlmostEqual(M.MAX_KMH / KMH_PER_KN, 11.0, delta=0.01)
        self.assertEqual(M.MIN_KMH, 0.0)

    def test_the_levels_are_the_three_stars_and_never_the_learner_level(self):
        self.assertEqual(M.LEVELS, ["star_1", "star_2", "star_3_plus"])
        valid = {l["key"] for l in LV.LEVELS}
        for lv in M.LEVELS:
            self.assertIn(lv, valid)
        self.assertNotIn("no_cert", M.LEVELS)

    def test_the_condition_type_is_the_one_the_rules_engine_reads(self):
        self.assertEqual(M.CONDITION_TYPE, "wind_speed_kmh")
        self.assertEqual(M.ACTIVITY_SLUG, "kayak")

    def test_the_note_says_provisional_and_not_reviewed(self):
        self.assertTrue(M.SOURCE_NOTE.startswith("Provisional."))
        self.assertIn("Not reviewed", M.SOURCE_NOTE)

    def test_nothing_is_marked_reviewed(self):
        self.assertNotIn("reviewed", M.INSERT_SQL)
        self.assertEqual(M.RULE_VERSION, "draft-1")

    def test_it_only_writes_to_the_rules_table(self):
        for sql in (M.INSERT_SQL, M.DELETE_SQL):
            self.assertRegex(sql, r"activity_condition_rules")
            self.assertNotRegex(sql, r"(?i)\bUPDATE\b|\bTRUNCATE\b|\bDROP\b")
        self.assertTrue(M.INSERT_SQL.startswith("INSERT INTO activity_condition_rules"))
        self.assertTrue(M.DELETE_SQL.startswith("DELETE FROM activity_condition_rules"))

    def test_the_delete_is_narrow(self):
        for part in ("activity_id =", "level = :level", "condition_type = :ctype", "rule_version = :version",
                     "reviewed_by IS NULL", "min_value = :min", "max_value = :max"):
            self.assertIn(part, M.DELETE_SQL)


class WithTheRatings(unittest.TestCase):
    """The numbers in this migration, run through the rating."""
    RULE = Rule("kayak", "star_1", M.CONDITION_TYPE, M.MIN_KMH, M.MAX_KMH, M.RULE_VERSION)

    def rate(self, low_kn, high_kn):
        return rate_slot(kmh_low=low_kn * KMH_PER_KN, kmh_high=high_kn * KMH_PER_KN, text="Fair", rule=self.RULE, cfg=CFG, bands=BANDS)

    def test_the_worked_example_is_good(self):
        self.assertEqual(self.rate(2.7, 8.1)["band"], "good")

    def test_a_high_of_eleven_knots_is_not_suitable_and_just_under_is_not(self):
        self.assertEqual(self.rate(5.0, 11.0)["band"], "not_suitable")
        self.assertNotEqual(self.rate(5.0, 10.9)["band"], "not_suitable")

    def test_light_wind_is_never_penalised(self):
        self.assertEqual(self.rate(0.0, 1.0)["band"], "good")


class Decisions(unittest.TestCase):
    SAME = (M.MIN_KMH, M.MAX_KMH, None)

    def test_a_missing_rule_is_inserted(self):
        self.assertEqual(M.decide_upgrade(True, None), "insert")

    def test_a_rule_already_as_intended_is_left_alone(self):
        self.assertEqual(M.decide_upgrade(True, self.SAME), "skip")
        self.assertEqual(M.decide_upgrade(True, (M.MIN_KMH, M.MAX_KMH, "Coach")), "skip")

    def test_a_different_rule_stops_the_upgrade(self):
        for row in ((0.0, 30.0, None), (5.0, M.MAX_KMH, None), (None, None, None)):
            with self.assertRaises(RuntimeError) as cm:
                M.decide_upgrade(True, row, "star_2")
            self.assertIn("Nothing was changed", str(cm.exception))
            self.assertIn("star_2", str(cm.exception))

    def test_a_missing_kayak_stops_the_upgrade(self):
        with self.assertRaises(RuntimeError):
            M.decide_upgrade(False, None)

    def test_the_downgrade_removes_only_the_exact_unreviewed_rule(self):
        self.assertEqual(M.decide_downgrade(self.SAME), "delete")
        self.assertEqual(M.decide_downgrade(None), "skip")
        self.assertEqual(M.decide_downgrade((0.0, 30.0, None)), "skip")

    def test_the_downgrade_stops_for_a_reviewed_rule(self):
        with self.assertRaises(RuntimeError) as cm:
            M.decide_downgrade((M.MIN_KMH, M.MAX_KMH, "Coach"), "star_1")
        self.assertIn("Nothing was changed", str(cm.exception))


class Chain(unittest.TestCase):
    def test_it_follows_the_unlink_migration_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "b5c9e2f7a143")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"b5c9e2f7a143"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow b5c9e2f7a143")


if __name__ == "__main__":
    unittest.main()
