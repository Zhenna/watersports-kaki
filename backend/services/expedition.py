"""
Expedition settings for a sport at a spot (spot_activities.config.expedition), cleaned before they go to the page,
and the rating of an expedition window for each forecast day. Pure, so it is unit-testable.

The settings are data, so a route, its start times or its closing hours can change without a deploy:

  routes             one or more routes. Each has a slug, a name, distance_km, window_hours (a planning figure that
                     depends on the group's pace), min_paddlers, min_level (the lowest skill level offered it), a status
                     (pending_operator_verification or verified), a geometry (illustrative or verified), and optionally
                     legs, each with a label, a name and a heading_deg. Legs are left out if any one of them is invalid,
                     because a wrong heading would give a wrong head, tail or cross wind. sea_bearing_deg, when present, is
                     the compass bearing the route's picture is turned to (the sea's bearing at the launch), so the picture
                     agrees with the launch's shore data. Leg headings are true bearings in that same frame.
  start              earliest, latest, step and default, in hours. The slider needs them on a grid, so anything that
                     does not line up means no expedition is offered at all.
  closing_hours      the closing times we know of, in hours. Only used for a plain warning, never to rate anything.
  morning_ends_hour  when the forecast's morning ends (default 12). A window touches the morning if it starts before
                     this, and the afternoon if it ends after it.
  operator_note      optional. What the operator at this location asks of a group before renting for an expedition,
                     in plain words, shown under "Before you go". The location and the operator are separate things, so
                     this names the operator. Dropped if it is not text or is longer than MAX_OPERATOR_NOTE.

clean_expedition fails closed: anything unusable becomes None (no expedition), never a guess.

The tide for the window: for each forecast day, the tide's direction and an estimated height at every time the start
slider can mean, and at the matching return times. It reuses the tide card's estimate (a smooth curve between NEA's
highs and lows, services/tide_table.py), so there is no new source. Times the table does not bracket are left out, and
the page then says nothing for them.

The rating: a window is rated from the slots the forecast already rated (services/ratings.py). A window that touches
both halves of the day takes the WORSE of the two, because thunder in either half is a reason not to go. An open-water
crossing is never better than Marginal, until waves and currents are assessed (condition_ratings.json, "expedition").
"""
from __future__ import annotations

import logging
import math
import re
from typing import Optional

log = logging.getLogger(__name__)

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
STATUSES = ("pending_operator_verification", "verified")
GEOMETRIES = ("illustrative", "verified")
STEPS = (0.25, 0.5, 1.0)
MAX_ROUTES = 5
MAX_LEGS = 8
MAX_OPERATOR_NOTE = 400
_ORDER = {"good": 0, "marginal": 1, "not_suitable": 2}      # lower is better. Matches services/ratings.py.


def _num(x) -> Optional[float]:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _text(x, longest: int) -> Optional[str]:
    if not isinstance(x, str):
        return None
    t = " ".join(x.split())
    return t if 1 <= len(t) <= longest and not any(ord(c) < 32 for c in t) else None


def _clean_legs(raw) -> Optional[list]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_LEGS:
        return None
    out = []
    for leg in raw:
        if not isinstance(leg, dict):
            return None
        label, name, heading = _text(leg.get("label"), 12), _text(leg.get("name"), 40), _num(leg.get("heading_deg"))
        if label is None or name is None or heading is None or not 0 <= heading < 360:
            return None
        out.append({"label": label, "name": name, "heading_deg": heading})
    return out


def _clean_route(raw, keys: tuple) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    slug = raw.get("slug")
    if not (isinstance(slug, str) and len(slug) <= 60 and SLUG_RE.match(slug)):
        return None
    name, dist, hours = _text(raw.get("name"), 80), _num(raw.get("distance_km")), _num(raw.get("window_hours"))
    paddlers, min_level = raw.get("min_paddlers"), raw.get("min_level")
    if name is None or dist is None or not 0 < dist <= 200:
        return None
    if hours is None or not 1 <= hours <= 12:
        return None
    if not (isinstance(paddlers, int) and not isinstance(paddlers, bool) and 1 <= paddlers <= 20):
        return None
    if not (isinstance(min_level, str) and min_level in keys):
        return None
    out = {
        "slug": slug, "name": name, "distance_km": dist, "window_hours": hours, "min_paddlers": paddlers,
        "min_level": min_level,
        "status": raw.get("status") if raw.get("status") in STATUSES else "pending_operator_verification",
        "geometry": raw.get("geometry") if raw.get("geometry") in GEOMETRIES else "illustrative",
    }
    legs = _clean_legs(raw.get("legs"))
    if legs:
        out["legs"] = legs
    sea = _num(raw.get("sea_bearing_deg"))
    if sea is not None and 0 <= sea < 360:
        out["sea_bearing_deg"] = sea
    return out


def _clean_start(raw) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    earliest, latest, step, default = (_num(raw.get(k)) for k in ("earliest", "latest", "step", "default"))
    if None in (earliest, latest, step, default) or step not in STEPS:
        return None
    if not 0 <= earliest < latest <= 24 or not earliest <= default <= latest:
        return None
    on_grid = lambda x: abs(((x - earliest) / step) - round((x - earliest) / step)) < 1e-9
    if not (on_grid(latest) and on_grid(default)):
        return None
    return {"earliest": earliest, "latest": latest, "step": step, "default": default}


def _clean_closing(raw) -> list:
    if not isinstance(raw, list) or len(raw) > 3:
        return []
    vals = [_num(x) for x in raw]
    if any(v is None or not 0 < v <= 24 for v in vals):
        return []
    return sorted(set(vals))


def clean_expedition(raw, level_keys) -> Optional[dict]:
    """The expedition settings as the page may see them, or None when there is nothing usable to offer."""
    if not isinstance(raw, dict) or not isinstance(raw.get("routes"), list):
        return None
    keys = tuple(level_keys or ())
    routes, seen = [], set()
    for item in raw["routes"][:MAX_ROUTES]:
        route = _clean_route(item, keys)
        if route and route["slug"] not in seen:
            routes.append(route)
            seen.add(route["slug"])
    start = _clean_start(raw.get("start"))
    if not routes or start is None:
        return None
    ends = _num(raw.get("morning_ends_hour"))
    out = {
        "routes": routes, "start": start, "closing_hours": _clean_closing(raw.get("closing_hours")),
        "morning_ends_hour": ends if ends is not None and 6 <= ends <= 18 else 12.0,
    }
    note = _text(raw.get("operator_note"), MAX_OPERATOR_NOTE)
    if note:
        out["operator_note"] = note
    return out


def routes_for_level(expedition, level_keys, level) -> list:
    """The routes this skill level is offered: those whose minimum level is this one or lower."""
    keys = list(level_keys or [])
    if not isinstance(expedition, dict) or level not in keys:
        return []
    return [r for r in expedition.get("routes", []) if r.get("min_level") in keys and keys.index(r["min_level"]) <= keys.index(level)]


# ---------- rating ----------
def _not_rated(reason) -> dict:
    return {"band": None, "label": None, "reason": None, "rated": False, "not_rated_reason": reason or "Forecast missing",
            "capped_from": None}


def _worse(am: dict, pm: dict) -> dict:
    for s in (am, pm):
        if not isinstance(s, dict) or not s.get("rated") or s.get("band") not in _ORDER:
            return _not_rated(s.get("not_rated_reason") if isinstance(s, dict) else None)
    worst = max((am, pm), key=lambda s: _ORDER[s["band"]])          # on a tie, the morning
    other = pm if worst is am else am
    reason = worst.get("reason")
    if not reason and other["band"] == worst["band"]:
        reason = other.get("reason")
    return {**worst, "reason": reason, "capped_from": None}


def _only(slot: dict) -> dict:
    if not isinstance(slot, dict) or not slot.get("rated") or slot.get("band") not in _ORDER:
        return _not_rated(slot.get("not_rated_reason") if isinstance(slot, dict) else None)
    return {**slot, "capped_from": None}


def _cap(window: dict, cfg: dict) -> dict:
    """An open-water crossing is never better than Marginal, until waves and currents are assessed."""
    rule = cfg["expedition"]
    if rule["cap_at_marginal"] and window.get("rated") and window.get("band") == "good":
        return {**window, "band": "marginal", "label": cfg["labels"]["marginal"], "reason": rule["cap_reason"], "capped_from": "good"}
    return window


def expedition_windows(slots: dict, cfg: dict) -> dict:
    """The band for a window that touches the morning only (am), both halves (am_pm) or the afternoon only (pm)."""
    am, pm = (slots or {}).get("AM"), (slots or {}).get("PM")
    return {"am": _cap(_only(am), cfg), "am_pm": _cap(_worse(am, pm), cfg), "pm": _cap(_only(pm), cfg)}


NEAR_MINUTES = 45      # "near low" or "near high" when an extreme is this close, before or after


def _clock(hours: float) -> str:
    m = int(round(hours * 60))
    return f"{m // 60:02d}:{m % 60:02d}"


def grid_hours(start: dict, window_hours: float) -> list:
    """Every launch time the slider offers and every return time that follows, on the slider's step, before midnight."""
    n = int(round((start["latest"] + window_hours - start["earliest"]) / start["step"]))
    return [h for h in (round(start["earliest"] + i * start["step"], 4) for i in range(n + 1)) if h < 24]


def tide_point(extremes, at) -> Optional[dict]:
    """The tide at one moment: its direction, an estimated height in metres above Chart Datum, and whether it is near
    a low or a high. None when the table does not bracket that moment."""
    from services.tide_table import tide_now
    state = tide_now(extremes, at)
    if state is None:
        return None
    since = (at - state["previous"].at).total_seconds() / 60
    if state["minutes_to_next"] <= NEAR_MINUTES:
        near = state["next"].kind
    elif since <= NEAR_MINUTES:
        near = state["previous"].kind
    else:
        near = None
    return {"state": state["state"], "height_m": state["height_estimate_m"], "near": near}


def add_expedition_tide_to_forecast(payload, expedition, level_keys, level, table) -> None:
    """Adds day["expedition_tide"] = {"HH:MM": {state, height_m, near}} to each forecast day, in place, for the times the
    slider and its returns can mean. Nothing is added when there are no routes for the level or no usable tide table.
    It never raises."""
    try:
        routes = routes_for_level(expedition, level_keys, level)
        if not routes or not isinstance(payload, dict) or not isinstance(payload.get("days"), list):
            return
        if not isinstance(table, dict) or not table.get("extremes"):
            return
        from datetime import date, datetime, timedelta
        from services.tide_table import SGT
        times = grid_hours(expedition["start"], max(r["window_hours"] for r in routes))
        for day in payload["days"]:
            if not isinstance(day, dict) or not isinstance(day.get("date"), str):
                continue
            try:
                d = date.fromisoformat(day["date"])
            except ValueError:
                continue
            base = datetime(d.year, d.month, d.day, tzinfo=SGT)
            points = {}
            for h in times:
                point = tide_point(table["extremes"], base + timedelta(hours=h))
                if point:
                    points[_clock(h)] = point
            if points:
                day["expedition_tide"] = points
    except Exception:       # a tide problem must never break the forecast
        log.warning("could not add expedition tide to the forecast", exc_info=True)
        for day in (payload.get("days") if isinstance(payload, dict) and isinstance(payload.get("days"), list) else []):
            if isinstance(day, dict):
                day.pop("expedition_tide", None)


def add_expedition_to_forecast(payload, expedition, level_keys, level, cfg=None) -> None:
    """Adds day["expedition"] = {am, am_pm, pm} to each forecast day that was rated, and payload["expedition"] with when
    the morning ends, in place. Nothing is added when there are no usable settings, when the level is not offered any
    route, when ratings are off, or when the config does not carry the expedition rule. It never raises."""
    try:
        if not routes_for_level(expedition, level_keys, level):
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("days"), list):
            return
        from services.ratings import load_config, validate_config
        cfg = cfg if cfg is not None else load_config()
        if cfg.get("status") not in ("provisional", "reviewed") or validate_config(cfg) or not isinstance(cfg.get("expedition"), dict):
            return
        added = False
        for day in payload["days"]:
            slots = ((day.get("rating") or {}).get("slots")) if isinstance(day, dict) else None
            if isinstance(slots, dict) and "AM" in slots and "PM" in slots:
                day["expedition"] = expedition_windows(slots, cfg)
                added = True
        if added:
            payload["expedition"] = {"morning_ends_hour": expedition["morning_ends_hour"]}
    except Exception:       # an expedition problem must never break the forecast
        log.warning("could not add expedition windows to the forecast", exc_info=True)
        for day in (payload.get("days") if isinstance(payload, dict) and isinstance(payload.get("days"), list) else []):
            if isinstance(day, dict):
                day.pop("expedition", None)
        if isinstance(payload, dict):
            payload.pop("expedition", None)
