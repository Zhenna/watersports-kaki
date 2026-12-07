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


N = load("d6e2b9a4f058", "kayak_rules_note_migration")
R = load("c3a8d1f6b972", "kayak_rules_migration")


class Notes(unittest.TestCase):
    def test_the_old_note_is_exactly_what_the_rules_migration_wrote(self):
        self.assertEqual(N.OLD_NOTE, R.SOURCE_NOTE)

    def test_the_new_note_says_what_was_asked(self):
        n = N.NEW_NOTE
        for phrase in ("conservative wind screen", "not an official Singapore kayaking limit", "11 knots or more",
                       "Good refers to wind only", "not overall paddling safety", "Not reviewed by an instructor or the outlet",
                       "outlet confirms its operational limits"):
            self.assertIn(phrase, n)
        self.assertTrue(n.startswith("Provisional."))

    def test_it_covers_the_same_rules_as_the_rules_migration(self):
        self.assertEqual(N.LEVELS, R.LEVELS)
        self.assertEqual(N.CONDITION_TYPE, R.CONDITION_TYPE)
        self.assertEqual(N.ACTIVITY_SLUG, R.ACTIVITY_SLUG)

    def test_the_numbers_are_not_touched(self):
        self.assertNotIn("min_value", N.UPDATE_SQL.split("WHERE")[0])
        self.assertNotIn("max_value", N.UPDATE_SQL.split("WHERE")[0])
        self.assertEqual(N.UPDATE_SQL.split("WHERE")[0].strip(), "UPDATE activity_condition_rules SET source_note = :to_note")

    def test_the_update_is_narrow(self):
        for part in ("source_note = :from_note", "reviewed_by IS NULL", "level = :level", "condition_type = :ctype", "activity_id ="):
            self.assertIn(part, N.UPDATE_SQL)


class Decisions(unittest.TestCase):
    def test_the_old_note_is_updated(self):
        self.assertEqual(N.decide((N.OLD_NOTE, None), N.OLD_NOTE, N.NEW_NOTE), "update")

    def test_the_new_note_is_left_alone(self):
        self.assertEqual(N.decide((N.NEW_NOTE, None), N.OLD_NOTE, N.NEW_NOTE), "skip")

    def test_a_missing_rule_is_skipped(self):
        self.assertEqual(N.decide(None, N.OLD_NOTE, N.NEW_NOTE), "skip")

    def test_an_edited_note_stops_everything(self):
        with self.assertRaises(RuntimeError) as cm:
            N.decide(("Something someone wrote", None), N.OLD_NOTE, N.NEW_NOTE, "star_2")
        self.assertIn("Nothing was changed", str(cm.exception))
        self.assertIn("star_2", str(cm.exception))

    def test_a_reviewed_rule_stops_everything(self):
        with self.assertRaises(RuntimeError):
            N.decide((N.OLD_NOTE, "Coach"), N.OLD_NOTE, N.NEW_NOTE)

    def test_the_downgrade_direction_works_the_same_way(self):
        self.assertEqual(N.decide((N.NEW_NOTE, None), N.NEW_NOTE, N.OLD_NOTE), "update")
        self.assertEqual(N.decide((N.OLD_NOTE, None), N.NEW_NOTE, N.OLD_NOTE), "skip")


class Chain(unittest.TestCase):
    def test_it_follows_the_rules_migration_and_nothing_else_does(self):
        self.assertEqual(N.down_revision, "c3a8d1f6b972")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"c3a8d1f6b972"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow c3a8d1f6b972")


if __name__ == "__main__":
    unittest.main()
