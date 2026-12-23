import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("c8e4a2f7b915")
ADD = load("b7d2e9f4a6c1")


class Result:
    def __init__(self, rows):
        self._rows = rows

    def first(self):
        return self._rows[0] if self._rows else None


class FakeBind:
    def __init__(self, config):
        self.config, self.updates = config, []

    def execute(self, stmt, params=None):
        if str(stmt).startswith("SELECT"):
            return Result([(self.config,)] if self.config is not None else [])
        self.updates.append(json.loads(params["config"]))
        return Result([])


def run(fn, bind):
    fake_sa, fake_op = mock.Mock(), mock.Mock()
    fake_sa.text = lambda sql: sql
    fake_op.get_bind.return_value = bind
    with mock.patch.object(M, "op", new=fake_op), mock.patch.object(M, "sa", new=fake_sa):
        fn()


class DropBedokNote(unittest.TestCase):
    def test_follows_the_spot_and_matches_its_note_word_for_word(self):
        self.assertEqual(M.down_revision, ADD.revision)
        self.assertEqual(M.NOTE, ADD.SPOT_ACTIVITY_CONFIG["note"])

    def test_upgrade_removes_only_the_note(self):
        b = FakeBind(dict(ADD.SPOT_ACTIVITY_CONFIG))
        run(M.upgrade, b)
        want = {k: v for k, v in ADD.SPOT_ACTIVITY_CONFIG.items() if k != "note"}
        self.assertEqual(b.updates, [want])

    def test_a_changed_note_stops_and_a_missing_one_or_spot_is_left_alone(self):
        with self.assertRaises(RuntimeError):
            run(M.upgrade, FakeBind({**ADD.SPOT_ACTIVITY_CONFIG, "note": "edited"}))
        for cfg in ({"show_tide": False}, None):
            b = FakeBind(cfg)
            run(M.upgrade, b)
            self.assertEqual(b.updates, [])

    def test_downgrade_puts_it_back(self):
        start = {k: v for k, v in ADD.SPOT_ACTIVITY_CONFIG.items() if k != "note"}
        b = FakeBind(start)
        run(M.downgrade, b)
        self.assertEqual(b.updates, [ADD.SPOT_ACTIVITY_CONFIG])


if __name__ == "__main__":
    unittest.main()
