import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

from services.launch_points import select_launch_point

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("f3c9d5a1e724")
ORIGINAL = load("b3e7f90a2d54")


class TheRow(unittest.TestCase):
    def test_it_is_the_row_the_launch_points_migration_added(self):
        self.assertEqual(M.NAME, ORIGINAL.NAME)
        self.assertEqual(M.ACTIVITY_SLUG, ORIGINAL.ACTIVITY_SLUG)
        self.assertEqual(M.SPOT_SLUG, "east-coast-carpark-f3")          # the spot's name since f2c8a6e4d913

    def test_shared_it_reaches_sup_as_well_as_windsurfing(self):
        windsurf, sup = "windsurf-id", "sup-id"
        row = lambda owner: SimpleNamespace(activity_id=owner, reviewed_by=None, name=M.NAME, lat=1.3, lng=103.9,
                                            shore_bearing_deg=75.0, sea_bearing_deg=165.0, note=None)
        self.assertIsNone(select_launch_point([row(windsurf)], sup, allow_unreviewed=True))      # the bug: no shoreline for SUP
        self.assertIsNotNone(select_launch_point([row(None)], sup, allow_unreviewed=True))        # after: shared
        self.assertIsNotNone(select_launch_point([row(None)], windsurf, allow_unreviewed=True))


class Guard(unittest.TestCase):
    def test_upgrade(self):
        self.assertEqual(M.decide([("id1", "windsurf")], None), ("update", "id1"))
        self.assertEqual(M.decide([("id1", None)], None), ("skip", None))
        for rows in ([], [("a", "windsurf"), ("b", "windsurf")], [("id1", "kayak")]):
            with self.assertRaises(RuntimeError):
                M.decide(rows, None)

    def test_downgrade(self):
        self.assertEqual(M.decide([("id1", None)], "windsurf"), ("update", "id1"))
        self.assertEqual(M.decide([("id1", "windsurf")], "windsurf"), ("skip", None))

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("f3c9d5a1e724", "e2a8c4f6b913"))


if __name__ == "__main__":
    unittest.main()
