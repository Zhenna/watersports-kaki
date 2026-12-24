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


M = load("a2d6f8c3e517")
STEP1 = load("f6a2c8e4b071")


class OrganiserRoute(unittest.TestCase):
    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("a2d6f8c3e517", "f6a2c8e4b071"))

    def test_it_starts_from_step_1s_routes_and_adds_organiser(self):
        self.assertEqual(M.OLD_ROUTES, STEP1.JOIN_ROUTES)
        self.assertEqual(M.NEW_ROUTES, ("organiser", "listing", "link", "code", "past_kaki_invite"))
        self.assertEqual(M.route_check(M.NEW_ROUTES),
                         "join_route IN ('organiser', 'listing', 'link', 'code', 'past_kaki_invite')")

    def test_the_engine_uses_the_same_routes(self):
        from services.sessions.engine import JOIN_ROUTES
        self.assertTrue(set(M.NEW_ROUTES) <= set(JOIN_ROUTES))           # later migrations add more (d8e4a6c2b913)

    def test_upgrade_replaces_the_check(self):
        fake_op = mock.MagicMock()
        with mock.patch.object(M, "op", new=fake_op):
            M.upgrade()
        fake_op.drop_constraint.assert_called_once_with("ck_members_join_route", "session_members", type_="check")
        fake_op.create_check_constraint.assert_called_once_with(
            "ck_members_join_route", "session_members", M.route_check(M.NEW_ROUTES))

    def test_downgrade_refuses_while_organiser_rows_exist(self):
        with self.assertRaises(RuntimeError):
            M.downgrade_allowed(2)
        self.assertTrue(M.downgrade_allowed(0))


if __name__ == "__main__":
    unittest.main()
