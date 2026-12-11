import copy
import json
import math
import os
import random
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import met_hourly, outlook as o, ratings  # noqa: E402
from services.conditions_rules import Rule  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
SGT = timezone(timedelta(hours=8))
UTC = timezone.utc
DAY = date(2026, 12, 9)
K = ratings.KMH_PER_KN

# the real rows from activity_level_rules, in km/h
RULES = [
    Rule("kayak", "star_1", "wind_speed_kmh", 0, 20.37, "draft-1"),
    Rule("windsurf", "beginner", "wind_speed_kmh", 8, 20, "draft-1"),
    Rule("windsurf", "intermediate", "wind_speed_kmh", 15, 35, "draft-1"),
    Rule("windsurf", "advanced", "wind_speed_kmh", 20, 60, "draft-1"),
]
PM_THUNDER = {"known": True, "slots": [
    {"slot": "AM", "start_hour": 6, "end_hour": 12, "text": "Fair (Day)", "thundery": False},
    {"slot": "PM", "start_hour": 12, "end_hour": 18, "text": "Thundery Showers", "thundery": True}]}


def at(h, m=0, day=DAY):
    return datetime(day.year, day.month, day.day, h, m, tzinfo=SGT)


def met_from(kn_by_hour, day=DAY, updated="2026-12-09T00:20:00Z"):
    """A parsed MET response with one point per listed hour of the Singapore day, given in knots."""
    pts = []
    for h, kn in sorted(kn_by_hour.items()):
        t = datetime(day.year, day.month, day.day, h, tzinfo=SGT).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        pts.append({"time": t, "data": {"instant": {"details": {"wind_speed": kn / 1.943844, "wind_from_direction": 90}}}})
    return met_hourly.parse_met({"properties": {"meta": {"updated_at": updated, "units": {"wind_speed": "m/s"}}, "timeseries": pts}})


def build(kn, now=None, level="beginner", slug="windsurf", day=DAY, **kw):
    now = now or at(8, 30, day)
    args = dict(now=now, met=met_from(kn, day), fetched_at=now - timedelta(minutes=10), thunder=None, nowcast=None,
                rules=RULES, activity_slug=slug, level=level, publish=True)
    args.update(kw)
    return o.build_outlook(**args)


FULL = {h: 5.0 for h in range(9, 18)}


def oracle(kn_by_hour, level, slug, earliest):
    """Every window by brute force: fine-grained numerical integration and the real rate_slot. Returns the good ones."""
    cfg = ratings.load_config()
    rule = ratings._wind_rule(RULES, slug, level)
    bands = ratings.bands_for(cfg, slug, level)

    def wind(t):
        h = math.floor(t + 1e-9)
        return kn_by_hour[h] if abs(t - h) < 1e-9 else kn_by_hour[h] + (kn_by_hour[h + 1] - kn_by_hour[h]) * (t - h)
    out = []
    s = earliest
    while s <= 15.0 + 1e-9:
        n = 4000
        xs = [wind(s + 2.0 * i / n) for i in range(n + 1)]
        avg = (sum(xs) - (xs[0] + xs[-1]) / 2) / n               # trapezoid rule on a fine grid
        r = ratings.rate_slot(kmh_low=min(xs) * K, kmh_high=max(xs) * K, average_kmh=avg * K, text="Wind only", rule=rule, cfg=cfg, bands=bands)
        if r["rated"] and r["band"] == "good":
            out.append((s, avg, max(xs)))
        s += 0.5
    return out


class TestWindowStats(unittest.TestCase):
    def test_a_steady_wind_has_the_same_average_and_extremes(self):
        s = o.window_stats(FULL, 10.0)
        self.assertEqual((round(s["avg"], 9), s["min"], s["max"]), (5.0, 5.0, 5.0))

    def test_a_straight_climb(self):
        s = o.window_stats({h: float(h) for h in range(9, 18)}, 10.0)       # 10 to 12 kn across the window
        self.assertAlmostEqual(s["avg"], 11.0)
        self.assertEqual((s["min"], s["max"]), (10.0, 12.0))

    def test_a_half_hour_start_interpolates_between_the_hours(self):
        s = o.window_stats({9: 0, 10: 4, 11: 8, 12: 0, 13: 0, 14: 0, 15: 0, 16: 0, 17: 0}, 9.5)     # 2 to 6 to 4 to 0 over 9:30 to 11:30
        # 9.5-10: 2 to 4 (avg 3 over .5 = 1.5); 10-11: 4 to 8 (6); 11-11.5: 8 to 4 (6 over .5 = 3) -> 10.5 / 2
        self.assertAlmostEqual(s["avg"], 10.5 / 2)
        self.assertAlmostEqual(s["max"], 8.0)

    def test_a_peak_inside_the_window_is_the_high(self):
        s = o.window_stats({9: 3, 10: 9, 11: 3, 12: 3, 13: 3, 14: 3, 15: 3, 16: 3, 17: 3}, 9.0)
        self.assertEqual(s["max"], 9)
        self.assertAlmostEqual(s["avg"], (3 + 9) / 2 * 1 / 2 + (9 + 3) / 2 * 1 / 2)

    def test_it_matches_a_fine_numerical_integration_on_random_days(self):
        rnd = random.Random(11)
        for _ in range(200):
            kn = {h: rnd.uniform(0, 20) for h in range(9, 18)}
            start = rnd.choice([9.0, 9.5, 11.0, 12.5, 14.0, 15.0])
            s = o.window_stats(kn, start)
            n = 20000
            xs = []
            for i in range(n + 1):
                t = start + 2.0 * i / n
                h = min(math.floor(t + 1e-9), 16)
                xs.append(kn[h] + (kn[h + 1] - kn[h]) * (t - h))
            self.assertAlmostEqual(s["avg"], (sum(xs) - (xs[0] + xs[-1]) / 2) / n, places=4)
            self.assertAlmostEqual(s["max"], max(xs), places=3)

    def test_a_missing_hour_anywhere_in_the_window_gives_none(self):
        kn = dict(FULL)
        del kn[12]
        self.assertIsNone(o.window_stats(kn, 10.0))        # touches 10, 11, 12
        self.assertIsNone(o.window_stats(kn, 11.5))        # touches 11, 12, 13
        self.assertIsNotNone(o.window_stats(kn, 13.0))
        self.assertIsNotNone(o.window_stats(kn, 9.0))      # touches 9, 10, 11 only


class TestTheRealForecastForTomorrow(unittest.TestCase):
    """The real MET sample (fetched 8 Dec) and your real ranges. Winds tomorrow are light, 2 to 7 knots."""

    def setUp(self):
        self.met = met_hourly.parse_met(json.loads((FIX / "met_pasir_ris.json").read_text(encoding="utf-8")))
        self.met["model_updated_at"] = None            # the sample is older than 12 hours by tomorrow, so ignore its age here
        self.now = at(8, 30, date(2026, 12, 9))

    def run_for(self, slug, level, **kw):
        return o.build_outlook(now=self.now, met=self.met, fetched_at=self.now - timedelta(minutes=5), thunder=None, nowcast=None,
                               rules=RULES, activity_slug=slug, level=level, publish=True, **kw)

    def test_the_hours_are_the_real_numbers(self):
        out = self.run_for("kayak", "star_1")
        self.assertEqual([h["kn"] for h in out["day"]["hours"]], [3.7, 3.1, 2.3, 4.7, 7.2, 6.6, 4.9, 4.9, 4.7])
        self.assertEqual(out["day"]["first_hour"], 9)

    def test_kayaking_gets_its_strongest_good_window(self):
        out = self.run_for("kayak", "star_1")
        w = out["window"]
        self.assertEqual(out["preference"], "high")
        self.assertEqual((w["rating"]["band"], w["rating"]["label"]), ("good", "Good on average wind"))
        # the windiest Good window by brute force, with the real rule: this one has the highest average of them all
        good = oracle({h["hour"]: h["kn"] for h in out["day"]["hours"]}, "star_1", "kayak", 9.0)
        want = max(good, key=lambda g: (round(g[1], 6), -g[0]))
        self.assertEqual(w["start_hour"], want[0])
        self.assertAlmostEqual(w["avg_kn"], want[1], delta=0.06)
        # and it is stronger than the calmest Good window, which this forecast used to give (09:30 to 11:30, 2.9 kn)
        self.assertGreater(w["avg_kn"], 2.9)
        self.assertGreater(w["start_hour"], 9.5)

    def test_a_windsurf_beginner_gets_a_good_window_that_is_not_too_light(self):
        w = self.run_for("windsurf", "beginner")["window"]
        self.assertEqual((w["start"], w["avg_kn"], w["max_kn"]), ("11:00", 4.7, 7.2))

    def test_intermediate_and_advanced_get_none_because_every_window_is_too_light(self):
        for level in ("intermediate", "advanced"):
            out = self.run_for("windsurf", level)
            self.assertIsNone(out["window"], level)
            self.assertEqual(out["window_reason"], "none_good")

    def test_today_in_the_sample_has_no_hours_before_the_current_one(self):
        now = at(16, 46, date(2026, 12, 8))
        out = o.build_outlook(now=now, met=self.met, fetched_at=now - timedelta(minutes=1), thunder=None, nowcast=None, rules=RULES,
                              activity_slug="kayak", level="star_1", publish=True, measured_kn=4.5)
        self.assertTrue(out["available"])
        self.assertEqual(out["day"]["first_hour"], 16)
        self.assertEqual([h["kn"] for h in out["day"]["hours"][:7]], [None] * 7)
        self.assertEqual([h["kn"] for h in out["day"]["hours"][7:]], [4.7, 4.7])
        self.assertIsNone(out["window"])
        self.assertEqual(out["window_reason"], "none_left")
        self.assertEqual(out["model_vs_measured"], {"model_kn": 4.7, "measured_kn": 4.5, "gap_kn": 0.2, "differs": False})


class TestChoosingTheWindow(unittest.TestCase):
    def test_it_agrees_with_an_independent_calculation_on_many_days(self):
        rnd = random.Random(5)
        checked = 0
        for _ in range(60):
            kn = {h: rnd.uniform(1, 16) for h in range(9, 18)}
            for slug, level in (("kayak", "star_1"), ("windsurf", "beginner"), ("windsurf", "intermediate"), ("windsurf", "advanced")):
                now = at(8, 30) if rnd.random() < .5 else at(rnd.choice([9, 10, 11, 12, 13]), rnd.choice([0, 10, 40]))
                got = build(kn, now=now, level=level, slug=slug)
                earliest = max(9.0, math.ceil((now.hour + now.minute / 60) / 0.5 - 1e-9) * 0.5)
                # the hours before the current one are not in the real feed, so give the oracle only what the feed has
                avail = {h: v for h, v in kn.items() if h >= now.hour}
                if now.hour > 9:
                    got = build(avail, now=now, level=level, slug=slug)
                good = [w for w in oracle(avail, level, slug, earliest) if all(h in avail for h in range(math.floor(w[0]), math.ceil(w[0] + 2) + 1))]
                if not good:
                    self.assertIsNone(got["window"], (level, kn))
                    self.assertIn(got["window_reason"], ("none_good", "none_left"))
                    continue
                pref = o.preference_for(level)
                cfg = ratings.load_config()
                span = o._good_span_kn(ratings._wind_rule(RULES, slug, level), ratings.bands_for(cfg, slug, level), cfg)
                want = min(good, key=lambda w: (o._score(pref, w[1], span), w[0]))
                self.assertEqual(got["window"]["start_hour"], want[0], (slug, level, pref, kn))
                self.assertAlmostEqual(got["window"]["avg_kn"], want[1], delta=0.06)
                self.assertEqual(got["window"]["rating"]["band"], "good")
                checked += 1
        self.assertGreater(checked, 100)

    def test_the_true_average_decides_not_the_midpoint_of_the_low_and_the_high(self):
        """A narrow spike makes the midpoint of low and high look fine while the time-weighted average is too light."""
        spike = {h: 2.0 for h in range(9, 18)}
        spike[11] = 8.0
        # 09:00 to 11:00 climbs 2, 2, 8: the midpoint of its low and high is 5.0 kn, but its true average is 3.5 kn.
        st = o.window_stats(spike, 9.0)
        self.assertAlmostEqual(st["avg"], 3.5)
        self.assertAlmostEqual((st["min"] + st["max"]) / 2, 5.0)
        out = build(spike, level="beginner")           # a beginner needs an average of 4.3 kn or more, and a high under 8.6
        self.assertIsNotNone(out["window"])
        self.assertNotEqual(out["window"]["start"], "09:00")
        self.assertGreaterEqual(out["window"]["avg_kn"], 4.3)

    def test_the_preference_follows_the_level(self):
        kn = {9: 5, 10: 6, 11: 7, 12: 8, 13: 9, 14: 10, 15: 11, 16: 12, 17: 13}
        beginner = build(kn, level="beginner")["window"]
        intermediate = build(kn, level="intermediate")["window"]
        advanced = build(kn, level="advanced")["window"]
        self.assertEqual(beginner["start"], "09:00")                                  # calmest Good window
        self.assertLess(beginner["avg_kn"], intermediate["avg_kn"])
        self.assertLess(intermediate["avg_kn"], advanced["avg_kn"])                   # advanced takes the windiest Good window
        self.assertEqual(advanced["start"], "15:00")

    def test_the_preference_by_level(self):
        self.assertEqual([o.preference_for(x) for x in ("beginner", "never_tried", "intermediate", "advanced")],
                         ["low", "low", "mid", "high"])
        self.assertEqual([o.preference_for(x) for x in ("no_cert", "star_1", "star_2", "star_3_plus")], ["high"] * 4,
                         "every kayaking level gets the strongest Good window")
        self.assertEqual(o.preference_for("something_new"), "low", "an unknown level still prefers the calmest")

    def test_the_provisional_choices_list_the_kayaking_levels_too(self):
        by_level = o.PROVISIONAL_CHOICES["preference_by_level"]
        self.assertEqual(by_level["star_2"], "high")
        self.assertEqual(by_level["default"], "low")

    def test_on_a_rising_day_kayaking_takes_the_windiest_good_window_and_a_windsurf_beginner_the_calmest(self):
        kn = {9: 2.0, 10: 2.5, 11: 3.0, 12: 3.5, 13: 4.0, 14: 4.5, 15: 5.0, 16: 5.5, 17: 6.0}      # no two windows tie
        key = lambda g: (round(g[1], 6), -g[0])
        good = oracle(kn, "star_1", "kayak", 9.0)
        self.assertGreater(len(good), 2)
        kayak = build(kn, level="star_1", slug="kayak")["window"]
        self.assertEqual(kayak["start_hour"], max(good, key=key)[0])
        self.assertGreater(kayak["avg_kn"], min(good, key=key)[1])
        self.assertEqual(kayak["rating"]["band"], "good")
        windsurf = oracle(kn, "beginner", "windsurf", 9.0)
        self.assertTrue(windsurf)
        beginner = build(kn, level="beginner", slug="windsurf")["window"]
        self.assertEqual(beginner["start_hour"], min(windsurf, key=key)[0], "a windsurf beginner still gets the calmest Good window")

    def test_only_a_good_window_is_ever_recommended(self):
        for slug, level in (("kayak", "star_1"), ("windsurf", "beginner"), ("windsurf", "intermediate"), ("windsurf", "advanced")):
            for base in (0.5, 3, 6, 9, 12, 18, 30):
                out = build({h: base for h in range(9, 18)}, level=level, slug=slug)
                if out["window"]:
                    self.assertEqual(out["window"]["rating"]["band"], "good", (level, base))
                else:
                    self.assertEqual(out["window_reason"], "none_good", (level, base))

    def test_kayaking_not_suitable_and_marginal_days_give_none(self):
        self.assertEqual(build({h: 12.0 for h in range(9, 18)}, level="star_1", slug="kayak")["window_reason"], "none_good")   # over 11 kn
        self.assertEqual(build({h: 8.0 for h in range(9, 18)}, level="star_1", slug="kayak")["window_reason"], "none_good")    # average over 7

    def test_a_window_never_starts_in_the_past_and_every_step_is_half_an_hour(self):
        out = build(FULL, now=at(13, 10), level="beginner")
        self.assertGreaterEqual(out["window"]["start_hour"], 13.5)
        self.assertEqual(out["window"]["start_hour"] % 0.5, 0)

    def test_the_last_window_starts_at_three_and_ends_at_five(self):
        rising = {h: 3.0 for h in range(9, 15)}
        rising.update({15: 5.0, 16: 5.0, 17: 5.0})
        out = build(rising, now=at(15, 0), level="beginner")        # beginner needs 4.3 or more: only 15:00 on is good
        self.assertEqual((out["window"]["start"], out["window"]["end"]), ("15:00", "17:00"))

    def test_after_the_last_start_there_is_no_window_left(self):
        for now in (at(15, 1), at(15, 20), at(16, 46), at(17, 0)):
            met = met_from({h: 5.0 for h in range(now.hour, 20)})               # the feed runs on past 5pm
            out = build(FULL, now=now, level="beginner", met=met)
            self.assertEqual((out["window"], out["window_reason"]), (None, "none_left"), now)

    def test_the_window_choice_is_in_the_payload_with_its_numbers(self):
        w = build(FULL, level="beginner")["window"]
        self.assertEqual(set(w), {"start_hour", "end_hour", "start", "end", "avg_kn", "max_kn", "rating"})
        self.assertEqual(w["end_hour"] - w["start_hour"], 2.0)


class TestHonestyAboutWhatIsMissing(unittest.TestCase):
    def test_hours_already_gone_have_no_value_and_the_first_hour_is_the_current_one(self):
        out = build({h: 5.0 for h in range(13, 18)}, now=at(13, 10), level="beginner")
        self.assertEqual(out["day"]["first_hour"], 13)
        self.assertEqual([h["kn"] for h in out["day"]["hours"]], [None, None, None, None, 5.0, 5.0, 5.0, 5.0, 5.0])
        self.assertEqual(len(out["day"]["hours"]), 9)

    def test_a_gap_in_the_hours_makes_the_outlook_unavailable(self):
        kn = dict(FULL)
        del kn[12]
        self.assertEqual(build(kn), {"available": False, "reason": "gaps"})

    def test_a_day_the_feed_does_not_cover_is_unavailable_while_there_is_still_time(self):
        elsewhere = met_from(FULL, updated=None)                                  # the feed is for another day than today
        self.assertEqual(build(FULL, now=at(8, 30, date(2026, 12, 12)), met=elsewhere), {"available": False, "reason": "no_hours"})
        self.assertEqual(build(FULL, now=at(12, 0, date(2026, 12, 12)), met=elsewhere), {"available": False, "reason": "no_hours"})

    def test_no_forecast_at_all(self):
        self.assertEqual(build(FULL, met=None), {"available": False, "reason": "no_forecast"})
        self.assertEqual(build(FULL, met={"points": [], "model_updated_at": None}), {"available": False, "reason": "no_forecast"})

    def test_an_old_fetch_or_an_old_model_run_is_stale(self):
        now = at(8, 30)
        self.assertEqual(build(FULL, now=now, fetched_at=now - timedelta(hours=3, minutes=1))["reason"], "stale")
        self.assertTrue(build(FULL, now=now, fetched_at=now - timedelta(hours=3))["available"])
        self.assertEqual(build(FULL, now=now, fetched_at=None)["reason"], "stale")
        old = met_from(FULL, updated=(now - timedelta(hours=12, minutes=1)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertEqual(build(FULL, now=now, met=old)["reason"], "stale")
        fine = met_from(FULL, updated=(now - timedelta(hours=11)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertTrue(build(FULL, now=now, met=fine)["available"])

    def test_without_the_gate_the_facts_stay_but_no_window_is_given(self):
        out = build(FULL, level="beginner", publish=False)
        self.assertEqual((out["window"], out["window_reason"]), (None, "not_published"))
        self.assertEqual(len(out["day"]["hours"]), 9)

    def test_ratings_switched_off_or_no_rule_means_no_window(self):
        cfg = copy.deepcopy(ratings.load_config())
        cfg["status"] = "draft"
        self.assertEqual(build(FULL, level="beginner", cfg=cfg)["window_reason"], "not_rated")
        self.assertEqual(build(FULL, level="beginner", rules=[])["window_reason"], "not_rated")
        self.assertEqual(build(FULL, level="advanced", rules=RULES[:2])["window_reason"], "not_rated")


class TestAfterTheLastStart(unittest.TestCase):
    """Once a 2-hour window can no longer finish by 5pm, "no window left today" is true whatever the model says, so it is
    shown all evening, with no hours, even when the model has nothing left of 9 to 5 or cannot be reached at all."""

    EVENING = met_from({18: 5.0, 19: 5.0, 20: 5.0}, updated=None)

    def check(self, out, reason="none_left"):
        self.assertTrue(out["available"], out)
        self.assertIsNone(out["window"])
        self.assertEqual(out["window_reason"], reason)
        self.assertIsNone(out["day"]["first_hour"])
        self.assertEqual([h["kn"] for h in out["day"]["hours"]], [None] * 9)
        self.assertEqual([h["hour"] for h in out["day"]["hours"]], list(range(9, 18)))

    def test_after_6pm_the_model_has_nothing_left_and_the_answer_is_still_none_left(self):
        for h, m in ((18, 0), (18, 30), (21, 15), (23, 59)):
            self.check(build(FULL, now=at(h, m), met=self.EVENING), "none_left")

    def test_it_does_not_need_the_model_at_all(self):
        self.check(build(FULL, now=at(19, 0), met=None))
        self.check(build(FULL, now=at(19, 0), met={"points": [], "model_updated_at": None}))
        self.check(build(FULL, now=at(19, 0), fetched_at=None))                                     # an old fetch is no reason to hide it
        old = met_from(FULL, updated=(at(19, 0) - timedelta(hours=13)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.check(build(FULL, now=at(19, 0), met=old))

    def test_from_3_01pm_a_down_model_does_not_hide_it(self):
        self.check(build(FULL, now=at(15, 1), met=None))
        self.assertFalse(build(FULL, now=at(14, 59), met=None)["available"], "at 14:59 a window could still start, so no model means no outlook")
        self.check(build(FULL, now=at(16, 20), met=None))

    def test_with_the_model_up_it_keeps_the_hours_left_and_the_line_data(self):
        out = build(FULL, now=at(16, 30), met=met_from({16: 5.0, 17: 5.0}))        # a real feed starts at the current hour
        self.assertEqual(out["window_reason"], "none_left")
        self.assertEqual(out["day"]["first_hour"], 16)
        self.assertEqual([h["kn"] for h in out["day"]["hours"] if h["hour"] >= 16], [5.0, 5.0])

    def test_the_reasons_that_come_before_it_still_win(self):
        self.check(build(FULL, now=at(19, 0), met=None, publish=False), "not_published")
        self.check(build(FULL, now=at(19, 0), met=None, level="no_such_level"), "not_rated")
        self.check(build(FULL, now=at(19, 0), met=None, slug="no_such_sport"), "not_rated")

    def test_the_comparison_is_not_made_without_hours(self):
        self.assertIsNone(build(FULL, now=at(19, 0), met=None, measured_kn=6.0)["model_vs_measured"])

    def test_it_carries_the_time_so_the_page_need_not_ask_the_day(self):
        self.assertEqual(build(FULL, now=at(19, 30), met=None)["now_hour"], 19.5)
        self.assertEqual(build(FULL, now=at(9, 15))["now_hour"], 9.25)

    def test_the_source_never_claims_a_fetch_that_did_not_happen(self):
        out = build(FULL, now=at(19, 0), met=None)
        self.assertIsNone(out["source"]["fetched_at"])
        self.assertIsNone(out["source"]["model_updated_at"])


class TestTheThunderPartStandsAlone(unittest.TestCase):
    """The thunder outlook and the next 2 hours come from NEA. A missing or stale wind model must not take them away."""

    NEXT = {"area": "Pasir Ris", "area_km": 1.8, "text": "Cloudy", "thundery": False, "valid_from": "x", "valid_to": "y", "updated_at": "z"}

    def test_a_down_model_in_the_morning_keeps_the_thunder_and_drops_the_wind(self):
        out = build(FULL, now=at(9, 10), met=None, thunder=PM_THUNDER, nowcast=self.NEXT)
        self.assertTrue(out["available"])
        self.assertIsNone(out["day"])
        self.assertIsNone(out["window"])
        self.assertEqual(out["window_reason"], "no_forecast")
        self.assertTrue(out["thunder"]["known"])
        self.assertEqual(out["next_2_hours"]["area"], "Pasir Ris")
        self.assertFalse(out["thunder"]["overlaps_window"])
        self.assertIsNone(out["model_vs_measured"])
        self.assertEqual(out["now_hour"], 9.17)

    def test_each_reason_the_model_cannot_be_used_keeps_the_thunder(self):
        now = at(9, 10)
        no_hours = build(FULL, now=now, met=met_from(FULL, date(2026, 12, 12), updated=None), thunder=PM_THUNDER)
        stale = build(FULL, now=now, fetched_at=now - timedelta(hours=4), thunder=PM_THUNDER)
        gaps = build({h: 5.0 for h in range(9, 18) if h != 12}, now=now, thunder=PM_THUNDER)
        for out, why in ((no_hours, "no_hours"), (stale, "stale"), (gaps, "gaps")):
            self.assertTrue(out["available"], why)
            self.assertIsNone(out["day"], why)
            self.assertEqual(out["window_reason"], why)
            self.assertTrue(out["thunder"]["known"], why)

    def test_the_next_2_hours_alone_is_enough(self):
        out = build(FULL, now=at(9, 10), met=None, nowcast=self.NEXT)
        self.assertTrue(out["available"])
        self.assertFalse(out["thunder"]["known"])
        self.assertIsNotNone(out["next_2_hours"])

    def test_thunder_that_is_not_known_and_no_nowcast_and_no_model_is_unavailable(self):
        self.assertEqual(build(FULL, now=at(9, 10), met=None, thunder={"known": False, "slots": []}), {"available": False, "reason": "no_forecast"})
        self.assertEqual(build(FULL, now=at(9, 10), met=None, thunder="nonsense", nowcast="nonsense"), {"available": False, "reason": "no_forecast"})
        self.assertEqual(build(FULL, now=at(9, 10), met=None, thunder=None, nowcast=[]), {"available": False, "reason": "no_forecast"})

    def test_thunder_is_also_there_all_evening(self):
        out = build(FULL, now=at(19, 0), met=None, thunder=PM_THUNDER, nowcast=self.NEXT)
        self.assertEqual(out["window_reason"], "none_left")
        self.assertTrue(out["thunder"]["known"])
        self.assertEqual(out["next_2_hours"]["text"], "Cloudy")

    def test_nothing_about_the_wind_leaks_when_the_model_is_down(self):
        out = build(FULL, now=at(9, 10), met=None, thunder=PM_THUNDER)
        self.assertIsNone(out["day"])
        self.assertNotIn("hours", out)


class TestThunderAndComparison(unittest.TestCase):
    def test_a_window_touching_a_thundery_afternoon_is_flagged(self):
        afternoon = {h: (2.0 if h < 13 else 5.0) for h in range(9, 18)}         # too light for a beginner until the afternoon
        out = build(afternoon, level="beginner", thunder=PM_THUNDER)
        self.assertGreaterEqual(out["window"]["start_hour"], 12.0)
        self.assertTrue(out["thunder"]["overlaps_window"])
        self.assertTrue(out["thunder"]["known"])

    def test_a_morning_window_is_not_flagged_when_only_the_afternoon_is_thundery(self):
        kn = {h: 5.0 if h < 12 else 12.0 for h in range(9, 18)}                 # only the morning is good for a beginner
        out = build(kn, level="beginner", thunder=PM_THUNDER)
        self.assertLessEqual(out["window"]["end_hour"], 12)
        self.assertFalse(out["thunder"]["overlaps_window"])

    def test_the_boundaries_of_a_thundery_slot(self):
        pm = {"slots": [{"start_hour": 12, "end_hour": 18, "thundery": True}]}
        am = {"slots": [{"start_hour": 6, "end_hour": 12, "thundery": True}]}
        self.assertFalse(o._overlaps_thunder(10.0, 12.0, pm))      # a window that ends at noon does not touch the afternoon
        self.assertTrue(o._overlaps_thunder(10.5, 12.5, pm))
        self.assertTrue(o._overlaps_thunder(15.0, 17.0, pm))
        self.assertFalse(o._overlaps_thunder(12.0, 14.0, am))      # a window that starts at noon does not touch the morning
        self.assertTrue(o._overlaps_thunder(11.5, 13.5, am))
        calm = {"slots": [{"start_hour": 12, "end_hour": 18, "thundery": False}]}
        self.assertFalse(o._overlaps_thunder(13.0, 15.0, calm))
        self.assertFalse(o._overlaps_thunder(13.0, 15.0, {"slots": []}))

    def test_a_morning_window_with_only_a_thundery_morning_is_flagged(self):
        am = {"known": True, "slots": [{"slot": "AM", "start_hour": 6, "end_hour": 12, "text": "Thundery Showers", "thundery": True}]}
        out = build({h: 5.0 for h in range(9, 18)}, level="beginner", thunder=am)
        self.assertEqual(out["window"]["start_hour"], 9.0)
        self.assertTrue(out["thunder"]["overlaps_window"])

    def test_unknown_thunder_is_reported_as_unknown_and_never_as_none(self):
        self.assertEqual(build(FULL, level="beginner")["thunder"], {"known": False, "slots": [], "overlaps_window": False})
        self.assertEqual(build(FULL, level="beginner", thunder={"known": False, "slots": []})["thunder"]["known"], False)

    def test_there_is_no_overlap_without_a_window(self):
        out = build({h: 20.0 for h in range(9, 18)}, level="beginner", thunder=PM_THUNDER)    # far too strong for a beginner
        self.assertIsNone(out["window"])
        self.assertFalse(out["thunder"]["overlaps_window"])

    def test_the_rating_does_not_change_with_thunder(self):
        a = build(FULL, level="beginner")["window"]
        b = build(FULL, level="beginner", thunder=PM_THUNDER)["window"]
        self.assertEqual(a, b)

    def test_the_nowcast_is_passed_through_untouched(self):
        nc = {"area": "Pasir Ris", "text": "Cloudy", "thundery": False}
        self.assertEqual(build(FULL, nowcast=nc)["next_2_hours"], nc)
        self.assertIsNone(build(FULL)["next_2_hours"])

    def test_model_against_measured(self):
        kn = {h: 6.0 for h in range(9, 18)}
        now = at(10, 0)
        self.assertEqual(build(kn, now=now, measured_kn=6.0)["model_vs_measured"], {"model_kn": 6.0, "measured_kn": 6.0, "gap_kn": 0.0, "differs": False})
        self.assertFalse(build(kn, now=now, measured_kn=3.1)["model_vs_measured"]["differs"])          # 2.9 apart
        self.assertTrue(build(kn, now=now, measured_kn=3.0)["model_vs_measured"]["differs"])           # exactly 3.0 apart
        self.assertTrue(build(kn, now=now, measured_kn=12.0)["model_vs_measured"]["differs"])
        self.assertIsNone(build(kn, now=now)["model_vs_measured"])
        self.assertIsNone(build(kn, now=now, measured_kn=float("nan"))["model_vs_measured"])

    def test_the_model_value_is_interpolated_to_the_minute(self):
        kn = {h: float(h) for h in range(9, 18)}
        self.assertAlmostEqual(build(kn, now=at(13, 30), measured_kn=0.0)["model_vs_measured"]["model_kn"], 13.5, places=1)


class TestPayload(unittest.TestCase):
    def test_it_can_be_sent_as_json_and_carries_the_source_and_the_choices(self):
        out = build(FULL, level="beginner", thunder=PM_THUNDER, nowcast={"area": "x"}, measured_kn=5.0)
        text = json.dumps(out)
        self.assertEqual(json.loads(text)["source"]["credit"], "Weather data from MET Norway")
        self.assertTrue(out["source"]["fetched_at"].endswith("+08:00"))
        self.assertTrue(out["source"]["model_updated_at"].endswith("+08:00"))
        self.assertEqual(out["provisional_choices"]["window_hours"], 2.0)
        self.assertEqual(out["provisional_choices"]["model_measured_gap_kn"], 3.0)
        self.assertEqual(out["provisional_choices"]["last_start_hour"], 15.0)
        self.assertEqual(out["preference"], "low")

    def test_the_hour_list_always_runs_from_nine_to_five(self):
        self.assertEqual([h["hour"] for h in build(FULL)["day"]["hours"]], list(range(9, 18)))

    def test_the_directions_come_through(self):
        self.assertEqual({h["from_deg"] for h in build(FULL)["day"]["hours"]}, {90})


if __name__ == "__main__":
    unittest.main()
