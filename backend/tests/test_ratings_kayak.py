import copy
import json
import unittest

from services.conditions_rules import Rule
from services.ratings import KMH_PER_KN, add_ratings_to_forecast, bands_for, load_config, rate_slot, validate_config

CFG = load_config()
BANDS = CFG["wind_bands"]["kayak"]
KN = 1.852
# The provisional kayak reference range: 0 up to the not-suitable wind, in km/h. 11 kn for 1 and 2 Star, 17 kn for 3 Star and above.
STAR1 = Rule("kayak", "star_1", "wind_speed_kmh", 0.0, 20.37, "draft-1")
STAR3 = Rule("kayak", "star_3_plus", "wind_speed_kmh", 0.0, 31.48, "draft-1")


def kmh(kn):
    return round(kn * KN, 2)


def rate(low_kn, high_kn, rule=STAR1, text="Partly Cloudy", **kw):
    return rate_slot(kmh_low=kmh(low_kn), kmh_high=kmh(high_kn), text=text, rule=rule, cfg=CFG, bands=BANDS, **kw)


def day(low_kn=2.7, high_kn=8.1, am="Partly Cloudy", pm="Partly Cloudy", flags=None):
    return {
        "date": "2026-12-08", "source": "nea_4day", "stale": False,
        "wind": {"kmh_low": kmh(low_kn), "kmh_high": kmh(high_kn), "knots_low": low_kn, "knots_high": high_kn},
        "weather": am,
        "slots": {"AM": {"text": am, "thundery": False, "source": "nea_24h"}, "PM": {"text": pm, "thundery": False, "source": "nea_24h"}},
        "guidance": {"flags": flags or []},
    }


class Config(unittest.TestCase):
    def test_the_real_file_has_the_kayak_bands_and_notes(self):
        self.assertEqual(validate_config(CFG), [])
        self.assertEqual(BANDS["good_avg_below_kn"], 7.0)
        self.assertEqual(CFG["activity_notes"]["kayak"], ["Waves and currents not included", "Wind only. Not an official limit"])
        for level in ("no_cert", "star_1", "star_2", "star_3_plus"):
            self.assertEqual(CFG["wind_bands"]["kayak"]["levels"][level]["good_avg_below_kn"], 7.0)
        self.assertEqual(CFG["reasons"]["strong_wind"], "Strong wind")
        self.assertEqual(CFG["reasons"]["moderate_wind"], "Moderate wind")

    def test_bad_bands_or_notes_are_refused(self):
        def broken(change):
            c = copy.deepcopy(CFG)
            change(c)
            return validate_config(c)
        self.assertTrue(broken(lambda c: c.update(wind_bands=[])))
        self.assertTrue(broken(lambda c: c.update(wind_bands={"kayak": {"good_avg_below_kn": 0}})))
        self.assertTrue(broken(lambda c: c.update(wind_bands={"kayak": {"good_avg_below_kn": -1}})))
        self.assertTrue(broken(lambda c: c.update(wind_bands={"kayak": {"good_avg_below_kn": "7"}})))
        self.assertTrue(broken(lambda c: c.update(wind_bands={"kayak": {}})))
        self.assertTrue(broken(lambda c: c.update(activity_notes={"kayak": "x"})))
        self.assertTrue(broken(lambda c: c.update(activity_notes={"kayak": [""]})))
        self.assertTrue(broken(lambda c: c.update(activity_notes={"kayak": ["a", "b", "c", "d"]})))
        self.assertTrue(broken(lambda c: c["wind_bands"]["kayak"].update(levels=[])))
        self.assertTrue(broken(lambda c: c["wind_bands"]["kayak"]["levels"].update(star_1={"good_avg_below_kn": 0})))
        self.assertTrue(broken(lambda c: c["wind_bands"]["kayak"]["levels"].update(star_1={})))
        self.assertTrue(broken(lambda c: c["reasons"].pop("strong_wind")))
        self.assertTrue(broken(lambda c: c["reasons"].pop("moderate_wind")))


class OneSlot(unittest.TestCase):
    def test_the_worked_example_is_good(self):
        r = rate(2.7, 8.1)
        self.assertEqual((r["band"], r["reason"]), ("good", None))

    def test_light_wind_is_fine_for_a_paddler(self):
        self.assertEqual(rate(0.0, 1.0)["band"], "good")
        self.assertEqual(rate(0.5, 1.5)["band"], "good")

    def test_an_average_at_seven_knots_is_marginal_and_just_under_is_good(self):
        r = rate(5.0, 9.0)                               # average 7.0
        self.assertEqual((r["band"], r["reason"]), ("marginal", "Moderate wind"))
        self.assertEqual(rate(4.9, 9.0)["band"], "good")      # average 6.95

    def test_an_average_exactly_on_the_line_is_marginal(self):
        # The line is set to exactly this slot's average, so rounding cannot hide an off-by-one.
        low, high = 8.0, 14.0
        line = ((low + high) / 2) / KMH_PER_KN
        on = rate_slot(kmh_low=low, kmh_high=high, text="Fair", rule=STAR1, cfg=CFG, bands={"good_avg_below_kn": line})
        above = rate_slot(kmh_low=low, kmh_high=high, text="Fair", rule=STAR1, cfg=CFG, bands={"good_avg_below_kn": line + 0.01})
        self.assertEqual((on["band"], on["reason"]), ("marginal", "Moderate wind"))
        self.assertEqual(above["band"], "good")

    def test_the_high_end_decides_not_suitable_even_when_the_average_is_moderate(self):
        r = rate(5.0, 12.0)                              # average 8.5 but the high end is 12
        self.assertEqual((r["band"], r["reason"]), ("not_suitable", "Strong wind"))

    def test_the_ceiling_is_inclusive(self):
        at = rate_slot(kmh_low=12.0, kmh_high=20.37, text="Fair", rule=STAR1, cfg=CFG, bands=BANDS)
        under = rate_slot(kmh_low=12.0, kmh_high=20.36, text="Fair", rule=STAR1, cfg=CFG, bands=BANDS)
        self.assertEqual(at["band"], "not_suitable")
        self.assertEqual(under["band"], "marginal")

    def test_three_star_and_above_has_a_higher_ceiling(self):
        r = rate(8.0, 15.0, rule=STAR3)                  # average 11.5, high 15 kn
        self.assertEqual((r["band"], r["reason"]), ("marginal", "Moderate wind"))
        self.assertEqual(rate(8.0, 15.0, rule=STAR1)["band"], "not_suitable")
        self.assertEqual(rate(10.0, 17.5, rule=STAR3)["band"], "not_suitable")

    def test_the_gust_margin_of_the_range_steps_is_not_used(self):
        # 80 percent of the 1 Star ceiling is 16.3 km/h. A 17 km/h high end is still only moderate, not capped by a margin.
        r = rate_slot(kmh_low=10.0, kmh_high=17.0, text="Fair", rule=STAR1, cfg=CFG, bands=BANDS)   # average 13.5 km/h = 7.3 kn
        self.assertEqual(r["band"], "marginal")
        self.assertEqual(r["reason"], "Moderate wind")
        r2 = rate_slot(kmh_low=5.0, kmh_high=17.0, text="Fair", rule=STAR1, cfg=CFG, bands=BANDS)   # average 11 km/h = 5.9 kn
        self.assertEqual(r2["band"], "good")

    def test_thunder_overrides_calm_wind(self):
        r = rate(0.0, 2.0, text="Thundery Showers")
        self.assertEqual((r["band"], r["reason"]), ("not_suitable", "Thunder"))

    def test_the_offshore_warning_lowers_good_to_marginal_only(self):
        self.assertEqual(rate(2.7, 8.1, advises_against=True)["reason"], "Offshore wind")
        self.assertEqual(rate(5.0, 9.0, advises_against=True)["reason"], "Moderate wind")
        self.assertEqual(rate(5.0, 12.0, advises_against=True)["band"], "not_suitable")

    def test_a_missing_ceiling_or_forecast_is_not_rated(self):
        for rule in (None, Rule("kayak", "star_1", "wind_speed_kmh", 0.0, None)):
            r = rate(2.7, 8.1, rule=rule)
            self.assertFalse(r["rated"])
            self.assertIsNone(r["band"])
        self.assertFalse(rate_slot(kmh_low=None, kmh_high=None, text="Fair", rule=STAR1, cfg=CFG, bands=BANDS)["rated"])
        self.assertFalse(rate(2.7, 8.1, stale=True)["rated"])
        self.assertFalse(rate(2.7, 8.1, text=None)["rated"])

    def test_a_missing_minimum_is_fine_for_kayak_but_not_for_windsurf(self):
        no_min = Rule("kayak", "star_1", "wind_speed_kmh", None, 20.37)
        self.assertEqual(rate(2.7, 8.1, rule=no_min)["band"], "good")
        self.assertFalse(rate_slot(kmh_low=5.0, kmh_high=15.0, text="Fair", rule=no_min, cfg=CFG)["rated"])


class TheWrittenSpec(unittest.TestCase):
    """The agreed table, for 1 Star, 2 Star and 3 Star and above alike:
    Not suitable if the forecast high is 11 kn or more. Good if the average is below 7 kn AND the high is below 11 kn.
    Otherwise the middle band. Not suitable takes precedence over Good."""
    LEVELS = ("no_cert", "star_1", "star_2", "star_3_plus")
    RULES = {lv: Rule("kayak", lv, "wind_speed_kmh", 0.0, 20.37, "draft-1") for lv in LEVELS}

    def band(self, level, low_kn, high_kn):
        return rate_slot(kmh_low=kmh(low_kn), kmh_high=kmh(high_kn), text="Fair", rule=self.RULES[level], cfg=CFG,
                         bands=bands_for(CFG, "kayak", level))["band"]

    def test_the_table_is_the_same_for_every_level(self):
        cases = [
            ((2.7, 8.1), "good"), ((0.0, 0.0), "good"), ((0.0, 6.9), "good"), ((3.0, 10.9), "good"),
            ((5.0, 9.0), "marginal"), ((6.0, 10.5), "marginal"), ((7.0, 10.9), "marginal"),
            ((2.0, 11.0), "not_suitable"), ((5.0, 11.0), "not_suitable"), ((5.0, 12.0), "not_suitable"),
            ((10.0, 12.0), "not_suitable"), ((12.0, 17.5), "not_suitable"), ((20.0, 25.0), "not_suitable"),
        ]
        for level in self.LEVELS:
            for (low, high), want in cases:
                self.assertEqual(self.band(level, low, high), want, f"{level} {low}-{high} kn")

    def test_not_suitable_wins_over_good_even_when_the_average_is_light(self):
        for level in self.LEVELS:
            self.assertEqual(self.band(level, 1.0, 11.0), "not_suitable")       # average 6.0, high 11.0

    def test_good_needs_both_a_light_average_and_a_high_below_the_ceiling(self):
        for level in self.LEVELS:
            self.assertEqual(self.band(level, 4.0, 10.0), "marginal")           # average 7.0 is not below 7
            self.assertEqual(self.band(level, 4.1, 9.7), "good")                # average 6.9, high 9.7
            self.assertEqual(self.band(level, 4.1, 11.0), "not_suitable")       # light average, but the high reaches 11


class PerLevelLine(unittest.TestCase):
    def cfg_with(self, **levels):
        c = copy.deepcopy(CFG)
        c["wind_bands"]["kayak"]["levels"].update(levels)
        return c

    def test_each_level_can_have_its_own_good_line(self):
        c = self.cfg_with(star_2={"good_avg_below_kn": 5.0})
        self.assertEqual(bands_for(c, "kayak", "star_1"), {"good_avg_below_kn": 7.0})
        self.assertEqual(bands_for(c, "kayak", "star_2"), {"good_avg_below_kn": 5.0})
        self.assertEqual(validate_config(c), [])
        slot = dict(kmh_low=kmh(5.0), kmh_high=kmh(8.0), text="Fair", cfg=c)      # average 6.5 kn
        self.assertEqual(rate_slot(rule=STAR1, bands=bands_for(c, "kayak", "star_1"), **slot)["band"], "good")
        self.assertEqual(rate_slot(rule=STAR1, bands=bands_for(c, "kayak", "star_2"), **slot)["band"], "marginal")

    def test_a_level_with_no_line_of_its_own_uses_the_activitys(self):
        self.assertEqual(bands_for(CFG, "kayak", "no_cert"), {"good_avg_below_kn": 7.0})
        self.assertEqual(bands_for(CFG, "kayak", "something_else"), {"good_avg_below_kn": 7.0})

    def test_other_activities_have_no_bands(self):
        self.assertIsNone(bands_for(CFG, "windsurf", "beginner"))
        self.assertIsNone(bands_for({}, "kayak", "star_1"))
        self.assertIsNone(bands_for({"wind_bands": []}, "kayak", "star_1"))

    def test_the_forecast_uses_the_level_line(self):
        c = self.cfg_with(star_2={"good_avg_below_kn": 5.0})
        for level, want in (("star_1", "good"), ("star_2", "marginal")):
            p = {"days": [day(5.0, 8.0)]}
            add_ratings_to_forecast(p, [STAR1, Rule("kayak", "star_2", "wind_speed_kmh", 0.0, 20.37, "draft-1")],
                                    "kayak", level, True, True, c)
            self.assertEqual(p["days"][0]["rating"]["day"]["band"], want, level)

    def test_the_ceiling_is_per_level_because_each_level_has_its_own_rule(self):
        low_ceiling = Rule("kayak", "star_2", "wind_speed_kmh", 0.0, 14.82, "draft-1")      # 8 kn
        p = {"days": [day(2.0, 9.0)]}
        add_ratings_to_forecast(p, [STAR1, low_ceiling], "kayak", "star_2", True, True)
        self.assertEqual(p["days"][0]["rating"]["day"]["band"], "not_suitable")
        q = {"days": [day(2.0, 9.0)]}
        add_ratings_to_forecast(q, [STAR1, low_ceiling], "kayak", "star_1", True, True)
        self.assertEqual(q["days"][0]["rating"]["day"]["band"], "good")


class InTheForecast(unittest.TestCase):
    def add(self, d, level="star_1", rules=None, activity="kayak"):
        p = {"days": [d]}
        add_ratings_to_forecast(p, [STAR1, STAR3] if rules is None else rules, activity, level, True, True)
        return p

    def test_kayak_uses_the_bands_and_the_waves_and_currents_note(self):
        p = self.add(day(5.0, 12.0))
        self.assertEqual(p["days"][0]["rating"]["day"]["band"], "not_suitable")
        self.assertEqual(p["days"][0]["rating"]["day"]["reason"], "Strong wind")
        self.assertEqual(p["rating"]["notes"],
                         ["Gusts not included", "Waves and currents not included", "Wind only. Not an official limit"])
        self.assertTrue(p["rating"]["provisional"])

    def test_a_good_kayak_day(self):
        self.assertEqual(self.add(day())["days"][0]["rating"]["day"]["band"], "good")

    def test_the_level_picks_the_rule(self):
        d = day(8.0, 15.0)
        self.assertEqual(self.add(d, "star_1")["days"][0]["rating"]["day"]["band"], "not_suitable")
        self.assertEqual(self.add(d, "star_3_plus")["days"][0]["rating"]["day"]["band"], "marginal")

    def test_a_kayak_level_with_no_rule_is_not_rated(self):
        rating = self.add(day(), "star_2")["days"][0]["rating"]
        self.assertFalse(rating["day"]["rated"])
        self.assertEqual(rating["slots"]["AM"]["not_rated_reason"], "No reference range for this level")
        self.assertEqual(rating["slots"]["PM"]["not_rated_reason"], "No reference range for this level")

    def test_the_offshore_flag_caps_a_kayak_day(self):
        flags = [{"code": "offshore_wind_beginner", "severity": "advise_against"}]
        r = self.add(day(flags=flags))["days"][0]["rating"]["day"]
        self.assertEqual((r["band"], r["reason"]), ("marginal", "Offshore wind"))

    def test_windsurf_is_untouched(self):
        windsurf = Rule("windsurf", "beginner", "wind_speed_kmh", 8.0, 20.0, "draft-1")
        p = self.add(day(2.7, 8.1), "beginner", [windsurf], "windsurf")
        self.assertEqual(p["rating"]["notes"], ["Gusts not included"])
        self.assertEqual(p["days"][0]["rating"]["day"]["band"], "good")      # the original worked example
        low = self.add(day(0.5, 1.5), "beginner", [windsurf], "windsurf")
        self.assertEqual(low["days"][0]["rating"]["day"]["reason"], "Too light")

    def test_the_result_is_plain_json(self):
        json.dumps(self.add(day()))


if __name__ == "__main__":
    unittest.main()
