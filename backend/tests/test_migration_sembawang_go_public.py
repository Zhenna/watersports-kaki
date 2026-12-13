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


M = load("c5f1a8e3d297")
SPOT = load("a9d3c7e1b524")
ROUTES = load("b6e2d8f4a173")
KAYAK_PUBLIC = {"levels": [{"key": "star_1", "label": "1 Star"}], "conditions_enabled": True}


def up(**over):
    args = dict(activity_found=True, activity_config=dict(KAYAK_PUBLIC), spot_found=True, is_public=False,
                link_found=True, link_config=ROUTES.TO_CONFIG)
    args.update(over)
    return M.plan_upgrade(**args)


class Names(unittest.TestCase):
    def test_it_publishes_the_spot_the_earlier_migrations_made(self):
        self.assertEqual(M.SPOT_SLUG, SPOT.SLUG)
        self.assertEqual(M.SPOT_SLUG, ROUTES.SPOT_SLUG)
        self.assertEqual(M.ACTIVITY_SLUG, "kayak")

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("c5f1a8e3d297", "b6e2d8f4a173"))

    def test_it_only_ever_changes_the_spot_never_the_activity(self):
        for sql in (M.PUBLISH_SQL, M.HIDE_SQL):
            self.assertTrue(sql.startswith("UPDATE spots SET is_public"), sql)
            self.assertIn("WHERE slug = :slug", sql)


class Upgrade(unittest.TestCase):
    def test_a_private_spot_with_its_routes_is_made_public(self):
        self.assertEqual(up(), "update")

    def test_an_already_public_spot_is_left_alone(self):
        self.assertEqual(up(is_public=True), "skip")

    def test_not_public_in_either_spelling_is_switched_on(self):
        self.assertEqual(up(is_public=None), "update")

    def test_anything_missing_stops_everything_and_says_what(self):
        cases = (
            (dict(spot_found=False), "was not found"),
            (dict(activity_found=False), "activity was not found"),
            (dict(link_found=False), "not linked"),
            (dict(activity_config={"levels": []}), "not public"),
            (dict(activity_config={**KAYAK_PUBLIC, "conditions_enabled": "yes"}), "not public"),
            (dict(link_config=ROUTES.FROM_CONFIG), "no expedition settings"),
            (dict(link_config=None), "no expedition settings"),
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
