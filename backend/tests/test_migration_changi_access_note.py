import glob
import importlib.util
import os
import re
import unittest

from services.spot_config import public_config

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load():
    path = glob.glob(os.path.join(VERSIONS, "c7e1a9d5b402_*.py"))
    assert len(path) == 1, "the Changi access note migration file was not found"
    spec = importlib.util.spec_from_file_location("changi_access_note_migration", path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load()


class Wording(unittest.TestCase):
    def test_it_says_launching_goes_through_the_centre(self):
        self.assertIn("Launching from this beach is arranged through the sea sports centre", M.NOTE)

    def test_it_claims_nothing_about_who_may_launch_or_what_it_costs_until_the_centre_confirms(self):
        for word in ("customer", "member", "public", "fee", "pay", "register", "free", "only", "everyone", "anyone"):
            self.assertNotIn(word, M.NOTE.lower(), word)

    def test_it_names_no_business_or_place_beyond_a_kind_of_place(self):
        self.assertNotRegex(M.NOTE.lower(), r"constant|passion|aloha|nsrcc|east coast|changi")
        self.assertIn("sea sports centre", M.NOTE)

    def test_it_gives_no_verdict_on_the_reader(self):
        for word in ("not allowed", "forbidden", "must not", "do not go", "unsafe", "dangerous", "not suitable", "trespass"):
            self.assertNotIn(word, M.NOTE.lower())

    def test_it_is_one_short_plain_line_the_server_will_pass_on(self):
        self.assertNotIn("\n", M.NOTE)
        self.assertEqual(public_config({"note": M.NOTE})["note"], M.NOTE)


class Safety(unittest.TestCase):
    def test_the_slug_and_activity(self):
        self.assertEqual(M.SLUG, "changi-coast-walk")
        self.assertEqual(M.ACTIVITY_SLUG, "windsurf")

    def test_the_upgrade_only_adds_a_note_where_there_is_none(self):
        self.assertIn("sa.config ->> 'note' IS NULL", M.ADD_NOTE_SQL)
        self.assertIn("sa.config || CAST(:patch AS jsonb)", M.ADD_NOTE_SQL)

    def test_the_upgrade_adds_to_the_config_and_never_replaces_it(self):
        self.assertNotIn("SET config = CAST", M.ADD_NOTE_SQL)

    def test_the_downgrade_removes_only_this_exact_note(self):
        self.assertIn("sa.config - 'note'", M.REMOVE_NOTE_SQL)
        self.assertIn("sa.config ->> 'note' = :note", M.REMOVE_NOTE_SQL)

    def test_it_is_bound_to_one_spot_and_one_activity_and_touches_one_table(self):
        for sql in (M.ADD_NOTE_SQL, M.REMOVE_NOTE_SQL, M.SELECT_NOTE_SQL):
            self.assertIn("s.slug = :slug", sql)
            self.assertIn("a.slug = :activity", sql)
            self.assertNotRegex(sql, r"DELETE|DROP|TRUNCATE|INSERT")
        self.assertTrue(M.ADD_NOTE_SQL.startswith("UPDATE spot_activities"))
        self.assertTrue(M.REMOVE_NOTE_SQL.startswith("UPDATE spot_activities"))

    def test_it_does_not_touch_whether_the_spot_is_public(self):
        for sql in (M.ADD_NOTE_SQL, M.REMOVE_NOTE_SQL):
            self.assertNotIn("is_public", sql)


class Decisions(unittest.TestCase):
    def test_a_link_with_no_note_is_updated(self):
        self.assertEqual(M.decide_upgrade(True, None), "update")

    def test_a_note_by_hand_is_never_overwritten(self):
        self.assertEqual(M.decide_upgrade(True, "Something I wrote myself."), "skip")
        self.assertEqual(M.decide_upgrade(True, M.NOTE), "skip")

    def test_a_missing_spot_or_link_is_left_alone(self):
        self.assertEqual(M.decide_upgrade(False, None), "skip")
        self.assertEqual(M.decide_downgrade(False, None), "skip")

    def test_the_downgrade_removes_the_note_only_while_it_is_exactly_this_text(self):
        self.assertEqual(M.decide_downgrade(True, M.NOTE), "update")
        self.assertEqual(M.decide_downgrade(True, "Edited by hand."), "skip")
        self.assertEqual(M.decide_downgrade(True, None), "skip")


def _read_all():
    out = []
    for path in glob.glob(os.path.join(VERSIONS, "*.py")):
        with open(path, encoding="utf-8") as fh:
            out.append((os.path.basename(path), fh.read()))
    return out


class Chain(unittest.TestCase):
    def test_it_follows_the_changi_coast_walk_migration(self):
        self.assertEqual(M.down_revision, "b8d4f2a6c391")

    def test_the_parent_migration_file_is_in_the_versions_folder(self):
        parents = [n for n, t in _read_all() if re.search(rf'^revision\s*=\s*"{M.down_revision}"', t, re.M)]
        self.assertEqual(len(parents), 1, f"no migration file has revision {M.down_revision}: copy it into alembic/versions")

    def test_nothing_else_follows_the_same_parent(self):
        followers = [n for n, t in _read_all() if re.search(rf'^down_revision\s*=\s*"{M.down_revision}"', t, re.M)]
        self.assertEqual(len(followers), 1, f"two migrations follow {M.down_revision}: {followers}")


if __name__ == "__main__":
    unittest.main()
