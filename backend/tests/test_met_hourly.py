import asyncio
import copy
import json
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import met_hourly as m  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
SGT = timezone(timedelta(hours=8))
UTC = timezone.utc


def real():
    return json.loads((FIX / "met_pasir_ris.json").read_text(encoding="utf-8"))


def tiny(points, updated="2026-12-08T08:20:34Z", units="m/s"):
    """A minimal response in MET's shape. points is a list of (time, wind m/s, direction)."""
    return {"type": "Feature", "properties": {
        "meta": {"updated_at": updated, "units": {"wind_speed": units}},
        "timeseries": [{"time": t, "data": {"instant": {"details": {"wind_speed": w, "wind_from_direction": d}}}}
                       for t, w, d in points]}}


class TestParseRealResponse(unittest.TestCase):
    def setUp(self):
        self.p = m.parse_met(real())

    def test_shape_of_the_real_sample(self):
        self.assertEqual(len(self.p["points"]), 91)
        self.assertEqual(self.p["model_updated_at"], datetime(2026, 12, 8, 8, 20, 34, tzinfo=UTC))
        first = self.p["points"][0]
        self.assertEqual(first["t"], datetime(2026, 12, 8, 8, 0, tzinfo=UTC))
        self.assertEqual(first["t"].astimezone(SGT).hour, 16)          # the response starts at the current hour

    def test_metres_per_second_become_knots(self):
        self.assertAlmostEqual(self.p["points"][0]["kn"], 2.4 * 1.943844, places=6)
        self.assertEqual(round(self.p["points"][0]["kn"], 1), 4.7)

    def test_points_are_in_time_order_and_all_finite(self):
        times = [x["t"] for x in self.p["points"]]
        self.assertEqual(times, sorted(times))
        self.assertTrue(all(x["kn"] >= 0 for x in self.p["points"]))

    def test_tomorrow_is_hourly_from_9_to_17_with_the_real_numbers(self):
        v = m.hourly_values(self.p["points"], date(2026, 12, 9))
        self.assertEqual([round(v[h]["kn"], 1) for h in range(9, 18)], [3.7, 3.1, 2.3, 4.7, 7.2, 6.6, 4.9, 4.9, 4.7])

    def test_today_has_no_hours_before_the_current_one(self):
        v = m.hourly_values(self.p["points"], date(2026, 12, 8))
        self.assertEqual(min(v), 16)
        self.assertFalse(any(h in v for h in range(0, 16)))

    def test_the_third_day_is_not_hourly_all_day(self):
        v = m.hourly_values(self.p["points"], date(2026, 12, 11))     # hourly only until 08:00
        self.assertFalse(all(h in v for h in range(9, 18)))

    def test_direction_is_kept(self):
        v = m.hourly_values(self.p["points"], date(2026, 12, 8))
        self.assertAlmostEqual(v[16]["from_deg"], 96.6)


class TestParseEdgeCases(unittest.TestCase):
    T = ["2026-12-08T08:00:00Z", "2026-12-08T09:00:00Z", "2026-12-08T10:00:00Z"]

    def test_unrecognised_shapes_give_nothing(self):
        for bad in (None, {}, [], "x", {"properties": None}, {"properties": {"timeseries": "no"}}, {"properties": {"timeseries": []}}):
            self.assertIsNone(m.parse_met(bad), bad)

    def test_a_response_in_other_units_is_refused_not_misread(self):
        self.assertIsNone(m.parse_met(tiny([(t, 3.0, 90) for t in self.T], units="km/h")))

    def test_bad_points_are_skipped(self):
        pts = [(self.T[0], 3.0, 90), (self.T[1], -1.0, 90), (self.T[2], 999.0, 90), ("2026-12-08T11:00:00Z", None, 90),
               ("2026-12-08T12:00:00", 3.0, 90), ("garbage", 3.0, 90), ("2026-12-08T13:00:00Z", 2.0, 90)]
        p = m.parse_met(tiny(pts))
        self.assertEqual([x["t"].hour for x in p["points"]], [8, 13])

    def test_fewer_than_two_good_points_gives_nothing(self):
        self.assertIsNone(m.parse_met(tiny([(self.T[0], 3.0, 90)])))

    def test_a_missing_direction_does_not_lose_the_point(self):
        p = m.parse_met(tiny([(self.T[0], 3.0, None), (self.T[1], 3.0, 400)]))
        self.assertEqual([x["from_deg"] for x in p["points"]], [None, None])

    def test_duplicate_times_collapse(self):
        p = m.parse_met(tiny([(self.T[0], 3.0, 90), (self.T[0], 4.0, 90), (self.T[1], 3.0, 90)]))
        self.assertEqual(len(p["points"]), 2)

    def test_a_missing_update_time_is_allowed(self):
        p = m.parse_met(tiny([(t, 3.0, 90) for t in self.T], updated=None))
        self.assertIsNone(p["model_updated_at"])

    def test_only_exact_hours_count_as_hourly(self):
        p = m.parse_met(tiny([("2026-12-08T08:30:00Z", 3.0, 90), ("2026-12-08T09:00:00Z", 3.0, 90)]))
        self.assertEqual(list(m.hourly_values(p["points"], date(2026, 12, 8))), [17])


class TestExpires(unittest.TestCase):
    NOW = datetime(2026, 12, 8, 8, 46, 33, tzinfo=UTC)

    def test_the_real_header(self):
        self.assertEqual(m._expires({"expires": "Tue, 08 Dec 2026 09:17:02 GMT"}, self.NOW), datetime(2026, 12, 8, 9, 17, 2, tzinfo=UTC))

    def test_missing_or_nonsense_falls_back_to_thirty_minutes(self):
        for h in ({}, {"expires": ""}, {"expires": "soon"}, None):
            self.assertEqual(m._expires(h, self.NOW), self.NOW + timedelta(minutes=30), h)

    def test_a_time_in_the_past_still_waits_a_minute(self):
        self.assertEqual(m._expires({"expires": "Tue, 08 Dec 2026 08:00:00 GMT"}, self.NOW), self.NOW + timedelta(minutes=1))

    def test_a_far_future_time_is_capped(self):
        self.assertEqual(m._expires({"expires": "Wed, 09 Dec 2026 08:00:00 GMT"}, self.NOW), self.NOW + timedelta(hours=3))


class FakeTransport:
    """Stands in for the HTTP call. script is a list of (status, headers, body) or an Exception, used in order."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def __call__(self, url, headers, timeout):
        self.calls.append((url, dict(headers)))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


OK_HEADERS = {"expires": "Tue, 08 Dec 2026 09:17:02 GMT", "last-modified": "Tue, 08 Dec 2026 08:46:33 GMT"}
START = datetime(2026, 12, 8, 8, 46, 33, tzinfo=UTC)


def run(coro):
    return asyncio.run(coro)


class TestMetFeed(unittest.TestCase):
    def feed(self, script, ua="WaterSportsKaki/1.0 https://www.watersportskaki.sg"):
        self.t = FakeTransport(script)
        self.clock = Clock(START)
        return m.MetFeed(user_agent=ua, transport=self.t, clock=self.clock)

    def test_the_first_call_asks_with_an_identifying_user_agent_and_four_decimals(self):
        f = self.feed([(200, OK_HEADERS, real())])
        r = run(f.get(1.38574999, 103.94459999))
        url, headers = self.t.calls[0]
        self.assertTrue(url.endswith("?lat=1.3857&lon=103.9446"), url)
        self.assertEqual(headers["User-Agent"], "WaterSportsKaki/1.0 https://www.watersportskaki.sg")
        self.assertNotIn("If-Modified-Since", headers)
        self.assertEqual((r["requested"], r["status"], r["fetched_at"]), (True, 200, START))
        self.assertEqual(r["expires"], datetime(2026, 12, 8, 9, 17, 2, tzinfo=UTC))

    def test_no_second_request_before_expires(self):
        f = self.feed([(200, OK_HEADERS, real())])
        run(f.get(1.3857, 103.9446))
        self.clock.now = START + timedelta(minutes=20)
        r = run(f.get(1.3857, 103.9446))
        self.assertEqual(len(self.t.calls), 1)
        self.assertEqual((r["requested"], r["status"]), (False, None))
        self.assertEqual(r["fetched_at"], START)

    def test_a_nearby_spot_that_rounds_the_same_shares_the_answer(self):
        f = self.feed([(200, OK_HEADERS, real())])
        run(f.get(1.38571, 103.94461))
        run(f.get(1.38569, 103.94459))
        self.assertEqual(len(self.t.calls), 1)

    def test_a_different_spot_asks_again(self):
        f = self.feed([(200, OK_HEADERS, real()), (200, OK_HEADERS, real())])
        run(f.get(1.3857, 103.9446))
        run(f.get(1.3000, 103.9000))
        self.assertEqual(len(self.t.calls), 2)

    def test_after_expires_it_asks_with_if_modified_since_and_a_304_keeps_the_data(self):
        f = self.feed([(200, OK_HEADERS, real()), (304, {"expires": "Tue, 08 Dec 2026 09:47:00 GMT"}, None)])
        first = run(f.get(1.3857, 103.9446))
        self.clock.now = datetime(2026, 12, 8, 9, 18, tzinfo=UTC)
        r = run(f.get(1.3857, 103.9446))
        self.assertEqual(self.t.calls[1][1]["If-Modified-Since"], "Tue, 08 Dec 2026 08:46:33 GMT")
        self.assertEqual((r["requested"], r["status"]), (True, 304))
        self.assertIs(r["raw"], first["raw"])
        self.assertEqual(r["fetched_at"], datetime(2026, 12, 8, 9, 18, tzinfo=UTC))        # MET confirmed it again
        self.assertEqual(r["expires"], datetime(2026, 12, 8, 9, 47, tzinfo=UTC))

    def test_a_new_200_replaces_the_data(self):
        newer = real()
        newer["properties"]["meta"]["updated_at"] = "2026-12-08T14:20:00Z"
        f = self.feed([(200, OK_HEADERS, real()), (200, {"expires": "Tue, 08 Dec 2026 15:00:00 GMT"}, newer)])
        run(f.get(1.3857, 103.9446))
        self.clock.now = datetime(2026, 12, 8, 9, 18, tzinfo=UTC)
        r = run(f.get(1.3857, 103.9446))
        self.assertEqual(r["raw"]["properties"]["meta"]["updated_at"], "2026-12-08T14:20:00Z")

    def test_a_failed_request_raises_and_waits_five_minutes_before_asking_again(self):
        f = self.feed([ConnectionError("down"), (200, OK_HEADERS, real())])
        with self.assertRaises(m.MetUnavailable):
            run(f.get(1.3857, 103.9446))
        self.clock.now = START + timedelta(minutes=2)
        with self.assertRaises(m.MetUnavailable) as cm:
            run(f.get(1.3857, 103.9446))
        self.assertIn(m.BACKOFF_MESSAGE, str(cm.exception))
        self.assertEqual(len(self.t.calls), 1)                                             # no request while waiting
        self.clock.now = START + timedelta(minutes=6)
        r = run(f.get(1.3857, 103.9446))
        self.assertEqual((len(self.t.calls), r["status"]), (2, 200))

    def test_a_failure_after_good_data_serves_the_old_data_and_says_it_is_old(self):
        f = self.feed([(200, OK_HEADERS, real()), (503, {}, None)])
        first = run(f.get(1.3857, 103.9446))
        self.clock.now = datetime(2026, 12, 8, 9, 18, tzinfo=UTC)
        with self.assertRaises(m.MetUnavailable):
            run(f.get(1.3857, 103.9446))
        self.clock.now = datetime(2026, 12, 8, 9, 20, tzinfo=UTC)
        r = run(f.get(1.3857, 103.9446))                                                    # waiting: the kept answer
        self.assertEqual((r["requested"], r["fetched_at"]), (False, first["fetched_at"]))   # fetched_at is still the old time

    def test_odd_answers_are_failures_not_data(self):
        for step in ((500, {}, None), (404, {}, None), (200, {}, None), (200, {}, ["a list"]), (304, {}, None)):
            f = self.feed([step])
            with self.assertRaises(m.MetUnavailable, msg=step):
                run(f.get(1.3857, 103.9446))

    def test_two_visitors_at_once_cause_one_request(self):
        class Slow(FakeTransport):
            async def __call__(self, url, headers, timeout):
                await asyncio.sleep(0.01)
                return await super().__call__(url, headers, timeout)
        self.t = Slow([(200, OK_HEADERS, real()), (200, OK_HEADERS, real())])
        f = m.MetFeed(transport=self.t, clock=Clock(START))

        async def both():
            return await asyncio.gather(f.get(1.3857, 103.9446), f.get(1.3857, 103.9446))
        a, b = run(both())
        self.assertEqual(len(self.t.calls), 1)
        self.assertEqual(sorted([a["requested"], b["requested"]]), [False, True])


if __name__ == "__main__":
    unittest.main()
