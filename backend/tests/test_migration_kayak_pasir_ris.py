import glob
import importlib.util
import json
import os
import re
import unittest

from services.levels import EXTRA_KEYS, KNOWN_KEYS, default_level, levels_for
from services.spot_config import MAX_NOTE, public_config

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load(prefix, name):
    path = glob.glob(os.path.join(VERSIONS, f"{prefix}_*.py"))
    assert len(path) == 1, f"the {name} migration file was not found"
    spec = importlib.util.spec_from_file_location(name, path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


L = load("e1b7c3a9d604", "kayak_levels_migration")
P = load("a2d6f8b4c915", "pasir_ris_migration")


def classify(bearing):
    hits = []
    for lo, hi, cls in P.SECTORS:
        inside = (lo <= bearing <= hi) if lo <= hi else (bearing >= lo or bearing <= hi)
        if inside:
            hits.append(cls)
    return hits


class Levels(unittest.TestCase):
    def test_the_levels_are_valid_and_match_the_known_keys(self):
        got = levels_for({"levels": L.LEVELS})
        self.assertEqual([l["key"] for l in got], ["no_cert", "star_1", "star_2", "star_3_plus"])
        self.assertEqual(tuple(l["key"] for l in got), EXTRA_KEYS)
        for key in EXTRA_KEYS:
            self.assertIn(key, KNOWN_KEYS)

    def test_only_no_certificate_is_the_learner_level_and_the_default_is_one_star(self):
        got = levels_for({"levels": L.LEVELS})
        self.assertEqual([l["key"] for l in got if l["learner"]], ["no_cert"])
        self.assertEqual(default_level(got), "star_1")

    def test_the_patch_is_preview_only_and_not_public(self):
        self.assertIs(L.PATCH["conditions_preview"], True)
        self.assertNotIn("conditions_enabled", L.PATCH)
        self.assertEqual(set(L.PATCH), {"levels", "conditions_preview"})

    def test_the_patch_is_plain_json(self):
        self.assertEqual(json.loads(json.dumps(L.PATCH)), L.PATCH)


class LevelDecisions(unittest.TestCase):
    CFG = {"wind_dependent": True}

    def test_a_fresh_kayak_config_is_updated(self):
        self.assertEqual(L.decide_upgrade(True, self.CFG), "update")
        self.assertEqual(L.decide_upgrade(True, {}), "update")
        self.assertEqual(L.decide_upgrade(True, None), "update")

    def test_already_set_up_is_left_alone(self):
        self.assertEqual(L.decide_upgrade(True, {**self.CFG, **L.PATCH}), "skip")

    def test_different_levels_stop_the_upgrade(self):
        with self.assertRaises(RuntimeError) as cm:
            L.decide_upgrade(True, {"levels": [{"key": "a", "label": "A"}]})
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_a_preview_flag_that_is_not_true_stops_the_upgrade(self):
        with self.assertRaises(RuntimeError):
            L.decide_upgrade(True, {"conditions_preview": False})

    def test_a_missing_kayak_stops_the_upgrade(self):
        with self.assertRaises(RuntimeError):
            L.decide_upgrade(False, None)

    def test_the_downgrade_only_touches_these_levels(self):
        self.assertEqual(L.decide_downgrade(True, {**self.CFG, **L.PATCH}), "update")
        self.assertEqual(L.decide_downgrade(True, {"levels": []}), "skip")
        self.assertEqual(L.decide_downgrade(True, self.CFG), "skip")
        self.assertEqual(L.decide_downgrade(False, None), "skip")

    def test_the_downgrade_stops_when_kayak_is_public(self):
        with self.assertRaises(RuntimeError):
            L.decide_downgrade(True, {**L.PATCH, "conditions_enabled": True})

    def test_it_merges_and_removes_only_its_own_keys(self):
        self.assertIn("||", "".join(open(glob.glob(os.path.join(VERSIONS, "e1b7c3a9d604_*.py"))[0]).read().split()))
        text = open(glob.glob(os.path.join(VERSIONS, "e1b7c3a9d604_*.py"))[0]).read()
        self.assertIn("config - 'levels' - 'conditions_preview'", text)
        self.assertNotIn("SET config = CAST", text)          # never a plain overwrite


class Sectors(unittest.TestCase):
    def test_every_degree_is_in_exactly_one_sector(self):
        b = 0.0
        while b < 360:
            self.assertEqual(len(classify(b)), 1, f"{b} matched {classify(b)}")
            b += 0.25
        for edge in (0, 86.999, 87, 176.999, 177, 267, 267.001, 357, 357.001, 359.999):
            self.assertEqual(len(classify(edge)), 1, edge)

    def test_the_sea_side_is_onshore_and_the_land_side_is_offshore(self):
        self.assertEqual(classify(P.SEA_BEARING_DEG), ["onshore"])
        self.assertEqual(classify((P.SEA_BEARING_DEG + 180) % 360), ["offshore"])
        self.assertEqual(classify(0), ["onshore"])             # a northerly blows from the sea
        self.assertEqual(classify(60), ["onshore"])
        self.assertEqual(classify(222), ["offshore"])          # a south-westerly blows off the land
        self.assertEqual(classify(132), ["cross_shore"])       # along the shore
        self.assertEqual(classify(312), ["cross_shore"])

    def test_boundaries_go_to_the_more_cautious_class(self):
        self.assertEqual(classify(177), ["offshore"])
        self.assertEqual(classify(267), ["offshore"])
        self.assertEqual(classify(357), ["cross_shore"])
        self.assertEqual(classify(87), ["cross_shore"])

    def test_the_bands_are_centred_on_the_sea_and_land_bearings(self):
        lo, hi, _ = next(s for s in P.SECTORS if s[2] == "onshore")
        self.assertGreater(lo, hi)
        self.assertAlmostEqual(((lo + hi + 360) / 2) % 360, P.SEA_BEARING_DEG, places=1)
        lo, hi, _ = next(s for s in P.SECTORS if s[2] == "offshore")
        self.assertAlmostEqual((lo + hi) / 2, (P.SEA_BEARING_DEG + 180) % 360, places=1)

    def test_values_fit_the_table_checks(self):
        for lo, hi, cls in P.SECTORS:
            self.assertTrue(0 <= lo <= 360 and 0 <= hi <= 360)
            self.assertIn(cls, ("onshore", "cross_shore", "offshore"))


class Spot(unittest.TestCase):
    def test_bearings_are_a_quarter_turn_apart(self):
        self.assertIn((P.SHORE_BEARING_DEG - P.SEA_BEARING_DEG) % 360, (90, 270))

    def test_the_sea_is_to_the_north_east_and_the_shore_runs_north_west_to_south_east(self):
        self.assertTrue(30 < P.SEA_BEARING_DEG < 60)
        self.assertTrue(120 < P.SHORE_BEARING_DEG < 150)

    def test_the_launch_is_at_pasir_ris_and_uses_the_east_region_and_s106(self):
        self.assertTrue(1.38 < P.SPOT_LAT < 1.39)
        self.assertTrue(103.94 < P.SPOT_LNG < 103.95)
        self.assertEqual(P.FORECAST_REGION, "east")
        self.assertEqual(P.NEA_STATION, "S106")

    def test_the_name_is_a_place_and_the_slug_is_clean(self):
        for text in (P.NAME, P.LAUNCH_NAME, P.SLUG):
            self.assertNotRegex(text.lower(), r"passion|constant|wind sea|aloha|nsrcc|people")
        self.assertRegex(P.SLUG, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_notes_say_provisional_and_not_reviewed(self):
        for note in (P.LAUNCH_NOTE, P.SECTOR_NOTE):
            self.assertTrue(note.startswith("Provisional:"))
            self.assertIn("Not reviewed", note)


class Privacy(unittest.TestCase):
    def test_the_spot_is_private_and_for_kayak_only(self):
        self.assertIs(P.IS_PUBLIC, False)
        self.assertIn("false", P.INSERT_SPOT_SQL.lower())
        self.assertIn("ARRAY['kayak']", P.INSERT_SPOT_SQL)
        self.assertEqual(P.ACTIVITY_SLUG, "kayak")

    def test_nothing_is_marked_reviewed(self):
        for sql in (P.INSERT_LAUNCH_SQL, P.INSERT_SECTOR_SQL, P.INSERT_LINK_SQL, P.INSERT_SPOT_SQL):
            self.assertNotIn("reviewed_by", sql)
            self.assertNotIn("reviewed_at", sql)
        self.assertEqual(P.SPOT_ACTIVITY_CONFIG["review_status"], "unreviewed")

    def test_it_only_writes_to_the_expected_tables(self):
        tables = {re.match(r"INSERT INTO (\w+)", sql).group(1)
                  for sql in (P.INSERT_SPOT_SQL, P.INSERT_LINK_SQL, P.INSERT_LAUNCH_SQL, P.INSERT_SECTOR_SQL)}
        self.assertEqual(tables, {"spots", "spot_activities", "spot_launch_points", "spot_wind_sectors"})


class SpotFacts(unittest.TestCase):
    def test_every_key_survives_the_server_whitelist_with_the_kayak_levels(self):
        cleaned = public_config(P.SPOT_ACTIVITY_CONFIG, list(EXTRA_KEYS))
        self.assertEqual(cleaned, P.SPOT_ACTIVITY_CONFIG)

    def test_the_levels_that_see_conditions_are_the_stars_and_not_the_learner_level(self):
        self.assertEqual(P.SPOT_ACTIVITY_CONFIG["conditions_levels"], ["star_1", "star_2", "star_3_plus"])
        self.assertNotIn("no_cert", P.SPOT_ACTIVITY_CONFIG["conditions_levels"])
        valid = {l["key"] for l in L.LEVELS}
        for key in P.SPOT_ACTIVITY_CONFIG["conditions_levels"]:
            self.assertIn(key, valid)

    def test_the_note_fits_and_says_it_is_unconfirmed(self):
        note = P.SPOT_ACTIVITY_CONFIG["note"]
        self.assertLessEqual(len(note), MAX_NOTE)
        self.assertIn("not yet confirmed", note)
        self.assertIn("1 Star", note)
        self.assertNotRegex(note.lower(), r"passion|people's association")

    def test_it_claims_no_lessons_and_no_self_launch(self):
        for key in ("lessons_here", "self_launch"):
            self.assertNotIn(key, P.SPOT_ACTIVITY_CONFIG)

    def test_the_config_is_plain_json(self):
        self.assertEqual(json.loads(json.dumps(P.SPOT_ACTIVITY_CONFIG)), P.SPOT_ACTIVITY_CONFIG)


class Decisions(unittest.TestCase):
    def test_upgrade_inserts_only_when_the_spot_is_new_and_kayak_exists(self):
        self.assertEqual(P.decide_upgrade(False, True), "insert")
        self.assertEqual(P.decide_upgrade(True, True), "skip")
        self.assertEqual(P.decide_upgrade(True, False), "skip")

    def test_upgrade_stops_when_kayak_is_missing(self):
        with self.assertRaises(RuntimeError) as cm:
            P.decide_upgrade(False, False)
        self.assertIn("Nothing was changed", str(cm.exception))

    def test_downgrade_removes_only_a_private_unreviewed_spot(self):
        self.assertEqual(P.decide_downgrade(True, False, 0), "delete")
        self.assertEqual(P.decide_downgrade(False, False, 0), "skip")

    def test_downgrade_stops_for_a_public_or_reviewed_spot(self):
        with self.assertRaises(RuntimeError):
            P.decide_downgrade(True, True, 0)
        with self.assertRaises(RuntimeError):
            P.decide_downgrade(True, False, 2)


class Chain(unittest.TestCase):
    def follows(self, parent):
        n = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(rf'^down_revision\s*=\s*"{parent}"', fh.read(), re.M):
                    n += 1
        return n

    def test_the_levels_migration_follows_the_access_note_and_the_spot_follows_it(self):
        self.assertEqual(L.down_revision, "c7e1a9d5b402")
        self.assertEqual(P.down_revision, "e1b7c3a9d604")
        self.assertEqual(self.follows("c7e1a9d5b402"), 1, "two migrations follow c7e1a9d5b402")
        self.assertEqual(self.follows("e1b7c3a9d604"), 1, "two migrations follow e1b7c3a9d604")


if __name__ == "__main__":
    unittest.main()
