import glob
import importlib.util
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load():
    path = glob.glob(os.path.join(VERSIONS, "d3e8a6b4f915_*.py"))
    assert len(path) == 1, "the Changi station migration file was not found"
    spec = importlib.util.spec_from_file_location("changi_station_migration", path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load()


class Upgrade(unittest.TestCase):
    def test_an_unmapped_spot_is_updated(self):
        self.assertEqual(M.decide_upgrade(True, None), "update")

    def test_a_spot_already_on_s199_or_missing_is_left_alone(self):
        self.assertEqual(M.decide_upgrade(True, "S199"), "skip")
        self.assertEqual(M.decide_upgrade(False, None), "skip")

    def test_a_spot_mapped_to_something_else_stops_with_an_error(self):
        for other in ("S910", "S107", "S24", ""):
            with self.assertRaises(RuntimeError, msg=repr(other)) as cm:
                M.decide_upgrade(True, other)
            self.assertIn("Nothing was changed", str(cm.exception))


class Downgrade(unittest.TestCase):
    def test_it_clears_the_station_only_while_it_is_still_s199(self):
        self.assertEqual(M.decide_downgrade(True, "S199"), "update")
        self.assertEqual(M.decide_downgrade(True, "S910"), "skip")
        self.assertEqual(M.decide_downgrade(True, None), "skip")
        self.assertEqual(M.decide_downgrade(False, None), "skip")


class Facts(unittest.TestCase):
    def test_the_slug_and_station(self):
        self.assertEqual(M.SPOT_SLUG, "changi-beach-carpark-2")
        self.assertRegex(M.NEW_STATION, r"^S\d+$")
        self.assertEqual(M.NEW_STATION, "S199")


class Chain(unittest.TestCase):
    def test_it_follows_the_changi_beach_migration_and_is_the_only_new_head(self):
        self.assertEqual(M.down_revision, "a4f9c2d17e63")
        followers = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"a4f9c2d17e63"', fh.read(), re.M):
                    followers += 1
        self.assertEqual(followers, 1, "two migrations follow a4f9c2d17e63")


if __name__ == "__main__":
    unittest.main()
