"""
The glue between the conditions route and the outlook. Kept out of the route so it can be tested without a database.

Everything here is behind one switch (WSK_HOURLY_OUTLOOK, off by default). With the switch off, fetch_feeds returns None
without calling anything, add_outlook does nothing, log_entries is empty, and the payload is byte for byte what it was.

Nothing here can break the Right now page: a feed that fails gives "no outlook", never an error.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

from services import forecast, met_hourly, nea_nowcast, outlook, plan_wind
from services.conditions_rules import WIND_STALE_MIN, WindReading

log = logging.getLogger(__name__)


def enabled(settings_obj) -> bool:
    return bool(getattr(settings_obj, "WSK_HOURLY_OUTLOOK", False))


def model_drives_wind(settings_obj) -> bool:
    """True only with the outlook on AND WSK_WIND_SOURCE set to "model". Anything else keeps the stations, as always."""
    return enabled(settings_obj) and str(getattr(settings_obj, "WSK_WIND_SOURCE", "stations") or "").strip().lower() == "model"


def model_wind_from_feeds(feeds: Optional[dict], now: Optional[datetime] = None) -> Optional[dict]:
    """MET Norway's wind for the nearest hour, from the feeds already fetched, or None. Never raises."""
    if feeds is None:
        return None
    try:
        met_result = feeds.get("met")
        if not met_result:
            return None
        return outlook.model_wind(now=now or datetime.now(timezone.utc), met=met_hourly.parse_met(met_result["raw"]),
                                  fetched_at=met_result["fetched_at"])
    except Exception:
        log.warning("could not read the model's wind", exc_info=True)
        return None


def observation_with_model(obs, model: Optional[dict]):
    """The observation the RATING uses when the model drives the wind: the model's speed in place of the stations'. The
    direction stays the stations', and the stations still stand in the payload as facts. With no model, or with no stations
    reporting (none, or none fresh), the observation is returned as it was, so the card behaves exactly as it does today and a
    station outage is never covered up by the model.
    The model's freshness was decided in outlook.model_wind, so the rating is given a reading of age 0, not the distance
    from now to the forecast hour (which can be 30 minutes, and the rating fails closed after 15)."""
    if not model or obs is None or obs.wind_kmh is None:
        return obs
    if obs.wind_age_min is None or obs.wind_age_min > WIND_STALE_MIN:
        return obs                                       # the stations are not reporting: the model does not cover for them
    return replace(obs, wind_kmh=model["kmh"], wind_readings=[WindReading(kmh=model["kmh"])], wind_age_min=0.0)


def add_model_wind(payload: dict, model: Optional[dict]) -> bool:
    """Puts the model's value in payload["observations"]["wind"]["model"], beside the stations' readings, and says it heads
    the card. Does nothing without a model or without a station wind block. Returns whether it did."""
    wind = (payload.get("observations") or {}).get("wind") if isinstance(payload, dict) else None
    if not model or not isinstance(wind, dict):
        return False
    wind["model"] = {"knots": model["kn"], "kmh": round(model["kmh"], 1), "hour": model["hour"], "from_deg": model["from_deg"],
                     "model_updated_at": model["model_updated_at"], "fetched_at": model["fetched_at"]}
    wind["source"] = "model"
    return True


async def fetch_feeds(on: bool, lat: float, lng: float, *, met_cache, forecast_cache, met_feed, get_24h, get_two_hour) -> Optional[dict]:
    """The three feeds the outlook needs, fetched together, or None when the switch is off or anything unexpected happens."""
    if not on:
        return None
    try:
        (met, met_info), (h24, h24_info), (two, two_info) = await asyncio.gather(
            met_cache.get(f"met:{lat:.4f},{lng:.4f}", lambda: met_feed.get(lat, lng)),
            forecast_cache.get("twenty-four-hr-forecast", get_24h),
            forecast_cache.get("two-hour-forecast", get_two_hour),
        )
    except Exception:
        log.warning("could not fetch the outlook feeds", exc_info=True)
        return None
    return {"met": met, "met_info": met_info, "h24": h24, "h24_info": h24_info, "two": two, "two_info": two_info}


async def fetch_met(on: bool, lat: float, lng: float, *, met_cache, met_feed) -> Optional[dict]:
    """MET Norway's forecast alone, for the plan-ahead days, or None when it is off or anything goes wrong. The same cached
    answer the Right now outlook uses, so asking for both costs one request. Never raises."""
    if not on:
        return None
    try:
        met, info = await met_cache.get(f"met:{lat:.4f},{lng:.4f}", lambda: met_feed.get(lat, lng))
    except Exception:
        log.warning("could not fetch the model forecast", exc_info=True)
        return None
    return {"met": met, "info": info}


def add_model_wind_to_forecast(payload: dict, fetched: Optional[dict], *, rules, activity_slug: str, level: str,
                               wind_dependent: bool, publish: bool, now: Optional[datetime] = None) -> int:
    """The model's wind in each plan-ahead day after today (see services.plan_wind). Does nothing when fetched is None, which
    is what it is when the setting is off, so the forecast is then exactly what it was. Never raises."""
    if not fetched or not fetched.get("met"):
        return 0
    try:
        met = met_hourly.parse_met(fetched["met"]["raw"])
        return plan_wind.add_model_wind_to_forecast(
            payload, met, fetched["met"]["fetched_at"], now or datetime.now(timezone.utc), rules, activity_slug, level,
            wind_dependent, publish)
    except Exception:
        log.warning("could not add the model's wind to the forecast", exc_info=True)
        return 0


def measured_knots(payload: dict) -> Optional[float]:
    """The wind measured now, in knots: the mean of the nearby stations' readings, unless the reading is stale or missing."""
    try:
        wind = (payload.get("observations") or {}).get("wind")
        if not wind or wind.get("stale"):
            return None
        vals = [r["knots"] for r in wind.get("readings") or [] if isinstance(r.get("knots"), (int, float))]
        return sum(vals) / len(vals) if vals else None
    except Exception:
        return None


def add_outlook(payload: dict, feeds: Optional[dict], *, lat: float, lng: float, region: Optional[str], rules, activity_slug: str,
                level: str, wind_dependent: bool, publish: bool, now: Optional[datetime] = None,
                model: Optional[dict] = None) -> None:
    """Adds payload["outlook"] in place. Does nothing when the switch is off (feeds is None) or the activity does not
    depend on wind. Never raises."""
    if feeds is None or not wind_dependent:
        return
    now = now or datetime.now(timezone.utc)
    try:
        met_result = feeds.get("met")
        met = met_hourly.parse_met(met_result["raw"]) if met_result else None
        h24 = forecast.parse_24h(feeds["h24"]) if feeds.get("h24") else None
        two = nea_nowcast.parse_two_hour(feeds["two"]) if feeds.get("two") else None
        payload["outlook"] = outlook.build_outlook(
            now=now, met=met, fetched_at=met_result["fetched_at"] if met_result else None,
            thunder=forecast.today_thunder(h24, region, now), nowcast=nea_nowcast.nowcast_for_spot(two, lat, lng, now),
            rules=rules, activity_slug=activity_slug, level=level, publish=publish, measured_kn=measured_knots(payload),
            compare_model_kn=model["kn"] if model else None, compare_model_hour=model["hour"] if model else None)
    except Exception:
        log.warning("could not build the outlook", exc_info=True)
        payload["outlook"] = {"available": False, "reason": "error"}


def met_log_entries(fetched: Optional[dict]) -> list:
    """The fetch-log row for a request to MET that really went out for the plan-ahead forecast (none for a kept answer)."""
    if not fetched:
        return []
    met, info = fetched.get("met"), fetched.get("info") or {}
    waiting = met_hourly.BACKOFF_MESSAGE in (info.get("error") or "")
    if info.get("cached") or waiting or not (met is None or met.get("requested")):
        return []
    return [{"source": "met", "feed": "locationforecast", "ok": info.get("ok"), "error": info.get("error"),
             "duration_ms": info.get("duration_ms")}]


def log_entries(feeds: Optional[dict]) -> list:
    """Fetch-log rows for the feeds that were really asked for just now. MET is logged only when a request really went out
    (not when its kept answer was reused, and not while it is waiting after a failure)."""
    if feeds is None:
        return []
    out = []
    met, info = feeds.get("met"), feeds["met_info"]
    waiting = met_hourly.BACKOFF_MESSAGE in (info.get("error") or "")
    if not info["cached"] and not waiting and (met is None or met.get("requested")):
        out.append({"source": "met", "feed": "locationforecast", "ok": info["ok"], "error": info["error"],
                    "duration_ms": info["duration_ms"]})
    for feed, raw, parse, key in (("twenty-four-hr-forecast", feeds.get("h24"), forecast.parse_24h, "h24_info"),
                                  ("two-hr-forecast", feeds.get("two"), nea_nowcast.parse_two_hour, "two_info")):
        i = feeds[key]
        if i["cached"]:
            continue
        ok = i["ok"] and (raw is None or parse(raw) is not None)
        out.append({"source": "nea", "feed": feed, "ok": ok, "error": i["error"] or (None if ok else "response shape not recognised"),
                    "duration_ms": i["duration_ms"]})
    return out
