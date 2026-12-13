import importlib.util
import json
import re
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


M = load("a9d3c7e1b524")


class Result:
    def __init__(self, rows=None, scalar=None):
        self._rows, self._scalar = rows or [], scalar

    def first(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def scalar(self):
        return self._scalar


class FakeBind:
    """Stands in for the database connection: it answers the migration's questions and records what it was told to do."""

    def __init__(self, spot=False, same_place=(), activity=True, is_public=False, reviewed=0):
        self.spot, self.same_place, self.activity, self.is_public, self.reviewed = spot, list(same_place), activity, is_public, reviewed
        self.calls = []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.calls.append((sql, params or {}))
        if sql.startswith("SELECT slug FROM spots"):
            return Result([(s,) for s in self.same_place])
        if sql.startswith("SELECT 1 FROM spots"):
            return Result([(1,)] if self.spot else [])
        if sql.startswith("SELECT 1 FROM activities"):
            return Result([(1,)] if self.activity else [])
        if sql.startswith("SELECT is_public"):
            return Result([(self.is_public,)] if self.spot else [])
        if sql.startswith("SELECT count(*)"):
            return Result(scalar=self.reviewed)
        return Result()

    def writes(self):
        return [(s, p) for s, p in self.calls if s.startswith(("INSERT", "DELETE"))]


def run(fn, bind):
    with mock.patch.object(M.op, "get_bind", return_value=bind):
        return fn()


def classify(b):
    b = b % 360
    for lo, hi, cls in M.SECTORS:
        inside = lo <= b <= hi if lo <= hi else (b >= lo or b <= hi)
        if inside:
            return cls
    return None


class TestWhatItSays(unittest.TestCase):
    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("a9d3c7e1b524", "f4c1b7d2a986"))

    def test_the_name_and_slug_are_the_agreed_ones_and_carry_no_brand(self):
        self.assertEqual((M.NAME, M.SLUG), ("Sembawang (Jalan Mempurong)", "sembawang-jalan-mempurong"))
        self.assertRegex(M.SLUG, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        for text in (M.NAME, M.SLUG, M.LAUNCH_NAME, M.LAUNCH_NOTE, M.SECTOR_NOTE):
            self.assertNotIn("passion", text.lower())

    def test_the_launch_is_the_pier_base_and_inside_singapore(self):
        self.assertEqual((M.SPOT_LAT, M.SPOT_LNG), (1.459268, 103.844499))
        self.assertTrue(1.1 < M.SPOT_LAT < 1.5 and 103.6 < M.SPOT_LNG < 104.1)

    def test_the_bearings_agree_with_each_other(self):
        self.assertEqual((M.SHORE_BEARING_DEG, M.SEA_BEARING_DEG), (123.0, 33.0))
        self.assertEqual((M.SHORE_BEARING_DEG - 90) % 360, M.SEA_BEARING_DEG)       # the sea is a quarter turn from the shore

    def test_the_station_and_region(self):
        self.assertEqual((M.NEA_STATION, M.FORECAST_REGION), ("S104", "north"))

    def test_it_is_kayak_only_private_and_has_no_tide(self):
        self.assertFalse(M.IS_PUBLIC)
        self.assertIn("ARRAY['kayak']::text[]", M.INSERT_SPOT_SQL)
        self.assertTrue(M.INSERT_SPOT_SQL.rstrip().endswith("false)"))
        self.assertEqual(M.SPOT_ACTIVITY_CONFIG["show_tide"], False)
        self.assertEqual(M.SPOT_ACTIVITY_CONFIG["review_status"], "unreviewed")
        self.assertEqual(M.SPOT_ACTIVITY_CONFIG["conditions_levels"], ["no_cert", "star_1", "star_2", "star_3_plus"])

    def test_the_notes_say_concrete_and_not_reviewed_and_promise_nothing_about_rentals(self):
        self.assertIn("concrete", M.LAUNCH_NOTE.lower())
        for note in (M.LAUNCH_NOTE, M.SECTOR_NOTE):
            self.assertIn("Not reviewed", note)
            self.assertIn("123 degrees", note)
        self.assertNotIn("note", M.SPOT_ACTIVITY_CONFIG)                              # no rental rules until the outlet confirms them


class TestTheBands(unittest.TestCase):
    def test_they_are_the_quarter_compass_bands_from_the_drawing(self):
        self.assertEqual(M.SECTORS, [(168.0, 258.0, "offshore"), (258.001, 348.0, "cross_shore"),
                                     (348.001, 77.999, "onshore"), (78.0, 167.999, "cross_shore")])

    def test_the_same_rule_gives_the_pasir_ris_bands(self):
        self.assertEqual(M.sectors_for(42.0), [(177, 267, "offshore"), (267.001, 357, "cross_shore"),
                                               (357.001, 86.999, "onshore"), (87, 176.999, "cross_shore")])

    def test_every_bearing_is_in_exactly_one_band(self):
        for i in range(0, 7200):
            b = i / 20                                                                 # every 0.05 degree
            hits = [c for lo, hi, c in M.SECTORS if (lo <= b <= hi if lo <= hi else (b >= lo or b <= hi))]
            if 77.999 < b < 78 or 167.999 < b < 168 or 257.999 < b < 258 or 347.999 < b < 348:
                continue                                                               # the 0.001 seam between two bands
            self.assertEqual(len(hits), 1, b)

    def test_the_directions_mean_what_they_should(self):
        self.assertEqual(classify(33), "onshore")                                      # from the sea
        self.assertEqual(classify(0), "onshore")
        self.assertEqual(classify(213), "offshore")                                    # from the land
        self.assertEqual(classify(123), "cross_shore")
        self.assertEqual(classify(303), "cross_shore")

    def test_the_edges_go_to_the_more_cautious_class(self):
        self.assertEqual((classify(168), classify(258)), ("offshore", "offshore"))
        self.assertEqual((classify(348), classify(78)), ("cross_shore", "cross_shore"))


class TestDeciding(unittest.TestCase):
    def test_an_existing_spot_with_this_slug_is_left_alone(self):
        self.assertEqual(M.decide_upgrade(True, [], True), "skip")
        self.assertEqual(M.decide_upgrade(True, ["another"], False), "skip")

    def test_another_spot_in_the_same_place_stops_it(self):
        with self.assertRaisesRegex(RuntimeError, "within 100 m of this launch point: some-spot"):
            M.decide_upgrade(False, ["some-spot"], True)

    def test_a_missing_activity_stops_it(self):
        with self.assertRaisesRegex(RuntimeError, "'kayak' activity was not found"):
            M.decide_upgrade(False, [], False)

    def test_otherwise_it_inserts(self):
        self.assertEqual(M.decide_upgrade(False, [], True), "insert")

    def test_downgrade_removes_only_a_private_unreviewed_spot(self):
        self.assertEqual(M.decide_downgrade(False, False, 0), "skip")
        self.assertEqual(M.decide_downgrade(True, False, 0), "delete")
        with self.assertRaisesRegex(RuntimeError, "is public now"):
            M.decide_downgrade(True, True, 0)
        with self.assertRaisesRegex(RuntimeError, "2 reviewed row"):
            M.decide_downgrade(True, False, 2)


class TestUpgrade(unittest.TestCase):
    def test_a_clean_database_gets_one_spot_one_link_one_launch_and_four_bands(self):
        bind = FakeBind()
        run(M.upgrade, bind)
        w = bind.writes()
        kinds = [s.split(" (")[0] for s, _ in w]
        self.assertEqual(kinds, ["INSERT INTO spots", "INSERT INTO spot_activities", "INSERT INTO spot_launch_points"] + ["INSERT INTO spot_wind_sectors"] * 4)
        spot = w[0][1]
        self.assertEqual((spot["slug"], spot["name"], spot["station"], spot["region"], spot["lat"], spot["lng"]),
                         (M.SLUG, M.NAME, "S104", "north", 1.459268, 103.844499))
        self.assertEqual(json.loads(w[1][1]["config"]), M.SPOT_ACTIVITY_CONFIG)
        launch = w[2][1]
        self.assertEqual((launch["shore"], launch["sea"], launch["slug"]), (123.0, 33.0, M.SLUG))
        self.assertEqual([(p["lo"], p["hi"], p["cls"]) for _, p in w[3:]], M.SECTORS)

    def test_an_existing_spot_changes_nothing(self):
        bind = FakeBind(spot=True)
        run(M.upgrade, bind)
        self.assertEqual(bind.writes(), [])

    def test_another_spot_in_the_same_place_changes_nothing_and_says_so(self):
        bind = FakeBind(same_place=["some-spot"])
        with self.assertRaises(RuntimeError):
            run(M.upgrade, bind)
        self.assertEqual(bind.writes(), [])

    def test_a_different_sembawang_spot_is_not_in_the_way(self):
        bind = FakeBind(same_place=[])                                                 # sembawang-park is elsewhere: the question finds nothing
        run(M.upgrade, bind)
        self.assertEqual(len(bind.writes()), 7)

    def test_the_question_asked_is_about_the_name_and_the_place_not_the_word_sembawang(self):
        bind = FakeBind()
        run(M.upgrade, bind)
        sql, params = next((s, p) for s, p in bind.calls if s.startswith("SELECT slug FROM spots"))
        self.assertNotIn("sembawang%", sql.lower())
        self.assertEqual(params, {"slug": M.SLUG, "name": M.NAME, "lat": M.SPOT_LAT, "lng": M.SPOT_LNG, "metres": 100})

    def test_a_missing_activity_changes_nothing_and_says_so(self):
        bind = FakeBind(activity=False)
        with self.assertRaises(RuntimeError):
            run(M.upgrade, bind)
        self.assertEqual(bind.writes(), [])


class TestDowngrade(unittest.TestCase):
    def test_a_private_unreviewed_spot_is_removed_child_rows_first(self):
        bind = FakeBind(spot=True)
        run(M.downgrade, bind)
        deletes = [s for s, _ in bind.writes()]
        self.assertEqual([re.search(r"DELETE FROM (\w+)", s).group(1) for s in deletes],
                         ["spot_wind_sectors", "spot_launch_points", "spot_activities", "spots"])
        self.assertTrue(deletes[-1].endswith("is_public = false"))

    def test_a_public_spot_or_reviewed_work_is_never_removed(self):
        for kw in ({"is_public": True}, {"reviewed": 1}):
            bind = FakeBind(spot=True, **kw)
            with self.assertRaises(RuntimeError):
                run(M.downgrade, bind)
            self.assertEqual(bind.writes(), [], kw)

    def test_no_spot_changes_nothing(self):
        bind = FakeBind(spot=False)
        run(M.downgrade, bind)
        self.assertEqual(bind.writes(), [])


if __name__ == "__main__":
    unittest.main()
