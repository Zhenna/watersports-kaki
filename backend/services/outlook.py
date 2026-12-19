"""
Today's wind outlook for the Right now page. Pure functions: no network, no database, no clock of its own.

It turns MET Norway's hourly wind into the strongest remaining 2-hour window, rated with the SAME rule as every other
rating on the page (ratings.rate_slot, with the window's own average, which that function now accepts), and adds today's
thunder outlook, NEA's next-2-hours word for the area, and a check against the wind measured right now.

What it will not do:
  - hide a window's rating. The strongest window is shown whatever its band, with that band's own label, so a stretch outside
    the Good range reads Marginal or Not suitable and never Good. With no window it says why (no_window, none_left,
    not_rated, not_published).
  - show a value for an hour the forecast does not cover. The response starts at the current hour, so hours already gone,
    and any hour with a gap, simply have no value. A window needs every hour it touches.
  - rate on weather. Thunder is reported beside the window, never mixed into its rating.
  - say "no thunder". MET Norway's hourly weather (showers or thunder) goes on each hour of the line and, for thunder, into
    thunder["model"]; an hour with nothing marked is "not named", and a model we do not trust gives known: False.
  - go on when its inputs are old: a forecast fetched more than 3 hours ago, or a model run older than 12 hours, is "stale".

PROVISIONAL CHOICES. These numbers are not in the site owner's rules. They are choices made while building this, they have
not been reviewed by an instructor, and they are listed in the payload so that they are easy to find and change.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Optional

from services import ratings
from services.conditions_service import SGT
from services.met_hourly import hourly_values

WINDOW_HOURS = 2.0                       # the length of the recommended window
STEP_HOURS = 0.5                         # windows start on the hour and the half hour
DAY_START = 9                            # the outlook covers 09:00 to 17:00
DAY_END = 17
LAST_START = DAY_END - WINDOW_HOURS      # so the last window starts at 15:00
DIVERGE_KN = 3.0                         # model and measured wind this far apart is worth a warning
MAX_FETCH_AGE = timedelta(hours=3)       # the forecast was last confirmed by MET longer ago than this: stale
MAX_MODEL_AGE = timedelta(hours=12)      # the model run itself is older than this: stale
WIND_ONLY_TEXT = "Wind only"             # a neutral weather word, so the rating looks at wind and nothing else
# Which window to show: the strongest remaining one, for every sport and level, whatever its rating. A kayaker sees when to
# avoid, a windsurfer sees when to catch the wind, and the label on the window says how the provisional rules rate it.
# A level can still be given its own choice here ("low" for the calmest, "mid" for the one nearest the middle of the Good range).
PREFERENCE: dict = {}
DEFAULT_PREFERENCE = "high"

PROVISIONAL_CHOICES = {
    "window_hours": WINDOW_HOURS, "step_hours": STEP_HOURS, "first_hour": DAY_START, "last_hour": DAY_END,
    "last_start_hour": LAST_START, "model_measured_gap_kn": DIVERGE_KN,
    "preference_by_level": dict(PREFERENCE, default=DEFAULT_PREFERENCE),
    "thunder_overlap": "any overlap with a morning or afternoon NEA says is thundery",
}


def preference_for(level: str) -> str:
    return PREFERENCE.get(level, DEFAULT_PREFERENCE)


def _clock(h: float) -> str:
    m = int(round(h * 60))
    return f"{m // 60:02d}:{m % 60:02d}"


def window_stats(kn_by_hour: dict, start: float, length: float = WINDOW_HOURS) -> Optional[dict]:
    """The time-weighted average, lowest and highest wind (knots) over [start, start + length], assuming the wind changes
    in a straight line between the hourly values. None if any hour the window touches has no value."""
    end = start + length
    first, last = math.floor(start + 1e-9), math.ceil(end - 1e-9)
    if any(h not in kn_by_hour for h in range(first, last + 1)):
        return None

    def at(t: float) -> float:
        h = math.floor(t + 1e-9)
        if abs(t - h) < 1e-9:
            return kn_by_hour[h]
        return kn_by_hour[h] + (kn_by_hour[h + 1] - kn_by_hour[h]) * (t - h)

    cuts = sorted({start, end, *[float(h) for h in range(first, last + 1) if start < h < end]})
    area = sum((cuts[i + 1] - cuts[i]) * (at(cuts[i]) + at(cuts[i + 1])) / 2 for i in range(len(cuts) - 1))
    vals = [at(t) for t in cuts]
    return {"avg": area / length, "min": min(vals), "max": max(vals)}


def _good_span_kn(rule, bands, cfg) -> tuple:
    """The wind (knots) a Good window sits in, for choosing the middle of it. Mirrors rate_slot's own limits."""
    if bands is not None:
        return 0.0, float(bands["good_avg_below_kn"])
    k = ratings.KMH_PER_KN
    gusts = cfg["gusts"]
    fraction = 1.0 if gusts["available"] else float(gusts["peak_margin_fraction"])
    return float(rule.min_value) / k, float(rule.max_value) * fraction / k


def _score(pref: str, avg: float, span: tuple) -> float:
    if pref == "high":
        return -avg
    if pref == "mid":
        return abs(avg - (span[0] + span[1]) / 2)
    return avg


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.astimezone(SGT).isoformat() if dt else None


def model_thunder_hours(details: dict, now_h: Optional[float]) -> list:
    """The hours from 09:00 to 16:00 (each meaning that hour to the next) that MET Norway marks as thundery, from the current hour
    on. now_h None means a day ahead, so every hour counts."""
    first = DAY_START if now_h is None else max(DAY_START, math.floor(now_h + 1e-9))
    return [h for h in range(first, DAY_END) if (details.get(h) or {}).get("sky") == "thunder"]


def _overlaps_thunder(start: float, end: float, thunder: dict) -> bool:
    return any(s["thundery"] and start < s["end_hour"] and end > s["start_hour"] for s in thunder.get("slots", []))


def model_wind(*, now: datetime, met: Optional[dict], fetched_at: Optional[datetime]) -> Optional[dict]:
    """MET Norway's wind for the hour nearest now, to head the Wind card when the model drives it. None when it cannot be
    trusted or does not cover the hour: no forecast, a forecast fetched more than 3 hours ago, a model run older than 12 hours,
    or a time outside the hours the outlook covers (09:00 to 17:00). The caller then keeps the stations, as always.

    It is a model value for an hour, never a reading, so it carries its hour. It is not blended between two hours: a blend
    would show a wind that no forecast hour says. Freshness is decided here, once, and the rating is then given a fresh reading."""
    if not met or not met.get("points"):
        return None
    now = now.astimezone(timezone.utc)
    local = now.astimezone(SGT)
    updated = met.get("model_updated_at")
    if fetched_at is None or now - fetched_at > MAX_FETCH_AGE or (updated is not None and now - updated > MAX_MODEL_AGE):
        return None
    hour = int(math.floor(local.hour + local.minute / 60 + local.second / 3600 + 0.5))
    if not DAY_START <= hour <= DAY_END:
        return None
    detail = hourly_values(met["points"], local.date()).get(hour)
    kn = detail.get("kn") if detail else None
    if isinstance(kn, bool) or not isinstance(kn, (int, float)) or not math.isfinite(kn) or kn < 0:
        return None
    deg = detail.get("from_deg")
    return {"hour": hour, "kn": round(kn, 1), "kmh": kn * ratings.KMH_PER_KN,
            "from_deg": round(deg) if isinstance(deg, (int, float)) and not isinstance(deg, bool) and math.isfinite(deg) else None,
            "model_updated_at": _iso(updated), "fetched_at": _iso(fetched_at)}


def best_window(values: dict, earliest: float, rule, bands, cfg: dict, pref: str) -> Optional[dict]:
    """The window the preference picks from every 2-hour window that starts on or after `earliest` and finishes by 17:00,
    rated with the same rule as everything else, whatever its band. None when no window can be made or rated."""
    span = _good_span_kn(rule, bands, cfg)
    k = ratings.KMH_PER_KN
    best = None
    n = int(round((LAST_START - earliest) / STEP_HOURS))
    for i in range(n + 1):
        s = earliest + i * STEP_HOURS
        st = window_stats(values, s)
        if st is None:
            continue
        r = ratings.rate_slot(kmh_low=st["min"] * k, kmh_high=st["max"] * k, average_kmh=st["avg"] * k,
                              text=WIND_ONLY_TEXT, rule=rule, cfg=cfg, bands=bands)
        if not r.get("rated"):
            continue
        key = (_score(pref, st["avg"], span), s)
        if best is None or key < best[0]:
            best = (key, s, st, r)
    if best is None:
        return None
    _, s, st, r = best
    return {"start_hour": s, "end_hour": s + WINDOW_HOURS, "start": _clock(s), "end": _clock(s + WINDOW_HOURS),
            "avg_kn": round(st["avg"], 1), "max_kn": round(st["max"], 1),
            "rating": {"band": r["band"], "label": r["label"], "reason": r["reason"]}}


def _model_now(kn_by_hour: dict, now_h: float) -> Optional[float]:
    h = math.floor(now_h + 1e-9)
    if h not in kn_by_hour:
        return None
    if abs(now_h - h) < 1e-9:
        return kn_by_hour[h]
    if h + 1 not in kn_by_hour:
        return None
    return kn_by_hour[h] + (kn_by_hour[h + 1] - kn_by_hour[h]) * (now_h - h)


def build_outlook(*, now: datetime, met: Optional[dict], fetched_at: Optional[datetime], thunder: Optional[dict],
                  nowcast: Optional[dict], rules, activity_slug: str, level: str, publish: bool,
                  measured_kn: Optional[float] = None, cfg: Optional[dict] = None,
                  compare_model_kn: Optional[float] = None, compare_model_hour: Optional[int] = None) -> dict:
    """The outlook block for the conditions payload. met is the output of met_hourly.parse_met.

    The wind part and the thunder part stand on their own. The wind part needs a model we trust, except once the last
    start time has passed, when "no window left today" is true whatever the model says. The thunder part comes from NEA,
    never from the model. Always returns a dict; {"available": False, "reason": ...} only when nothing at all can be shown."""
    now = now.astimezone(timezone.utc)
    local = now.astimezone(SGT)
    now_h = local.hour + local.minute / 60 + local.second / 3600
    earliest = max(DAY_START, math.ceil(now_h / STEP_HOURS - 1e-9) * STEP_HOURS)
    past_last = earliest > LAST_START + 1e-9

    # What the model can tell us, and why not if it cannot.
    problem, values, details, updated = None, {}, {}, None
    if not met or not met.get("points"):
        problem = "no_forecast"
    else:
        updated = met.get("model_updated_at")
        if fetched_at is None or now - fetched_at > MAX_FETCH_AGE or (updated is not None and now - updated > MAX_MODEL_AGE):
            problem = "stale"
        else:
            details = hourly_values(met["points"], local.date())
            values = {h: v["kn"] for h, v in details.items() if DAY_START <= h <= DAY_END}
            if not values:
                problem = "no_hours"
            elif any(h not in values for h in range(min(values), DAY_END + 1)):
                problem = "gaps"
    if problem:
        values, details = {}, {}                       # nothing is taken from a model we do not trust

    cfg = cfg if cfg is not None else ratings.load_config()
    ratings_on = cfg.get("status") in ("provisional", "reviewed") and not ratings.validate_config(cfg)
    rule = ratings._wind_rule(rules, activity_slug, level)
    bands = ratings.bands_for(cfg, activity_slug, level, getattr(rule, "craft", None)) if ratings_on else None
    pref = preference_for(level)

    # The wind part. With no model and time still to go there is no wind outlook at all (day is None). Once the last start
    # has passed there is one, with no hours, because "no window left today" does not depend on the model.
    window, reason, day = None, None, None
    if not problem or past_last:
        first_hour = min(values) if values else None
        day = {"date": local.date().isoformat(), "start_hour": DAY_START, "end_hour": DAY_END, "first_hour": first_hour,
               "now_hour": round(now_h, 2),
               "hours": [{"hour": h, "kn": round(values[h], 1) if h in values else None,
                          "from_deg": (round(details[h]["from_deg"]) if h in details and details[h]["from_deg"] is not None else None),
                          "sky": details[h].get("sky") if h in details and h < DAY_END else None}
                         for h in range(DAY_START, DAY_END + 1)]}
        if not publish:
            reason = "not_published"
        elif not ratings_on or rule is None:
            reason = "not_rated"
        elif past_last:
            reason = "none_left"
        else:
            window = best_window(values, earliest, rule, bands, cfg, pref)
            if window is None:
                reason = "no_window"
    else:
        reason = problem

    thunder = thunder if isinstance(thunder, dict) else {"known": False, "slots": []}
    thunder = dict(thunder, overlaps_window=bool(window and _overlaps_thunder(window["start_hour"], window["end_hour"], thunder)))
    thunder["model"] = ({"known": True, "hours": model_thunder_hours(details, now_h)} if not problem
                        else {"known": False, "hours": []})
    nowcast = nowcast if isinstance(nowcast, dict) else None

    # Nothing to show at all: say why, and let the page add nothing.
    if day is None and not thunder.get("known") and nowcast is None:
        return {"available": False, "reason": problem or "no_forecast"}

    # What the model says is compared with the stations. When the model heads the card, it is the very value the card shows
    # (the nearest hour's, with that hour), so the warning and the headline cannot disagree. Otherwise it is the model's
    # value for this minute, between two hours.
    compare = None
    shown = (isinstance(compare_model_kn, (int, float)) and not isinstance(compare_model_kn, bool) and math.isfinite(compare_model_kn)
             and isinstance(compare_model_hour, int) and not isinstance(compare_model_hour, bool))
    model_now = compare_model_kn if shown else _model_now(values, now_h)
    if model_now is not None and isinstance(measured_kn, (int, float)) and math.isfinite(measured_kn):
        gap = abs(model_now - measured_kn)
        compare = {"model_kn": round(model_now, 1), "measured_kn": round(measured_kn, 1), "gap_kn": round(gap, 1),
                   "differs": gap >= DIVERGE_KN}
        if shown:
            compare["model_hour"] = compare_model_hour

    return {
        "available": True,
        "generated_at": _iso(now),
        "now_hour": round(now_h, 2),
        "source": {"name": "MET Norway", "credit": "Weather data from MET Norway",
                   "model_updated_at": _iso(updated), "fetched_at": _iso(fetched_at) if met else None},
        "day": day,
        "window": window,
        "window_reason": reason,
        "preference": pref,
        "thunder": thunder,
        "next_2_hours": nowcast,
        "model_vs_measured": compare,
        "provisional_choices": PROVISIONAL_CHOICES,
    }
