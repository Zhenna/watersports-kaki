import copy
import unittest
from unittest import mock

from services import expedition as E
from services.conditions_rules import Rule
from services.ratings import _ORDER, add_ratings_to_forecast, load_config, validate_config
from services.spot_config import catalog_item, public_config

KEYS = ["no_cert", "star_1", "star_2", "star_3_plus"]
CFG = load_config()


def route(**over):
    r = {
        "slug": "pulau-ubin-via-pulau-ketam", "name": "Pulau Ubin via Pulau Ketam", "distance_km": 11.1, "window_hours": 5,
        "min_paddlers": 3, "min_level": "star_2", "status": "pending_operator_verification", "geometry": "illustrative",
        "legs": [{"label": "A \u2192 B", "name": "Outbound crossing", "heading_deg": 280},
                 {"label": "B \u2192 C", "name": "Island sector", "heading_deg": 65},
                 {"label": "C \u2192 A", "name": "Return crossing", "heading_deg": 132}],
    }
    r.update(over)
    return r


def raw(**over):
    d = {"routes": [route()], "start": {"earliest": 9, "latest": 13, "step": 0.5, "default": 10}, "closing_hours": [16, 17], "morning_ends_hour": 12}
    d.update(over)
    return d


class Cleaning(unittest.TestCase):
    def test_a_valid_block_comes_through_with_numbers_as_numbers(self):
        got = E.clean_expedition(raw(), KEYS)
        self.assertEqual(got["start"], {"earliest": 9.0, "latest": 13.0, "step": 0.5, "default": 10.0})
        self.assertEqual(got["closing_hours"], [16.0, 17.0])
        self.assertEqual(got["morning_ends_hour"], 12.0)
        r = got["routes"][0]
        self.assertEqual((r["slug"], r["distance_km"], r["window_hours"], r["min_paddlers"], r["min_level"]), ("pulau-ubin-via-pulau-ketam", 11.1, 5.0, 3, "star_2"))
        self.assertEqual([l["heading_deg"] for l in r["legs"]], [280.0, 65.0, 132.0])

    def test_nothing_unknown_is_passed_on(self):
        d = raw(stray="x")
        d["routes"][0]["stray"] = "y"
        d["routes"][0]["legs"][0]["stray"] = "z"
        got = E.clean_expedition(d, KEYS)
        self.assertNotIn("stray", got)
        self.assertNotIn("stray", got["routes"][0])
        self.assertNotIn("stray", got["routes"][0]["legs"][0])

    def test_garbage_is_no_expedition(self):
        for bad in (None, [], "x", 5, True, {}, {"routes": "x"}, {"routes": []}, {"routes": [route()]}, {"start": raw()["start"]}):
            self.assertIsNone(E.clean_expedition(bad, KEYS), repr(bad))

    def test_a_bad_route_is_dropped_and_a_good_one_beside_it_is_kept(self):
        bad_routes = [route(slug="Has Space"), route(slug="UPPER"), route(slug="x" * 61), route(slug=5), route(name=""), route(name="x" * 81),
                      route(name=5), route(distance_km=0), route(distance_km=-1), route(distance_km=201), route(distance_km=True), route(distance_km="11"),
                      route(window_hours=0.5), route(window_hours=13), route(min_paddlers=0), route(min_paddlers=21), route(min_paddlers=True),
                      route(min_paddlers="3"), route(min_paddlers=3.5), route(min_level="beginner"), route(min_level=None), route(min_level=2)]
        for r in bad_routes:
            got = E.clean_expedition(raw(routes=[r, route(slug="ok-route")]), KEYS)
            self.assertEqual([x["slug"] for x in got["routes"]], ["ok-route"], repr(r))
            self.assertIsNone(E.clean_expedition(raw(routes=[r]), KEYS), repr(r))

    def test_an_unknown_status_or_geometry_falls_back_to_the_cautious_value(self):
        r = E.clean_expedition(raw(routes=[route(status="official", geometry="surveyed")]), KEYS)["routes"][0]
        self.assertEqual((r["status"], r["geometry"]), ("pending_operator_verification", "illustrative"))
        r = E.clean_expedition(raw(routes=[route(status="verified", geometry="verified")]), KEYS)["routes"][0]
        self.assertEqual((r["status"], r["geometry"]), ("verified", "verified"))

    def test_one_bad_leg_removes_all_legs_but_keeps_the_route(self):
        good = {"label": "A", "name": "ok", "heading_deg": 10}
        for bad in ({"label": "", "name": "n", "heading_deg": 10}, {"label": "A", "name": "x" * 41, "heading_deg": 10}, {"label": "A" * 13, "name": "n", "heading_deg": 10},
                    {"label": "A", "name": "n", "heading_deg": 360}, {"label": "A", "name": "n", "heading_deg": -1}, {"label": "A", "name": "n", "heading_deg": "10"},
                    {"label": "A", "name": "n", "heading_deg": True}, {"label": "A", "name": "n"}, "x", None):
            r = E.clean_expedition(raw(routes=[route(legs=[good, bad])]), KEYS)["routes"][0]
            self.assertNotIn("legs", r, repr(bad))
        for legs in ([], "x", None, [good] * 9):
            self.assertNotIn("legs", E.clean_expedition(raw(routes=[route(legs=legs)]), KEYS)["routes"][0])

    def test_the_pictures_bearing_is_kept_when_it_is_a_real_bearing_and_dropped_alone_when_it_is_not(self):
        self.assertEqual(E.clean_expedition(raw(routes=[route(sea_bearing_deg=42)]), KEYS)["routes"][0]["sea_bearing_deg"], 42.0)
        self.assertEqual(E.clean_expedition(raw(routes=[route(sea_bearing_deg=0)]), KEYS)["routes"][0]["sea_bearing_deg"], 0.0)
        self.assertEqual(E.clean_expedition(raw(routes=[route(sea_bearing_deg=359.9)]), KEYS)["routes"][0]["sea_bearing_deg"], 359.9)
        for bad in (360, -1, 400, "42", None, True, float("nan"), float("inf"), [42], {}):
            r = E.clean_expedition(raw(routes=[route(sea_bearing_deg=bad)]), KEYS)["routes"][0]
            self.assertNotIn("sea_bearing_deg", r, repr(bad))
            self.assertEqual(r["slug"], "pulau-ubin-via-pulau-ketam")            # the route itself is kept
        self.assertNotIn("sea_bearing_deg", E.clean_expedition(raw(), KEYS)["routes"][0])

    def test_a_repeated_slug_counts_once_and_there_are_at_most_five_routes(self):
        self.assertEqual(len(E.clean_expedition(raw(routes=[route(), route()]), KEYS)["routes"]), 1)
        many = [route(slug=f"r{i}") for i in range(8)]
        self.assertEqual(len(E.clean_expedition(raw(routes=many), KEYS)["routes"]), E.MAX_ROUTES)

    def test_the_start_settings_must_line_up_or_there_is_no_expedition(self):
        ok = {"earliest": 9, "latest": 13, "step": 0.5, "default": 10}
        for change in ({"step": 0.3}, {"step": 2}, {"step": 0}, {"earliest": 13}, {"earliest": 14}, {"latest": 25}, {"default": 8}, {"default": 14},
                       {"default": 9.25}, {"latest": 13.2}, {"earliest": "9"}, {"default": True}, {"step": None}):
            self.assertIsNone(E.clean_expedition(raw(start={**ok, **change}), KEYS), repr(change))
        for missing in ok:
            self.assertIsNone(E.clean_expedition(raw(start={k: v for k, v in ok.items() if k != missing}), KEYS), missing)
        self.assertIsNotNone(E.clean_expedition(raw(start={**ok, "step": 1, "default": 11}), KEYS))
        self.assertIsNotNone(E.clean_expedition(raw(start={**ok, "step": 0.25, "default": 10.75}), KEYS))

    def test_closing_hours_that_are_not_clean_become_none_known(self):
        self.assertEqual(E.clean_expedition(raw(closing_hours=[17, 16, 16]), KEYS)["closing_hours"], [16.0, 17.0])
        for bad in (["16"], [25], [0], [-1], [16, True], "16", None, [16, 17, 18, 19], [float("nan")]):
            self.assertEqual(E.clean_expedition(raw(closing_hours=bad), KEYS)["closing_hours"], [], repr(bad))

    def test_when_the_morning_ends_defaults_to_noon(self):
        self.assertEqual(E.clean_expedition(raw(morning_ends_hour=11), KEYS)["morning_ends_hour"], 11.0)
        for bad in (5, 19, "12", None, True):
            self.assertEqual(E.clean_expedition(raw(morning_ends_hour=bad), KEYS)["morning_ends_hour"], 12.0, repr(bad))

    def test_it_does_not_change_what_it_was_given(self):
        d = raw()
        before = copy.deepcopy(d)
        E.clean_expedition(d, KEYS)
        self.assertEqual(d, before)


class Levels(unittest.TestCase):
    def setUp(self):
        self.exp = E.clean_expedition(raw(), KEYS)

    def test_a_route_is_offered_from_its_minimum_level_up(self):
        for level, n in (("no_cert", 0), ("star_1", 0), ("star_2", 1), ("star_3_plus", 1)):
            self.assertEqual(len(E.routes_for_level(self.exp, KEYS, level)), n, level)

    def test_nothing_is_offered_for_an_unknown_level_or_missing_settings(self):
        self.assertEqual(E.routes_for_level(self.exp, KEYS, "beginner"), [])
        self.assertEqual(E.routes_for_level(None, KEYS, "star_2"), [])
        self.assertEqual(E.routes_for_level({}, KEYS, "star_2"), [])
        self.assertEqual(E.routes_for_level(self.exp, None, "star_2"), [])


def ok(band, reason=None):
    return {"band": band, "label": CFG["labels"][band], "reason": reason, "rated": True, "not_rated_reason": None}


def no(why):
    return {"band": None, "label": None, "reason": None, "rated": False, "not_rated_reason": why}


CAP = "Waves and currents not assessed"


class Windows(unittest.TestCase):
    def test_the_order_matches_the_ratings_module(self):
        self.assertEqual(E._ORDER, _ORDER)

    def test_two_good_halves_give_marginal_for_every_window(self):
        w = E.expedition_windows({"AM": ok("good"), "PM": ok("good")}, CFG)
        for key in ("am", "am_pm", "pm"):
            self.assertEqual((w[key]["band"], w[key]["label"], w[key]["reason"], w[key]["capped_from"]), ("marginal", CFG["labels"]["marginal"], CAP, "good"), key)

    def test_thunder_in_either_half_makes_a_window_that_touches_it_not_suitable(self):
        am_t = E.expedition_windows({"AM": ok("not_suitable", "Thunder"), "PM": ok("good")}, CFG)
        self.assertEqual((am_t["am_pm"]["band"], am_t["am_pm"]["reason"]), ("not_suitable", "Thunder"))
        self.assertEqual(am_t["am"]["band"], "not_suitable")
        self.assertEqual((am_t["pm"]["band"], am_t["pm"]["reason"]), ("marginal", CAP))          # a start at noon skips it
        pm_t = E.expedition_windows({"AM": ok("good"), "PM": ok("not_suitable", "Thunder")}, CFG)
        self.assertEqual((pm_t["am_pm"]["band"], pm_t["pm"]["band"]), ("not_suitable", "not_suitable"))
        self.assertEqual(pm_t["am"]["band"], "marginal")

    def test_marginal_stays_marginal_with_its_own_reason_and_is_not_marked_as_capped(self):
        w = E.expedition_windows({"AM": ok("marginal", "Moderate wind"), "PM": ok("good")}, CFG)
        self.assertEqual((w["am_pm"]["band"], w["am_pm"]["reason"], w["am_pm"]["capped_from"]), ("marginal", "Moderate wind", None))
        self.assertEqual((w["pm"]["reason"], w["pm"]["capped_from"]), (CAP, "good"))

    def test_on_a_tie_the_morning_gives_the_reason_and_a_missing_reason_is_filled_from_the_other(self):
        w = E.expedition_windows({"AM": ok("not_suitable", "Thunder"), "PM": ok("not_suitable", "Strong wind")}, CFG)
        self.assertEqual(w["am_pm"]["reason"], "Thunder")
        w = E.expedition_windows({"AM": ok("marginal"), "PM": ok("marginal", "Moderate wind")}, CFG)
        self.assertEqual(w["am_pm"]["reason"], "Moderate wind")

    def test_a_half_that_could_not_be_rated_means_a_window_that_needs_it_is_not_rated(self):
        w = E.expedition_windows({"AM": no("Forecast out of date"), "PM": ok("good")}, CFG)
        self.assertEqual((w["am"]["rated"], w["am_pm"]["rated"], w["am_pm"]["not_rated_reason"]), (False, False, "Forecast out of date"))
        self.assertEqual((w["pm"]["rated"], w["pm"]["band"]), (True, "marginal"))
        w = E.expedition_windows({"AM": ok("good"), "PM": no("Wind forecast missing")}, CFG)
        self.assertEqual((w["am_pm"]["rated"], w["pm"]["rated"], w["am"]["rated"]), (False, False, True))

    def test_missing_or_odd_slots_are_not_rated_never_good(self):
        for slots in (None, {}, {"AM": None, "PM": None}, {"AM": "x", "PM": 5}, {"AM": {"rated": True, "band": "great"}, "PM": ok("good")}):
            w = E.expedition_windows(slots, CFG)
            self.assertFalse(w["am_pm"]["rated"], repr(slots))
            self.assertIsNone(w["am_pm"]["band"])

    def test_with_the_cap_off_a_good_window_stays_good(self):
        cfg = {**CFG, "expedition": {"cap_at_marginal": False, "cap_reason": "x"}}
        w = E.expedition_windows({"AM": ok("good"), "PM": ok("good")}, cfg)
        self.assertEqual((w["am_pm"]["band"], w["am_pm"]["capped_from"]), ("good", None))

    def test_it_does_not_change_the_slots_it_was_given(self):
        slots = {"AM": ok("good"), "PM": ok("not_suitable", "Thunder")}
        before = copy.deepcopy(slots)
        E.expedition_windows(slots, CFG)
        self.assertEqual(slots, before)


def forecast_payload(am_text, pm_text, kmh=(5, 15)):
    day = {"date": "2026-12-08", "source": "nea_4day", "stale": False, "weather": am_text,
           "wind": {"kmh_low": kmh[0], "kmh_high": kmh[1], "knots_low": 2.7, "knots_high": 8.1, "direction": "NNE"},
           "slots": {"AM": {"text": am_text, "thundery": False}, "PM": {"text": pm_text, "thundery": False}}, "guidance": {}}
    return {"available": True, "days": [day]}


RULES = [Rule("kayak", "star_2", "wind_speed_kmh", 0.0, 20.37, "draft-1")]


class OnTheForecast(unittest.TestCase):
    def setUp(self):
        self.exp = E.clean_expedition(raw(), KEYS)

    def rated(self, am, pm, kmh=(5, 15)):
        p = forecast_payload(am, pm, kmh)
        add_ratings_to_forecast(p, RULES, "kayak", "star_2", True, True)
        return p

    def test_a_fine_day_is_marginal_for_an_expedition_and_the_morning_is_in_the_payload(self):
        p = self.rated("Partly Cloudy", "Partly Cloudy")
        E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
        w = p["days"][0]["expedition"]
        self.assertEqual((w["am_pm"]["band"], w["am_pm"]["reason"]), ("marginal", CAP))
        self.assertEqual(p["expedition"], {"morning_ends_hour": 12.0})
        self.assertEqual(p["days"][0]["rating"]["day"]["band"], "good")        # the recreational rating is untouched

    def test_afternoon_thunder_makes_the_whole_window_not_suitable_and_a_noon_start_too(self):
        p = self.rated("Partly Cloudy", "Thundery Showers")
        E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
        w = p["days"][0]["expedition"]
        self.assertEqual((w["am_pm"]["band"], w["pm"]["band"], w["pm"]["reason"]), ("not_suitable", "not_suitable", "Thunder"))
        self.assertEqual(w["am"]["band"], "marginal")

    def test_morning_thunder_is_skipped_by_a_start_at_noon_or_later(self):
        p = self.rated("Thundery Showers", "Partly Cloudy")
        E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
        w = p["days"][0]["expedition"]
        self.assertEqual((w["am_pm"]["band"], w["pm"]["band"]), ("not_suitable", "marginal"))

    def test_a_strong_wind_is_not_suitable_in_every_window(self):
        p = self.rated("Partly Cloudy", "Partly Cloudy", kmh=(12, 28))
        E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
        w = p["days"][0]["expedition"]
        self.assertEqual({w[k]["band"] for k in ("am", "am_pm", "pm")}, {"not_suitable"})

    def test_nothing_is_added_below_the_route_level_or_without_settings(self):
        for level, exp in (("star_1", self.exp), ("no_cert", self.exp), ("star_2", None), ("star_2", {}), ("star_2", {"routes": []})):
            p = self.rated("Partly Cloudy", "Partly Cloudy")
            E.add_expedition_to_forecast(p, exp, KEYS, level)
            self.assertNotIn("expedition", p, (level, exp))
            self.assertNotIn("expedition", p["days"][0])

    def test_nothing_is_added_when_ratings_are_off_or_the_day_was_not_rated(self):
        p = forecast_payload("Partly Cloudy", "Partly Cloudy")          # no ratings were added
        E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
        self.assertNotIn("expedition", p)
        self.assertNotIn("expedition", p["days"][0])
        q = self.rated("Partly Cloudy", "Partly Cloudy")
        E.add_expedition_to_forecast(q, self.exp, KEYS, "star_2", cfg={**CFG, "status": "draft"})
        self.assertNotIn("expedition", q)

    def test_a_config_without_the_expedition_rule_adds_nothing(self):
        cfg = {k: v for k, v in CFG.items() if k != "expedition"}
        p = self.rated("Partly Cloudy", "Partly Cloudy")
        E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2", cfg=cfg)
        self.assertNotIn("expedition", p)

    def test_odd_payloads_never_raise_and_are_not_changed(self):
        for p in (None, [], "x", 5, {}, {"days": "x"}, {"days": [None, 5, "x"]}, {"days": [{"rating": None}, {"rating": {"slots": None}}, {"rating": {"slots": {"AM": ok("good")}}}]}):
            before = copy.deepcopy(p)
            E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
            self.assertEqual(p, before, repr(p))

    def test_a_failure_inside_removes_what_was_added_and_does_not_raise(self):
        p = self.rated("Partly Cloudy", "Partly Cloudy")
        with mock.patch.object(E, "expedition_windows", side_effect=RuntimeError("boom")):
            with self.assertLogs(E.log, level="WARNING"):
                E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
        self.assertNotIn("expedition", p)
        self.assertNotIn("expedition", p["days"][0])
        self.assertIn("rating", p["days"][0])


class ThroughTheCatalog(unittest.TestCase):
    def test_the_cleaned_block_reaches_the_page_and_a_bad_one_does_not(self):
        got = public_config({"equipment_rental": True, "expedition": raw()}, KEYS)
        self.assertEqual(got["expedition"], E.clean_expedition(raw(), KEYS))
        self.assertNotIn("expedition", public_config({"expedition": raw(start={})}, KEYS))
        self.assertNotIn("expedition", public_config({"expedition": "yes"}, KEYS))

    def test_the_rental_level_and_operator_pass_through_only_when_valid(self):
        got = public_config({"rental_min_level": "star_1", "rental_operator": "PAssion WaVe"}, KEYS)
        self.assertEqual((got.get("rental_min_level"), got.get("rental_operator")), ("star_1", "PAssion WaVe"))
        self.assertNotIn("rental_min_level", public_config({"rental_min_level": "gold"}, KEYS))
        self.assertNotIn("rental_operator", public_config({"rental_operator": "X"}, KEYS))
        self.assertNotIn("expedition", public_config({"equipment_rental": True}, KEYS))

    def test_it_is_checked_against_the_activitys_own_levels(self):
        self.assertNotIn("expedition", public_config({"expedition": raw(routes=[route(min_level="star_2")])}, ["never_tried", "beginner"]))

    def test_it_reaches_the_catalog_item(self):
        item = catalog_item("pasir-ris-beach-carpark-e", "Pasir Ris Beach (Carpark E)", {"expedition": raw()}, KEYS)
        self.assertEqual(item["config"]["expedition"]["routes"][0]["slug"], "pulau-ubin-via-pulau-ketam")


class Config(unittest.TestCase):
    def test_the_real_ratings_config_is_valid_and_carries_the_rule(self):
        self.assertEqual(validate_config(CFG), [])
        self.assertEqual(CFG["expedition"], {"cap_at_marginal": True, "cap_reason": CAP})

    def test_a_broken_expedition_section_makes_the_config_invalid(self):
        for bad in ("x", None, {}, {"cap_at_marginal": "yes", "cap_reason": "x"}, {"cap_at_marginal": True}, {"cap_at_marginal": True, "cap_reason": ""},
                    {"cap_at_marginal": True, "cap_reason": "x" * 61}, {"cap_at_marginal": True, "cap_reason": 5}):
            self.assertTrue(validate_config({**CFG, "expedition": bad}), repr(bad))

    def test_a_config_without_the_section_is_still_valid(self):
        self.assertEqual(validate_config({k: v for k, v in CFG.items() if k != "expedition"}), [])


if __name__ == "__main__":
    unittest.main()


# ---------- the tide for the window ----------
from datetime import datetime  # noqa: E402

from services.tide_table import SGT, Extreme  # noqa: E402


def ext(day, hh, mm, kind, h):
    return Extreme(at=datetime(2026, 12, day, hh, mm, tzinfo=SGT), height_m=h, kind=kind)


TABLE = {"extremes": [ext(7, 22, 30, "high", 2.8), ext(8, 4, 0, "low", 1.6), ext(8, 9, 30, "high", 2.9), ext(8, 16, 20, "low", 0.6),
                      ext(8, 23, 30, "high", 2.8), ext(9, 5, 0, "low", 1.7)]}


def day_payload(iso="2026-12-08"):
    return {"days": [{"date": iso}]}


class TideForTheWindow(unittest.TestCase):
    def setUp(self):
        self.exp = E.clean_expedition(raw(), KEYS)

    def points(self, table=TABLE, level="star_2", payload=None):
        p = payload if payload is not None else day_payload()
        E.add_expedition_tide_to_forecast(p, self.exp, KEYS, level, table)
        return p

    def test_the_times_are_every_launch_and_every_return_on_the_slider_step(self):
        keys = list(self.points()["days"][0]["expedition_tide"])
        self.assertEqual(keys[0], "09:00")
        self.assertEqual(keys[-1], "18:00")
        self.assertEqual(len(keys), 19)
        self.assertEqual(keys, sorted(keys))
        self.assertIn("10:00", keys)
        self.assertIn("15:30", keys)

    def test_grid_hours_follow_the_settings_and_stop_before_midnight(self):
        s = {"earliest": 9.0, "latest": 13.0, "step": 0.5, "default": 10.0}
        self.assertEqual(E.grid_hours(s, 5.0)[:3], [9.0, 9.5, 10.0])
        self.assertEqual(E.grid_hours(s, 5.0)[-1], 18.0)
        self.assertEqual(E.grid_hours(s, 3.0)[-1], 16.0)
        self.assertTrue(all(h < 24 for h in E.grid_hours({"earliest": 20.0, "latest": 23.0, "step": 1.0, "default": 20.0}, 6.0)))

    def test_after_a_high_it_is_falling_and_after_a_low_it_is_rising(self):
        t = self.points()["days"][0]["expedition_tide"]
        self.assertEqual(t["10:00"]["state"], "falling")      # the high was at 09:30
        self.assertEqual(t["12:30"]["state"], "falling")
        self.assertEqual(t["17:00"]["state"], "rising")       # the low was at 16:20

    def test_the_height_is_an_estimate_between_the_neighbouring_extremes_in_one_decimal(self):
        t = self.points()["days"][0]["expedition_tide"]
        self.assertEqual(t["10:00"]["height_m"], 2.9)
        for point in t.values():
            self.assertTrue(0.6 <= point["height_m"] <= 2.9, point)
            self.assertEqual(point["height_m"], round(point["height_m"], 1))

    def test_near_an_extreme_is_said_within_45_minutes_either_side(self):
        t = self.points()["days"][0]["expedition_tide"]
        self.assertEqual(t["09:00"]["near"], "high")          # 30 minutes before the high
        self.assertEqual(t["10:00"]["near"], "high")          # 30 minutes after it
        self.assertEqual(t["16:00"]["near"], "low")           # 20 minutes before the low
        self.assertEqual(t["16:30"]["near"], "low")           # 10 minutes after it
        self.assertIsNone(t["12:30"]["near"])

    def test_a_time_the_table_does_not_bracket_is_left_out_not_guessed(self):
        short = {"extremes": TABLE["extremes"][:3]}           # the table ends at 09:30 on the 8th
        p = self.points(short)
        self.assertEqual(list(p["days"][0]["expedition_tide"]), ["09:00"])     # 09:00 is bracketed, nothing after 09:30 is
        gone = {"extremes": TABLE["extremes"][:1]}            # nothing on the 8th is bracketed at all
        self.assertNotIn("expedition_tide", self.points(gone)["days"][0])
        later = {"extremes": TABLE["extremes"][:4]}           # ends at 16:20
        t = self.points(later)["days"][0]["expedition_tide"]
        self.assertIn("12:00", t)
        self.assertNotIn("17:00", t)
        self.assertNotIn("18:00", t)

    def test_nothing_is_added_below_the_route_level_or_without_a_table_or_settings(self):
        for level, table, exp in (("star_1", TABLE, self.exp), ("no_cert", TABLE, self.exp), ("star_2", None, self.exp), ("star_2", {}, self.exp),
                                  ("star_2", {"extremes": []}, self.exp), ("star_2", TABLE, None), ("star_2", TABLE, {})):
            p = day_payload()
            E.add_expedition_tide_to_forecast(p, exp, KEYS, level, table)
            self.assertNotIn("expedition_tide", p["days"][0], (level, table is None, exp is None))

    def test_a_day_with_no_date_or_a_bad_one_is_skipped_and_the_rest_are_kept(self):
        p = {"days": [{"date": "2026-12-08"}, {"date": "tomorrow"}, {}, {"date": 5}, None, "x"]}
        E.add_expedition_tide_to_forecast(p, self.exp, KEYS, "star_2", TABLE)
        self.assertIn("expedition_tide", p["days"][0])
        self.assertNotIn("expedition_tide", p["days"][1])
        self.assertNotIn("expedition_tide", p["days"][2])

    def test_odd_payloads_never_raise(self):
        for p in (None, [], "x", 5, {}, {"days": "x"}, {"days": None}):
            E.add_expedition_tide_to_forecast(p, self.exp, KEYS, "star_2", TABLE)

    def test_a_failure_inside_removes_what_was_added_and_does_not_raise(self):
        p = {"days": [{"date": "2026-12-08"}]}
        with mock.patch.object(E, "tide_point", side_effect=RuntimeError("boom")):
            with self.assertLogs(E.log, level="WARNING"):
                E.add_expedition_tide_to_forecast(p, self.exp, KEYS, "star_2", TABLE)
        self.assertNotIn("expedition_tide", p["days"][0])

    def test_the_clock_rounds_to_the_nearest_minute_even_when_a_fraction_of_an_hour_is_not_exact(self):
        for hours, clock in ((9.0, "09:00"), (9.5, "09:30"), (13.0, "13:00"), (18.0, "18:00"), (0.0, "00:00"), (9.1, "09:06"), (9.35, "09:21"),
                             (10.7, "10:42"), (11.55, "11:33"), (12.3, "12:18"), (15.95, "15:57"), (9.01, "09:01"), (9.99, "09:59"), (8.2, "08:12"), (16.4, "16:24")):
            self.assertEqual(E._clock(hours), clock, hours)

    def test_it_does_not_change_the_table_or_its_own_settings(self):
        before_t, before_e = copy.deepcopy(TABLE["extremes"]), copy.deepcopy(self.exp)
        self.points()
        self.assertEqual(TABLE["extremes"], before_t)
        self.assertEqual(self.exp, before_e)

    def test_it_sits_beside_the_windows_without_disturbing_them(self):
        p = forecast_payload("Partly Cloudy", "Partly Cloudy")
        add_ratings_to_forecast(p, RULES, "kayak", "star_2", True, True)
        E.add_expedition_to_forecast(p, self.exp, KEYS, "star_2")
        windows = copy.deepcopy(p["days"][0]["expedition"])
        p["days"][0]["date"] = "2026-12-08"
        E.add_expedition_tide_to_forecast(p, self.exp, KEYS, "star_2", TABLE)
        self.assertEqual(p["days"][0]["expedition"], windows)
        self.assertIn("expedition_tide", p["days"][0])
