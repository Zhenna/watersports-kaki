import unittest
from datetime import datetime, timedelta

from services.nea_tide import CREDIT_URL, TIDE_FEED_URL, TideFeed, get_tide_table
from services.tide_table import SGT, TideTableError, parse_tide_json, tide_now
from tests.test_tide_table import REAL_FEED, feed

NOW = datetime(2026, 12, 6, 13, 33, tzinfo=SGT)       # when the live feed was read


def fake_get(data):
    calls = []

    async def get(url):
        calls.append(url)
        if isinstance(data, Exception):
            raise data
        return data
    get.calls = calls
    return get


class GetTideTable(unittest.IsolatedAsyncioTestCase):
    async def test_a_good_feed_gives_a_table(self):
        get = fake_get(REAL_FEED)
        table = await get_tide_table(get, NOW)
        self.assertEqual(len(table["extremes"]), 8)
        self.assertEqual(table["fetched_at"], NOW)
        self.assertEqual(table["source_url"], CREDIT_URL)
        self.assertEqual(get.calls, ["https://neaweather.com/api/v1/tides"])
        self.assertEqual(TIDE_FEED_URL, get.calls[0])

    async def test_a_feed_that_is_not_what_we_expect_raises(self):
        for data in ("", "<html>Maintenance</html>", [], {}, {"today": "x"}, {"today": [{"date": "x"}]}, None, 5):
            with self.assertRaises(TideTableError, msg=repr(data)):
                await get_tide_table(fake_get(data), NOW)

    async def test_a_table_that_fails_its_checks_raises(self):
        broken = feed("2026-12-06", "2026-12-07")
        drop = "08:56:00"                                           # two lows in a row, and a 12-hour gap
        broken["today"] = [r for r in broken["today"] if r["tide_time"] != drop]
        broken["upcoming"] = [r for r in broken["upcoming"] if r["tide_time"] != drop]
        with self.assertRaises(TideTableError) as cm:
            await get_tide_table(fake_get(broken), NOW)
        self.assertIn("failed its checks", str(cm.exception))

    async def test_a_table_that_has_run_out_raises(self):
        with self.assertRaises(TideTableError) as cm:
            await get_tide_table(fake_get(REAL_FEED), datetime(2026, 12, 8, 12, 0, tzinfo=SGT))
        self.assertIn("does not reach", str(cm.exception))

    async def test_before_the_first_tide_of_the_day_is_accepted(self):
        # The feed has nothing before 04:05, but TideFeed fills that in from earlier fetches. The fetch itself must not fail.
        table = await get_tide_table(fake_get(feed("2026-12-07", "2026-12-08")), datetime(2026, 12, 7, 2, 0, tzinfo=SGT))
        self.assertEqual(table["extremes"][0].at, datetime(2026, 12, 7, 4, 5, tzinfo=SGT))

    async def test_a_network_error_is_not_swallowed(self):
        with self.assertRaises(ConnectionError):
            await get_tide_table(fake_get(ConnectionError("down")), NOW)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def tbl(first, last, fetched):
    return {"extremes": parse_tide_json(feed(first, last)), "fetched_at": fetched, "source_url": CREDIT_URL}


T1 = tbl("2026-12-06", "2026-12-07", NOW)                                                  # fetched 6 Dec 13:33
T2 = tbl("2026-12-07", "2026-12-08", datetime(2026, 12, 7, 4, 30, tzinfo=SGT))            # fetched 7 Dec 04:30


class TideFeedBehaviour(unittest.IsolatedAsyncioTestCase):
    def feed(self, results, **kw):
        self.clock = Clock()
        self.calls = 0
        queue = list(results)

        async def fetcher():
            self.calls += 1
            r = queue.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return TideFeed(ttl_seconds=100, retry_after_seconds=50, fetcher=fetcher, clock=self.clock, **kw)

    async def test_first_get_fetches_and_the_second_uses_the_cache(self):
        f = self.feed([T1])
        t, info = await f.get()
        self.assertEqual((info["ok"], info["cached"]), (True, False))
        self.assertIs(t, T1)
        t, info = await f.get()
        self.assertEqual((info["ok"], info["cached"]), (True, True))
        self.assertIs(t, T1)
        self.assertEqual(self.calls, 1)

    async def test_it_refetches_after_the_ttl(self):
        f = self.feed([T1, T2])
        await f.get()
        self.clock.t += 101
        t, info = await f.get()
        self.assertEqual((t["fetched_at"], info["cached"]), (T2["fetched_at"], False))
        self.assertEqual(self.calls, 2)

    async def test_a_refetch_keeps_earlier_tides_so_the_early_morning_can_be_placed(self):
        f = self.feed([T1, T2])
        await f.get()
        self.clock.t += 101
        t, _ = await f.get()
        times = [e.at for e in t["extremes"]]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(times), len(set(times)))                        # no tide listed twice
        self.assertEqual(times[0], datetime(2026, 12, 6, 3, 20, tzinfo=SGT))   # kept from the first fetch
        self.assertEqual(times[-1], T2["extremes"][-1].at)
        # 02:00 on 7 Dec is before the new feed's first tide (04:05), but last night's 22:41 high is still known
        n = tide_now(t["extremes"], datetime(2026, 12, 7, 2, 0, tzinfo=SGT))
        self.assertEqual(n["state"], "falling")
        self.assertEqual(n["previous"].at, datetime(2026, 12, 6, 22, 41, tzinfo=SGT))

    async def test_the_new_feed_wins_where_it_overlaps_the_history(self):
        changed = tbl("2026-12-06", "2026-12-07", NOW)
        e0 = changed["extremes"][5]                                           # a 7 Dec tide, repeated in the next feed
        t2 = {"extremes": [type(e0)(e.at, e.height_m + 0.1, e.kind) for e in T2["extremes"]],
              "fetched_at": T2["fetched_at"], "source_url": CREDIT_URL}
        f = self.feed([changed, t2])
        await f.get()
        self.clock.t += 101
        t, _ = await f.get()
        by_time = {e.at: e for e in t["extremes"]}
        for e in t2["extremes"]:
            self.assertEqual(by_time[e.at].height_m, e.height_m)

    async def test_tides_older_than_a_day_and_a_half_are_dropped(self):
        f = self.feed([T1, T2, tbl("2026-12-09", "2026-12-10", datetime(2026, 12, 9, 6, 0, tzinfo=SGT))])
        await f.get()
        self.clock.t += 101
        await f.get()
        self.clock.t += 101
        t, _ = await f.get()
        cutoff = datetime(2026, 12, 9, 6, 0, tzinfo=SGT) - timedelta(hours=36)
        self.assertTrue(all(e.at >= cutoff for e in t["extremes"]))
        self.assertEqual(t["extremes"][0].at.date(), cutoff.date())

    async def test_failure_with_nothing_cached_means_unavailable(self):
        f = self.feed([ConnectionError("down")])
        t, info = await f.get()
        self.assertIsNone(t)
        self.assertFalse(info["ok"])
        self.assertFalse(info["served_stale"])
        self.assertIn("ConnectionError", info["error"])

    async def test_it_backs_off_after_a_failure_and_does_not_log_again(self):
        f = self.feed([ConnectionError("down"), T1])
        await f.get()
        for _ in range(5):
            t, info = await f.get()
            self.assertIsNone(t)
            self.assertTrue(info["cached"])      # the route logs only uncached fetches, so no repeated rows
            self.assertFalse(info["ok"])
        self.assertEqual(self.calls, 1)
        self.clock.t += 51
        t, info = await f.get()
        self.assertEqual((t, info["ok"]), (T1, True))
        self.assertEqual(self.calls, 2)

    async def test_failure_after_success_serves_the_last_good_table(self):
        f = self.feed([T1, TideTableError("layout changed")])
        await f.get()
        self.clock.t += 101
        t, info = await f.get()
        self.assertIs(t, T1)
        self.assertFalse(info["ok"])
        self.assertTrue(info["served_stale"])
        self.assertIn("layout changed", info["error"])
        t, info = await f.get()                  # during the back-off it still serves it
        self.assertIs(t, T1)
        self.assertTrue(info["served_stale"])

    async def test_a_success_clears_the_back_off_and_the_error(self):
        f = self.feed([ConnectionError("x"), T1, T2])
        await f.get()
        self.clock.t += 51
        await f.get()
        self.clock.t += 101
        t, info = await f.get()
        self.assertEqual((t["fetched_at"], info["error"]), (T2["fetched_at"], None))

    async def test_the_error_text_is_short(self):
        f = self.feed([RuntimeError("x" * 1000)])
        _, info = await f.get()
        self.assertLessEqual(len(info["error"]), 300)

    async def test_it_works_with_the_real_fetcher_and_a_fake_download(self):
        get = fake_get(REAL_FEED)

        async def fetcher():
            return await get_tide_table(get, NOW)
        f = TideFeed(fetcher=fetcher)
        t, info = await f.get()
        self.assertTrue(info["ok"])
        self.assertEqual(len(t["extremes"]), 8)


if __name__ == "__main__":
    unittest.main()
