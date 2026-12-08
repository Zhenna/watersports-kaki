"""
The glue between the conditions route and the outlook. Kept out of the route so it can be tested without a database.

Everything here is behind one switch (WSK_HOURLY_OUTLOOK, off by default). With the switch off, fetch_feeds returns None
without calling anything, add_outlook does nothing, log_entries is empty, and the payload is byte for byte what it was.

Nothing here can break the Right now page: a feed that fails gives "no outlook", never an error.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from services import forecast, met_hourly, nea_nowcast, outlook

log = logging.getLogger(__name__)


def enabled(settings_obj) -> bool:
    return bool(getattr(settings_obj, "WSK_HOURLY_OUTLOOK", False))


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
                level: str, wind_dependent: bool, publish: bool, now: Optional[datetime] = None) -> None:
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
            rules=rules, activity_slug=activity_slug, level=level, publish=publish, measured_kn=measured_knots(payload))
    except Exception:
        log.warning("could not build the outlook", exc_info=True)
        payload["outlook"] = {"available": False, "reason": "error"}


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
