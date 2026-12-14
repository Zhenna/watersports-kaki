import importlib.util
import unittest
from pathlib import Path

from services.levels import level_keys
from services.spot_config import activity_listed, public_config

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("d1f7b3c8e524")
SAILING = load("a7c3e5f9b214")


class GoPublic(unittest.TestCase):
    def test_listed_publicly_after_and_only_in_preview_before(self):
        self.assertFalse(activity_listed(M.ACTIVITY_FROM, include_private=False))
        self.assertTrue(activity_listed(M.ACTIVITY_TO, include_private=False))
        self.assertEqual({k: v for k, v in M.ACTIVITY_TO.items() if k != "conditions_enabled"}, SAILING.ACTIVITY_CONFIG)

    def test_the_draft_note_reaches_the_page_and_the_spot_stays_unreviewed(self):
        cleaned = public_config(M.LINK_TO, level_keys(SAILING.ACTIVITY_CONFIG))
        self.assertEqual(cleaned["note"], "Draft: the sailing wind ratings here are for testing.")
        self.assertEqual(cleaned["review_status"], "unreviewed")          # the page adds "Provisional: not yet reviewed by an instructor."
        self.assertEqual({k: v for k, v in M.LINK_TO.items() if k != "note"}, SAILING.SPOT_ACTIVITY_CONFIG)

    def test_plan_ahead_already_carries_the_draft_lines(self):
        from services import ratings
        notes = ratings.load_config()["activity_notes"]["sailing"]
        self.assertIn("Draft wind values for testing", notes)
        self.assertIn("Not reviewed by an instructor", notes)


class Guard(unittest.TestCase):
    def test_update_skip_and_stop(self):
        self.assertEqual(M.decide("x", True, M.ACTIVITY_FROM, M.ACTIVITY_FROM, M.ACTIVITY_TO), "update")
        self.assertEqual(M.decide("x", True, M.ACTIVITY_TO, M.ACTIVITY_FROM, M.ACTIVITY_TO), "skip")
        with self.assertRaises(RuntimeError):
            M.decide("x", False, None, M.ACTIVITY_FROM, M.ACTIVITY_TO)
        with self.assertRaises(RuntimeError):
            M.decide("x", True, {**M.ACTIVITY_FROM, "level_hint": "edited"}, M.ACTIVITY_FROM, M.ACTIVITY_TO)

    def test_downgrade_goes_back_exactly(self):
        self.assertEqual(M.decide("x", True, M.LINK_TO, M.LINK_TO, M.LINK_FROM), "update")

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("d1f7b3c8e524", "c9e5a2b7d416"))


if __name__ == "__main__":
    unittest.main()
