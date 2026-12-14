import importlib.util
import unittest
from pathlib import Path

from services import ratings
from services.spot_config import activity_listed, public_config

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("a4b8e2f6c357")


class GoPublic(unittest.TestCase):
    def test_listed_publicly_after_and_only_in_preview_before(self):
        self.assertEqual(M.ACTIVITY_FROM, {"wind_dependent": True, "conditions_preview": True})
        self.assertFalse(activity_listed(M.ACTIVITY_FROM))
        self.assertTrue(activity_listed(M.ACTIVITY_TO))

    def test_each_spot_gets_the_draft_banner_and_stays_unreviewed(self):
        cleaned = public_config(M.LINK_TO)
        self.assertEqual(cleaned, {"note": "Draft: the SUP wind ratings here are for testing.", "review_status": "unreviewed"})
        self.assertEqual(len(M.SPOT_SLUGS), 3)

    def test_the_ratings_it_relies_on_are_in_the_config(self):
        cfg = ratings.load_config()
        self.assertEqual(ratings.validate_config(cfg), [])
        self.assertIn("sup", cfg["wind_bands"])
        self.assertIn("Draft wind values for testing", cfg["activity_notes"]["sup"])


class Guard(unittest.TestCase):
    def test_update_skip_and_stop(self):
        self.assertEqual(M.decide("x", True, M.LINK_FROM, M.LINK_FROM, M.LINK_TO), "update")
        self.assertEqual(M.decide("x", True, M.LINK_TO, M.LINK_FROM, M.LINK_TO), "skip")
        with self.assertRaises(RuntimeError):
            M.decide("x", False, None, M.LINK_FROM, M.LINK_TO)
        with self.assertRaises(RuntimeError):
            M.decide("x", True, {"note": "edited"}, M.LINK_FROM, M.LINK_TO)

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("a4b8e2f6c357", "f3c9d5a1e724"))


if __name__ == "__main__":
    unittest.main()
