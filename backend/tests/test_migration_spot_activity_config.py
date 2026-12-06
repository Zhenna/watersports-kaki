import glob
import importlib.util
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load():
    path = glob.glob(os.path.join(VERSIONS, "f6a3d1c8b207_*.py"))
    assert len(path) == 1, "the spot_activities config migration file was not found"
    spec = importlib.util.spec_from_file_location("spot_activity_config_migration", path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load()
KNOWN_KEYS = {"lessons_here", "equipment_rental", "self_launch", "conditions_levels", "note", "review_status"}
CHANGI = "changi-beach-carpark-2"
EAST_COAST = "east-coast-parkway-carpark-e5"


class Data(unittest.TestCase):
    def test_both_spots_are_configured_for_windsurf(self):
        self.assertEqual(M.ACTIVITY_SLUG, "windsurf")
        self.assertEqual(set(M.CONFIGS), {EAST_COAST, CHANGI})

    def test_every_config_is_plain_json_with_known_keys_only(self):
        for slug, cfg in M.CONFIGS.items():
            self.assertEqual(json.loads(json.dumps(cfg)), cfg, slug)
            self.assertTrue(set(cfg) <= KNOWN_KEYS, f"{slug}: {set(cfg) - KNOWN_KEYS}")

    def test_changi_is_self_launch_with_no_lessons_or_rental(self):
        cfg = M.CONFIGS[CHANGI]
        self.assertIs(cfg["lessons_here"], False)
        self.assertIs(cfg["equipment_rental"], False)
        self.assertIs(cfg["self_launch"], True)

    def test_changi_shows_conditions_to_advanced_only(self):
        levels = M.CONFIGS[CHANGI]["conditions_levels"]
        self.assertEqual(levels, ["advanced"])
        self.assertTrue(set(levels) <= set(M.LEVELS))

    def test_east_coast_has_lessons_and_rental_and_no_level_limit(self):
        cfg = M.CONFIGS[EAST_COAST]
        self.assertIs(cfg["lessons_here"], True)
        self.assertIs(cfg["equipment_rental"], True)
        self.assertNotIn("conditions_levels", cfg)
        self.assertNotIn("note", cfg)

    def test_the_wording_is_provisional_everywhere(self):
        for slug, cfg in M.CONFIGS.items():
            self.assertEqual(cfg["review_status"], "unreviewed", slug)


class Wording(unittest.TestCase):
    NOTE = M.CHANGI_NOTE

    def test_the_note_says_rental_not_hire(self):
        self.assertIn("equipment rental", self.NOTE)
        self.assertNotRegex(self.NOTE.lower(), r"\bhire\b")

    def test_the_note_has_the_rescue_sentence_on_its_own(self):
        self.assertIn("They should not need a rescue service.", self.NOTE)

    def test_the_note_describes_the_spot_and_gives_no_verdict(self):
        for word in ("not suitable", "dangerous", "unsafe", "do not go", "must not", "beginners should"):
            self.assertNotIn(word, self.NOTE.lower())
        self.assertIn("Self-launch", self.NOTE)

    def test_no_operator_or_venue_is_named(self):
        text = json.dumps(M.CONFIGS).lower()
        self.assertNotRegex(text, r"constant|passion|aloha|nsrcc")

    def test_the_note_is_one_short_line(self):
        self.assertNotIn("\n", self.NOTE)
        self.assertLess(len(self.NOTE), 200)

    def test_the_note_is_the_one_stored_in_the_config(self):
        self.assertEqual(M.CONFIGS[CHANGI]["note"], self.NOTE)


class Safety(unittest.TestCase):
    def test_the_column_is_additive_and_empty_by_default(self):
        self.assertIn("ADD COLUMN IF NOT EXISTS config jsonb", M.ADD_COLUMN_SQL)
        self.assertIn("DEFAULT '{}'::jsonb", M.ADD_COLUMN_SQL)
        self.assertIn("NOT NULL", M.ADD_COLUMN_SQL)

    def test_a_row_is_only_written_while_its_config_is_still_empty(self):
        self.assertIn("sa.config = '{}'::jsonb", M.UPDATE_SQL)

    def test_the_update_is_bound_to_one_spot_and_one_activity(self):
        self.assertIn("s.slug = :slug", M.UPDATE_SQL)
        self.assertIn("a.slug = :activity", M.UPDATE_SQL)
        self.assertIn("CAST(:cfg AS jsonb)", M.UPDATE_SQL)

    def test_it_touches_nothing_but_spot_activities(self):
        for sql in (M.ADD_COLUMN_SQL, M.UPDATE_SQL, M.DROP_COLUMN_SQL):
            self.assertIn("spot_activities", sql)
        for sql in (M.ADD_COLUMN_SQL, M.UPDATE_SQL, M.DROP_COLUMN_SQL):
            self.assertNotRegex(sql, r"DELETE|TRUNCATE|DROP TABLE")

    def test_the_downgrade_only_drops_the_column(self):
        self.assertEqual(M.DROP_COLUMN_SQL, "ALTER TABLE spot_activities DROP COLUMN IF EXISTS config")


def _read_all():
    out = []
    for path in glob.glob(os.path.join(VERSIONS, "*.py")):
        with open(path, encoding="utf-8") as fh:
            out.append((os.path.basename(path), fh.read()))
    return out


class Chain(unittest.TestCase):
    def test_its_parent_is_one_of_the_two_expected_migrations(self):
        # d3e8a6b4f915 maps the Changi spot to S199. a4f9c2d17e63 adds the spot. Follow d3e8 if S199 is mapped.
        self.assertIn(M.down_revision, ("d3e8a6b4f915", "a4f9c2d17e63"))

    def test_the_parent_migration_file_is_in_the_versions_folder(self):
        parents = [name for name, text in _read_all()
                   if re.search(rf'^revision\s*=\s*"{M.down_revision}"', text, re.M)]
        self.assertEqual(len(parents), 1, f"no migration file has revision {M.down_revision}: copy it into alembic/versions")

    def test_nothing_else_follows_the_same_parent(self):
        followers = [name for name, text in _read_all()
                     if re.search(rf'^down_revision\s*=\s*"{M.down_revision}"', text, re.M)]
        self.assertEqual(len(followers), 1, f"two migrations follow {M.down_revision}: {followers}")


if __name__ == "__main__":
    unittest.main()
