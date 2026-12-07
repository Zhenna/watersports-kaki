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


M = load("f2c8a6e4d913", "rename_east_coast_migration")
OLD = ("East Coast Parkway (Carpark E5)", True)


class Names(unittest.TestCase):
    def test_the_new_name_is_exactly_what_was_asked(self):
        self.assertEqual(M.NEW_NAME, "East Coast Carpark F3")
        self.assertEqual(M.NEW_SLUG, "east-coast-carpark-f3")
        self.assertEqual(M.NEW_SHORT, "Carpark F3")

    def test_the_old_values_are_the_live_ones(self):
        self.assertEqual(M.OLD_SLUG, "east-coast-parkway-carpark-e5")
        self.assertEqual(M.OLD_NAME, "East Coast Parkway (Carpark E5)")
        self.assertEqual(M.OLD_SHORT, "Carpark E5")

    def test_the_new_slug_is_clean_and_agrees_with_the_name(self):
        self.assertRegex(M.NEW_SLUG, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertEqual(M.NEW_SLUG, re.sub(r"[^a-z0-9]+", "-", M.NEW_NAME.lower()).strip("-"))
        self.assertNotIn("e5", M.NEW_SLUG)
        self.assertNotIn("E5", M.NEW_NAME)

    def test_the_other_spots_keep_their_names(self):
        for other in ("changi", "pasir-ris"):
            self.assertNotIn(other, M.NEW_SLUG)


class Decisions(unittest.TestCase):
    def test_the_live_spot_with_the_old_name_is_renamed_even_though_it_is_public(self):
        self.assertEqual(M.decide(OLD, None, M.OLD_NAME), "rename")
        self.assertEqual(M.decide((M.OLD_NAME, False), None, M.OLD_NAME), "rename")

    def test_a_missing_or_already_renamed_spot_is_left_alone(self):
        self.assertEqual(M.decide(None, None, M.OLD_NAME), "skip")
        self.assertEqual(M.decide(None, (M.NEW_NAME, True), M.OLD_NAME), "skip")

    def test_both_slugs_existing_stops_everything(self):
        with self.assertRaises(RuntimeError) as cm:
            M.decide(OLD, (M.NEW_NAME, True), M.OLD_NAME)
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_an_edited_name_stops_everything(self):
        with self.assertRaises(RuntimeError) as cm:
            M.decide(("East Coast Park", True), None, M.OLD_NAME)
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_the_downgrade_direction(self):
        self.assertEqual(M.decide((M.NEW_NAME, True), None, M.NEW_NAME), "rename")
        self.assertEqual(M.decide(None, OLD, M.NEW_NAME), "skip")


class Sql(unittest.TestCase):
    def test_the_spot_update_changes_only_name_and_slug_and_is_narrow(self):
        self.assertEqual(M.UPDATE_SPOT_SQL.split("WHERE")[0].strip(), "UPDATE spots SET name = :to_name, slug = :to_slug")
        for part in ("slug = :from_slug", "name = :from_name"):
            self.assertIn(part, M.UPDATE_SPOT_SQL)

    def test_it_never_changes_privacy(self):
        text = open(glob.glob(os.path.join(VERSIONS, "f2c8a6e4d913_*.py"))[0]).read()
        self.assertNotRegex(text, r"(?i)is_public\s*=")

    def test_note_edits_are_limited_to_this_spot_and_to_rows_that_mention_the_old_name(self):
        for sql in (M.UPDATE_LAUNCH_SQL, M.UPDATE_SECTOR_SQL):
            self.assertIn("spot_id = (SELECT id FROM spots WHERE slug = :slug)", sql)
            self.assertIn("LIKE :like", sql)
            self.assertIn("replace(replace(", sql)
        self.assertNotIn("reviewed_by", M.UPDATE_LAUNCH_SQL + M.UPDATE_SECTOR_SQL)     # review marks are never touched

    def test_the_full_name_is_replaced_before_the_short_one(self):
        sql = M.UPDATE_SECTOR_SQL
        self.assertLess(sql.index(":from_name"), sql.index(":from_short"))

    def test_it_writes_only_to_the_expected_tables(self):
        tables = set(re.findall(r"UPDATE (\w+)", M.UPDATE_SPOT_SQL + M.UPDATE_LAUNCH_SQL + M.UPDATE_SECTOR_SQL))
        self.assertEqual(tables, {"spots", "spot_launch_points", "spot_wind_sectors"})


class Chain(unittest.TestCase):
    def test_it_follows_the_pasir_ris_rename_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "e7f3a1c5d286")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"e7f3a1c5d286"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow e7f3a1c5d286")


if __name__ == "__main__":
    unittest.main()
