import importlib.util
import unittest
from pathlib import Path

from services import profile

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("b9c2e7d4f150")


class Gender(unittest.TestCase):
    # This migration reads the gender list from services/profile.py. Since f6a2c8e4b071 (Phase 2A, 24 Dec 2026) that
    # list is woman and man only, and the options no longer offered become blank.
    def test_older_free_text_is_mapped_and_blank_is_emptied(self):
        plan = M.gender_plan(["Female", "male", "Non-binary", "woman", "", "  Prefer not to say "])
        self.assertEqual(plan, {"Female": "woman", "male": "man", "Non-binary": None, "": None,
                                "  Prefer not to say ": None})

    def test_values_already_right_need_no_change(self):
        self.assertEqual(M.gender_plan(list(profile.GENDERS)), {})

    def test_an_unknown_value_stops_everything(self):
        with self.assertRaises(RuntimeError) as e:
            M.gender_plan(["woman", "attack helicopter", "x"])
        self.assertIn("Nothing was changed", str(e.exception))

    def test_the_check_lists_the_current_values(self):
        self.assertEqual(M.GENDER_CHECK, "gender IS NULL OR gender IN ('woman', 'man')")
        self.assertEqual(M.BIRTH_YEAR_CHECK, "birth_year IS NULL OR birth_year BETWEEN 1900 AND 2100")


class Downgrade(unittest.TestCase):
    def test_refuses_when_a_year_would_be_lost(self):
        self.assertTrue(M.downgrade_allowed(0))
        with self.assertRaises(RuntimeError):
            M.downgrade_allowed(3)


class Profile(unittest.TestCase):
    def test_birth_year_allowed_at_sign_up(self):
        self.assertTrue(profile.birth_year_allowed(1990, 2026))
        self.assertTrue(profile.birth_year_allowed(2008, 2026))
        self.assertFalse(profile.birth_year_allowed(2009, 2026))
        self.assertFalse(profile.birth_year_allowed(1899, 2026))

    def test_age_bands_never_show_the_year(self):
        self.assertEqual(profile.age_band(1992, 2026), "30s")
        self.assertEqual(profile.age_band(2000, 2026), "20s")
        self.assertEqual(profile.age_band(2008, 2026), "Under 20")
        self.assertIsNone(profile.age_band(None, 2026))
        self.assertIsNone(profile.age_band(2012, 2026))

    def test_age_is_the_same_all_year(self):
        self.assertEqual(profile.age_in(1996, 2026), 30)

    def test_normalise(self):
        self.assertIsNone(profile.normalise_gender(None))
        self.assertIsNone(profile.normalise_gender("   "))
        self.assertEqual(profile.normalise_gender("F"), "woman")
        with self.assertRaises(ValueError):
            profile.normalise_gender("other")


class Chain(unittest.TestCase):
    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("b9c2e7d4f150", "a4b8e2f6c357"))

    def test_it_is_the_only_head(self):
        downs = set()
        revs = set()
        for f in VERSIONS.glob("*.py"):
            text = f.read_text()
            for line in text.splitlines():
                if line.startswith("revision = "):
                    revs.add(line.split('"')[1])
                if line.startswith("down_revision = ") and '"' in line:
                    downs.add(line.split('"')[1])
        self.assertEqual(len(revs - downs), 1, f"more than one head: {sorted(revs - downs)}")


if __name__ == "__main__":
    unittest.main()
