import importlib.util
import json
import unittest
from pathlib import Path

from services.spot_config import public_config

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("a3e8c6d0f549")
KAYAK_LEVELS = ("no_cert", "star_1", "star_2", "star_3_plus")


class Result:
    def __init__(self, rows=None):
        self._rows = rows or []

    def first(self):
        return self._rows[0] if self._rows else None


class FakeBind:
    def __init__(self, spot=False, activity=True, is_public=False):
        self.spot, self.activity, self.is_public = spot, activity, is_public
        self.calls = []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.calls.append((sql, params or {}))
        if sql.startswith("SELECT 1 FROM spots"):
            return Result([(1,)] if self.spot else [])
        if sql.startswith("SELECT 1 FROM activities"):
            return Result([(1,)] if self.activity else [])
        if sql.startswith("SELECT is_public"):
            return Result([(self.is_public,)] if self.spot else [])
        return Result()

    def writes(self):
        return [(s, p) for s, p in self.calls if s.startswith(("INSERT", "DELETE"))]


def run(fn, bind):
    from unittest import mock
    fake_sa = mock.Mock()
    fake_sa.text = lambda sql: sql          # the statement as plain text, so this runs without a database driver
    fake_op = mock.Mock()
    fake_op.get_bind.return_value = bind
    with mock.patch.object(M, "op", new=fake_op), mock.patch.object(M, "sa", new=fake_sa):
        fn()


class MarinaReservoirSpot(unittest.TestCase):
    def test_follows_the_latest_revision(self):
        self.assertEqual(M.down_revision, "f2d7b5c9e438")

    def test_the_spot_is_private_named_after_the_place_and_at_the_launch_pin(self):
        b = FakeBind()
        run(M.upgrade, b)
        (spot_sql, spot), (link_sql, link) = b.writes()
        self.assertIn("false)", spot_sql)
        self.assertIn("NULL", spot_sql, "no mapped wind station")
        self.assertEqual(spot["name"], "Marina Reservoir (Bay East Car Park)")
        self.assertEqual(spot["region"], "central")
        self.assertNotIn("PAssion", spot["name"])
        self.assertEqual((spot["lat"], spot["lng"]), (1.294986, 103.866214))
        self.assertEqual(link["activity"], "kayak")
        self.assertFalse(any("spot_wind_sectors" in s or "spot_launch_points" in s for s, _ in b.writes()),
                         "a reservoir has no shore sectors and no launch-point row")

    def test_settings_hide_the_tide_and_let_every_kayak_level_see_conditions(self):
        cfg = public_config(json.loads(json.dumps(M.SPOT_ACTIVITY_CONFIG)), KAYAK_LEVELS)
        self.assertIs(cfg["show_tide"], False)
        self.assertEqual(cfg["conditions_levels"], list(KAYAK_LEVELS))
        self.assertNotIn("note", cfg, "no note box, as at the other spots")
        self.assertEqual(cfg["review_status"], "unreviewed")

    def test_upgrade_leaves_an_existing_spot_alone_and_stops_without_kayak(self):
        b = FakeBind(spot=True)
        run(M.upgrade, b)
        self.assertEqual(b.writes(), [])
        with self.assertRaises(RuntimeError):
            run(M.upgrade, FakeBind(activity=False))

    def test_downgrade_removes_only_a_private_spot(self):
        b = FakeBind(spot=True)
        run(M.downgrade, b)
        self.assertEqual(len(b.writes()), 2)
        self.assertTrue(all("DELETE" in s for s, _ in b.writes()))
        with self.assertRaises(RuntimeError):
            run(M.downgrade, FakeBind(spot=True, is_public=True))
        missing = FakeBind()
        run(M.downgrade, missing)
        self.assertEqual(missing.writes(), [])


if __name__ == "__main__":
    unittest.main()
