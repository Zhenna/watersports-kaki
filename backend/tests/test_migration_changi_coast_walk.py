import glob
import importlib.util
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load():
    path = glob.glob(os.path.join(VERSIONS, "b8d4f2a6c391_*.py"))
    assert len(path) == 1, "the Changi Coast Walk migration file was not found"
    spec = importlib.util.spec_from_file_location("changi_coast_walk_migration", path[0])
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
        for edge in (0, 28.999, 29, 29.001, 118.999, 119, 119.001, 208.999, 209, 298.999, 299, 359.999):
            self.assertEqual(len(classify(edge)), 1, edge)

    def test_the_sea_side_is_onshore_and_the_land_side_is_offshore(self):
        self.assertEqual(classify(M.SEA_BEARING_DEG), ["onshore"])
        self.assertEqual(classify((M.SEA_BEARING_DEG + 180) % 360), ["offshore"])
        self.assertEqual(classify(164), ["onshore"])           # a south-south-easterly blows from the sea onto the beach
        self.assertEqual(classify(344), ["offshore"])          # a north-north-westerly blows off the land
        self.assertEqual(classify(74), ["cross_shore"])        # along the shore
        self.assertEqual(classify(254), ["cross_shore"])
        self.assertEqual(classify(45), ["cross_shore"])        # a north-easterly runs along this shore

    def test_boundaries_go_to_the_more_cautious_class(self):
        self.assertEqual(classify(299), ["offshore"])          # offshore wins against cross-shore
        self.assertEqual(classify(29), ["offshore"])
        self.assertEqual(classify(119), ["cross_shore"])       # cross-shore wins against onshore
        self.assertEqual(classify(209), ["cross_shore"])

    def test_the_onshore_band_is_centred_on_the_sea_bearing(self):
        lo, hi, _ = next(s for s in M.SECTORS if s[2] == "onshore")
        self.assertLess(lo, hi)
        self.assertAlmostEqual((lo + hi) / 2, M.SEA_BEARING_DEG, places=1)

    def test_the_offshore_band_is_centred_on_the_land_bearing_and_wraps_through_north(self):
        lo, hi, _ = next(s for s in M.SECTORS if s[2] == "offshore")
        self.assertGreater(lo, hi)
        self.assertAlmostEqual(((lo + hi + 360) / 2) % 360, (M.SEA_BEARING_DEG + 180) % 360, places=1)

    def test_values_fit_the_table_checks(self):
        for lo, hi, cls in M.SECTORS:
            self.assertTrue(0 <= lo <= 360 and 0 <= hi <= 360)
            self.assertIn(cls, ("onshore", "cross_shore", "offshore"))


class LaunchPoint(unittest.TestCase):
    def test_bearings_are_a_quarter_turn_apart_and_in_range(self):
        self.assertIn((M.SEA_BEARING_DEG - M.SHORE_BEARING_DEG) % 360, (90, 270))
        self.assertTrue(0 <= M.SHORE_BEARING_DEG <= 360 and 0 <= M.SEA_BEARING_DEG <= 360)

    def test_the_sea_is_on_the_same_side_as_east_coast(self):
        self.assertAlmostEqual(M.SEA_BEARING_DEG, 165, delta=5)

    def test_the_sea_is_the_opposite_side_to_changi_beach(self):
        changi_beach_sea = 21
        self.assertGreater(abs(((M.SEA_BEARING_DEG - changi_beach_sea) + 180) % 360 - 180), 90)

    def test_coordinates_are_at_the_changi_coast_walk_launch(self):
        self.assertTrue(1.31 < M.SPOT_LAT < 1.32)
        self.assertTrue(103.97 < M.SPOT_LNG < 103.99)
        self.assertEqual(M.FORECAST_REGION, "east")
        self.assertIn(M.FORECAST_REGION, ("north", "south", "east", "west", "central"))

    def test_it_is_not_the_changi_beach_spot(self):
        self.assertNotEqual(M.SLUG, "changi-beach-carpark-2")
        self.assertGreater(abs(M.SPOT_LAT - 1.391819), 0.05)      # about 8.5 km away

    def test_names_are_places_and_not_an_operator(self):
        for text in (M.NAME, M.LAUNCH_NAME, M.SLUG, M.LAUNCH_NOTE, M.SECTOR_NOTE):
            self.assertNotRegex(text.lower(), r"constant|wind sea|passion|aloha|nsrcc")
        self.assertRegex(M.SLUG, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_notes_say_provisional_and_not_reviewed(self):
        for note in (M.LAUNCH_NOTE, M.SECTOR_NOTE):
            self.assertTrue(note.startswith("Provisional:"))
            self.assertIn("Not reviewed", note)


class Station(unittest.TestCase):
    def test_it_is_mapped_to_the_nearest_reporting_station(self):
        self.assertEqual(M.NEA_STATION_ID, "S910")
        self.assertIn(":station", M.INSERT_SPOT_SQL)
        self.assertNotIn("NULL, :region", M.INSERT_SPOT_SQL)


class ActivityFacts(unittest.TestCase):
    def test_lessons_and_rental_are_run_here_with_no_level_limit(self):
        self.assertIs(M.LINK_CONFIG["lessons_here"], True)
        self.assertIs(M.LINK_CONFIG["equipment_rental"], True)
        self.assertNotIn("conditions_levels", M.LINK_CONFIG)
        self.assertNotIn("self_launch", M.LINK_CONFIG)
        self.assertEqual(M.LINK_CONFIG["review_status"], "unreviewed")

    def test_the_config_is_only_written_while_it_is_still_empty(self):
        self.assertIn("sa.config = '{}'::jsonb", M.UPDATE_LINK_CONFIG_SQL)
        self.assertIn("CAST(:cfg AS jsonb)", M.UPDATE_LINK_CONFIG_SQL)
        self.assertIn("s.slug = :slug", M.UPDATE_LINK_CONFIG_SQL)
        self.assertIn("a.slug = :activity", M.UPDATE_LINK_CONFIG_SQL)

    def test_the_config_names_no_operator(self):
        self.assertNotRegex(str(M.LINK_CONFIG).lower(), r"constant|passion|aloha|nsrcc")


class Privacy(unittest.TestCase):
    def test_the_spot_is_added_private_and_for_windsurf_only(self):
        self.assertIs(M.IS_PUBLIC, False)
        self.assertIn("false", M.INSERT_SPOT_SQL.lower())
        self.assertIn("ARRAY['windsurf']", M.INSERT_SPOT_SQL)
        self.assertEqual(M.ACTIVITY_SLUG, "windsurf")

    def test_nothing_is_marked_reviewed(self):
        for sql in (M.INSERT_LAUNCH_SQL, M.INSERT_SECTOR_SQL):
            self.assertNotIn("reviewed_by", sql)
            self.assertNotIn("reviewed_at", sql)

    def test_it_only_writes_to_the_expected_tables(self):
        tables = set()
        for sql in (M.INSERT_SPOT_SQL, M.INSERT_LINK_SQL, M.INSERT_LAUNCH_SQL, M.INSERT_SECTOR_SQL):
            tables.add(re.match(r"INSERT INTO (\w+)", sql).group(1))
        tables.add(re.match(r"UPDATE (\w+)", M.UPDATE_LINK_CONFIG_SQL).group(1))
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


def _read_all():
    out = []
    for path in glob.glob(os.path.join(VERSIONS, "*.py")):
        with open(path, encoding="utf-8") as fh:
            out.append((os.path.basename(path), fh.read()))
    return out


class Chain(unittest.TestCase):
    def test_it_follows_the_spot_activity_config_migration(self):
        self.assertEqual(M.down_revision, "f6a3d1c8b207")

    def test_the_parent_migration_file_is_in_the_versions_folder(self):
        parents = [n for n, t in _read_all() if re.search(rf'^revision\s*=\s*"{M.down_revision}"', t, re.M)]
        self.assertEqual(len(parents), 1, f"no migration file has revision {M.down_revision}: copy it into alembic/versions")

    def test_nothing_else_follows_the_same_parent(self):
        followers = [n for n, t in _read_all() if re.search(rf'^down_revision\s*=\s*"{M.down_revision}"', t, re.M)]
        self.assertEqual(len(followers), 1, f"two migrations follow {M.down_revision}: {followers}")


if __name__ == "__main__":
    unittest.main()
