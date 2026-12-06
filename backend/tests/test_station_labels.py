import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.conditions_service import (  # noqa: E402
    UNNAMED_STATION_LABELS, station_label, nearby_stations, nearest_station, build_observation, _proxy_note,
)

SPOT = (1.3021, 103.9130)   # near Carpark E5


def feed(**names):
    """Three stations like the live feed: an unnamed S910, Kim Chuan Road and Marina Barrage."""
    return [
        {"station_id": "S910", "station_name": names.get("s910", "S910"), "value_kmh": 6.9, "lat": 1.31183, "lng": 103.95438},
        {"station_id": "S43", "station_name": "Kim Chuan Road", "value_kmh": 3.0, "lat": 1.3399, "lng": 103.8878},
        {"station_id": "S108", "station_name": "Marina Barrage", "value_kmh": 3.3, "lat": 1.2799, "lng": 103.8710},
    ]


class StationLabel(unittest.TestCase):
    def test_an_unnamed_station_gets_its_label(self):
        self.assertEqual(station_label("S910", "S910"), UNNAMED_STATION_LABELS["S910"])

    def test_a_missing_or_blank_name_also_gets_the_label(self):
        for name in (None, "", "   ", "S910 "):
            with self.subTest(name=name):
                self.assertEqual(station_label("S910", name), UNNAMED_STATION_LABELS["S910"])

    def test_a_name_from_nea_always_wins_so_the_label_stops_applying_by_itself(self):
        self.assertEqual(station_label("S910", "Outward Bound Singapore (East Coast)"), "Outward Bound Singapore (East Coast)")
        self.assertEqual(station_label("S910", "  East Coast Park  "), "East Coast Park")

    def test_a_station_with_no_label_keeps_what_it_had(self):
        self.assertEqual(station_label("S199", "S199"), "S199")
        self.assertEqual(station_label("S43", "Kim Chuan Road"), "Kim Chuan Road")
        self.assertEqual(station_label("S199", None), "S199")
        self.assertEqual(station_label("S199", ""), "S199")

    def test_odd_input_does_not_raise(self):
        for sid, name in ((None, None), (None, "x"), ("S910", 5), ("S910", ["a"]), (123, "123")):
            with self.subTest(sid=sid, name=name):
                station_label(sid, name)

    def test_labels_state_a_position_and_never_name_an_operator_or_use_a_dash(self):
        self.assertTrue(UNNAMED_STATION_LABELS)
        for sid, label in UNNAMED_STATION_LABELS.items():
            self.assertRegex(sid, r"^S\d+$")
            self.assertTrue(label.strip())
            self.assertNotRegex(label, r"(?i)passion|outward|obs\b|wave|club|sailing")
            self.assertNotIn("\u2014", label)
            self.assertNotIn("\u2013", label)
            self.assertNotIn(",", label)          # the note joins names with commas, so a comma would look like another station
            self.assertNotIn("(", label)


class SelectorsUseTheLabel(unittest.TestCase):
    def test_nearby_stations_shows_the_label_and_keeps_the_order_and_distances(self):
        got = nearby_stations(feed(), *SPOT, "value_kmh")
        self.assertEqual([s["station_id"] for s in got], ["S910", "S43", "S108"])
        self.assertEqual(got[0]["station_name"], UNNAMED_STATION_LABELS["S910"])
        self.assertEqual(got[1]["station_name"], "Kim Chuan Road")
        self.assertTrue(4.6 < got[0]["distance_km"] < 4.8)
        self.assertTrue(all(s["selection"] == "nearest" for s in got))

    def test_a_mapped_station_is_labelled_too(self):
        got = nearby_stations(feed(), *SPOT, "value_kmh", preferred_id="S910")
        self.assertEqual(got[0]["selection"], "mapped")
        self.assertEqual(got[0]["station_name"], UNNAMED_STATION_LABELS["S910"])

    def test_the_label_never_changes_which_stations_are_chosen_or_their_readings(self):
        plain = nearby_stations([dict(r, station_name=r["station_id"]) for r in feed()], *SPOT, "value_kmh")
        labelled = nearby_stations(feed(), *SPOT, "value_kmh")
        strip = lambda rows: [(s["station_id"], s["value"], s["distance_km"], s["selection"]) for s in rows]
        self.assertEqual(strip(plain), strip(labelled))

    def test_nearest_station_is_labelled(self):
        got = nearest_station(feed(), *SPOT, "value_kmh")
        self.assertEqual(got["station_id"], "S910")
        self.assertEqual(got["station_name"], UNNAMED_STATION_LABELS["S910"])

    def test_once_nea_names_the_station_its_name_is_shown(self):
        got = nearby_stations(feed(s910="Outward Bound Singapore (East Coast)"), *SPOT, "value_kmh")
        self.assertEqual(got[0]["station_name"], "Outward Bound Singapore (East Coast)")


class MetaAndNote(unittest.TestCase):
    def meta(self):
        wind = {"timestamp": "2026-12-06T12:00:00+08:00", "readings": feed()}
        return build_observation(wind, None, None, *SPOT)[1]

    def test_the_station_lists_in_the_meta_carry_the_label(self):
        meta = self.meta()
        self.assertEqual(meta["wind_station"]["station_name"], UNNAMED_STATION_LABELS["S910"])
        self.assertEqual([s["station_name"] for s in meta["wind_stations"]],
                         [UNNAMED_STATION_LABELS["S910"], "Kim Chuan Road", "Marina Barrage"])
        self.assertEqual(meta["wind_stations"][0]["station_id"], "S910")           # the id is still there

    def test_the_note_under_the_wind_names_the_station_by_its_label_not_its_id(self):
        note = _proxy_note(self.meta())
        self.assertIn(UNNAMED_STATION_LABELS["S910"], note)
        self.assertIn("3 nearby stations", note)
        self.assertNotRegex(note, r"\(S910,")

    def test_the_note_lists_exactly_as_many_names_as_stations(self):
        note = _proxy_note(self.meta())
        names = re.search(r"\((.*)\)", note).group(1).split(", ")
        self.assertEqual(names, [UNNAMED_STATION_LABELS["S910"], "Kim Chuan Road", "Marina Barrage"])
        self.assertEqual(len(names), 3)

    def test_a_single_labelled_station_is_named_in_the_note(self):
        wind = {"timestamp": "2026-12-06T12:00:00+08:00", "readings": feed()}
        meta = build_observation(wind, None, None, *SPOT, max_stations=1)[1]
        self.assertIn(UNNAMED_STATION_LABELS["S910"], _proxy_note(meta))


if __name__ == "__main__":
    unittest.main()
