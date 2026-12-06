import copy
import json
import unittest

from services import ratings
from services.conditions_rules import Rule
from services.ratings import (BANDS, add_ratings_to_forecast, load_config, rate_day, rate_slot, validate_config)

CFG = load_config()
# The beginner windsurf reference range in the app today: 8 to 20 km/h, not reviewed.
RULE = Rule(activity_slug="windsurf", level="beginner", condition_type="wind_speed_kmh", min_value=8.0, max_value=20.0,
            rule_version="draft-1")
KN = 1.852


def kmh(knots):
    return round(knots * KN, 1)


def slot(low_kn, high_kn, text="Partly Cloudy", **kw):
    args = dict(kmh_low=kmh(low_kn), kmh_high=kmh(high_kn), text=text, rule=RULE, cfg=CFG)
    args.update(kw)
    return rate_slot(**args)


def day(date="2026-12-08", low_kn=2.7, high_kn=8.1, am="Partly Cloudy", pm="Partly Cloudy", stale=False,
        source="nea_4day", flags=None):
    return {
        "date": date, "source": source, "stale": stale,
        "wind": {"kmh_low": kmh(low_kn), "kmh_high": kmh(high_kn), "knots_low": low_kn, "knots_high": high_kn,
                 "direction": "NNE", "from_deg": 22.5},
        "weather": am,
        "slots": {"AM": {"text": am, "thundery": "thunder" in (am or "").lower(), "source": "nea_24h"},
                  "PM": {"text": pm, "thundery": "thunder" in (pm or "").lower(), "source": "nea_24h"}},
        "guidance": {"flags": flags or []},
    }


def payload(*days):
    return {"days": list(days)}


class TheConfig(unittest.TestCase):
    def test_the_real_file_loads_and_passes_its_checks(self):
        self.assertEqual(validate_config(CFG), [])
        self.assertEqual(CFG["status"], "provisional")
        self.assertIsNone(CFG["reviewed_by"])
        self.assertIsNone(CFG["last_reviewed"])

    def test_the_good_label_is_never_a_bare_good(self):
        self.assertNotEqual(CFG["labels"]["good"].strip().lower(), "good")
        self.assertIn("average wind", CFG["labels"]["good"])

    def test_the_wording_gives_no_advice_or_verdict_on_the_reader(self):
        text = json.dumps({k: CFG[k] for k in ("labels", "reasons")}).lower()
        for word in ("you should", "safe", "recommend", "go now", "for your level", "dangerous"):
            self.assertNotIn(word, text)

    def test_the_gust_rule_records_its_reason_and_when_to_remove_it(self):
        self.assertFalse(CFG["gusts"]["available"])
        self.assertEqual(CFG["gusts"]["show_text"], "Gusts not included")
        self.assertTrue(CFG["gusts"]["reason"].strip())
        self.assertTrue(CFG["gusts"]["remove_when"].strip())

    def test_the_default_weather_words_are_thunder_and_heavy_showers(self):
        words = [i["match"] for i in CFG["weather"]["not_suitable_if_text_contains"]]
        self.assertEqual(words, ["thunder", "heavy shower"])
        self.assertEqual(CFG["weather"]["cap_at_marginal_if_text_contains"], [])

    def test_a_broken_config_is_refused(self):
        def broken(change):
            c = copy.deepcopy(CFG)
            change(c)
            return validate_config(c)
        self.assertTrue(validate_config(None))
        self.assertTrue(validate_config([]))
        self.assertTrue(broken(lambda c: c.update(status="live")))
        self.assertTrue(broken(lambda c: c["labels"].pop("marginal")))
        self.assertTrue(broken(lambda c: c["labels"].update(good="")))
        self.assertTrue(broken(lambda c: c["reasons"].pop("too_light")))
        self.assertTrue(broken(lambda c: c["weather"].update(not_suitable_if_text_contains="thunder")))
        self.assertTrue(broken(lambda c: c["weather"]["not_suitable_if_text_contains"].append({"match": "x"})))
        self.assertTrue(broken(lambda c: c["gusts"].update(peak_margin_fraction=None)))
        self.assertTrue(broken(lambda c: c["gusts"].update(peak_margin_fraction=0)))
        self.assertTrue(broken(lambda c: c["gusts"].update(peak_margin_fraction=1.5)))
        self.assertTrue(broken(lambda c: c["gusts"].update(available="no")))
        self.assertTrue(broken(lambda c: c["direction"].update(cap_at_marginal_when_guidance_advises_against="yes")))

    def test_a_missing_or_unreadable_file_turns_ratings_off(self):
        original = ratings.CONFIG_PATH
        try:
            ratings.CONFIG_PATH = original.parent / "does_not_exist.json"
            load_config.cache_clear()
            self.assertEqual(load_config()["status"], "draft")
        finally:
            ratings.CONFIG_PATH = original
            load_config.cache_clear()
        self.assertEqual(load_config()["status"], "provisional")


class OneSlot(unittest.TestCase):
    def test_the_worked_example_is_good_on_average_wind(self):
        r = slot(2.7, 8.1)             # 5.0 to 15.0 km/h: average 10.0, forecast high under 16.0
        self.assertEqual((r["band"], r["reason"], r["label"]), ("good", None, "Good on average wind"))

    def test_an_average_below_the_minimum_is_marginal_too_light(self):
        r = rate_slot(kmh_low=2.0, kmh_high=10.0, text="Fair", rule=RULE, cfg=CFG)   # average 6.0 under 8.0
        self.assertEqual((r["band"], r["reason"]), ("marginal", "Too light"))

    def test_an_average_exactly_at_the_minimum_is_not_too_light(self):
        r = rate_slot(kmh_low=6.0, kmh_high=10.0, text="Fair", rule=RULE, cfg=CFG)   # average 8.0
        self.assertEqual(r["band"], "good")

    def test_a_forecast_high_at_the_margin_is_marginal_near_the_upper_limit(self):
        r = rate_slot(kmh_low=10.0, kmh_high=16.0, text="Fair", rule=RULE, cfg=CFG)  # 0.8 x 20 = 16.0
        self.assertEqual((r["band"], r["reason"]), ("marginal", "Near the upper limit"))

    def test_a_forecast_high_just_under_the_margin_is_good(self):
        r = rate_slot(kmh_low=10.0, kmh_high=15.9, text="Fair", rule=RULE, cfg=CFG)
        self.assertEqual(r["band"], "good")

    def test_an_average_above_the_maximum_says_above_not_near(self):
        r = rate_slot(kmh_low=22.0, kmh_high=30.0, text="Fair", rule=RULE, cfg=CFG)
        self.assertEqual((r["band"], r["reason"]), ("marginal", "Above the upper limit"))

    def test_strong_wind_alone_never_makes_a_slot_not_suitable(self):
        r = rate_slot(kmh_low=60.0, kmh_high=90.0, text="Fair", rule=RULE, cfg=CFG)
        self.assertEqual(r["band"], "marginal")

    def test_thunder_or_heavy_showers_override_everything_else(self):
        for text, reason in (("Thundery Showers", "Thunder"), ("Heavy Thundery Showers with Gusty Winds", "Thunder"),
                             ("Heavy Showers", "Heavy showers"), ("heavy shower", "Heavy showers")):
            r = slot(2.7, 8.1, text=text)
            self.assertEqual((r["band"], r["reason"]), ("not_suitable", reason), text)

    def test_the_override_applies_even_when_the_wind_or_the_range_is_missing(self):
        self.assertEqual(rate_slot(kmh_low=None, kmh_high=None, text="Thundery Showers", rule=RULE, cfg=CFG)["band"], "not_suitable")
        self.assertEqual(rate_slot(kmh_low=5.0, kmh_high=9.0, text="Thundery Showers", rule=None, cfg=CFG)["band"], "not_suitable")

    def test_plain_showers_do_not_change_the_band_by_default(self):
        self.assertEqual(slot(2.7, 8.1, text="Showers")["band"], "good")
        self.assertEqual(slot(2.7, 8.1, text="Light Showers")["band"], "good")

    def test_a_cap_word_in_the_config_lowers_good_to_marginal_and_never_raises_anything(self):
        cfg = copy.deepcopy(CFG)
        cfg["weather"]["cap_at_marginal_if_text_contains"] = [{"match": "showers", "reason": "Showers"}]
        good = rate_slot(kmh_low=5.0, kmh_high=15.0, text="Showers", rule=RULE, cfg=cfg)
        self.assertEqual((good["band"], good["reason"]), ("marginal", "Showers"))
        light = rate_slot(kmh_low=2.0, kmh_high=10.0, text="Showers", rule=RULE, cfg=cfg)
        self.assertEqual(light["reason"], "Too light")                           # an existing reason is kept
        thunder = rate_slot(kmh_low=5.0, kmh_high=15.0, text="Thundery Showers", rule=RULE, cfg=cfg)
        self.assertEqual(thunder["band"], "not_suitable")

    def test_a_direction_warning_from_the_guidance_lowers_good_to_marginal(self):
        r = slot(2.7, 8.1, advises_against=True)
        self.assertEqual((r["band"], r["reason"]), ("marginal", "Offshore wind"))

    def test_a_direction_warning_never_overrides_a_worse_band_or_a_reason(self):
        self.assertEqual(slot(2.7, 8.1, text="Thundery Showers", advises_against=True)["band"], "not_suitable")
        self.assertEqual(rate_slot(kmh_low=2.0, kmh_high=10.0, text="Fair", rule=RULE, cfg=CFG, advises_against=True)["reason"], "Too light")

    def test_the_direction_cap_can_be_switched_off_in_the_config(self):
        cfg = copy.deepcopy(CFG)
        cfg["direction"]["cap_at_marginal_when_guidance_advises_against"] = False
        self.assertEqual(rate_slot(kmh_low=5.0, kmh_high=15.0, text="Fair", rule=RULE, cfg=cfg, advises_against=True)["band"], "good")

    def test_once_gusts_are_available_the_margin_no_longer_applies(self):
        cfg = copy.deepcopy(CFG)
        cfg["gusts"]["available"] = True
        self.assertEqual(rate_slot(kmh_low=12.0, kmh_high=17.0, text="Fair", rule=RULE, cfg=cfg)["band"], "good")
        self.assertEqual(rate_slot(kmh_low=12.0, kmh_high=20.0, text="Fair", rule=RULE, cfg=cfg)["band"], "marginal")

    def test_missing_inputs_are_not_rated_and_never_good(self):
        cases = [
            dict(kmh_low=5.0, kmh_high=15.0, text=None, rule=RULE),
            dict(kmh_low=5.0, kmh_high=15.0, text="  ", rule=RULE),
            dict(kmh_low=None, kmh_high=15.0, text="Fair", rule=RULE),
            dict(kmh_low=5.0, kmh_high=None, text="Fair", rule=RULE),
            dict(kmh_low=float("nan"), kmh_high=15.0, text="Fair", rule=RULE),
            dict(kmh_low=-1.0, kmh_high=15.0, text="Fair", rule=RULE),
            dict(kmh_low=15.0, kmh_high=5.0, text="Fair", rule=RULE),
            dict(kmh_low=True, kmh_high=15.0, text="Fair", rule=RULE),
            dict(kmh_low=5.0, kmh_high=15.0, text="Fair", rule=None),
            dict(kmh_low=5.0, kmh_high=15.0, text="Fair", rule=Rule("windsurf", "beginner", "wind_speed_kmh", None, 20.0)),
            dict(kmh_low=5.0, kmh_high=15.0, text="Fair", rule=Rule("windsurf", "beginner", "wind_speed_kmh", 8.0, None)),
            dict(kmh_low=5.0, kmh_high=15.0, text="Fair", rule=RULE, stale=True),
        ]
        for case in cases:
            r = rate_slot(cfg=CFG, **case)
            self.assertFalse(r["rated"], case)
            self.assertIsNone(r["band"], case)
            self.assertTrue(r["not_rated_reason"], case)

    def test_a_stale_forecast_is_not_rated_even_with_thunder(self):
        self.assertFalse(slot(2.7, 8.1, text="Thundery Showers", stale=True)["rated"])


class OneDay(unittest.TestCase):
    def test_the_day_takes_the_better_slot_and_flags_a_split(self):
        am, pm = slot(2.7, 8.1), slot(2.7, 8.1, text="Thundery Showers")
        d = rate_day(am, pm)
        self.assertEqual((d["band"], d["split"]), ("good", True))

    def test_equal_slots_are_one_band_with_no_split(self):
        d = rate_day(slot(2.7, 8.1), slot(2.7, 8.1))
        self.assertEqual((d["band"], d["split"]), ("good", False))

    def test_two_thundery_slots_make_a_not_suitable_day_with_its_reason(self):
        t = slot(2.7, 8.1, text="Thundery Showers")
        d = rate_day(t, t)
        self.assertEqual((d["band"], d["reason"], d["split"]), ("not_suitable", "Thunder", False))

    def test_marginal_beats_not_suitable(self):
        d = rate_day(slot(2.7, 8.1, text="Thundery Showers"), rate_slot(kmh_low=2.0, kmh_high=10.0, text="Fair", rule=RULE, cfg=CFG))
        self.assertEqual(d["band"], "marginal")

    def test_a_day_with_no_rated_slot_is_not_rated(self):
        n = slot(2.7, 8.1, stale=True)
        d = rate_day(n, n)
        self.assertEqual((d["band"], d["rated"], d["split"]), (None, False, False))

    def test_one_rated_slot_is_enough_for_a_band(self):
        d = rate_day(slot(2.7, 8.1, stale=True), slot(2.7, 8.1))
        self.assertEqual((d["band"], d["split"]), ("good", True))


class InTheForecast(unittest.TestCase):
    def add(self, *days, publish=True, wind_dependent=True, cfg=None, rules=None, level="beginner"):
        p = payload(*days)
        add_ratings_to_forecast(p, [RULE] if rules is None else rules, "windsurf", level, wind_dependent, publish, cfg)
        return p

    def test_the_thundery_day_on_the_screen_is_not_suitable_in_both_slots(self):
        p = self.add(day("2026-12-08", am="Thundery Showers", pm="Thundery Showers"))
        r = p["days"][0]["rating"]
        self.assertEqual([r["slots"]["AM"]["band"], r["slots"]["PM"]["band"]], ["not_suitable", "not_suitable"])
        self.assertEqual((r["day"]["band"], r["day"]["reason"], r["day"]["split"]), ("not_suitable", "Thunder", False))

    def test_a_fair_day_with_the_same_wind_is_good(self):
        p = self.add(day("2026-12-09", am="Partly Cloudy", pm="Fair"))
        self.assertEqual(p["days"][0]["rating"]["day"]["band"], "good")

    def test_a_day_with_thunder_only_in_the_afternoon_splits(self):
        p = self.add(day("2026-12-10", am="Fair", pm="Thundery Showers"))
        r = p["days"][0]["rating"]
        self.assertEqual([r["slots"]["AM"]["band"], r["slots"]["PM"]["band"]], ["good", "not_suitable"])
        self.assertTrue(r["day"]["split"])
        self.assertEqual(r["day"]["band"], "good")

    def test_the_payload_says_provisional_and_that_gusts_are_not_included(self):
        meta = self.add(day())["rating"]
        self.assertTrue(meta["provisional"])
        self.assertIsNone(meta["last_reviewed"])
        self.assertEqual(meta["notes"], ["Gusts not included"])
        self.assertEqual(meta["labels"]["good"], "Good on average wind")
        self.assertEqual(meta["version"], "ratings-1")

    def test_a_reviewed_config_and_a_reviewed_rule_drop_the_provisional_label(self):
        cfg = copy.deepcopy(CFG)
        cfg["status"] = "reviewed"
        reviewed = Rule("windsurf", "beginner", "wind_speed_kmh", 8.0, 20.0, "v2", reviewed_by="Coach")
        self.assertFalse(self.add(day(), cfg=cfg, rules=[reviewed])["rating"]["provisional"])
        self.assertTrue(self.add(day(), cfg=cfg, rules=[RULE])["rating"]["provisional"])      # rule not reviewed
        self.assertTrue(self.add(day(), rules=[reviewed])["rating"]["provisional"])           # config not reviewed

    def test_nothing_is_added_when_ratings_are_off_or_unpublished_or_not_wind_dependent(self):
        off = copy.deepcopy(CFG)
        off["status"] = "draft"
        for p in (self.add(day(), cfg=off), self.add(day(), publish=False), self.add(day(), wind_dependent=False),
                  self.add(day(), cfg={"status": "draft"}), self.add(day(), cfg={"status": "provisional"})):
            self.assertNotIn("rating", p)
            self.assertNotIn("rating", p["days"][0])

    def test_a_stale_day_or_a_day_with_no_source_is_not_rated(self):
        for d in (day(stale=True), day(source=None)):
            r = self.add(d)["days"][0]["rating"]
            self.assertFalse(r["day"]["rated"])
            self.assertIsNone(r["day"]["band"])

    def test_a_day_with_no_wind_is_not_rated_unless_it_is_thundery(self):
        d = day()
        d["wind"] = None
        self.assertFalse(self.add(d)["days"][0]["rating"]["day"]["rated"])
        t = day(am="Thundery Showers", pm="Thundery Showers")
        t["wind"] = None
        self.assertEqual(self.add(t)["days"][0]["rating"]["day"]["band"], "not_suitable")

    def test_a_missing_range_for_the_level_means_no_slot_is_rated_good(self):
        r = self.add(day(), level="advanced", rules=[RULE])["days"][0]["rating"]
        self.assertFalse(r["day"]["rated"])

    def test_the_guidance_offshore_warning_caps_the_day_at_marginal(self):
        flags = [{"code": "offshore_wind_beginner", "severity": "advise_against", "message": "x"}]
        r = self.add(day(flags=flags))["days"][0]["rating"]
        self.assertEqual((r["day"]["band"], r["day"]["reason"]), ("marginal", "Offshore wind"))
        info = [{"code": "gusts_not_available", "severity": "info", "message": "x"}]
        self.assertEqual(self.add(day(flags=info))["days"][0]["rating"]["day"]["band"], "good")

    def test_each_day_is_rated_on_its_own(self):
        p = self.add(day("2026-12-08", am="Thundery Showers", pm="Thundery Showers"), day("2026-12-09"), day("2026-12-10", low_kn=0.5, high_kn=1.5))
        self.assertEqual([d["rating"]["day"]["band"] for d in p["days"]], ["not_suitable", "good", "marginal"])

    def test_odd_payloads_never_raise_and_are_left_alone(self):
        for p in (None, "x", 5, [], {}, {"days": None}, {"days": "x"}, {"days": [None, 5, "x", {}]}):
            try:
                add_ratings_to_forecast(p, [RULE], "windsurf", "beginner", True, True)
            except Exception as e:  # pragma: no cover
                self.fail(f"raised for {p!r}: {e}")
        p = {"days": [None, 5, {"date": "2026-12-08"}]}
        add_ratings_to_forecast(p, [RULE], "windsurf", "beginner", True, True)
        self.assertFalse(p["days"][2]["rating"]["day"]["rated"])

    def test_a_failure_halfway_leaves_no_rating_behind(self):
        class Boom(dict):
            def get(self, *a, **k):
                raise RuntimeError("boom")
        good = day("2026-12-09")
        p = {"days": [good, Boom()]}
        add_ratings_to_forecast(p, [RULE], "windsurf", "beginner", True, True)
        self.assertNotIn("rating", p)
        self.assertNotIn("rating", good)

    def test_the_result_is_plain_json(self):
        json.dumps(self.add(day(), day("2026-12-09", am="Thundery Showers")))

    def test_bands_are_only_the_three_known_ones(self):
        p = self.add(day(), day("2026-12-09", am="Thundery Showers"), day("2026-12-10", low_kn=0.5, high_kn=1.0))
        for d in p["days"]:
            for s in (d["rating"]["slots"]["AM"], d["rating"]["slots"]["PM"], d["rating"]["day"]):
                self.assertIn(s["band"], BANDS + (None,))


if __name__ == "__main__":
    unittest.main()
