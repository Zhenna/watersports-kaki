import asyncio
import copy
import json
import math
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import met_hourly, outlook_service as svc, plan_wind as pw, ratings  # noqa: E402
from services.conditions_rules import Rule  # noqa: E402
from services.forecast import build_days, build_forecast_payload, parse_24h, parse_four_day  # noqa: E402

SGT = timezone(timedelta(hours=8))
UTC = timezone.utc
NOW = datetime(2026, 11, 15, 10, 0, tzinfo=SGT)                       # a Sunday
ISSUED = "2026-11-15T06:00:00+08:00"
RULES = [Rule("windsurf", "beginner", "wind_speed_kmh", 8, 20, "v1", "Instructor", "2026-11-10"),
         Rule("kayak", "star_2", "wind_speed_kmh", 0, 20.37, "v1", "Instructor", "2026-11-10")]
K = ratings.KMH_PER_KN

# A rating config of this test's own, so the labels and limits it checks are the ones written here.
CFG = {
    "version": "test", "status": "provisional", "last_reviewed": None, "set_by": "site owner",
    "labels": {"good": "Good on average wind", "marginal": "Marginal", "not_suitable": "Not suitable"},
    "reasons": {"too_light": "Too light", "near_upper_limit": "Near the upper limit", "above_upper_limit": "Above the upper limit",
                "offshore_wind": "Offshore wind", "moderate_wind": "Moderate wind", "strong_wind": "Strong wind"},
    "weather": {"not_suitable_if_text_contains": [{"match": "thunder", "reason": "Thunder"}],
                "cap_at_marginal_if_text_contains": []},
    "gusts": {"available": False, "show_text": "Gusts not included", "peak_margin_fraction": 0.8},
    "wind_bands": {"kayak": {"good_avg_below_kn": 7}},
    "activity_notes": {},
    "direction": {"cap_at_marginal_when_guidance_advises_against": True},
}


def nea_day(date, low, high, direction, text):
    return {"timestamp": f"{date}T00:00:00+08:00", "forecast": {"summary": text, "code": "FA", "text": text},
            "wind": {"speed": {"low": low, "high": high}, "direction": direction}}


FOUR = {"code": 0, "data": {"records": [{"date": "2026-11-15", "updatedTimestamp": ISSUED, "timestamp": ISSUED, "forecasts": [
    nea_day("2026-11-16", 10, 20, "NE", "Afternoon thundery showers"),
    nea_day("2026-11-17", 5, 25, "NE", "Fair"),                      # hourly model day
    nea_day("2026-11-18", 5, 25, "NE", "Cloudy"),                    # six-hourly model day
    nea_day("2026-11-19", 5, 25, "NE", "Fair"),                      # a day the model does not cover
]}]}}


def met_from(points, updated="2026-11-15T00:20:00Z"):
    """points: {(iso date, hour in Singapore time): knots} -> a parsed MET response."""
    ts = []
    for (d, h), kn in sorted(points.items()):
        y, mo, da = map(int, d.split("-"))
        t = datetime(y, mo, da, h, tzinfo=SGT).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        ts.append({"time": t, "data": {"instant": {"details": {"wind_speed": kn / 1.943844, "wind_from_direction": 60}}}})
    return met_hourly.parse_met({"properties": {"meta": {"updated_at": updated, "units": {"wind_speed": "m/s"}}, "timeseries": ts}})


HOURLY = {9: 3.0, 10: 3.4, 11: 3.9, 12: 4.4, 13: 5.2, 14: 6.0, 15: 6.8, 16: 7.4, 17: 7.1}      # a rising morning and afternoon
SAMPLE = {**{("2026-11-17", h): v for h, v in HOURLY.items()},
          ("2026-11-16", 8): 4.0, ("2026-11-16", 14): 4.0,                                      # an earlier day with only its 6-hourly values
          ("2026-11-18", 2): 2.0, ("2026-11-18", 8): 3.8, ("2026-11-18", 14): 6.4, ("2026-11-18", 20): 5.0}


def payload_for(level="beginner", slug="windsurf", publish=True, wind_dependent=True, cfg=CFG, h24=None):
    days = build_days(parse_four_day(FOUR), parse_24h(h24) if h24 else None, None, RULES, slug, level, wind_dependent, [], publish, now=NOW)
    p = build_forecast_payload({"slug": "x"}, slug, level, days, True, now=NOW)
    ratings.add_ratings_to_forecast(p, RULES, slug, level, wind_dependent, publish, cfg=cfg)
    return p


def by_date(p):
    return {d["date"]: d for d in p["days"]}


_SAMPLE_MET = object()


def apply(p, points=SAMPLE, fetched_minutes_ago=10, level="beginner", slug="windsurf", publish=True, wind_dependent=True, cfg=CFG, met=_SAMPLE_MET):
    met = met_from(points) if met is _SAMPLE_MET else met
    return pw.add_model_wind_to_forecast(p, met, NOW - timedelta(minutes=fetched_minutes_ago), NOW, RULES, slug, level,
                                         wind_dependent, publish, cfg=cfg)


class TestModelForDay(unittest.TestCase):
    def details(self, kn):
        return {h: {"kn": v, "from_deg": 60} for h, v in kn.items()}

    def test_a_day_with_every_hour_is_hourly_with_a_range_for_each_card(self):
        m = pw.model_for_day(self.details(HOURLY))
        self.assertEqual(m["kind"], "hourly")
        am, pm = m["slots"]["AM"], m["slots"]["PM"]
        self.assertEqual((am["kn_low"], am["kn_high"], am["from_hour"], am["to_hour"]), (3.0, 4.4, 9, 12))
        self.assertEqual((pm["kn_low"], pm["kn_high"], pm["from_hour"], pm["to_hour"]), (4.4, 7.4, 12, 17))
        self.assertAlmostEqual(am["kn_avg"], (3.2 + 3.65 + 4.15) / 3)                 # the average over the hours, not the middle of the range
        self.assertAlmostEqual(pm["kn_avg"], (4.8 + 5.6 + 6.4 + 7.1 + 7.25) / 5)

    def test_one_missing_hour_means_the_6_hourly_shape(self):
        kn = {h: v for h, v in HOURLY.items() if h != 13}
        kn.update({8: 3.8, 14: 6.4})
        m = pw.model_for_day(self.details(kn))
        self.assertEqual(m["kind"], "six_hourly")

    def test_six_hourly_gives_one_value_per_card_from_inside_the_cards_own_time(self):
        m = pw.model_for_day(self.details({2: 2.0, 8: 3.8, 14: 6.4, 20: 5.0}))
        self.assertEqual(m["kind"], "six_hourly")
        self.assertEqual({k: (s["kn_low"], s["kn_high"], s["at"]) for k, s in m["slots"].items()},
                         {"AM": (3.8, 3.8, 8), "PM": (6.4, 6.4, 14)})                 # 02:00 and 20:00 are in neither card

    def test_the_value_nearest_the_middle_of_the_card_stands_for_it(self):
        m = pw.model_for_day(self.details({7: 1.0, 9: 2.0, 11: 3.0}))
        self.assertEqual(m["slots"]["AM"]["at"], 9)

    def test_a_card_with_no_value_is_left_out_and_a_day_with_none_is_none(self):
        self.assertEqual(set(pw.model_for_day(self.details({8: 3.8}))["slots"]), {"AM"})
        self.assertIsNone(pw.model_for_day(self.details({2: 2.0, 20: 5.0})))
        self.assertIsNone(pw.model_for_day({}))

    def test_values_that_are_not_usable_are_ignored(self):
        bad = {8: -1.0, 14: float("nan"), 9: "4", 15: None, 10: True}
        self.assertIsNone(pw.model_for_day(self.details(bad)))
        self.assertEqual(pw.model_for_day(self.details({8: -1.0, 14: 6.4}))["slots"]["PM"]["kn_avg"], 6.4)


class TestTheCards(unittest.TestCase):
    def setUp(self):
        self.p = payload_for()
        self.before = copy.deepcopy(self.p)
        self.changed = apply(self.p)
        self.d = by_date(self.p)

    def test_the_days_with_model_values_change_and_the_others_do_not(self):
        self.assertEqual(self.changed, 3)                                             # 16th (6-hourly), 17th (hourly), 18th (6-hourly)
        self.assertNotIn("model", self.d["2026-11-19"])
        self.assertNotIn("wind", self.d["2026-11-19"]["slots"]["AM"])
        self.assertEqual(self.d["2026-11-19"], by_date(self.before)["2026-11-19"])

    def test_an_hourly_day_has_a_range_in_each_card(self):
        s = self.d["2026-11-17"]["slots"]
        self.assertEqual(s["AM"]["wind"], {"source": "model", "kind": "hourly", "knots_low": 3.0, "knots_high": 4.4, "from_hour": 9, "to_hour": 12})
        self.assertEqual(s["PM"]["wind"], {"source": "model", "kind": "hourly", "knots_low": 4.4, "knots_high": 7.4, "from_hour": 12, "to_hour": 17})

    def test_a_6_hourly_day_has_one_value_in_each_card(self):
        s = self.d["2026-11-18"]["slots"]
        self.assertEqual(s["AM"]["wind"], {"source": "model", "kind": "six_hourly", "knots_low": 3.8, "knots_high": 3.8, "at": 8})
        self.assertEqual(s["PM"]["wind"], {"source": "model", "kind": "six_hourly", "knots_low": 6.4, "knots_high": 6.4, "at": 14})

    def test_the_day_says_where_the_wind_came_from(self):
        m = self.d["2026-11-17"]["model"]
        self.assertEqual((m["kind"], m["credit"]), ("hourly", "Weather data from MET Norway"))
        self.assertTrue(m["fetched_at"].endswith("+08:00"))
        self.assertEqual(self.d["2026-11-18"]["model"]["kind"], "six_hourly")
        self.assertIsNone(self.d["2026-11-18"]["model"]["outlook"])                   # no line and no window without hourly values

    def test_the_nea_wind_for_the_day_is_left_alone(self):
        for date in ("2026-11-17", "2026-11-18"):
            self.assertEqual(self.d[date]["wind"], by_date(self.before)[date]["wind"])
            self.assertEqual(self.d[date]["guidance"], by_date(self.before)[date]["guidance"])

    def test_it_is_plain_json(self):
        json.dumps(self.p)


class TestTheRatings(unittest.TestCase):
    def setUp(self):
        self.p = payload_for()
        self.before = by_date(copy.deepcopy(self.p))
        apply(self.p)
        self.d = by_date(self.p)

    def slot(self, date, key):
        return self.d[date]["rating"]["slots"][key]

    def test_each_card_is_rated_from_its_own_model_wind(self):
        am, pm = self.slot("2026-11-17", "AM"), self.slot("2026-11-17", "PM")
        self.assertEqual((am["band"], am["reason"]), ("marginal", "Too light"))       # about 6.8 km/h: under a beginner's 8
        self.assertEqual((pm["band"], pm["label"]), ("good", "Good on average wind"))   # about 11.5 km/h: inside 8 to 20
        # the NEA outlook said 5 to 25 km/h for the whole day, which straddles the range: that is not what rates the card now
        self.assertNotEqual(self.before["2026-11-17"]["rating"]["slots"]["AM"], am)

    def test_the_day_follows_its_better_card(self):
        day = self.d["2026-11-17"]["rating"]["day"]
        self.assertEqual((day["band"], day["split"]), ("good", True))

    def test_a_6_hourly_value_is_rated_as_a_single_figure(self):
        am, pm = self.slot("2026-11-18", "AM"), self.slot("2026-11-18", "PM")
        self.assertEqual((am["band"], pm["band"]), ("marginal", "good"))               # 3.8 kn is 7.0 km/h, and 6.4 kn is 11.9 km/h

    def test_thunder_still_decides_first(self):
        h24 = {"code": 0, "data": {"records": [{"updatedTimestamp": ISSUED, "general": {"forecast": {"text": "Fair"}, "wind": {}, "validPeriod": {}},
               "periods": []}]}}
        p = payload_for()
        p["days"][1]["slots"]["PM"]["text"] = "Thundery Showers"                      # 17th, afternoon
        ratings.add_ratings_to_forecast(p, RULES, "windsurf", "beginner", True, True, cfg=CFG)
        apply(p)
        pm = by_date(p)["2026-11-17"]["rating"]["slots"]["PM"]
        self.assertEqual((pm["band"], pm["reason"]), ("not_suitable", "Thunder"))
        self.assertEqual(by_date(p)["2026-11-17"]["slots"]["PM"]["wind"]["knots_high"], 7.4)    # the wind is still shown

    def test_a_card_the_model_does_not_cover_keeps_its_nea_rating(self):
        p = payload_for()
        before = by_date(copy.deepcopy(p))["2026-11-18"]["rating"]["slots"]["PM"]
        # a morning value only. MET gives at least two points, so there is another on a day that no card covers (20:00 is in neither).
        apply(p, points={("2026-11-18", 8): 3.8, ("2026-11-19", 20): 4.0})
        d = by_date(p)["2026-11-18"]
        self.assertEqual(d["rating"]["slots"]["PM"], before)
        self.assertNotIn("wind", d["slots"]["PM"])
        self.assertIn("wind", d["slots"]["AM"])

    def test_kayaking_uses_its_own_ceilings(self):
        p = payload_for(level="star_2", slug="kayak")
        apply(p, level="star_2", slug="kayak")
        pm = by_date(p)["2026-11-17"]["rating"]["slots"]["PM"]
        am = by_date(p)["2026-11-17"]["rating"]["slots"]["AM"]
        self.assertEqual((am["band"], pm["band"]), ("good", "good"))                    # both averages are under 7 kn, and the highs under the ceiling
        strong = {("2026-11-17", h): 12.0 for h in range(9, 18)}
        p2 = payload_for(level="star_2", slug="kayak")
        apply(p2, points=strong, level="star_2", slug="kayak")
        self.assertEqual(by_date(p2)["2026-11-17"]["rating"]["slots"]["AM"]["band"], "not_suitable")   # 12 kn is over 20.37 km/h


class TestTheOutlookBlock(unittest.TestCase):
    def setUp(self):
        self.p = payload_for()
        apply(self.p)
        self.d = by_date(self.p)

    def test_an_hourly_day_gets_the_outlook_block_with_its_strongest_window(self):
        o = self.d["2026-11-17"]["model"]["outlook"]
        self.assertTrue(o["available"])
        self.assertIsNone(o["now_hour"])
        self.assertEqual([h["hour"] for h in o["day"]["hours"]], list(range(9, 18)))
        self.assertEqual([h["kn"] for h in o["day"]["hours"]], [3.0, 3.4, 3.9, 4.4, 5.2, 6.0, 6.8, 7.4, 7.1])
        w = o["window"]
        self.assertEqual((w["start"], w["end"], w["avg_kn"], w["max_kn"]), ("15:00", "17:00", 7.2, 7.4))
        self.assertEqual(w["rating"]["band"], "good")
        self.assertEqual(o["preference"], "high")

    def test_the_window_is_rated_even_when_it_is_outside_the_range(self):
        p = payload_for()
        apply(p, points={("2026-11-17", h): 1.5 for h in range(9, 18)})
        w = by_date(p)["2026-11-17"]["model"]["outlook"]["window"]
        self.assertEqual(w["rating"]["band"], "marginal")                               # too light for a beginner, and it says so

    def test_no_outlook_block_without_published_ratings(self):
        p = payload_for(publish=False)
        apply(p, publish=False)
        d = by_date(p)["2026-11-17"]
        self.assertIsNone(d["model"]["outlook"])
        self.assertIn("wind", d["slots"]["AM"])                                         # the facts are still shown
        self.assertNotIn("rating", d)

    def test_no_outlook_block_when_ratings_are_off(self):
        off = {"status": "draft"}
        p = payload_for(cfg=off)
        apply(p, cfg=off)
        self.assertIsNone(by_date(p)["2026-11-17"]["model"]["outlook"])
        self.assertNotIn("rating", by_date(p)["2026-11-17"])


class TestWhenNothingChanges(unittest.TestCase):
    def check(self, **kw):
        p = payload_for()
        before = json.dumps(p, sort_keys=True)
        n = apply(p, **kw)
        self.assertEqual(n, 0)
        self.assertEqual(json.dumps(p, sort_keys=True), before)

    def test_an_old_forecast(self):
        self.check(fetched_minutes_ago=181)

    def test_no_forecast(self):
        self.check(met={"points": [], "model_updated_at": None})
        self.check(met=None)

    def test_an_old_model_run(self):
        self.check(met=met_from(SAMPLE, updated="2026-11-14T10:00:00Z"))

    def test_an_activity_that_ignores_wind(self):
        p = payload_for(wind_dependent=False)
        before = json.dumps(p, sort_keys=True)
        self.assertEqual(apply(p, wind_dependent=False), 0)
        self.assertEqual(json.dumps(p, sort_keys=True), before)

    def test_today_is_left_to_right_now(self):
        p = payload_for()
        today = copy.deepcopy(p["days"][0])
        today["date"] = "2026-11-15"
        p["days"].insert(0, today)
        before = copy.deepcopy(today)
        apply(p, points={**SAMPLE, **{("2026-11-15", h): 5.0 for h in range(9, 18)}})
        self.assertEqual(p["days"][0], before)

    def test_a_problem_inside_leaves_every_day_exactly_as_it_was(self):
        p = payload_for()
        before = json.dumps(p, sort_keys=True)
        real = pw.model_for_day
        calls = {"n": 0}

        def boom(details):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("unexpected")
            return real(details)
        with mock.patch.object(pw, "model_for_day", boom):
            self.assertEqual(apply(p), 0)
        self.assertEqual(json.dumps(p, sort_keys=True), before)                         # even the day done before the problem


class TestTheService(unittest.TestCase):
    def test_off_means_nothing_is_fetched_and_nothing_added(self):
        class Cache:
            async def get(self, *a, **k):
                raise AssertionError("must not be asked")
        self.assertIsNone(asyncio.run(svc.fetch_met(False, 1.3, 103.9, met_cache=Cache(), met_feed=None)))
        p = payload_for()
        before = json.dumps(p, sort_keys=True)
        self.assertEqual(svc.add_model_wind_to_forecast(p, None, rules=RULES, activity_slug="windsurf", level="beginner",
                                                        wind_dependent=True, publish=True, now=NOW), 0)
        self.assertEqual(json.dumps(p, sort_keys=True), before)

    def test_a_failing_fetch_is_no_model_not_an_error(self):
        class Cache:
            async def get(self, *a, **k):
                raise RuntimeError("down")
        self.assertIsNone(asyncio.run(svc.fetch_met(True, 1.3, 103.9, met_cache=Cache(), met_feed=None)))

    def test_a_kept_answer_is_not_logged_as_a_request(self):
        info = {"ok": True, "cached": True, "error": None, "duration_ms": 3}
        self.assertEqual(svc.met_log_entries({"met": {"requested": False}, "info": info}), [])
        self.assertEqual(svc.met_log_entries(None), [])
        fresh = svc.met_log_entries({"met": {"requested": True}, "info": dict(info, cached=False)})
        self.assertEqual((fresh[0]["source"], fresh[0]["feed"]), ("met", "locationforecast"))

    def test_the_glue_never_raises(self):
        p = payload_for()
        before = json.dumps(p, sort_keys=True)
        self.assertEqual(svc.add_model_wind_to_forecast(p, {"met": {"raw": {"nonsense": 1}, "fetched_at": NOW}}, rules=RULES,
                                                        activity_slug="windsurf", level="beginner", wind_dependent=True,
                                                        publish=True, now=NOW), 0)
        self.assertEqual(json.dumps(p, sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
