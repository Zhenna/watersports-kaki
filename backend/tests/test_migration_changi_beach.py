import glob
import importlib.util
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load():
    path = glob.glob(os.path.join(VERSIONS, "a4f9c2d17e63_*.py"))
    assert len(path) == 1, "the Changi Beach migration file was not found"
    spec = importlib.util.spec_from_file_location("changi_beach_migration", path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load()


def classify(bearing):
    """The class of a wind FROM `bearing`, read the way the sectors are defined: clockwise from -> to, may wrap."""
    hits = []
    for lo, hi, cls in M.SECTORS:
        inside = (lo <= bearing <= hi) if lo <= hi else (bearing >= lo or bearing <= hi)
        if inside:
            hits.append(cls)
    return hits


class Sectors(unittest.TestCase):
    def test_every_degree_is_in_exactly_one_sector(self):
        b = 0.0
        while b < 360:
            self.assertEqual(len(classify(b)), 1, f"{b} matched {classify(b)}")
            b += 0.25
        for edge in (0, 65.999, 66, 155.999, 156, 246, 246.001, 336, 336.001, 359.999):
            self.assertEqual(len(classify(edge)), 1, edge)

    def test_the_sea_side_is_onshore_and_the_land_side_is_offshore(self):
        self.assertEqual(classify(M.SEA_BEARING_DEG), ["onshore"])
        self.assertEqual(classify((M.SEA_BEARING_DEG + 180) % 360), ["offshore"])
        self.assertEqual(classify(45), ["onshore"])            # a north-easterly blows from the sea onto the beach
        self.assertEqual(classify(0), ["onshore"])
        self.assertEqual(classify(207), ["offshore"])          # a south-south-westerly blows off the land
        self.assertEqual(classify(111), ["cross_shore"])       # along the shore
        self.assertEqual(classify(291), ["cross_shore"])

    def test_boundaries_go_to_the_more_cautious_class(self):
        self.assertEqual(classify(156), ["offshore"])          # offshore wins against cross-shore
        self.assertEqual(classify(246), ["offshore"])
        self.assertEqual(classify(336), ["cross_shore"])       # cross-shore wins against onshore
        self.assertEqual(classify(66), ["cross_shore"])

    def test_the_onshore_band_is_centred_on_the_sea_bearing(self):
        lo, hi, _ = next(s for s in M.SECTORS if s[2] == "onshore")
        self.assertGreater(lo, hi)                              # it wraps through north
        centre = ((lo + hi + 360) / 2) % 360
        self.assertAlmostEqual(centre, M.SEA_BEARING_DEG, places=1)

    def test_the_offshore_band_is_centred_on_the_land_bearing(self):
        lo, hi, _ = next(s for s in M.SECTORS if s[2] == "offshore")
        self.assertAlmostEqual((lo + hi) / 2, (M.SEA_BEARING_DEG + 180) % 360, places=1)

    def test_values_fit_the_table_checks(self):
        for lo, hi, cls in M.SECTORS:
            self.assertTrue(0 <= lo <= 360 and 0 <= hi <= 360)
            self.assertIn(cls, ("onshore", "cross_shore", "offshore"))


class LaunchPoint(unittest.TestCase):
    def test_bearings_are_a_quarter_turn_apart_and_in_range(self):
        self.assertIn((M.SHORE_BEARING_DEG - M.SEA_BEARING_DEG) % 360, (90, 270))
        self.assertTrue(0 <= M.SHORE_BEARING_DEG <= 360 and 0 <= M.SEA_BEARING_DEG <= 360)

    def test_the_sea_is_the_opposite_side_to_east_coast(self):
        east_coast_sea = 165
        self.assertNotAlmostEqual(M.SEA_BEARING_DEG, east_coast_sea, delta=60)

    def test_coordinates_are_at_changi_beach(self):
        self.assertTrue(1.38 < M.SPOT_LAT < 1.40)
        self.assertTrue(103.98 < M.SPOT_LNG < 104.00)
        self.assertEqual(M.FORECAST_REGION, "east")
        self.assertIn(M.FORECAST_REGION, ("north", "south", "east", "west", "central"))

    def test_names_are_places_and_not_an_operator(self):
        for text in (M.NAME, M.LAUNCH_NAME, M.SLUG):
            self.assertNotRegex(text.lower(), r"constant|wind sea|passion|aloha|nsrcc")
        self.assertRegex(M.SLUG, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_notes_say_provisional_and_not_reviewed(self):
        for note in (M.LAUNCH_NOTE, M.SECTOR_NOTE):
            self.assertTrue(note.startswith("Provisional:"))
            self.assertIn("Not reviewed", note)


class Privacy(unittest.TestCase):
    def test_the_spot_is_added_private_and_for_windsurf_only(self):
        self.assertIs(M.IS_PUBLIC, False)
        self.assertIn("false", M.INSERT_SPOT_SQL.lower())
        self.assertIn("ARRAY['windsurf']", M.INSERT_SPOT_SQL)
        self.assertIn("NULL, :region", M.INSERT_SPOT_SQL)         # no station mapped yet
        self.assertEqual(M.ACTIVITY_SLUG, "windsurf")

    def test_nothing_is_marked_reviewed(self):
        for sql in (M.INSERT_LAUNCH_SQL, M.INSERT_SECTOR_SQL):
            self.assertNotIn("reviewed_by", sql)
            self.assertNotIn("reviewed_at", sql)

    def test_it_only_writes_to_the_expected_tables(self):
        tables = set()
        for sql in (M.INSERT_SPOT_SQL, M.INSERT_LINK_SQL, M.INSERT_LAUNCH_SQL, M.INSERT_SECTOR_SQL):
            tables.add(re.match(r"INSERT INTO (\w+)", sql).group(1))
        self.assertEqual(tables, {"spots", "spot_activities", "spot_launch_points", "spot_wind_sectors"})


class Decisions(unittest.TestCase):
    def test_upgrade_inserts_only_when_the_spot_is_new_and_windsurf_exists(self):
        self.assertEqual(M.decide_upgrade(False, True), "insert")
        self.assertEqual(M.decide_upgrade(True, True), "skip")
        self.assertEqual(M.decide_upgrade(True, False), "skip")

    def test_upgrade_stops_when_windsurf_is_missing(self):
        with self.assertRaises(RuntimeError) as cm:
            M.decide_upgrade(False, False)
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_downgrade_removes_only_a_private_unreviewed_spot(self):
        self.assertEqual(M.decide_downgrade(True, False, 0), "delete")
        self.assertEqual(M.decide_downgrade(False, False, 0), "skip")

    def test_downgrade_stops_for_a_public_or_reviewed_spot(self):
        with self.assertRaises(RuntimeError):
            M.decide_downgrade(True, True, 0)
        with self.assertRaises(RuntimeError):
            M.decide_downgrade(True, False, 2)


class Chain(unittest.TestCase):
    def test_it_follows_the_s910_migration_and_is_the_only_new_head(self):
        self.assertEqual(M.down_revision, "c8a1d4e7f203")
        heads_after_s910 = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"c8a1d4e7f203"', fh.read(), re.M):
                    heads_after_s910 += 1
        self.assertEqual(heads_after_s910, 1, "two migrations follow c8a1d4e7f203")


if __name__ == "__main__":
    unittest.main()
