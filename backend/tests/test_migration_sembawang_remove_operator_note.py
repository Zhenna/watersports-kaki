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


M = load("e4a9c1f7b285")
NOTE = load("d2b7e4c9a316")
ROUTES = load("b6e2d8f4a173")


class Removal(unittest.TestCase):
    def test_it_starts_where_the_note_migration_left_off(self):
        self.assertEqual(M.FROM_CONFIG, NOTE.TO_CONFIG)
        self.assertIn("operator_note", M.FROM_CONFIG["expedition"])

    def test_it_ends_exactly_as_the_routes_migration_left_the_settings(self):
        self.assertEqual(M.TO_CONFIG, ROUTES.TO_CONFIG)
        self.assertNotIn("operator_note", M.TO_CONFIG["expedition"])

    def test_same_spot(self):
        self.assertEqual(M.SPOT_SLUG, NOTE.SPOT_SLUG)


class Guard(unittest.TestCase):
    def test_updates_skips_and_stops_as_the_other_route_migrations_do(self):
        self.assertEqual(M.decide(True, M.FROM_CONFIG, M.FROM_CONFIG, M.TO_CONFIG), "update")
        self.assertEqual(M.decide(True, M.TO_CONFIG, M.FROM_CONFIG, M.TO_CONFIG), "skip")
        self.assertEqual(M.decide(False, None, M.FROM_CONFIG, M.TO_CONFIG), "skip")
        with self.assertRaises(RuntimeError):
            M.decide(True, {**M.FROM_CONFIG, "show_tide": True}, M.FROM_CONFIG, M.TO_CONFIG)

    def test_downgrade_puts_the_note_back(self):
        self.assertEqual(M.decide(True, M.TO_CONFIG, M.TO_CONFIG, M.FROM_CONFIG), "update")

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("e4a9c1f7b285", "d2b7e4c9a316"))


if __name__ == "__main__":
    unittest.main()
