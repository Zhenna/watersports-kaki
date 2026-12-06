import json
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.conditions_service import (  # noqa: E402
    build_observation, build_payload, nearby_stations, _proxy_note, _missing_station_sentence,
)

SPOT = (1.3021, 103.9130)
SENTENCE = "The station set for this spot (S107) is not reporting right now, so the nearest stations are shown instead."


def feed(include_mapped=False, mapped_value=9.0):
    rows = [
        {"station_id": "S910", "station_name": "S910", "value_kmh": 5.7, "lat": 1.31183, "lng": 103.95438},
        {"station_id": "S43", "station_name": "Kim Chuan Road", "value_kmh": 6.1, "lat": 1.3399, "lng": 103.8878},
        {"station_id": "S108", "station_name": "Marina Barrage", "value_kmh": 3.7, "lat": 1.2799, "lng": 103.8710},
    ]
    if include_mapped:
        rows.append({"station_id": "S107", "station_name": "East Coast Parkway", "value_kmh": mapped_value,
                     "lat": 1.3135, "lng": 103.9625})
    return {"timestamp": "2026-12-06T12:00:00+08:00", "readings": rows}


def meta_for(wind, preferred="S107", **kw):
    return build_observation(wind, None, None, *SPOT, preferred_station_id=preferred, **kw)[1]


def assessment():
    return SimpleNamespace(status="x", summary="x", flags=[], wind_status=None, wind_summary=None, wind_reasons=[],
                           scope={}, wind_position=None, review_status="unreviewed", rule_version="v", rules_engine_version="1")


class Notice(unittest.TestCase):
    def test_a_chosen_station_that_is_missing_from_the_feed_is_said_so(self):
        meta = meta_for(feed())
        self.assertEqual(meta["mapped_station_missing"], "S107")
        note = _proxy_note(meta)
        self.assertTrue(note.startswith(SENTENCE), note)
        self.assertIn("3 nearby stations", note)                       # the usual sentence is still there, after it

    def test_a_chosen_station_that_is_reporting_gives_no_notice(self):
        meta = meta_for(feed(include_mapped=True))
        self.assertIsNone(meta["mapped_station_missing"])
        self.assertNotIn("not reporting", _proxy_note(meta))

    def test_a_chosen_station_in_the_feed_with_no_valid_reading_counts_as_missing(self):
        for bad in (None, float("nan"), "n/a"):
            with self.subTest(value=bad):
                meta = meta_for(feed(include_mapped=True, mapped_value=bad))
                self.assertEqual(meta["mapped_station_missing"], "S107")
                self.assertTrue(_proxy_note(meta).startswith(SENTENCE))

    def test_a_spot_with_no_chosen_station_is_never_told_it_is_missing(self):
        for preferred in (None, ""):
            meta = meta_for(feed(), preferred=preferred)
            self.assertIsNone(meta["mapped_station_missing"])
            self.assertNotIn("not reporting", _proxy_note(meta))

    def test_a_failed_wind_feed_is_a_different_problem_and_says_nothing_about_the_station(self):
        meta = meta_for(None)
        self.assertIsNone(meta["mapped_station_missing"])
        self.assertIsNone(_proxy_note(meta))
        self.assertTrue(meta["wind_feed_ok"] is False)

    def test_the_notice_comes_through_when_only_one_station_on_site_is_used(self):
        on_site = {"timestamp": "2026-12-06T12:00:00+08:00", "readings": [
            {"station_id": "S_ON", "station_name": "On Site", "value_kmh": 5.0, "lat": SPOT[0], "lng": SPOT[1]}]}
        note = _proxy_note(meta_for(on_site))
        self.assertEqual(note, SENTENCE)                                # the usual note says nothing for a station within 1 km

    def test_with_one_station_farther_away_both_sentences_are_shown_notice_first(self):
        one_away = {"timestamp": "2026-12-06T12:00:00+08:00", "readings": feed()["readings"][:1]}
        note = _proxy_note(meta_for(one_away))
        self.assertTrue(note.startswith(SENTENCE), note)
        self.assertIn("4.7 km from this spot", note)
        self.assertIn("Conditions at the spot can differ.", note)

    def test_the_notice_is_in_the_message_when_no_station_is_near_enough_to_show_wind(self):
        far = {"timestamp": "2026-12-06T12:00:00+08:00", "readings": [
            {"station_id": "S1", "station_name": "Far", "value_kmh": 4.0, "lat": 1.45, "lng": 103.82}]}
        obs, meta = build_observation(far, None, None, *SPOT, preferred_station_id="S107")
        p = build_payload({"slug": "x"}, "windsurf", "beginner", obs, meta, assessment(), False)
        self.assertIsNone(p["observations"]["wind"])
        msg = p["observations"]["wind_message"]
        self.assertTrue(msg.startswith("No wind-reporting station within 10 km of this spot."), msg)
        self.assertTrue(msg.endswith(SENTENCE), msg)

    def test_the_message_is_unchanged_when_there_is_no_chosen_station(self):
        far = {"timestamp": "2026-12-06T12:00:00+08:00", "readings": [
            {"station_id": "S1", "station_name": "Far", "value_kmh": 4.0, "lat": 1.45, "lng": 103.82}]}
        obs, meta = build_observation(far, None, None, *SPOT)
        p = build_payload({"slug": "x"}, "windsurf", "beginner", obs, meta, assessment(), False)
        self.assertEqual(p["observations"]["wind_message"], "No wind-reporting station within 10 km of this spot.")


class Unchanged(unittest.TestCase):
    def test_the_notice_never_changes_which_stations_are_chosen_or_their_readings(self):
        with_pref = build_observation(feed(), None, None, *SPOT, preferred_station_id="S107")[0]
        without = build_observation(feed(), None, None, *SPOT)[0]
        self.assertEqual([r.kmh for r in with_pref.wind_readings], [r.kmh for r in without.wind_readings])
        self.assertEqual(with_pref.wind_kmh, without.wind_kmh)

    def test_the_station_lists_are_the_same_with_and_without_the_notice(self):
        a = meta_for(feed())["wind_stations"]
        b = meta_for(feed(), preferred=None)["wind_stations"]
        self.assertEqual(a, b)

    def test_the_payload_carries_the_notice_in_the_wind_note_and_stays_json(self):
        obs, meta = build_observation(feed(), None, None, *SPOT, preferred_station_id="S107")
        p = build_payload({"slug": "x"}, "windsurf", "beginner", obs, meta, assessment(), False)
        self.assertTrue(p["observations"]["wind"]["note"].startswith(SENTENCE))
        json.dumps(p)

    def test_a_chosen_station_that_is_reporting_is_still_first_and_marked_mapped(self):
        got = nearby_stations(feed(include_mapped=True)["readings"], *SPOT, "value_kmh", preferred_id="S107")
        self.assertEqual((got[0]["station_id"], got[0]["selection"]), ("S107", "mapped"))

    def test_the_sentence_is_plain_and_has_no_dash(self):
        s = _missing_station_sentence({"mapped_station_missing": "S24"})
        self.assertEqual(s, "The station set for this spot (S24) is not reporting right now, so the nearest stations are shown instead.")
        self.assertNotIn("\u2014", s)
        self.assertIsNone(_missing_station_sentence({}))


if __name__ == "__main__":
    unittest.main()
