import copy
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import nea_nowcast as n  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
SGT = timezone(timedelta(hours=8))
PASIR_RIS_SPOT = (1.3857, 103.9446)
NOW = datetime(2026, 12, 8, 16, 46, tzinfo=SGT)     # ten minutes after NEA's update


def real():
    return json.loads((FIX / "nea_two_hr.json").read_text(encoding="utf-8"))


def camel(obj):
    """The same response with camelCase names, to prove either spelling is accepted."""
    names = {"area_metadata": "areaMetadata", "label_location": "labelLocation", "update_timestamp": "updateTimestamp",
             "valid_period": "validPeriod"}
    if isinstance(obj, dict):
        return {names.get(k, k): camel(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [camel(x) for x in obj]
    return obj


class TestParse(unittest.TestCase):
    def setUp(self):
        self.p = n.parse_two_hour(real())

    def test_the_real_sample(self):
        self.assertEqual(len(self.p["areas"]), 47)
        self.assertEqual(len(self.p["forecasts"]), 47)
        self.assertEqual(self.p["updated_at"], "2026-12-08T16:36:39+08:00")
        self.assertEqual(self.p["valid_end"], "2026-12-08T18:30:00+08:00")
        self.assertEqual(self.p["valid_text"], "4.30 pm to 6.30 pm")
        self.assertEqual(self.p["forecasts"]["Pasir Ris"], "Cloudy")
        self.assertEqual(self.p["forecasts"]["Boon Lay"], "Thundery Showers")

    def test_the_other_spelling_is_accepted(self):
        self.assertEqual(n.parse_two_hour(camel(real()))["forecasts"], self.p["forecasts"])

    def test_the_latest_item_wins(self):
        r = real()
        older = copy.deepcopy(r["data"]["items"][0])
        older["update_timestamp"] = "2026-12-08T16:06:00+08:00"
        older["forecasts"] = [{"area": "Pasir Ris", "forecast": "Fair"}]
        r["data"]["items"].insert(0, older)
        self.assertEqual(n.parse_two_hour(r)["forecasts"]["Pasir Ris"], "Cloudy")

    def test_unrecognised_shapes_give_nothing(self):
        for bad in (None, {}, [], "x", {"data": None}, {"data": {"items": [], "area_metadata": []}},
                    {"data": {"items": [{"forecasts": []}], "area_metadata": [{"name": "A"}]}}):
            self.assertIsNone(n.parse_two_hour(bad), bad)

    def test_areas_without_coordinates_and_blank_forecasts_are_dropped(self):
        r = real()
        r["data"]["area_metadata"][0]["label_location"] = {"latitude": None, "longitude": 103.8}
        r["data"]["items"][0]["forecasts"][1]["forecast"] = "  "
        p = n.parse_two_hour(r)
        self.assertEqual(len(p["areas"]), 46)
        self.assertNotIn("Bedok", p["forecasts"])


class TestNearestArea(unittest.TestCase):
    def setUp(self):
        self.p = n.parse_two_hour(real())

    def test_pasir_ris_spot_belongs_to_the_pasir_ris_area(self):
        a = n.nearest_area(self.p["areas"], *PASIR_RIS_SPOT)
        self.assertEqual(a["name"], "Pasir Ris")
        self.assertAlmostEqual(a["km"], 1.8, delta=0.2)

    def test_other_places_find_their_own_area(self):
        self.assertEqual(n.nearest_area(self.p["areas"], 1.326, 103.737)["name"], "Jurong East")
        self.assertEqual(n.nearest_area(self.p["areas"], 1.357, 103.987)["name"], "Changi")

    def test_a_spot_far_from_every_area_gets_none(self):
        self.assertIsNone(n.nearest_area(self.p["areas"], 1.0, 104.6))
        self.assertIsNone(n.nearest_area([], 1.3, 103.8))


class TestNowcastForSpot(unittest.TestCase):
    def setUp(self):
        self.p = n.parse_two_hour(real())

    def test_pasir_ris_is_cloudy_while_most_of_the_island_is_thundery(self):
        r = n.nowcast_for_spot(self.p, *PASIR_RIS_SPOT, now=NOW)
        self.assertEqual((r["area"], r["text"], r["thundery"]), ("Pasir Ris", "Cloudy", False))
        self.assertEqual((r["valid_from"], r["valid_to"]), ("2026-12-08T16:30:00+08:00", "2026-12-08T18:30:00+08:00"))
        self.assertEqual(r["valid_text"], "4.30 pm to 6.30 pm")
        thundery = n.nowcast_for_spot(self.p, 1.326, 103.737, now=NOW)
        self.assertEqual((thundery["area"], thundery["thundery"]), ("Jurong East", True))

    def test_the_two_hours_being_over_gives_nothing(self):
        p = copy.deepcopy(self.p)
        p["updated_at"] = "2026-12-08T18:20:00+08:00"          # kept fresh, so only the end of the two hours matters
        self.assertIsNotNone(n.nowcast_for_spot(p, *PASIR_RIS_SPOT, now=datetime(2026, 12, 8, 18, 29, tzinfo=SGT)))
        self.assertIsNone(n.nowcast_for_spot(p, *PASIR_RIS_SPOT, now=datetime(2026, 12, 8, 18, 30, tzinfo=SGT)))
        self.assertIsNone(n.nowcast_for_spot(p, *PASIR_RIS_SPOT, now=datetime(2026, 12, 8, 19, 0, tzinfo=SGT)))

    def test_a_feed_that_has_stopped_updating_gives_nothing(self):
        # updated 16:36:39. At 18:07 it is 90.3 minutes old, though its two hours are not quite over.
        self.assertIsNone(n.nowcast_for_spot(self.p, *PASIR_RIS_SPOT, now=datetime(2026, 12, 8, 18, 7, tzinfo=SGT)))
        self.assertIsNotNone(n.nowcast_for_spot(self.p, *PASIR_RIS_SPOT, now=datetime(2026, 12, 8, 18, 5, tzinfo=SGT)))

    def test_nothing_in_nothing_out(self):
        self.assertIsNone(n.nowcast_for_spot(None, *PASIR_RIS_SPOT, now=NOW))
        self.assertIsNone(n.nowcast_for_spot(self.p, 1.0, 104.6, now=NOW))

    def test_an_area_with_no_word_gives_nothing(self):
        p = copy.deepcopy(self.p)
        del p["forecasts"]["Pasir Ris"]
        self.assertIsNone(n.nowcast_for_spot(p, *PASIR_RIS_SPOT, now=NOW))

    def test_a_missing_time_gives_nothing(self):
        for key in ("valid_end", "updated_at"):
            p = copy.deepcopy(self.p)
            p[key] = None
            self.assertIsNone(n.nowcast_for_spot(p, *PASIR_RIS_SPOT, now=NOW), key)

    def test_a_time_without_a_zone_is_not_trusted(self):
        p = copy.deepcopy(self.p)
        p["valid_end"] = "2026-12-08T18:30:00"
        self.assertIsNone(n.nowcast_for_spot(p, *PASIR_RIS_SPOT, now=NOW))

    def test_the_result_can_be_sent_as_json(self):
        json.dumps(n.nowcast_for_spot(self.p, *PASIR_RIS_SPOT, now=NOW))


if __name__ == "__main__":
    unittest.main()
