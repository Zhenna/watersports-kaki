import asyncio
import copy
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import met_hourly, outlook_service as svc  # noqa: E402
from services.conditions_rules import Observation, Rule, WindReading, evaluate  # noqa: E402
from services.feed_cache import FeedCache  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
SGT = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 8, 16, 46, tzinfo=SGT)
SPOT = (1.3857, 103.9446)
RULES = [Rule("kayak", "star_1", "wind_speed_kmh", 0, 20.37, "draft-1")]


def fixture(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def run(coro):
    return asyncio.run(coro)


class Counter:
    def __init__(self, result=None, error=None):
        self.n, self.result, self.error = 0, result, error

    async def __call__(self):
        self.n += 1
        if self.error:
            raise self.error
        return self.result


class MetTransport:
    def __init__(self, status=200, body=None, boom=None):
        self.calls, self.status, self.body, self.boom = 0, status, body, boom

    async def __call__(self, url, headers, timeout):
        self.calls += 1
        if self.boom:
            raise self.boom
        return self.status, {"expires": "Tue, 08 Dec 2026 09:17:02 GMT", "last-modified": "Tue, 08 Dec 2026 08:46:33 GMT"}, self.body


def kit(met_transport=None, h24=None, two=None):
    mt = met_transport or MetTransport(body=fixture("met_pasir_ris.json"))
    return dict(met_cache=FeedCache(60), forecast_cache=FeedCache(900),
                met_feed=met_hourly.MetFeed(transport=mt, clock=lambda: NOW.astimezone(timezone.utc)),
                get_24h=h24 or Counter(None), get_two_hour=two or Counter(fixture("nea_two_hr.json"))), mt


def payload(readings=(4.5, 4.7), stale=False):
    return {"spot": {"slug": "x"}, "observations": {"wind": {"stale": stale, "readings": [{"knots": r} for r in readings]}},
            "guidance": {"status": "x"}}


class TestSwitch(unittest.TestCase):
    def test_enabled(self):
        self.assertTrue(svc.enabled(SimpleNamespace(WSK_HOURLY_OUTLOOK=True)))
        self.assertFalse(svc.enabled(SimpleNamespace(WSK_HOURLY_OUTLOOK=False)))
        self.assertFalse(svc.enabled(SimpleNamespace()))
        self.assertFalse(svc.enabled(None))

    def test_off_means_nothing_is_fetched_added_or_logged(self):
        k, mt = kit()
        self.assertIsNone(run(svc.fetch_feeds(False, *SPOT, **k)))
        self.assertEqual((mt.calls, k["get_24h"].n, k["get_two_hour"].n), (0, 0, 0))
        p = payload()
        before = json.dumps(p, sort_keys=True)
        svc.add_outlook(p, None, lat=SPOT[0], lng=SPOT[1], region="east", rules=RULES, activity_slug="kayak", level="star_1",
                        wind_dependent=True, publish=True, now=NOW)
        self.assertEqual(json.dumps(p, sort_keys=True), before)       # byte for byte what it was
        self.assertNotIn("outlook", p)
        self.assertEqual(svc.log_entries(None), [])

    def test_a_setting_that_is_on_but_an_activity_that_ignores_wind_gets_no_block(self):
        k, _ = kit()
        feeds = run(svc.fetch_feeds(True, *SPOT, **k))
        p = payload()
        svc.add_outlook(p, feeds, lat=SPOT[0], lng=SPOT[1], region=None, rules=[], activity_slug="sup", level="beginner",
                        wind_dependent=False, publish=True, now=NOW)
        self.assertNotIn("outlook", p)


class TestFetch(unittest.TestCase):
    def test_all_three_feeds_are_asked_for_once_and_then_kept(self):
        k, mt = kit()
        feeds = run(svc.fetch_feeds(True, *SPOT, **k))
        self.assertEqual((mt.calls, k["get_24h"].n, k["get_two_hour"].n), (1, 1, 1))
        self.assertTrue(feeds["met"]["requested"])
        run(svc.fetch_feeds(True, *SPOT, **k))
        self.assertEqual((mt.calls, k["get_24h"].n, k["get_two_hour"].n), (1, 1, 1))        # inside the short cache

    def test_a_failing_feed_is_a_missing_feed_not_an_error(self):
        k, _ = kit(met_transport=MetTransport(boom=ConnectionError("down")), h24=Counter(error=RuntimeError("x")))
        feeds = run(svc.fetch_feeds(True, *SPOT, **k))
        self.assertIsNone(feeds["met"])
        self.assertFalse(feeds["met_info"]["ok"])
        self.assertIsNone(feeds["h24"])
        p = payload()
        svc.add_outlook(p, feeds, lat=SPOT[0], lng=SPOT[1], region="east", rules=RULES, activity_slug="kayak", level="star_1",
                        wind_dependent=True, publish=True, now=NOW)
        o = p["outlook"]
        self.assertTrue(o["available"])                                   # 16:46: no window is left, and NEA's next 2 hours still works
        self.assertEqual(o["window_reason"], "none_left")
        self.assertFalse(o["thunder"]["known"])                           # the 24-hour feed is down too, so thunder is not known
        self.assertEqual(o["next_2_hours"]["area"], "Pasir Ris")
        self.assertEqual(p["guidance"], {"status": "x"})                  # the rest of the payload is untouched

    def test_a_whole_gather_failure_gives_none(self):
        k, _ = kit()
        k["met_cache"] = None                                             # nonsense on purpose
        self.assertIsNone(run(svc.fetch_feeds(True, *SPOT, **k)))


class TestAddOutlookWithTheRealSamples(unittest.TestCase):
    def setUp(self):
        k, self.mt = kit()
        self.feeds = run(svc.fetch_feeds(True, *SPOT, **k))

    def add(self, p, feeds=None, **kw):
        args = dict(lat=SPOT[0], lng=SPOT[1], region="east", rules=RULES, activity_slug="kayak", level="star_1",
                    wind_dependent=True, publish=True, now=NOW)
        args.update(kw)
        svc.add_outlook(p, feeds or self.feeds, **args)
        return p["outlook"]

    def test_the_block_for_pasir_ris_at_the_time_of_the_sample(self):
        out = self.add(payload())
        self.assertTrue(out["available"])
        self.assertEqual(out["source"]["credit"], "Weather data from MET Norway")
        self.assertEqual(out["next_2_hours"]["area"], "Pasir Ris")
        self.assertEqual((out["next_2_hours"]["text"], out["next_2_hours"]["thundery"]), ("Cloudy", False))
        t = out["thunder"]
        self.assertEqual({k: t[k] for k in ("known", "slots", "overlaps_window")},
                         {"known": False, "slots": [], "overlaps_window": False})      # no 24-hour forecast was given
        self.assertEqual(out["window_reason"], "none_left")                                            # 16:46
        self.assertEqual(out["model_vs_measured"]["measured_kn"], 4.6)
        self.assertFalse(out["model_vs_measured"]["differs"])
        json.dumps(out)

    def test_an_unpublished_spot_gets_the_facts_and_no_window(self):
        out = self.add(payload(), publish=False)
        self.assertEqual(out["window_reason"], "not_published")

    def test_a_stale_measured_wind_is_not_compared(self):
        self.assertIsNone(self.add(payload(stale=True))["model_vs_measured"])

    def test_anything_unexpected_becomes_unavailable_never_an_exception(self):
        broken = dict(self.feeds, met={"raw": fixture("met_pasir_ris.json"), "fetched_at": "not a datetime"})
        self.assertEqual(self.add(payload(), broken), {"available": False, "reason": "error"})
        weird = dict(self.feeds, met={"raw": {"nonsense": 1}, "fetched_at": NOW})
        out = self.add(payload(), weird)                               # 16:46: the last start has passed, whatever the model says
        self.assertTrue(out["available"])
        self.assertEqual(out["window_reason"], "none_left")
        self.assertIsNone(out["day"]["first_hour"])
        self.assertEqual(out["next_2_hours"]["area"], "Pasir Ris")     # the thunder part is unaffected
        morning = datetime(2026, 12, 9, 9, 10, tzinfo=timezone(timedelta(hours=8)))
        p = payload()
        svc.add_outlook(p, dict(weird, h24=None), lat=SPOT[0], lng=SPOT[1], region="east", rules=RULES, activity_slug="kayak",
                        level="star_1", wind_dependent=True, publish=True, now=morning)
        self.assertEqual(p["outlook"], {"available": False, "reason": "no_forecast"})   # in the morning there is nothing to show


class TestMeasured(unittest.TestCase):
    def test_the_mean_of_the_readings(self):
        self.assertAlmostEqual(svc.measured_knots(payload((2.0, 4.0, 6.0))), 4.0)

    def test_missing_stale_or_odd_gives_none(self):
        for p in (payload(stale=True), payload(()), {}, {"observations": {}}, {"observations": {"wind": None}},
                  {"observations": {"wind": {"readings": [{"knots": "x"}]}}}, None):
            self.assertIsNone(svc.measured_knots(p), p)


class TestLogEntries(unittest.TestCase):
    def info(self, **kw):
        base = {"ok": True, "cached": False, "served_stale": False, "error": None, "duration_ms": 12}
        base.update(kw)
        return base

    def feeds(self, **kw):
        base = {"met": {"requested": True}, "met_info": self.info(), "h24": None, "h24_info": self.info(cached=True),
                "two": fixture("nea_two_hr.json"), "two_info": self.info(cached=True)}
        base.update(kw)
        return base

    def test_a_real_met_request_is_logged_and_so_is_a_failed_one(self):
        self.assertEqual(svc.log_entries(self.feeds())[0]["feed"], "locationforecast")
        failed = svc.log_entries(self.feeds(met=None, met_info=self.info(ok=False, error="MetUnavailable: MET answered 503")))
        self.assertEqual((failed[0]["feed"], failed[0]["ok"]), ("locationforecast", False))

    def test_a_kept_answer_and_a_waiting_period_are_not_logged_as_requests(self):
        self.assertEqual(svc.log_entries(self.feeds(met={"requested": False})), [])
        self.assertEqual(svc.log_entries(self.feeds(met_info=self.info(cached=True))), [])
        waiting = self.feeds(met=None, met_info=self.info(ok=False, error="MetUnavailable: " + met_hourly.BACKOFF_MESSAGE))
        self.assertEqual(svc.log_entries(waiting), [])

    def test_nea_feeds_are_logged_only_when_really_fetched_and_a_bad_shape_is_a_failure(self):
        out = svc.log_entries(self.feeds(two_info=self.info(), h24=None, h24_info=self.info()))
        self.assertEqual(sorted(e["feed"] for e in out if e["source"] == "nea"), ["twenty-four-hr-forecast", "two-hr-forecast"])
        odd = svc.log_entries(self.feeds(two={"data": "nope"}, two_info=self.info()))
        entry = [e for e in odd if e["feed"] == "two-hr-forecast"][0]
        self.assertEqual((entry["ok"], entry["error"]), (False, "response shape not recognised"))


MODEL = {"hour": 15, "kn": 7.0, "kmh": 7.0 * 1.852, "from_deg": 69,
         "model_updated_at": "2026-12-11T08:20:00+08:00", "fetched_at": "2026-12-11T14:50:00+08:00"}
BEGINNER = [Rule("windsurf", "beginner", "wind_speed_kmh", 8, 20, "draft-1")]


def stations_obs(age=6.0, kmh=(6.7, 5.4, 3.5), from_deg=123.0):
    return Observation(wind_kmh=kmh[0], wind_readings=[WindReading(kmh=k) for k in kmh], wind_from_deg=from_deg, wind_age_min=age)


class TestModelDrivesWind(unittest.TestCase):
    def test_only_with_the_outlook_on_and_the_setting_set_to_model(self):
        on = lambda src: SimpleNamespace(WSK_HOURLY_OUTLOOK=True, WSK_WIND_SOURCE=src)
        self.assertTrue(svc.model_drives_wind(on("model")))
        self.assertTrue(svc.model_drives_wind(on("  Model ")))
        for src in ("stations", "", "something", None):
            self.assertFalse(svc.model_drives_wind(on(src)), src)
        self.assertFalse(svc.model_drives_wind(SimpleNamespace(WSK_HOURLY_OUTLOOK=True)))                # the setting is missing
        self.assertFalse(svc.model_drives_wind(SimpleNamespace(WSK_HOURLY_OUTLOOK=False, WSK_WIND_SOURCE="model")))   # the outlook is off
        self.assertFalse(svc.model_drives_wind(None))


class TestObservationWithModel(unittest.TestCase):
    def test_the_model_takes_the_speed_and_the_stations_keep_the_direction(self):
        obs = stations_obs()
        out = svc.observation_with_model(obs, MODEL)
        self.assertIsNot(out, obs)
        self.assertAlmostEqual(out.wind_kmh, MODEL["kmh"])
        self.assertEqual([r.kmh for r in out.wind_readings], [MODEL["kmh"]])
        self.assertEqual(out.wind_age_min, 0.0)
        self.assertEqual(out.wind_from_deg, 123.0)                      # the stations' direction, not the model's

    def test_the_stations_are_left_as_they_were(self):
        obs = stations_obs()
        svc.observation_with_model(obs, MODEL)
        self.assertEqual((obs.wind_kmh, len(obs.wind_readings), obs.wind_age_min), (6.7, 3, 6.0))

    def test_with_no_model_nothing_changes(self):
        obs = stations_obs()
        self.assertIs(svc.observation_with_model(obs, None), obs)

    def test_with_no_stations_nothing_changes(self):
        obs = Observation(wind_kmh=None, wind_readings=[], wind_age_min=None)
        self.assertIs(svc.observation_with_model(obs, MODEL), obs)

    def test_stations_that_are_not_reporting_are_not_covered_for(self):
        for age in (None, 15.1, 40):
            obs = stations_obs(age=age)
            self.assertIs(svc.observation_with_model(obs, MODEL), obs, age)
        self.assertIsNot(svc.observation_with_model(stations_obs(age=15), MODEL), None)
        self.assertEqual(svc.observation_with_model(stations_obs(age=15), MODEL).wind_age_min, 0.0)


class TestTheRatingFollowsTheModel(unittest.TestCase):
    def test_the_same_afternoon_rated_on_the_stations_and_on_the_model(self):
        stations = evaluate("windsurf", "beginner", stations_obs(), BEGINNER, sectors=[])
        model = evaluate("windsurf", "beginner", svc.observation_with_model(stations_obs(), MODEL), BEGINNER, sectors=[],
                         single_subject="The forecast model gives")
        self.assertEqual((stations.wind_status, stations.wind_position), ("outside", "below"))     # 3.5 to 6.7 km/h: under 8
        self.assertEqual((model.wind_status, model.wind_position), ("within", "within"))           # 7.0 kn is 13.0 km/h
        self.assertTrue(model.wind_summary.startswith("The forecast model gives 13.0 km/h (7.0 knots), within the WSK reference range of 8 to 20 km/h for beginner windsurf"), model.wind_summary)

    def test_without_the_wording_it_would_say_wind_is(self):
        plain = evaluate("windsurf", "beginner", svc.observation_with_model(stations_obs(), MODEL), BEGINNER, sectors=[])
        self.assertTrue(plain.wind_summary.startswith("Wind is 13.0 km/h"), plain.wind_summary)

    def test_a_model_value_that_is_too_strong_is_outside_too(self):
        strong = dict(MODEL, kn=14.0, kmh=14.0 * 1.852)
        out = evaluate("windsurf", "beginner", svc.observation_with_model(stations_obs(), strong), BEGINNER, sectors=[],
                       single_subject="The forecast model gives")
        self.assertEqual((out.wind_status, out.wind_position), ("outside", "above"))

    def test_stations_that_are_not_reporting_still_fail_closed(self):
        stale = svc.observation_with_model(stations_obs(age=40), MODEL)
        out = evaluate("windsurf", "beginner", stale, BEGINNER, sectors=[])
        self.assertEqual(out.wind_status, "unavailable")


class TestAddModelWind(unittest.TestCase):
    def test_it_goes_beside_the_stations_and_says_it_heads_the_card(self):
        p = payload((3.6, 2.9, 1.9))
        before = json.dumps(p["observations"]["wind"]["readings"], sort_keys=True)
        self.assertTrue(svc.add_model_wind(p, MODEL))
        w = p["observations"]["wind"]
        self.assertEqual(w["source"], "model")
        self.assertEqual(w["model"], {"knots": 7.0, "kmh": 13.0, "hour": 15, "from_deg": 69,
                                      "model_updated_at": MODEL["model_updated_at"], "fetched_at": MODEL["fetched_at"]})
        self.assertEqual(json.dumps(w["readings"], sort_keys=True), before)          # the stations' readings are untouched
        json.dumps(p)

    def test_nothing_without_a_model_or_a_station_block(self):
        p = payload()
        before = json.dumps(p, sort_keys=True)
        self.assertFalse(svc.add_model_wind(p, None))
        self.assertEqual(json.dumps(p, sort_keys=True), before)
        for bad in ({}, {"observations": {}}, {"observations": {"wind": None}}, None):
            self.assertFalse(svc.add_model_wind(bad, MODEL))

    def test_the_outlook_compares_against_the_model_value_the_card_shows(self):
        k, _ = kit()
        feeds = run(svc.fetch_feeds(True, *SPOT, **k))
        p = payload()                                                             # stations 4.5 and 4.7: a mean of 4.6
        svc.add_outlook(p, feeds, lat=SPOT[0], lng=SPOT[1], region="east", rules=RULES, activity_slug="kayak", level="star_1",
                        wind_dependent=True, publish=True, now=NOW, model=dict(MODEL, kn=9.0, hour=17))
        self.assertEqual(p["outlook"]["model_vs_measured"], {"model_kn": 9.0, "measured_kn": 4.6, "gap_kn": 4.4, "differs": True, "model_hour": 17})

    def test_without_a_model_the_comparison_is_as_it_was(self):
        k, _ = kit()
        feeds = run(svc.fetch_feeds(True, *SPOT, **k))
        p = payload()
        svc.add_outlook(p, feeds, lat=SPOT[0], lng=SPOT[1], region="east", rules=RULES, activity_slug="kayak", level="star_1",
                        wind_dependent=True, publish=True, now=NOW)
        self.assertNotIn("model_hour", p["outlook"]["model_vs_measured"])


class TestModelWindFromTheFeeds(unittest.TestCase):
    def test_the_real_sample_at_16_46_gives_the_5pm_value(self):
        k, _ = kit()
        feeds = run(svc.fetch_feeds(True, *SPOT, **k))
        out = svc.model_wind_from_feeds(feeds, NOW)
        self.assertEqual((out["hour"], out["kn"]), (17, 4.7))                    # the sample has 4.7 kn at 16:00 and at 17:00
        self.assertAlmostEqual(out["kmh"], out["kn"] * 1.852, delta=0.1)       # km/h comes from the unrounded knots: within the rounding of one decimal

    def test_no_feeds_no_forecast_or_a_broken_one_is_none_and_never_an_error(self):
        k, _ = kit()
        feeds = run(svc.fetch_feeds(True, *SPOT, **k))
        self.assertIsNone(svc.model_wind_from_feeds(None, NOW))
        self.assertIsNone(svc.model_wind_from_feeds(dict(feeds, met=None), NOW))
        self.assertIsNone(svc.model_wind_from_feeds(dict(feeds, met={"raw": {"nonsense": 1}, "fetched_at": NOW}), NOW))
        self.assertIsNone(svc.model_wind_from_feeds(dict(feeds, met={"raw": fixture("met_pasir_ris.json"), "fetched_at": "x"}), NOW))


if __name__ == "__main__":
    unittest.main()
