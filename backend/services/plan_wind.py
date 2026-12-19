"""
MET Norway's wind on the Plan ahead days. Pure functions: no network, no database, no clock of its own.

NEA's 4-day outlook gives one wind range for the whole island and the whole day. MET Norway's model gives a value for the
spot, hourly for about the next 2.5 days and then only every 6 hours. This puts that in the days of the plan-ahead forecast,
for days AFTER today (today is Right now's job), in one of two shapes:

  hourly       every hour from 09:00 to 17:00 is there. The morning card gets the model's range over 09:00 to 12:00, the
               afternoon card over 12:00 to 17:00, each rated from its own average. The day also gets the same outlook block
               as Right now (the line and the strongest 2-hour window), under the cards.
  six_hourly   the model has only its 6-hourly values (about 08:00 and 14:00 Singapore time). Each card gets the one value
               nearest the middle of its hours, shown as a single figure for the time given, not a range, and no bar.

A day the model cannot cover keeps NEA's range, as it always was. Nothing the model gives is blended or invented: a missing
hour, an old forecast or a value that is not a number means no model wind for that day.

The rating is the same rule as every other rating (ratings.rate_slot). Weather text, and so thunder, still comes from NEA and
still decides first, exactly as it does for the NEA numbers. Nothing here runs unless the caller turns it on.
"""
from __future__ import annotations

import copy
import logging
import math
from datetime import datetime, timezone
from typing import Optional

from services import ratings
from services.conditions_service import SGT
from services.met_hourly import hourly_values
from services.outlook import (
    DAY_END, DAY_START, MAX_FETCH_AGE, MAX_MODEL_AGE, PROVISIONAL_CHOICES, best_window, preference_for, window_stats,
)

log = logging.getLogger(__name__)

# The part of each card's time that the model's hourly outlook covers, and the hour that stands for the card on a 6-hourly day.
COVERED = {"AM": (DAY_START, 12), "PM": (12, DAY_END)}
STANDS_FOR = {"AM": 9, "PM": 15}
CREDIT = "Weather data from MET Norway"


def _kn(x) -> Optional[float]:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0 else None


def trusted(met: Optional[dict], fetched_at: Optional[datetime], now: datetime) -> bool:
    """The same freshness as the Right now outlook: fetched within 3 hours, model run under 12 hours old."""
    if not met or not met.get("points") or fetched_at is None:
        return False
    now = now.astimezone(timezone.utc)
    updated = met.get("model_updated_at")
    return not (now - fetched_at > MAX_FETCH_AGE or (updated is not None and now - updated > MAX_MODEL_AGE))


def _direction(detail) -> Optional[float]:
    d = detail.get("from_deg") if isinstance(detail, dict) else None
    return d if isinstance(d, (int, float)) and not isinstance(d, bool) and math.isfinite(d) else None


def model_for_day(details: dict) -> Optional[dict]:
    """details is hourly_values(points, date): {hour: {"kn", "from_deg"}}. The hourly shape when every hour 09:00 to 17:00
    is there, else the 6-hourly shape when at least one card has a value, else None."""
    clean = {h: _kn(v.get("kn")) for h, v in details.items() if isinstance(v, dict) and isinstance(h, int)}
    clean = {h: kn for h, kn in clean.items() if kn is not None}
    if all(h in clean for h in range(DAY_START, DAY_END + 1)):
        kn = {h: clean[h] for h in range(DAY_START, DAY_END + 1)}
        slots = {}
        for key, (a, b) in COVERED.items():
            st = window_stats(kn, float(a), float(b - a))
            slots[key] = {"kn_low": st["min"], "kn_high": st["max"], "kn_avg": st["avg"], "from_hour": a, "to_hour": b}
        sky = {h: (details.get(h) or {}).get("sky") for h in kn}
        return {"kind": "hourly", "kn": kn, "deg": {h: _direction(details.get(h)) for h in kn}, "sky": sky, "slots": slots}
    slots = {}
    for key, (a, b) in COVERED.items():
        # one value for a card: the model's own point nearest the middle of the hours it covers, inside the card's own time
        lo, hi = (6, 12) if key == "AM" else (12, 18)
        near = sorted((h for h in clean if lo <= h < hi), key=lambda h: (abs(h - STANDS_FOR[key]), h))
        if near:
            h = near[0]
            slots[key] = {"kn_low": clean[h], "kn_high": clean[h], "kn_avg": clean[h], "at": h}
    return {"kind": "six_hourly", "slots": slots} if slots else None


def _slot_wind(kind: str, s: dict) -> dict:
    out = {"source": "model", "kind": kind, "knots_low": round(s["kn_low"], 1), "knots_high": round(s["kn_high"], 1)}
    if kind == "hourly":
        out.update(from_hour=s["from_hour"], to_hour=s["to_hour"])
    else:
        out["at"] = s["at"]
    return out


def _advises_against(day: dict) -> bool:
    flags = (day.get("guidance") or {}).get("flags") if isinstance(day.get("guidance"), dict) else None
    return any(isinstance(f, dict) and f.get("severity") in ("advise_against", "hazard") for f in flags or [])


def _outlook_block(day: dict, m: dict, window: Optional[dict], reason: Optional[str], pref: str, updated, fetched) -> dict:
    """The block the page's outlook code already understands, for a day in the future: no 'now', no thunder of its own."""
    return {
        "available": True, "generated_at": None, "now_hour": None,
        "source": {"name": "MET Norway", "credit": CREDIT, "model_updated_at": updated, "fetched_at": fetched},
        "day": {"date": day["date"], "start_hour": DAY_START, "end_hour": DAY_END, "first_hour": DAY_START, "now_hour": None,
                "hours": [{"hour": h, "kn": round(m["kn"][h], 1),
                           "from_deg": round(m["deg"][h]) if m["deg"][h] is not None else None,
                           "sky": m.get("sky", {}).get(h) if h < DAY_END else None} for h in range(DAY_START, DAY_END + 1)]},
        "window": window, "window_reason": reason, "preference": pref,
        "thunder": {"known": False, "slots": [], "overlaps_window": False}, "next_2_hours": None, "model_vs_measured": None,
        "provisional_choices": PROVISIONAL_CHOICES,
    }


def add_model_wind_to_forecast(payload, met, fetched_at, now, rules, activity_slug, level, wind_dependent, publish,
                               cfg=None) -> int:
    """Adds the model's wind to each plan-ahead day after today, in place. Returns how many days it changed.

    Per day: slots[AM|PM]["wind"] (the card's wind row), day["model"] (what it is, with the hourly outlook block under
    day["model"]["outlook"] when there is a window to show), and, where the day already carries a rating, the AM and PM
    ratings made again from the model's wind. Nothing is added for a wind-independent activity, for an old or missing
    forecast, or for a day the model does not cover. It never raises: if anything is unexpected the payload is left as it was."""
    changed = 0
    if not wind_dependent or not isinstance(payload, dict) or not isinstance(payload.get("days"), list):
        return 0
    backup = copy.deepcopy(payload["days"])
    try:
        if not trusted(met, fetched_at, now):
            return 0
        cfg = cfg if cfg is not None else ratings.load_config()
        ratings_on = cfg.get("status") in ("provisional", "reviewed") and not ratings.validate_config(cfg)
        rule = ratings._wind_rule(rules, activity_slug, level)
        bands = ratings.bands_for(cfg, activity_slug, level, getattr(rule, "craft", None)) if ratings_on else None
        k = ratings.KMH_PER_KN
        today = now.astimezone(SGT).date()
        updated = met.get("model_updated_at")
        updated_iso = updated.astimezone(SGT).isoformat() if updated else None
        fetched_iso = fetched_at.astimezone(SGT).isoformat()
        for day in payload["days"]:
            if not isinstance(day, dict) or not isinstance(day.get("date"), str):
                continue
            try:
                d = datetime.strptime(day["date"], "%Y-%m-%d").date()
            except ValueError:
                continue
            if d <= today:
                continue
            m = model_for_day(hourly_values(met["points"], d))
            if m is None:
                continue
            slots_in = day.get("slots") if isinstance(day.get("slots"), dict) else {}
            for key, s in m["slots"].items():
                if isinstance(slots_in.get(key), dict):
                    slots_in[key]["wind"] = _slot_wind(m["kind"], s)
            day["model"] = {"kind": m["kind"], "credit": CREDIT, "model_updated_at": updated_iso, "fetched_at": fetched_iso,
                            "outlook": None}
            if ratings_on and publish and isinstance(day.get("rating"), dict) and isinstance(day["rating"].get("slots"), dict):
                for key, s in m["slots"].items():
                    text = (slots_in.get(key) or {}).get("text") if isinstance(slots_in.get(key), dict) else None
                    day["rating"]["slots"][key] = ratings.rate_slot(
                        kmh_low=s["kn_low"] * k, kmh_high=s["kn_high"] * k, average_kmh=s["kn_avg"] * k,
                        text=text or day.get("weather"), rule=rule, cfg=cfg, stale=bool(day.get("stale")),
                        advises_against=_advises_against(day), bands=bands)
                rs = day["rating"]["slots"]
                day["rating"]["day"] = ratings.rate_day(rs["AM"], rs["PM"])
            if m["kind"] == "hourly" and ratings_on and publish and rule is not None:
                window = best_window(m["kn"], float(DAY_START), rule, bands, cfg, preference_for(level))
                day["model"]["outlook"] = _outlook_block(day, m, window, None if window else "no_window",
                                                         preference_for(level), updated_iso, fetched_iso)
            changed += 1
    except Exception:       # the model's wind must never break the plan-ahead forecast
        log.warning("could not add the model's wind to the forecast", exc_info=True)
        payload["days"][:] = backup                      # every day exactly as it was
        return 0
    return changed
