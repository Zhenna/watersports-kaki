import glob
import importlib.util
import os
import re
import unittest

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


M = load("c4f8a2d6e913", "hide_tide_migration")
NC = load("a9d4c7e2b351", "no_cert_migration")


class Settings(unittest.TestCase):
    def test_the_starting_point_is_exactly_what_the_previous_migration_left(self):
        self.assertEqual(M.BASE_CONFIG, NC.NEW_SPOT_CONFIG)
        self.assertEqual(M.SPOT_SLUG, NC.SPOT_SLUG)
        self.assertEqual(M.ACTIVITY_SLUG, NC.ACTIVITY_SLUG)

    def test_the_only_difference_is_show_tide_false(self):
        self.assertEqual({k: v for k, v in M.HIDDEN_CONFIG.items() if k != "show_tide"}, M.BASE_CONFIG)
        self.assertIs(M.HIDDEN_CONFIG["show_tide"], False)

    def test_every_key_survives_the_server_whitelist(self):
        self.assertEqual(public_config(M.HIDDEN_CONFIG, list(EXTRA_KEYS)), M.HIDDEN_CONFIG)


class Decisions(unittest.TestCase):
    def test_the_base_settings_are_updated_and_the_hidden_ones_left_alone(self):
        self.assertEqual(M.decide(True, M.BASE_CONFIG, M.BASE_CONFIG, M.HIDDEN_CONFIG), "update")
        self.assertEqual(M.decide(True, M.HIDDEN_CONFIG, M.BASE_CONFIG, M.HIDDEN_CONFIG), "skip")

    def test_a_missing_spot_or_link_is_skipped(self):
        self.assertEqual(M.decide(False, None, M.BASE_CONFIG, M.HIDDEN_CONFIG), "skip")

    def test_edited_settings_stop_everything(self):
        for cfg in ({**M.BASE_CONFIG, "note": "someone wrote this"}, {"equipment_rental": True}, {}, None, {**M.HIDDEN_CONFIG, "show_tide": True}):
            with self.assertRaises(RuntimeError) as cm:
                M.decide(True, cfg, M.BASE_CONFIG, M.HIDDEN_CONFIG)
            self.assertIn("Nothing was changed", str(cm.exception))

    def test_the_downgrade_direction(self):
        self.assertEqual(M.decide(True, M.HIDDEN_CONFIG, M.HIDDEN_CONFIG, M.BASE_CONFIG), "update")
        self.assertEqual(M.decide(True, M.BASE_CONFIG, M.HIDDEN_CONFIG, M.BASE_CONFIG), "skip")


class Sql(unittest.TestCase):
    def test_it_writes_one_link_only(self):
        self.assertIn("spot_id = (SELECT id FROM spots WHERE slug = :spot)", M.UPDATE_LINK_SQL)
        self.assertIn("activity_id = (SELECT id FROM activities WHERE slug = :activity)", M.UPDATE_LINK_SQL)
        tables = set(re.findall(r"UPDATE (\w+)", M.UPDATE_LINK_SQL))
        self.assertEqual(tables, {"spot_activities"})

    def test_it_never_publishes_or_enables_anything(self):
        text = open(glob.glob(os.path.join(VERSIONS, "c4f8a2d6e913_*.py"))[0]).read()
        self.assertNotIn("conditions_enabled", text)
        self.assertNotRegex(text, r"(?i)is_public\s*=")


class Chain(unittest.TestCase):
    def test_it_follows_the_no_certification_migration_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "a9d4c7e2b351")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"a9d4c7e2b351"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow a9d4c7e2b351")


if __name__ == "__main__":
    unittest.main()
