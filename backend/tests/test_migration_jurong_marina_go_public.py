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


M = load("b4f9d7e1a650")
JURONG = load("f2d7b5c9e438")
MARINA = load("a3e8c6d0f549")
KAYAK_PUBLIC = {"levels": [{"key": "star_1", "label": "1 Star"}], "conditions_enabled": True}


def reading(**over):
    r = dict(activity_found=True, activity_config=dict(KAYAK_PUBLIC), spot_found=True, is_public=False,
             link_found=True, link_config=dict(JURONG.SPOT_ACTIVITY_CONFIG))
    r.update(over)
    return (r["activity_found"], r["activity_config"], r["spot_found"], r["is_public"], r["link_found"], r["link_config"])


def both(jurong=None, marina=None):
    return {JURONG.SLUG: jurong or reading(), MARINA.SLUG: marina or reading(link_config=dict(MARINA.SPOT_ACTIVITY_CONFIG))}


class Names(unittest.TestCase):
    def test_it_publishes_the_two_spots_the_earlier_migrations_made(self):
        self.assertEqual(M.SPOT_SLUGS, (JURONG.SLUG, MARINA.SLUG))
        self.assertEqual(M.ACTIVITY_SLUG, "kayak")

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("b4f9d7e1a650", "a3e8c6d0f549"))

    def test_it_only_ever_changes_the_spots_never_the_activity(self):
        for sql in (M.PUBLISH_SQL, M.HIDE_SQL):
            self.assertTrue(sql.startswith("UPDATE spots SET is_public"), sql)
            self.assertIn("WHERE slug = :slug", sql)


class Upgrade(unittest.TestCase):
    def test_both_private_spots_are_made_public(self):
        self.assertEqual(M.plan_upgrade(both()), {JURONG.SLUG: "update", MARINA.SLUG: "update"})

    def test_a_spot_already_public_is_left_alone(self):
        self.assertEqual(M.plan_upgrade(both(jurong=reading(is_public=True))), {JURONG.SLUG: "skip", MARINA.SLUG: "update"})

    def test_a_problem_with_either_spot_stops_both_and_says_what(self):
        cases = (
            (dict(spot_found=False), "was not found"),
            (dict(activity_found=False), "activity was not found"),
            (dict(link_found=False), "not linked"),
            (dict(activity_config={"levels": []}), "not public"),
            (dict(link_config={"show_tide": True}), "would show a tide"),
            (dict(link_config=None), "would show a tide"),
        )
        for over, text in cases:
            for which in ("jurong", "marina"):
                with self.assertRaises(RuntimeError, msg=f"{which} {over}") as cm:
                    M.plan_upgrade(both(**{which: reading(**over)}))
                self.assertIn(text, str(cm.exception))


class Downgrade(unittest.TestCase):
    def test_a_public_spot_is_hidden_and_anything_else_is_left_alone(self):
        self.assertEqual(M.plan_downgrade(True, True), "update")
        self.assertEqual(M.plan_downgrade(True, False), "skip")
        self.assertEqual(M.plan_downgrade(False, None), "skip")


if __name__ == "__main__":
    unittest.main()
