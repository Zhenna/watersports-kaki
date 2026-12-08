"""
NEA's 2-hour weather forecast, for the area nearest a spot. Pure functions: no network, no database.

The feed (data.gov.sg v2, /two-hr-forecast, updated every 30 minutes) gives one weather word per named area,
for the next two hours. Checked against a saved sample: data.area_metadata[] holds each area's name and label point,
and data.items[] holds update_timestamp, valid_period {start, end, text} and forecasts[] {area, forecast}.

The area is chosen by distance from the spot to each area's label point, so nothing is hard-coded per spot. A spot
that is not near any area (more than MAX_AREA_KM) gets nothing, and so does a forecast whose two hours are over or that
was last updated too long ago. Both are treated as "no nowcast", never as "no thunder".
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

from services.conditions_service import SGT, haversine_km, parse_iso

MAX_AREA_KM = 8.0
MAX_AGE_MIN = 90          # NEA updates every 30 minutes. Older than this means the feed has stopped.


def _num(x) -> Optional[float]:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _first(d: dict, *names):
    for n in names:
        if n in d:
            return d[n]
    return None


def parse_two_hour(payload) -> Optional[dict]:
    """{"updated_at", "valid_start", "valid_end", "valid_text", "forecasts": {area: text}, "areas": [{name, lat, lng}]}
    from the latest item, or None if the response is not the shape we know."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return None
    items = [i for i in (data.get("items") if isinstance(data.get("items"), list) else []) if isinstance(i, dict)]
    meta = _first(data, "area_metadata", "areaMetadata")
    if not items or not isinstance(meta, list):
        return None
    latest = max(items, key=lambda i: str(_first(i, "update_timestamp", "updateTimestamp", "timestamp") or ""))
    valid = _first(latest, "valid_period", "validPeriod")
    valid = valid if isinstance(valid, dict) else {}
    forecasts = {}
    for f in latest.get("forecasts") if isinstance(latest.get("forecasts"), list) else []:
        if isinstance(f, dict) and isinstance(f.get("area"), str) and isinstance(f.get("forecast"), str) and f["forecast"].strip():
            forecasts[f["area"]] = f["forecast"].strip()
    areas = []
    for a in meta:
        loc = _first(a, "label_location", "labelLocation") if isinstance(a, dict) else None
        if isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(loc, dict):
            lat, lng = _num(loc.get("latitude")), _num(loc.get("longitude"))
            if lat is not None and lng is not None:
                areas.append({"name": a["name"], "lat": lat, "lng": lng})
    if not forecasts or not areas:
        return None
    return {
        "updated_at": _first(latest, "update_timestamp", "updateTimestamp"),
        "valid_start": valid.get("start"), "valid_end": valid.get("end"), "valid_text": valid.get("text"),
        "forecasts": forecasts, "areas": areas,
    }


def nearest_area(areas, lat: float, lng: float, max_km: float = MAX_AREA_KM) -> Optional[dict]:
    """The area whose label point is closest to the spot, with its distance, or None if none is near enough."""
    best = None
    for a in areas or []:
        d = haversine_km(lat, lng, a["lat"], a["lng"])
        if best is None or d < best[0]:
            best = (d, a)
    if best is None or best[0] > max_km:
        return None
    return {"name": best[1]["name"], "km": best[0]}


def _sgt(iso) -> Optional[str]:
    dt = parse_iso(iso)
    return dt.astimezone(SGT).isoformat() if dt else None


def nowcast_for_spot(parsed: Optional[dict], lat: float, lng: float, now: Optional[datetime] = None) -> Optional[dict]:
    """What NEA expects over the next two hours near the spot, or None.

    {"area", "area_km", "text", "thundery", "valid_from", "valid_to", "valid_text", "updated_at"} (times in Singapore time).
    None when there is no parsed feed, no area near the spot, no word for that area, the two hours are over, or the
    feed has not been updated for 90 minutes.
    """
    if not parsed:
        return None
    now = now or datetime.now(timezone.utc)
    area = nearest_area(parsed["areas"], lat, lng)
    if area is None:
        return None
    text = parsed["forecasts"].get(area["name"])
    end, updated = parse_iso(parsed.get("valid_end")), parse_iso(parsed.get("updated_at"))
    if not text or end is None or updated is None:
        return None
    if now >= end or (now - updated).total_seconds() / 60 > MAX_AGE_MIN:
        return None
    return {
        "area": area["name"], "area_km": round(area["km"], 1), "text": text, "thundery": "thunder" in text.lower(),
        "valid_from": _sgt(parsed.get("valid_start")), "valid_to": _sgt(parsed.get("valid_end")),
        "valid_text": parsed.get("valid_text"), "updated_at": _sgt(parsed.get("updated_at")),
    }
