import importlib.util
import unittest
from pathlib import Path

from services import expedition as E
from services.spot_config import public_config

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("d2b7e4c9a316")
ROUTES = load("b6e2d8f4a173")
KEYS = ROUTES.BASE_CONFIG["conditions_levels"]


class Note(unittest.TestCase):
    def test_it_starts_from_what_the_routes_migration_left(self):
        self.assertEqual(M.FROM_CONFIG, ROUTES.TO_CONFIG)
        self.assertEqual(M.SPOT_SLUG, ROUTES.SPOT_SLUG)

    def test_only_the_note_is_added(self):
        without = {**M.TO_CONFIG, "expedition": {k: v for k, v in M.TO_CONFIG["expedition"].items() if k != "operator_note"}}
        self.assertEqual(without, M.FROM_CONFIG)

    def test_the_note_reaches_the_page_whole(self):
        cleaned = public_config(M.TO_CONFIG, KEYS)
        self.assertEqual(cleaned["expedition"]["operator_note"], M.OPERATOR_NOTE)
        self.assertLessEqual(len(M.OPERATOR_NOTE), E.MAX_OPERATOR_NOTE)

    def test_it_names_the_operator_and_asks_for_the_group_details(self):
        for text in ("PAssion WaVe Sembawang", "who is leading", "most experienced", "certification", "where it was obtained"):
            self.assertIn(text, M.OPERATOR_NOTE)

    def test_the_routes_are_unchanged(self):
        self.assertEqual(M.TO_CONFIG["expedition"]["routes"], ROUTES.TO_CONFIG["expedition"]["routes"])


class Guard(unittest.TestCase):
    def test_updates_skips_and_stops_as_the_other_route_migrations_do(self):
        self.assertEqual(M.decide(True, M.FROM_CONFIG, M.FROM_CONFIG, M.TO_CONFIG), "update")
        self.assertEqual(M.decide(True, M.TO_CONFIG, M.FROM_CONFIG, M.TO_CONFIG), "skip")
        self.assertEqual(M.decide(False, None, M.FROM_CONFIG, M.TO_CONFIG), "skip")
        with self.assertRaises(RuntimeError):
            M.decide(True, {**M.FROM_CONFIG, "show_tide": True}, M.FROM_CONFIG, M.TO_CONFIG)

    def test_downgrade_goes_back_exactly(self):
        self.assertEqual(M.decide(True, M.TO_CONFIG, M.TO_CONFIG, M.FROM_CONFIG), "update")

    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("d2b7e4c9a316", "c5f1a8e3d297"))


class Cleaning(unittest.TestCase):
    BASE = ROUTES.TO_CONFIG["expedition"]

    def test_no_note_means_no_key(self):
        self.assertNotIn("operator_note", E.clean_expedition(self.BASE, KEYS))

    def test_a_bad_note_is_dropped_and_the_rest_still_works(self):
        for bad in (123, "", "   ", "x" * (E.MAX_OPERATOR_NOTE + 1), "a\x07b", None, ["a"]):
            out = E.clean_expedition({**self.BASE, "operator_note": bad}, KEYS)
            self.assertIsNotNone(out, repr(bad))
            self.assertNotIn("operator_note", out, repr(bad))

    def test_spaces_and_line_breaks_are_tidied(self):
        out = E.clean_expedition({**self.BASE, "operator_note": "  Call   them\nfirst. "}, KEYS)
        self.assertEqual(out["operator_note"], "Call them first.")


if __name__ == "__main__":
    unittest.main()
