import copy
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


M = load("d9f5b3a8c216")
ROUTES = load("f4c1b7d2a986")
CONFIG = {"conditions_levels": ["no_cert"], "expedition": {"routes": copy.deepcopy([ROUTES.UBIN_VIA_KETAM, *ROUTES.NEW_ROUTES]), **copy.deepcopy(ROUTES._REST)}}


def legs(cfg, slug):
    return {l["label"]: l["heading_deg"] for r in cfg["expedition"]["routes"] if r["slug"] == slug for l in r.get("legs", [])}


class RouteHeadings(unittest.TestCase):
    def test_follows_the_bedok_note_migration(self):
        self.assertEqual(M.down_revision, "c8e4a2f7b915")

    def test_the_old_headings_are_the_stored_ones(self):
        for slug, pairs in M.HEADINGS.items():
            self.assertEqual(legs(CONFIG, slug), {k: v[0] for k, v in pairs.items()}, slug)

    def test_upgrade_moves_only_the_headings(self):
        new = M.turn(CONFIG, True)
        self.assertEqual(legs(new, "pulau-ubin-via-pulau-ketam"), {"A \u2192 B": 35, "B \u2192 C": 82, "C \u2192 A": 240})
        self.assertEqual(legs(new, "pasir-ris-to-changi-beach"), {"A \u2192 B": 88, "B \u2192 A": 268})
        for before, after in zip(CONFIG["expedition"]["routes"], new["expedition"]["routes"]):
            self.assertEqual(before["distance_km"], after["distance_km"])
            self.assertEqual(before.get("window_hours"), after.get("window_hours"))
            self.assertEqual([l["name"] for l in before.get("legs", [])], [l["name"] for l in after.get("legs", [])])
        self.assertEqual(new["conditions_levels"], ["no_cert"])
        self.assertIsNone(M.turn(new, True), "running again changes nothing")

    def test_downgrade_puts_them_back_and_an_edited_heading_stops(self):
        self.assertEqual(M.turn(M.turn(CONFIG, True), False), CONFIG)
        edited = copy.deepcopy(CONFIG)
        edited["expedition"]["routes"][0]["legs"][0]["heading_deg"] = 300
        with self.assertRaises(RuntimeError):
            M.turn(edited, True)
        self.assertIsNone(M.turn({"show_tide": False}, True))


if __name__ == "__main__":
    unittest.main()
