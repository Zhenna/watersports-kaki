import glob
import importlib.util
import os
import re
import unittest

from services.conditions_rules import Rule
from services.levels import EXTRA_KEYS, default_level, level_hint_for, levels_for
from services.ratings import KMH_PER_KN, bands_for, load_config, rate_slot
from services.spot_config import MAX_NOTE, public_config

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load(prefix, name):
    path = glob.glob(os.path.join(VERSIONS, f"{prefix}_*.py"))
    assert len(path) == 1, f"the {name} migration file was not found"
    spec = importlib.util.spec_from_file_location(name, path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load("a9d4c7e2b351", "no_cert_migration")
LV = load("e1b7c3a9d604", "kayak_levels_migration")
SPOT = load("a2d6f8b4c915", "pasir_ris_spot_migration")
RULES = load("c3a8d1f6b972", "kayak_rules_migration")
CFG = load_config()


class Levels(unittest.TestCase):
    def test_the_old_values_are_exactly_what_the_earlier_migrations_wrote(self):
        self.assertEqual(M.OLD_LEVELS, LV.LEVELS)
        self.assertEqual(M.OLD_SPOT_CONFIG, SPOT.SPOT_ACTIVITY_CONFIG)

    def test_the_first_level_is_no_certification_and_not_a_learner(self):
        got = levels_for({"levels": M.NEW_LEVELS})
        self.assertEqual(got[0], {"key": "no_cert", "label": "No certification", "learner": False})
        self.assertEqual([l["learner"] for l in got], [False, False, False, False])

    def test_the_keys_and_the_other_labels_are_unchanged(self):
        self.assertEqual(tuple(l["key"] for l in M.NEW_LEVELS), EXTRA_KEYS)
        self.assertEqual([l["label"] for l in M.NEW_LEVELS[1:]], ["1 Star", "2 Star", "3 Star and above"])

    def test_the_default_level_is_no_certification(self):
        self.assertEqual(default_level(levels_for({"levels": M.NEW_LEVELS})), "no_cert")

    def test_the_hint_is_valid_and_explains_open_and_closed_deck(self):
        self.assertEqual(level_hint_for({"level_hint": M.NEW_HINT}), M.NEW_HINT)
        for phrase in ("No certification", "open-deck", "Closed-deck", "1 Star"):
            self.assertIn(phrase, M.NEW_HINT)


class SpotSettings(unittest.TestCase):
    def test_the_note_is_gone_and_no_cert_now_sees_conditions(self):
        cfg = M.NEW_SPOT_CONFIG
        self.assertNotIn("note", cfg)
        self.assertEqual(cfg["conditions_levels"], ["no_cert", "star_1", "star_2", "star_3_plus"])

    def test_every_key_survives_the_server_whitelist(self):
        self.assertEqual(public_config(M.NEW_SPOT_CONFIG, list(EXTRA_KEYS)), M.NEW_SPOT_CONFIG)

    def test_nothing_is_claimed_beyond_what_is_known(self):
        for key in ("lessons_here", "self_launch"):
            self.assertNotIn(key, M.NEW_SPOT_CONFIG)
        self.assertEqual(M.NEW_SPOT_CONFIG["review_status"], "unreviewed")
        self.assertLessEqual(len(M.NEW_SPOT_CONFIG.get("note", "")), MAX_NOTE)

    def test_it_targets_the_renamed_spot(self):
        self.assertEqual(M.SPOT_SLUG, "pasir-ris-beach-carpark-e")


class TheRule(unittest.TestCase):
    def test_it_has_the_same_numbers_as_the_star_rules(self):
        self.assertEqual((M.MIN_KMH, M.MAX_KMH, M.RULE_VERSION, M.CONDITION_TYPE),
                         (RULES.MIN_KMH, RULES.MAX_KMH, RULES.RULE_VERSION, RULES.CONDITION_TYPE))
        self.assertEqual(M.RULE_LEVEL, "no_cert")
        self.assertAlmostEqual(M.MAX_KMH / KMH_PER_KN, 11.0, delta=0.01)

    def test_the_note_says_provisional_not_official_and_wind_only(self):
        n = M.SOURCE_NOTE
        for phrase in ("Provisional.", "not an official Singapore kayaking limit", "wind only", "Not reviewed"):
            self.assertIn(phrase, n)

    def test_nothing_is_marked_reviewed(self):
        self.assertNotIn("reviewed", M.INSERT_RULE_SQL)

    def test_the_numbers_give_the_agreed_bands_for_no_certification(self):
        rule = Rule("kayak", "no_cert", M.CONDITION_TYPE, M.MIN_KMH, M.MAX_KMH, M.RULE_VERSION)
        bands = bands_for(CFG, "kayak", "no_cert")
        def band(low, high):
            return rate_slot(kmh_low=low * KMH_PER_KN, kmh_high=high * KMH_PER_KN, text="Fair", rule=rule, cfg=CFG, bands=bands)["band"]
        self.assertEqual(band(2.7, 8.1), "good")
        self.assertEqual(band(5.2, 9.0), "marginal")          # average 7.1 kn, clear of the line
        self.assertEqual(band(2.0, 11.0), "not_suitable")


class Decisions(unittest.TestCase):
    OLD_CFG = {"wind_dependent": True, "levels": M.OLD_LEVELS}
    NEW_CFG = {"wind_dependent": True, "levels": M.NEW_LEVELS, "level_hint": M.NEW_HINT}

    def up(self, found, cfg):
        return M.decide_levels(found, cfg, M.OLD_LEVELS, M.NEW_LEVELS, None, M.NEW_HINT)

    def test_the_old_levels_are_updated_and_the_new_ones_left_alone(self):
        self.assertEqual(self.up(True, self.OLD_CFG), "update")
        self.assertEqual(self.up(True, self.NEW_CFG), "skip")

    def test_anything_else_stops_everything(self):
        for cfg in ({"levels": [{"key": "a", "label": "A"}]}, {"levels": M.NEW_LEVELS}, {"levels": M.OLD_LEVELS, "level_hint": "other"}, {}, None):
            with self.assertRaises(RuntimeError) as cm:
                self.up(True, cfg)
            self.assertIn("Nothing was changed", str(cm.exception))

    def test_a_missing_kayak_stops_everything(self):
        with self.assertRaises(RuntimeError):
            self.up(False, None)

    def test_the_downgrade_direction(self):
        self.assertEqual(M.decide_levels(True, self.NEW_CFG, M.NEW_LEVELS, M.OLD_LEVELS, M.NEW_HINT, None), "update")
        self.assertEqual(M.decide_levels(True, self.OLD_CFG, M.NEW_LEVELS, M.OLD_LEVELS, M.NEW_HINT, None), "skip")

    def test_the_spot_settings(self):
        old, new = M.OLD_SPOT_CONFIG, M.NEW_SPOT_CONFIG
        self.assertEqual(M.decide_link(True, old, old, new), "update")
        self.assertEqual(M.decide_link(True, new, old, new), "skip")
        self.assertEqual(M.decide_link(False, None, old, new), "skip")
        with self.assertRaises(RuntimeError):
            M.decide_link(True, {"note": "someone edited"}, old, new)

    def test_the_rule(self):
        self.assertEqual(M.decide_rule_upgrade(True, None), "insert")
        self.assertEqual(M.decide_rule_upgrade(True, (M.MIN_KMH, M.MAX_KMH, None)), "skip")
        with self.assertRaises(RuntimeError):
            M.decide_rule_upgrade(True, (0.0, 30.0, None))
        with self.assertRaises(RuntimeError):
            M.decide_rule_upgrade(False, None)
        self.assertEqual(M.decide_rule_downgrade((M.MIN_KMH, M.MAX_KMH, None)), "delete")
        self.assertEqual(M.decide_rule_downgrade(None), "skip")
        with self.assertRaises(RuntimeError):
            M.decide_rule_downgrade((M.MIN_KMH, M.MAX_KMH, "Coach"))


class Sql(unittest.TestCase):
    def test_levels_are_merged_not_replaced_and_the_hint_is_removed_by_key(self):
        self.assertIn("config || CAST(:patch AS jsonb)", M.UPDATE_LEVELS_SQL)
        self.assertIn("config - 'level_hint'", M.REMOVE_HINT_SQL)

    def test_it_never_enables_or_publishes_anything(self):
        text = open(glob.glob(os.path.join(VERSIONS, "a9d4c7e2b351_*.py"))[0]).read()
        self.assertNotIn("conditions_enabled", text.split("revision =")[1])
        self.assertNotRegex(text, r"(?i)is_public\s*=")

    def test_the_rule_delete_is_narrow(self):
        for part in ("level = :level", "condition_type = :ctype", "rule_version = :version", "reviewed_by IS NULL", "min_value = :min", "max_value = :max"):
            self.assertIn(part, M.DELETE_RULE_SQL)


class Chain(unittest.TestCase):
    def test_it_follows_the_east_coast_rename_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "f2c8a6e4d913")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"f2c8a6e4d913"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow f2c8a6e4d913")


if __name__ == "__main__":
    unittest.main()
