import json
import unittest
from datetime import datetime, timedelta

from services.tide_table import (SGT, Extreme, TideTableError, coverage_end, parse_tide_json, tide_now,
                                 validate_extremes)

# NEA tide timings for Nov and Dec 2026, as read from the page: day: time height H/L, ...
NOV = """
1: 0418 2.6 H, 0905 1.8 L, 1439 2.9 H, 2158 0.5 L
2: 0531 2.4 H, 1011 1.9 L, 1550 2.7 H, 2322 0.7 L
3: 0654 2.4 H, 1152 1.8 L, 1726 2.5 H
4: 0054 0.9 L, 0758 2.5 H, 1339 1.6 L, 1926 2.5 H
5: 0211 0.9 L, 0843 2.6 H, 1448 1.3 L, 2046 2.7 H
6: 0309 1.0 L, 0916 2.7 H, 1533 1.0 L, 2146 2.8 H
7: 0354 1.1 L, 0941 2.8 H, 1609 0.8 L, 2237 2.9 H
8: 0431 1.1 L, 1005 2.9 H, 1641 0.6 L, 2320 3.0 H
9: 0505 1.3 L, 1031 3.0 H, 1709 0.5 L
10: 0000 3.0 H, 0537 1.4 L, 1100 3.0 H, 1739 0.4 L
11: 0039 2.9 H, 0609 1.4 L, 1131 3.0 H, 1811 0.4 L
12: 0118 2.9 H, 0639 1.5 L, 1201 3.0 H, 1845 0.4 L
13: 0158 2.8 H, 0711 1.6 L, 1233 3.0 H, 1922 0.5 L
14: 0235 2.6 H, 0739 1.6 L, 1307 2.9 H, 2001 0.6 L
15: 0315 2.5 H, 0811 1.7 L, 1341 2.8 H, 2045 0.7 L
16: 0358 2.4 H, 0850 1.7 L, 1420 2.7 H, 2137 0.9 L
17: 0450 2.3 H, 0948 1.8 L, 1511 2.6 H, 2241 1.0 L
18: 0554 2.3 H, 1107 1.8 L, 1626 2.4 H, 2346 1.1 L
19: 0656 2.4 H, 1233 1.7 L, 1816 2.3 H
20: 0056 1.2 L, 0743 2.5 H, 1346 1.4 L, 1948 2.4 H
21: 0156 1.2 L, 0822 2.7 H, 1439 1.1 L, 2056 2.6 H
22: 0248 1.3 L, 0856 2.9 H, 1518 0.8 L, 2154 2.8 H
23: 0335 1.3 L, 0928 3.0 H, 1556 0.5 L, 2246 2.9 H
24: 0420 1.4 L, 1001 3.1 H, 1633 0.3 L, 2341 3.0 H
25: 0503 1.5 L, 1039 3.2 H, 1715 0.1 L
26: 0035 3.1 H, 0550 1.6 L, 1120 3.3 H, 1801 0.1 L
27: 0131 3.0 H, 0637 1.7 L, 1205 3.3 H, 1850 0.1 L
28: 0224 3.0 H, 0724 1.8 L, 1252 3.3 H, 1946 0.2 L
29: 0316 2.9 H, 0811 1.8 L, 1345 3.2 H, 2046 0.4 L
30: 0407 2.8 H, 0901 1.8 L, 1443 3.0 H, 2148 0.6 L
"""
DEC = """
1: 0500 2.7 H, 1003 1.8 L, 1548 2.8 H, 2254 0.9 L
2: 0552 2.6 H, 1124 1.7 L, 1709 2.6 H
3: 0005 1.1 L, 0645 2.6 H, 1256 1.5 L, 1856 2.5 H
4: 0118 1.3 L, 0733 2.7 H, 1411 1.3 L, 2033 2.5 H
5: 0226 1.5 L, 0816 2.7 H, 1507 1.0 L, 2145 2.6 H
6: 0320 1.5 L, 0856 2.8 H, 1548 0.8 L, 2241 2.7 H
7: 0405 1.6 L, 0931 2.9 H, 1622 0.6 L, 2326 2.8 H
8: 0443 1.6 L, 1005 3.0 H, 1654 0.5 L
9: 0003 2.8 H, 0516 1.7 L, 1041 3.0 H, 1726 0.5 L
10: 0037 2.8 H, 0548 1.7 L, 1115 3.0 H, 1758 0.5 L
11: 0113 2.8 H, 0620 1.7 L, 1148 3.1 H, 1833 0.5 L
12: 0146 2.8 H, 0650 1.7 L, 1222 3.1 H, 1907 0.6 L
13: 0218 2.7 H, 0724 1.7 L, 1258 3.0 H, 1943 0.6 L
14: 0250 2.7 H, 0758 1.7 L, 1333 3.0 H, 2020 0.7 L
15: 0324 2.7 H, 0837 1.7 L, 1411 2.9 H, 2058 0.8 L
16: 0401 2.6 H, 0926 1.6 L, 1458 2.7 H, 2141 1.0 L
17: 0445 2.6 H, 1026 1.6 L, 1554 2.5 H, 2231 1.1 L
18: 0533 2.6 H, 1133 1.5 L, 1720 2.4 H, 2330 1.3 L
19: 0624 2.7 H, 1243 1.3 L, 1903 2.3 H
20: 0037 1.5 L, 0715 2.7 H, 1348 1.0 L, 2037 2.4 H
21: 0152 1.6 L, 0801 2.8 H, 1443 0.7 L, 2158 2.6 H
22: 0300 1.7 L, 0848 2.9 H, 1531 0.5 L, 2300 2.8 H
23: 0358 1.8 L, 0935 3.1 H, 1618 0.3 L, 2354 3.0 H
24: 0448 1.8 L, 1024 3.2 H, 1705 0.1 L
25: 0045 3.0 H, 0539 1.8 L, 1113 3.3 H, 1758 0.1 L
26: 0133 3.1 H, 0626 1.8 L, 1201 3.4 H, 1852 0.2 L
27: 0216 3.0 H, 0715 1.7 L, 1252 3.4 H, 1946 0.3 L
28: 0258 3.0 H, 0801 1.7 L, 1343 3.3 H, 2037 0.5 L
29: 0335 2.9 H, 0850 1.6 L, 1435 3.1 H, 2126 0.7 L
30: 0407 2.9 H, 0943 1.5 L, 1533 2.9 H, 2211 1.0 L
31: 0443 2.8 H, 1043 1.4 L, 1641 2.6 H, 2301 1.3 L
"""


def days(text):
    out = []
    for line in text.strip().splitlines():
        d, rest = line.split(":", 1)
        rows = [tuple(x.split()) for x in rest.split(",")]
        out.append((int(d), rows))
    return out



def rows(month, text, year=2026):
    out = []
    for d, items in days(text):
        for t, h, k in items:
            out.append({"id": len(out), "date": f"{year}-{month:02d}-{d:02d}", "tide_time": f"{t[:2]}:{t[2:]}:00",
                        "height_metres": f"{float(h):.2f}", "tide_type": "high" if k == "H" else "low"})
    return out


ALL_ROWS = rows(11, NOV) + rows(12, DEC)


def feed(first=None, last=None):
    """JSON shaped like https://neaweather.com/api/v1/tides. No arguments: the whole Nov and Dec table.
    With dates ("2026-12-06", "2026-12-07"): "today" is the first day and "upcoming" runs from the first day to
    the last, as the live feed does."""
    sel = [r for r in ALL_ROWS if (first is None or r["date"] >= first) and (last is None or r["date"] <= last)]
    start = first or sel[0]["date"]
    return {"today": [r for r in sel if r["date"] == start], "upcoming": sel,
            "astronomical": {"date": start, "sunrise": "06:54:22"}, "updated_at": "2026-12-06T13:33:30+08:00"}


# What the live feed returned on 6 Dec 2026 (fields trimmed to the ones that matter).
def _r(i, date, t, h, k):
    return {"id": i, "date": date, "tide_time": t, "height_metres": h, "tide_type": k,
            "created_at": "2026-12-05 04:00:49+00", "updated_at": "2026-12-06 04:01:33+00"}


_TODAY = [_r(8602, "2026-12-06", "03:20:00", "1.50", "low"), _r(8603, "2026-12-06", "08:56:00", "2.80", "high"),
          _r(8604, "2026-12-06", "15:48:00", "0.80", "low"), _r(8605, "2026-12-06", "22:41:00", "2.70", "high")]
_TOMORROW = [_r(8614, "2026-12-07", "04:05:00", "1.60", "low"), _r(8615, "2026-12-07", "09:31:00", "2.90", "high"),
             _r(8616, "2026-12-07", "16:22:00", "0.60", "low"), _r(8617, "2026-12-07", "23:26:00", "2.80", "high")]
REAL_FEED = {"today": _TODAY, "upcoming": _TODAY + _TOMORROW,
             "astronomical": {"id": 1988, "date": "2026-12-06", "sunrise": "06:54:22", "moonrise": None},
             "updated_at": "2026-12-06T13:33:30+08:00"}


def at(m, d, hh, mm):
    return datetime(2026, m, d, hh, mm, tzinfo=SGT)


class ParseTheFeed(unittest.TestCase):
    def test_the_live_feed_gives_eight_tides_with_overlap_removed(self):
        ex = parse_tide_json(REAL_FEED)
        self.assertEqual(len(ex), 8)          # "today" is repeated inside "upcoming"
        self.assertEqual((ex[0].at, ex[0].kind, ex[0].height_m), (at(12, 6, 3, 20), "low", 1.5))
        self.assertEqual((ex[-1].at, ex[-1].kind, ex[-1].height_m), (at(12, 7, 23, 26), "high", 2.8))

    def test_the_live_feed_agrees_with_the_nea_table_fixture_for_the_same_days(self):
        self.assertEqual(parse_tide_json(REAL_FEED), parse_tide_json(feed("2026-12-06", "2026-12-07")))

    def test_the_whole_table_has_the_expected_count(self):
        self.assertEqual(len(parse_tide_json(feed())), 236)   # Nov 116 + Dec 120

    def test_either_list_alone_is_enough(self):
        self.assertEqual(len(parse_tide_json({"today": _TODAY})), 4)
        self.assertEqual(len(parse_tide_json({"upcoming": _TODAY + _TOMORROW})), 8)

    def test_extra_fields_and_missing_seconds_are_fine(self):
        row = dict(_TODAY[0], tide_time="03:20", extra="x")
        self.assertEqual(parse_tide_json({"today": [row], "whatever": 1})[0].at, at(12, 6, 3, 20))

    def test_known_values_from_the_real_table(self):
        ex = {e.at: e for e in parse_tide_json(feed())}
        self.assertEqual((ex[at(11, 16, 3, 58)].kind, ex[at(11, 16, 3, 58)].height_m), ("high", 2.4))
        self.assertEqual((ex[at(11, 16, 8, 50)].kind, ex[at(11, 16, 8, 50)].height_m), ("low", 1.7))
        self.assertEqual((ex[at(11, 16, 14, 20)].kind, ex[at(11, 16, 14, 20)].height_m), ("high", 2.7))
        self.assertEqual((ex[at(11, 16, 21, 37)].kind, ex[at(11, 16, 21, 37)].height_m), ("low", 0.9))
        self.assertEqual(ex[at(12, 26, 12, 1)].height_m, 3.4)
        self.assertEqual(ex[at(11, 10, 0, 0)].kind, "high")           # midnight

    def test_a_day_with_three_tides_is_kept_as_three(self):
        day = [e for e in parse_tide_json(feed()) if e.at.date() == at(11, 3, 0, 0).date()]
        self.assertEqual(len(day), 3)

    def test_times_are_singapore_time(self):
        for e in parse_tide_json(REAL_FEED):
            self.assertEqual(e.at.utcoffset(), timedelta(hours=8))

    def test_results_are_in_time_order_even_if_the_feed_is_not(self):
        shuffled = {"today": list(reversed(_TODAY)), "upcoming": list(reversed(_TOMORROW))}
        ex = parse_tide_json(shuffled)
        self.assertEqual(ex, sorted(ex, key=lambda e: e.at))

    def test_results_are_in_order_across_the_month_boundary(self):
        ex = parse_tide_json(feed())
        self.assertEqual(ex, sorted(ex, key=lambda e: e.at))
        nov30 = [e for e in ex if e.at.date() == at(11, 30, 0, 0).date()][-1]
        dec1 = [e for e in ex if e.at.date() == at(12, 1, 0, 0).date()][0]
        self.assertEqual((nov30.kind, dec1.kind), ("low", "high"))

    def test_something_that_is_not_a_feed_raises(self):
        for bad in (None, "", "x", 5, [], {}, {"today": None, "upcoming": None}, {"today": "x"}, {"upcoming": 5},
                    json.loads("[1, 2]")):
            with self.assertRaises(TideTableError, msg=repr(bad)):
                parse_tide_json(bad)

    def test_a_bad_row_raises(self):
        good = _TODAY[0]
        bad_rows = [
            None, "x", {}, {k: v for k, v in good.items() if k != "tide_time"},
            {k: v for k, v in good.items() if k != "height_metres"},
            {k: v for k, v in good.items() if k != "tide_type"},
            dict(good, tide_time="25:99:00"), dict(good, tide_time="soon"),
            dict(good, height_metres="abc"), dict(good, height_metres=None),
            dict(good, tide_type="medium"), dict(good, tide_type=None),
            dict(good, date="2026-11-31"), dict(good, date=None),
        ]
        for row in bad_rows:
            with self.assertRaises(TideTableError, msg=repr(row)):
                parse_tide_json({"today": [row]})

    def test_one_bad_row_spoils_the_whole_feed(self):
        with self.assertRaises(TideTableError):
            parse_tide_json({"today": _TODAY + [dict(_TOMORROW[0], height_metres="abc")]})


class ValidateTheTable(unittest.TestCase):
    def setUp(self):
        self.ex = parse_tide_json(feed())

    def test_the_real_table_passes(self):
        self.assertEqual(validate_extremes(self.ex), [])

    def test_the_live_feed_shape_of_two_days_passes(self):
        self.assertEqual(validate_extremes(parse_tide_json(REAL_FEED)), [])

    def test_empty_fails(self):
        self.assertTrue(validate_extremes([]))
        self.assertTrue(validate_extremes(None))

    def test_a_single_full_day_passes(self):
        # 15 Dec 2026: the feed listed only today. A full day of tides is still a sound table.
        one_day = parse_tide_json(feed("2026-12-06", "2026-12-06"))
        self.assertGreaterEqual(len(one_day), 3)
        self.assertEqual(validate_extremes(one_day), [])

    def test_a_table_cut_short_fails(self):
        two = parse_tide_json(feed("2026-12-06", "2026-12-06"))[:2]
        self.assertTrue(any("tides listed" in p for p in validate_extremes(two)))

    def test_two_highs_in_a_row_fails(self):
        bad = list(self.ex)
        bad[5] = Extreme(bad[5].at, bad[5].height_m, "high" if bad[5].kind == "low" else "low")
        self.assertTrue(validate_extremes(bad))

    def test_an_implausible_height_fails(self):
        bad = list(self.ex)
        bad[10] = Extreme(bad[10].at, 25.0, bad[10].kind)
        self.assertTrue(any("implausible" in p for p in validate_extremes(bad)))

    def test_a_missing_tide_leaves_a_gap_that_fails(self):
        bad = self.ex[:20] + self.ex[22:]
        self.assertTrue(validate_extremes(bad))

    def test_a_high_below_its_low_fails(self):
        bad = list(self.ex)
        e = bad[8] if bad[8].kind == "high" else bad[9]
        i = bad.index(e)
        bad[i] = Extreme(e.at, 0.0, "high")
        self.assertTrue(any("neighbouring low" in p for p in validate_extremes(bad)))

    def test_nan_height_fails(self):
        bad = list(self.ex)
        bad[3] = Extreme(bad[3].at, float("nan"), bad[3].kind)
        self.assertTrue(validate_extremes(bad))


class TideNow(unittest.TestCase):
    def setUp(self):
        self.ex = parse_tide_json(feed())

    def test_rising_between_the_low_and_the_high(self):
        n = tide_now(self.ex, at(11, 16, 12, 30))
        self.assertEqual(n["state"], "rising")
        self.assertEqual((n["previous"].at, n["next"].at), (at(11, 16, 8, 50), at(11, 16, 14, 20)))
        self.assertEqual(n["leg_height_m"], 1.0)
        self.assertEqual(n["leg_midpoint"], at(11, 16, 11, 35))
        self.assertEqual(n["minutes_to_next"], 110)
        self.assertGreaterEqual(n["height_estimate_m"], 2.4)
        self.assertLessEqual(n["height_estimate_m"], 2.5)

    def test_falling_between_the_high_and_the_low(self):
        n = tide_now(self.ex, at(11, 16, 18, 0))
        self.assertEqual(n["state"], "falling")
        self.assertEqual(n["leg_height_m"], 1.8)
        self.assertLess(n["height_estimate_m"], 2.7)
        self.assertGreater(n["height_estimate_m"], 0.9)

    def test_estimate_is_the_extreme_itself_at_an_extreme(self):
        n = tide_now(self.ex, at(11, 16, 14, 20))
        self.assertEqual(n["previous"].height_m, 2.7)
        self.assertEqual(n["height_estimate_m"], 2.7)
        self.assertEqual(n["state"], "falling")

    def test_estimate_always_stays_between_the_two_extremes(self):
        t = at(11, 16, 8, 50)
        while t < at(11, 16, 14, 20):
            n = tide_now(self.ex, t)
            self.assertTrue(1.7 <= n["height_estimate_m"] <= 2.7, t)
            t += timedelta(minutes=7)

    def test_it_works_across_midnight_and_the_month_boundary(self):
        n = tide_now(self.ex, at(11, 30, 23, 30))
        self.assertEqual(n["state"], "rising")
        self.assertEqual(n["next"].at, at(12, 1, 5, 0))

    def test_the_live_example_moment(self):
        n = tide_now(parse_tide_json(REAL_FEED), at(12, 6, 13, 33))
        self.assertEqual(n["state"], "falling")
        self.assertEqual((n["previous"].kind, n["next"].at), ("high", at(12, 6, 15, 48)))
        self.assertEqual(n["height_estimate_m"], 1.3)

    def test_before_the_first_tide_of_a_two_day_feed_means_none(self):
        # the feed has no tide earlier than 03:20 today, so 02:00 cannot be placed: unavailable, never a guess
        self.assertIsNone(tide_now(parse_tide_json(REAL_FEED), at(12, 6, 2, 0)))

    def test_not_covered_means_none(self):
        self.assertIsNone(tide_now(self.ex, at(10, 31, 12, 0)))
        self.assertIsNone(tide_now(self.ex, at(1, 1, 12, 0).replace(year=2027)))
        self.assertIsNone(tide_now([], at(11, 16, 12, 0)))
        self.assertIsNone(tide_now(None, at(11, 16, 12, 0)))

    def test_a_gap_that_is_too_long_means_none(self):
        sparse = [self.ex[0], self.ex[10]]
        self.assertIsNone(tide_now(sparse, sparse[0].at + timedelta(hours=1)))

    def test_two_of_the_same_kind_means_none(self):
        a, b = self.ex[0], self.ex[2]
        self.assertIsNone(tide_now([a, b], a.at + timedelta(hours=2)))

    def test_coverage_end(self):
        self.assertEqual(coverage_end(self.ex), at(12, 31, 23, 1))
        self.assertIsNone(coverage_end([]))


if __name__ == "__main__":
    unittest.main()
