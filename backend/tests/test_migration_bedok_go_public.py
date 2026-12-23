import importlib.util
import unittest
from pathlib import Path

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("e1c6a4b9d327")
SPOT = load("b7d2e9f4a6c1")
KAYAK_PUBLIC = {"levels": [{"key": "star_1", "label": "1 Star"}], "conditions_enabled": True}
LINK = {k: v for k, v in SPOT.SPOT_ACTIVITY_CONFIG.items() if k != "note"}     # as it is after c8e4a2f7b915


def up(**over):
    args = dict(activity_found=True, activity_config=dict(KAYAK_PUBLIC), spot_found=True, is_public=False,
                link_found=True, link_config=dict(LINK))
    args.update(over)
    return M.plan_upgrade(**args)


class Names(unittest.TestCase):
    def test_it_publishes_the_spot_the_earlier_migration_made(self):
        self.assertEqual(M.SPOT_SLUG, SPOT.SLUG)
        self.assertEqual(M.ACTIVITY_SLUG, SPOT.ACTIVITY_SLUG)

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("e1c6a4b9d327", "d9f5b3a8c216"))

    def test_it_only_ever_changes_the_spot_never_the_activity(self):
        for sql in (M.PUBLISH_SQL, M.HIDE_SQL):
            self.assertTrue(sql.startswith("UPDATE spots SET is_public"), sql)
            self.assertIn("WHERE slug = :slug", sql)


class Upgrade(unittest.TestCase):
    def test_the_private_spot_is_made_public(self):
        self.assertEqual(up(), "update")
        self.assertEqual(up(is_public=None), "update")

    def test_an_already_public_spot_is_left_alone(self):
        self.assertEqual(up(is_public=True), "skip")

    def test_anything_missing_stops_everything_and_says_what(self):
        cases = (
            (dict(spot_found=False), "was not found"),
            (dict(activity_found=False), "activity was not found"),
            (dict(link_found=False), "not linked"),
            (dict(activity_config={"levels": []}), "not public"),
            (dict(link_config={**LINK, "show_tide": True}), "would show a tide"),
            (dict(link_config={k: v for k, v in LINK.items() if k != "show_tide"}), "would show a tide"),
            (dict(link_config=None), "would show a tide"),
        )
        for over, text in cases:
            with self.assertRaises(RuntimeError, msg=str(over)) as cm:
                up(**over)
            self.assertIn(text, str(cm.exception))


class Downgrade(unittest.TestCase):
    def test_a_public_spot_is_hidden_and_anything_else_is_left_alone(self):
        self.assertEqual(M.plan_downgrade(True, True), "update")
        self.assertEqual(M.plan_downgrade(True, False), "skip")
        self.assertEqual(M.plan_downgrade(False, None), "skip")


if __name__ == "__main__":
    unittest.main()
