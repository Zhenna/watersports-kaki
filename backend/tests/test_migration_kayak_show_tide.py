import importlib.util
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


M = load("f6b2d9a4c718")
PASIR_RIS = load("f4c1b7d2a986").TO_CONFIG          # Pasir Ris's kayak settings as they stand
SEMBAWANG = load("e4a9c1f7b285").TO_CONFIG          # Sembawang's kayak settings as they stand
KEYS = ["no_cert", "star_1", "star_2", "star_3_plus"]


class Upgrade(unittest.TestCase):
    def test_both_spots_had_the_tide_hidden(self):
        self.assertIs(PASIR_RIS.get("show_tide"), False)
        self.assertIs(SEMBAWANG.get("show_tide"), False)

    def test_the_tide_is_shown_and_nothing_else_changes(self):
        for cfg in (PASIR_RIS, SEMBAWANG):
            new = M.shown(cfg)
            self.assertNotIn("show_tide", new)
            self.assertEqual({**new, "show_tide": False}, cfg)
            self.assertNotIn("show_tide", public_config(new, KEYS))       # the page then shows the tide

    def test_settings_that_already_show_the_tide_are_left_alone(self):
        for cfg in ({}, {"show_tide": True}, {"equipment_rental": True}, None, "x", {"show_tide": "false"}):
            self.assertIsNone(M.shown(cfg), repr(cfg))


class Downgrade(unittest.TestCase):
    def test_it_hides_the_tide_again_exactly(self):
        for cfg in (PASIR_RIS, SEMBAWANG):
            self.assertEqual(M.hidden(M.shown(cfg)), cfg)

    def test_a_spot_that_sets_show_tide_either_way_is_left_alone(self):
        self.assertIsNone(M.hidden({"show_tide": True}))
        self.assertIsNone(M.hidden({"show_tide": False}))
        self.assertIsNone(M.hidden(None))

    def test_only_the_two_spots_that_had_it_hidden(self):
        self.assertEqual(set(M.HIDDEN_BEFORE), {"pasir-ris-beach-carpark-e", "sembawang-jalan-mempurong"})


class Chain(unittest.TestCase):
    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("f6b2d9a4c718", "e4a9c1f7b285"))

    def test_it_only_ever_writes_kayak_settings(self):
        self.assertEqual(M.ACTIVITY_SLUG, "kayak")
        self.assertIn("a.slug = :activity", M.SELECT_LINKS_SQL)


if __name__ == "__main__":
    unittest.main()
