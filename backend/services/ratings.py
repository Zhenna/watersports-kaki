"""
Suitability bands for the plan-ahead slots: Good on average wind, Marginal, Not suitable.

Pure functions plus one loader: no network, no database. The numbers come from two places and nowhere else:
the wind reference range in activity_condition_rules (the minimum and maximum the app already shows, in km/h),
and backend/config/condition_ratings.json (the labels, the weather words, and the margin for missing gusts).

A band describes the forecast wind and the weather text. It says nothing about a person. It is never shown alone:
the caller shows "Gusts not included" and "Provisional" with it, and the config says when each can go.

Fail closed. A stale forecast, missing weather text, a missing wind figure or a missing range is "not rated", never a
guess. A config that cannot be read or fails its checks turns ratings off.

Steps for one slot, in order:
  1. Stale forecast or no weather text: not rated.
  2. Weather text with thunder or heavy showers: Not suitable. Nothing else is looked at.
  3. No wind figure, or no reference range for this level: not rated.
  4. Average of the slot's low and high wind below the range minimum: Marginal, "Too light".
  5. Average above the range maximum: Marginal, "Above the upper limit".
  6. Forecast high at or above the margin fraction of the maximum (the maximum itself once gusts are available):
     Marginal, "Near the upper limit".
  7. Otherwise Good on average wind.
  Then caps: a weather word on the cap list, or a direction warning from the guidance, lowers Good to Marginal.

Activities with wind_bands in the config (kayaking) use ceilings instead of steps 4 to 7. The Good line can be set
per level (wind_bands.<activity>.levels), and the ceiling is each level's own rule row. Light wind is fine for a
paddler, so there is no "too light". The forecast high at or above the range maximum is Not suitable ("Strong wind"),
because gusts and chop are not in the forecast. Otherwise an average at or above good_avg_below_kn is Marginal
("Moderate wind"), and anything lower is Good on average wind. The range maximum is the one number for the ceiling,
so the Right now pill and the rating cannot disagree. The same caps apply.
"""
from __future__ import annotations

import json
import logging
import math
from functools import lru_cache
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "condition_ratings.json"
STATUSES = ("draft", "provisional", "reviewed")
BANDS = ("good", "marginal", "not_suitable")
_ORDER = {"good": 0, "marginal": 1, "not_suitable": 2}      # lower is better
OFF = {"status": "draft"}                                   # what a broken config becomes: ratings off
KMH_PER_KN = 1.852


def _num(x) -> Optional[float]:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def validate_config(cfg) -> list:
    """A list of problems, empty when the config can be used."""
    if not isinstance(cfg, dict):
        return ["the config is not an object"]
    problems = []
    if cfg.get("status") not in STATUSES:
        problems.append("status must be draft, provisional or reviewed")
    labels = cfg.get("labels")
    if not isinstance(labels, dict) or not all(isinstance(labels.get(b), str) and labels[b].strip() for b in BANDS):
        problems.append("labels must name all three bands")
    reasons = cfg.get("reasons")
    need = ("too_light", "near_upper_limit", "above_upper_limit", "offshore_wind", "moderate_wind", "strong_wind")
    if not isinstance(reasons, dict) or not all(isinstance(reasons.get(k), str) and reasons[k].strip() for k in need):
        problems.append("reasons must name too_light, near_upper_limit, above_upper_limit and offshore_wind")
    weather = cfg.get("weather")
    if not isinstance(weather, dict):
        problems.append("weather is missing")
    else:
        for key in ("not_suitable_if_text_contains", "cap_at_marginal_if_text_contains"):
            items = weather.get(key)
            if not isinstance(items, list) or not all(
                    isinstance(i, dict) and isinstance(i.get("match"), str) and i["match"].strip()
                    and isinstance(i.get("reason"), str) and i["reason"].strip() for i in items):
                problems.append(f"weather.{key} must be a list of match and reason pairs")
    gusts = cfg.get("gusts")
    if not isinstance(gusts, dict) or not isinstance(gusts.get("available"), bool):
        problems.append("gusts.available must be true or false")
    else:
        if not (isinstance(gusts.get("show_text"), str) and gusts["show_text"].strip()):
            problems.append("gusts.show_text is missing")
        frac = _num(gusts.get("peak_margin_fraction"))
        if not gusts["available"] and (frac is None or not 0 < frac <= 1):
            problems.append("gusts.peak_margin_fraction must be a number above 0 and up to 1 while gusts are missing")
    bands = cfg.get("wind_bands", {})

    def _line_ok(entry):
        return isinstance(entry, dict) and _num(entry.get("good_avg_below_kn")) is not None and entry["good_avg_below_kn"] > 0

    def _crafts_ok(entry):
        per_craft = entry.get("crafts", {})
        return isinstance(per_craft, dict) and all(isinstance(k, str) and _line_ok(v) for k, v in per_craft.items())

    def _levels_ok(entry):
        per_level = entry.get("levels", {})
        return isinstance(per_level, dict) and all(isinstance(k, str) and _line_ok(v) and _crafts_ok(v) for k, v in per_level.items())

    if not isinstance(bands, dict) or not all(isinstance(k, str) and _line_ok(v) and _levels_ok(v)
                                              and isinstance(v.get("too_light", False), bool) for k, v in bands.items()):
        problems.append("wind_bands must map an activity to a good_avg_below_kn above 0, and any per-level and per-boat "
                        "lines the same; too_light, if given, is true or false")
    notes = cfg.get("activity_notes", {})
    if not isinstance(notes, dict) or not all(
            isinstance(k, str) and isinstance(v, list) and len(v) <= 3
            and all(isinstance(x, str) and x.strip() and len(x) <= 60 for x in v) for k, v in notes.items()):
        problems.append("activity_notes must map an activity to up to three short lines")
    direction = cfg.get("direction")
    if not isinstance(direction, dict) or not isinstance(direction.get("cap_at_marginal_when_guidance_advises_against"), bool):
        problems.append("direction.cap_at_marginal_when_guidance_advises_against must be true or false")
    if "expedition" in cfg:
        exp = cfg["expedition"]
        reason = exp.get("cap_reason") if isinstance(exp, dict) else None
        if not isinstance(exp, dict) or not isinstance(exp.get("cap_at_marginal"), bool) \
                or not (isinstance(reason, str) and 0 < len(reason.strip()) <= 60):
            problems.append("expedition must say cap_at_marginal (true or false) and a short cap_reason")
    return problems


@lru_cache(maxsize=1)
def load_config() -> dict:
    """The config, or OFF (ratings off) when it is missing, unreadable or fails its checks."""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("ratings are off: could not read %s: %s", CONFIG_PATH, e)
        return dict(OFF)
    problems = validate_config(cfg)
    if problems:
        log.warning("ratings are off: %s", "; ".join(problems))
        return dict(OFF)
    return cfg


def _not_rated(reason: str) -> dict:
    return {"band": None, "label": None, "reason": None, "rated": False, "not_rated_reason": reason}


def _slot(cfg: dict, band: str, reason: Optional[str]) -> dict:
    return {"band": band, "label": cfg["labels"][band], "reason": reason, "rated": True, "not_rated_reason": None}


def _match(text: str, items: list) -> Optional[str]:
    low = text.lower()
    for item in items:
        if item["match"].lower() in low:
            return item["reason"]
    return None


def rate_slot(*, kmh_low, kmh_high, text, rule, cfg, stale=False, advises_against=False, bands=None, average_kmh=None) -> dict:
    """One slot's band. rule is the wind reference range (min_value and max_value in km/h) or None. bands is the
    activity's entry in the config's wind_bands (ceilings, for kayaking), or None for the range-and-margin steps.
    average_kmh is optional. A forecast range has no better average than its midpoint, which is the default. A caller
    that knows the true average over a period (the hourly outlook does) passes it, and the rules use that instead."""
    if stale:
        return _not_rated("Forecast out of date")
    if not isinstance(text, str) or not text.strip():
        return _not_rated("Weather forecast missing")
    weather = cfg["weather"]
    why = _match(text, weather["not_suitable_if_text_contains"])
    if why:
        return _slot(cfg, "not_suitable", why)

    low, high = _num(kmh_low), _num(kmh_high)
    lo_rule = _num(getattr(rule, "min_value", None))
    hi_rule = _num(getattr(rule, "max_value", None))
    if low is None or high is None or low < 0 or high < low:
        return _not_rated("Wind forecast missing")
    if hi_rule is None or (bands is None and lo_rule is None):
        return _not_rated("No reference range for this level")

    given = _num(average_kmh)
    average = given if given is not None and given >= 0 else (low + high) / 2
    reasons = cfg["reasons"]
    if bands is not None:
        # Ceilings: the high end decides Not suitable, the average decides Good. No "too light" for a paddler; a sport
        # that needs wind (too_light, sailing) is Marginal below the rule's minimum.
        if high >= hi_rule:
            return _slot(cfg, "not_suitable", reasons["strong_wind"])
        if bands.get("too_light") is True and lo_rule is not None and average < lo_rule:
            band, reason = "marginal", reasons["too_light"]
        elif average / KMH_PER_KN >= bands["good_avg_below_kn"]:
            band, reason = "marginal", reasons["moderate_wind"]
        else:
            band, reason = "good", None
    else:
        gusts = cfg["gusts"]
        peak_limit = hi_rule if gusts["available"] else hi_rule * gusts["peak_margin_fraction"]
        if average < lo_rule:
            band, reason = "marginal", reasons["too_light"]
        elif average > hi_rule:
            band, reason = "marginal", reasons["above_upper_limit"]
        elif high >= peak_limit:
            band, reason = "marginal", reasons["near_upper_limit"]
        else:
            band, reason = "good", None

    if band == "good":
        capped = _match(text, weather["cap_at_marginal_if_text_contains"])
        if capped:
            band, reason = "marginal", capped
        elif advises_against and cfg["direction"]["cap_at_marginal_when_guidance_advises_against"]:
            band, reason = "marginal", reasons["offshore_wind"]
    return _slot(cfg, band, reason)


def rate_day(am: dict, pm: dict) -> dict:
    """The day's band is the better of its two slots. split is true when the slots differ."""
    rated = [s for s in (am, pm) if s.get("rated")]
    if not rated:
        return {**_not_rated("No slot could be rated"), "split": False}
    best = min(rated, key=lambda s: _ORDER[s["band"]])
    same = am.get("band") == pm.get("band") and am.get("reason") == pm.get("reason")
    return {
        "band": best["band"], "label": best["label"], "reason": best["reason"] if same or len(rated) == 1 else None,
        "rated": True, "not_rated_reason": None,
        "split": am.get("band") != pm.get("band"),
    }


def bands_for(cfg, activity_slug, level, craft=None):
    """The Good line for this activity, level and boat, or None if the activity has no wind_bands. A per-level line, when
    the config has one, replaces the activity's own, and a per-boat line under the level replaces that. The Not suitable
    ceiling is the rule maximum, so it is per level and boat too, because each has its own rule row. too_light is true
    for a sport that needs wind, which is Marginal below the rule's minimum."""
    base = (cfg.get("wind_bands") or {}).get(activity_slug)
    if not isinstance(base, dict):
        return None
    line = base["good_avg_below_kn"]
    override = (base.get("levels") or {}).get(level)
    if isinstance(override, dict) and "good_avg_below_kn" in override:
        line = override["good_avg_below_kn"]
    per_craft = ((override or {}).get("crafts") or {}).get(craft) if isinstance(override, dict) and craft else None
    if isinstance(per_craft, dict) and "good_avg_below_kn" in per_craft:
        line = per_craft["good_avg_below_kn"]
    out = {"good_avg_below_kn": line}
    if base.get("too_light") is True:          # only for a sport that needs wind, so every other sport's bands are as they were
        out["too_light"] = True
    return out


def _wind_rule(rules, activity_slug, level):
    for r in rules or []:
        if (getattr(r, "activity_slug", None) == activity_slug and getattr(r, "level", None) == level
                and getattr(r, "condition_type", None) == "wind_speed_kmh"):
            return r
    return None


def _advises_against(day: dict) -> bool:
    flags = (day.get("guidance") or {}).get("flags") if isinstance(day.get("guidance"), dict) else None
    return any(isinstance(f, dict) and f.get("severity") in ("advise_against", "hazard") for f in flags or [])


def add_ratings_to_forecast(payload, rules, activity_slug, level, wind_dependent, publish, cfg=None) -> None:
    """Adds a "rating" to each forecast day, and a "rating" block to the payload, in place. It never raises: if
    anything is unexpected the payload is left as it was. Nothing is added when ratings are off (draft or a broken
    config), when the guidance is not published, or for an activity that does not depend on wind."""
    try:
        cfg = cfg if cfg is not None else load_config()
        if cfg.get("status") not in ("provisional", "reviewed") or validate_config(cfg):
            return
        if not publish or not wind_dependent or not isinstance(payload, dict) or not isinstance(payload.get("days"), list):
            return
        rule = _wind_rule(rules, activity_slug, level)
        bands = bands_for(cfg, activity_slug, level, getattr(rule, "craft", None))
        for day in payload["days"]:
            if not isinstance(day, dict):
                continue
            wind = day.get("wind") if isinstance(day.get("wind"), dict) else {}
            slots_in = day.get("slots") if isinstance(day.get("slots"), dict) else {}
            rated = {}
            for key in ("AM", "PM"):
                text = (slots_in.get(key) or {}).get("text") if isinstance(slots_in.get(key), dict) else None
                rated[key] = rate_slot(
                    kmh_low=wind.get("kmh_low"), kmh_high=wind.get("kmh_high"), text=text or day.get("weather"),
                    rule=rule, cfg=cfg, stale=bool(day.get("stale")) or not day.get("source"),
                    advises_against=_advises_against(day), bands=bands,
                )
            day["rating"] = {"slots": rated, "day": rate_day(rated["AM"], rated["PM"])}
        reviewed = cfg["status"] == "reviewed" and bool(getattr(rule, "reviewed_by", None))
        payload["rating"] = {
            "version": cfg.get("version"),
            "provisional": not reviewed,
            "last_reviewed": cfg.get("last_reviewed"),
            "set_by": cfg.get("set_by"),
            "labels": cfg["labels"],
            "notes": ([] if cfg["gusts"]["available"] else [cfg["gusts"]["show_text"]])
                     + list((cfg.get("activity_notes") or {}).get(activity_slug, [])),
        }
    except Exception:       # a rating problem must never break the forecast, but it must not hide either
        log.warning("could not add ratings to the forecast", exc_info=True)
        for day in (payload.get("days") if isinstance(payload, dict) and isinstance(payload.get("days"), list) else []):
            if isinstance(day, dict):
                day.pop("rating", None)
        if isinstance(payload, dict):
            payload.pop("rating", None)
