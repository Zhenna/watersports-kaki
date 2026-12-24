import importlib.util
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


M = load("c9e4b2a7f638")


class SweepAndFood(unittest.TestCase):
    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("c9e4b2a7f638", "a2d6f8c3e517"))

    def test_the_sweep_is_going_and_never_the_lead(self):
        self.assertEqual(M.SWEEP_CHECK, "NOT is_sweep OR (state = 'going' AND NOT is_lead)")

    def test_upgrade_adds_both_columns_the_check_and_one_sweep_per_session(self):
        fake_op, fake_sa = mock.MagicMock(), mock.MagicMock()
        fake_sa.text = lambda s: s
        with mock.patch.object(M, "op", new=fake_op), mock.patch.object(M, "sa", new=fake_sa):
            M.upgrade()
        self.assertEqual([c.args[0] for c in fake_op.add_column.call_args_list], ["session_members", "session_members"])
        fake_op.create_check_constraint.assert_called_once_with("ck_members_sweep", "session_members", M.SWEEP_CHECK)
        args, kw = fake_op.create_index.call_args
        self.assertEqual(args, ("uq_session_one_sweep", "session_members", ["session_id"]))
        self.assertEqual((kw["unique"], kw["postgresql_where"]), (True, "is_sweep"))

    def test_downgrade_removes_them(self):
        fake_op = mock.MagicMock()
        with mock.patch.object(M, "op", new=fake_op):
            M.downgrade()
        self.assertEqual(sorted(c.args[1] for c in fake_op.drop_column.call_args_list), ["is_sweep", "up_for_food"])


class EngineAgrees(unittest.TestCase):
    def test_the_engine_has_the_same_two_fields(self):
        from services.sessions.engine import Member
        m = Member("x")
        self.assertEqual((m.sweep, m.up_for_food), (False, False))

    def test_equipment_words(self):
        from services.sessions.engine import equipment, operator_check
        self.assertEqual(equipment("kayak"), "kayaks")
        self.assertEqual(equipment("windsurf"), "boards and sails in the right sizes")
        self.assertEqual(equipment("diving"), "equipment")
        self.assertIn("pay for themselves", operator_check("sup"))
        self.assertIn("enough boards for everyone", operator_check("sup"))


if __name__ == "__main__":
    unittest.main()
