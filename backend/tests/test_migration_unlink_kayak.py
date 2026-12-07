import glob
import importlib.util
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load(prefix, name):
    path = glob.glob(os.path.join(VERSIONS, f"{prefix}_*.py"))
    assert len(path) == 1, f"the {name} migration file was not found"
    spec = importlib.util.spec_from_file_location(name, path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load("b5c9e2f7a143", "unlink_kayak_migration")
KEPT = "pasir-ris-beach-carpark-c"


class WhichSpots(unittest.TestCase):
    def test_it_lists_the_seven_unprepared_spots(self):
        self.assertEqual(sorted(M.SPOT_SLUGS), sorted([
            "bedok-reservoir", "east-coast-parkway-carpark-e5", "lazarus-island", "marina-barrage",
            "pasir-ris-park", "sembawang-park", "st-john-s-island"]))

    def test_the_spot_set_up_for_kayak_is_never_unlinked(self):
        self.assertNotIn(KEPT, M.SPOT_SLUGS)

    def test_slugs_are_clean_and_unique(self):
        self.assertEqual(len(set(M.SPOT_SLUGS)), len(M.SPOT_SLUGS))
        for slug in M.SPOT_SLUGS:
            self.assertRegex(slug, r"^[a-z0-9]+(-[a-z0-9]+)*$")


class Decisions(unittest.TestCase):
    def test_an_empty_link_is_deleted(self):
        for empty in ({}, None, "{}"):
            self.assertEqual(M.decide_unlink(True, empty), "delete", empty)

    def test_a_missing_link_is_skipped(self):
        self.assertEqual(M.decide_unlink(False, None), "skip")

    def test_a_link_with_settings_stops_everything(self):
        for cfg in ({"note": "x"}, {"conditions_levels": ["star_1"]}, {"equipment_rental": True}, {"review_status": "unreviewed"}):
            with self.assertRaises(RuntimeError) as cm:
                M.decide_unlink(True, cfg, "some-spot")
            self.assertIn("Nothing was changed", str(cm.exception))
            self.assertIn("some-spot", str(cm.exception))


class Sql(unittest.TestCase):
    def test_only_the_kayak_link_with_an_empty_config_is_deleted(self):
        sql = M.DELETE_LINK_SQL
        self.assertTrue(sql.startswith("DELETE FROM spot_activities"))
        self.assertIn("a.slug", M.SELECT_CONFIG_SQL)
        self.assertIn("activity_id = (SELECT id FROM activities WHERE slug = :activity)", sql)
        self.assertIn("spot_id = (SELECT id FROM spots WHERE slug = :slug)", sql)
        self.assertIn("config = '{}'::jsonb", sql)
        self.assertEqual(M.ACTIVITY_SLUG, "kayak")

    def test_it_touches_no_other_table(self):
        for sql in (M.DELETE_LINK_SQL, M.INSERT_LINK_SQL):
            self.assertNotRegex(sql, r"(?i)\b(UPDATE|TRUNCATE|DROP)\b")
            self.assertNotRegex(sql, r"(?i)(DELETE FROM|INSERT INTO)\s+(?!spot_activities\b)")

    def test_the_downgrade_restores_only_missing_links_with_an_empty_config(self):
        self.assertIn("'{}'::jsonb", M.INSERT_LINK_SQL)
        self.assertIn("NOT EXISTS", M.INSERT_LINK_SQL)

    def test_the_spots_column_is_not_touched(self):
        text = open(glob.glob(os.path.join(VERSIONS, "b5c9e2f7a143_*.py"))[0]).read()
        self.assertNotRegex(text, r"(?i)UPDATE\s+spots")
        self.assertNotRegex(text, r"(?i)DELETE FROM\s+spots")


class Chain(unittest.TestCase):
    def test_it_follows_the_pasir_ris_spot_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "a2d6f8b4c915")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"a2d6f8b4c915"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow a2d6f8b4c915")


if __name__ == "__main__":
    unittest.main()
