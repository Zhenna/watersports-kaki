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


M = load("e7f3a1c5d286", "rename_pasir_ris_migration")
SPOT = load("a2d6f8b4c915", "pasir_ris_spot_migration")
OLD = (M.OLD_NAME, False)


class Names(unittest.TestCase):
    def test_the_old_values_are_what_the_spot_migration_created(self):
        self.assertEqual(M.OLD_SLUG, SPOT.SLUG)
        self.assertEqual(M.OLD_NAME, SPOT.NAME)

    def test_the_new_name_is_carpark_e_and_the_slug_agrees_with_it(self):
        self.assertEqual(M.NEW_NAME, "Pasir Ris Beach (Carpark E)")
        self.assertEqual(M.NEW_SLUG, "pasir-ris-beach-carpark-e")
        self.assertRegex(M.NEW_SLUG, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertNotIn("carpark c", M.NEW_NAME.lower())
        self.assertNotIn("carpark-c", M.NEW_SLUG)

    def test_the_name_is_a_place_and_not_an_operator(self):
        self.assertNotRegex((M.NEW_NAME + M.NEW_SLUG).lower(), r"passion|constant|people")


class Decisions(unittest.TestCase):
    def test_a_private_spot_with_the_old_name_is_renamed(self):
        self.assertEqual(M.decide(OLD, None, M.OLD_NAME), "rename")

    def test_a_missing_or_already_renamed_spot_is_left_alone(self):
        self.assertEqual(M.decide(None, None, M.OLD_NAME), "skip")
        self.assertEqual(M.decide(None, (M.NEW_NAME, False), M.OLD_NAME), "skip")

    def test_both_slugs_existing_stops_everything(self):
        with self.assertRaises(RuntimeError) as cm:
            M.decide(OLD, (M.NEW_NAME, False), M.OLD_NAME)
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_a_public_spot_is_not_renamed(self):
        with self.assertRaises(RuntimeError) as cm:
            M.decide((M.OLD_NAME, True), None, M.OLD_NAME)
        self.assertIn("public", str(cm.exception))

    def test_an_edited_name_stops_everything(self):
        with self.assertRaises(RuntimeError) as cm:
            M.decide(("Something else", False), None, M.OLD_NAME)
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_the_downgrade_direction(self):
        self.assertEqual(M.decide((M.NEW_NAME, False), None, M.NEW_NAME), "rename")
        self.assertEqual(M.decide(None, (M.OLD_NAME, False), M.NEW_NAME), "skip")


class Sql(unittest.TestCase):
    def test_it_changes_only_the_name_and_slug_of_one_private_spot(self):
        head = M.UPDATE_SQL.split("WHERE")[0].strip()
        self.assertEqual(head, "UPDATE spots SET name = :to_name, slug = :to_slug")
        for part in ("slug = :from_slug", "name = :from_name", "is_public = false"):
            self.assertIn(part, M.UPDATE_SQL)

    def test_it_never_makes_a_spot_public_or_touches_other_tables(self):
        text = open(glob.glob(os.path.join(VERSIONS, "e7f3a1c5d286_*.py"))[0]).read()
        self.assertNotRegex(text, r"(?i)is_public\s*=\s*true")
        self.assertNotRegex(text, r"(?i)(UPDATE|DELETE FROM|INSERT INTO)\s+(?!spots\b)\w+")


class Chain(unittest.TestCase):
    def test_it_follows_the_note_migration_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "d6e2b9a4f058")
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"d6e2b9a4f058"', fh.read(), re.M):
                    n += 1
        self.assertEqual(n, 1, "two migrations follow d6e2b9a4f058")


if __name__ == "__main__":
    unittest.main()
