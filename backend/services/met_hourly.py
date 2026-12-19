"""
Hourly wind from MET Norway (Locationforecast 2.0, compact). Pure parsing, plus one small fetcher.

What the real response looks like (checked against a saved sample for Pasir Ris):
  - a GeoJSON Feature. properties.meta.updated_at is when the model run was made, and
    properties.meta.units.wind_speed is "m/s".
  - properties.timeseries is a list of {time (UTC, "...Z"), data.instant.details.{wind_speed, wind_from_direction}}.
  - it starts at the CURRENT hour, so there are no values for hours already gone.
  - hourly for about the first 2.7 days, then every 6 hours. There are no gusts for Singapore.
  - an hourly point also has data.next_1_hours.summary.symbol_code, the weather for that hour ("rainshowersandthunder_day",
    "lightrain", "cloudy" ...). Only two things are taken from it: thunder, and rain of any kind (called showers).

Rules this module follows (MET Norway terms of service):
  - an identifying User-Agent on every request, with a way to contact us,
  - coordinates with at most 4 decimals,
  - never repeat a request before the Expires time MET sent, and use If-Modified-Since afterwards,
  - the response is kept per spot, so any number of visitors cost one request per spot per Expires period.

Anything unexpected becomes "no forecast" and never a guess: the parser returns None, the fetcher raises.
Data from MET Norway is licensed CC BY 4.0, so the page must say "Weather data from MET Norway".
"""
from __future__ import annotations

import asyncio
import logging
import math
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Awaitable, Callable, Optional

log = logging.getLogger(__name__)

SGT = timezone(timedelta(hours=8))
MS_TO_KN = 1.943844                      # metres per second to knots
DEFAULT_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
DEFAULT_USER_AGENT = "WaterSportsKaki/1.0 https://www.watersportskaki.sg"
MAX_PLAUSIBLE_MS = 60.0                  # about 117 knots. A bigger number is a bad value, not weather.
DEFAULT_EXPIRY = timedelta(minutes=30)   # used only when MET sends no usable Expires header
MIN_EXPIRY = timedelta(minutes=1)
MAX_EXPIRY = timedelta(hours=3)
RETRY_AFTER_FAILURE = timedelta(minutes=5)   # after a failed request, wait this long before asking again


BACKOFF_MESSAGE = "waiting after a failed request"


class MetUnavailable(Exception):
    """MET could not be asked, or did not give a usable answer."""


def _num(x) -> Optional[float]:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _utc(ts) -> Optional[datetime]:
    """An ISO timestamp with a time zone, in UTC. Anything else is None."""
    if not isinstance(ts, str) or not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo is not None else None


def sky_of(symbol) -> Optional[str]:
    """"thunder" when MET's symbol for the hour names thunder, "showers" when it names rain or sleet, else None. Anything that is
    not a symbol string is None, which means "nothing to show", never "dry"."""
    if not isinstance(symbol, str) or not symbol:
        return None
    s = symbol.lower()
    if "thunder" in s:
        return "thunder"
    if "rain" in s or "sleet" in s:
        return "showers"
    return None


def parse_met(payload) -> Optional[dict]:
    """The wind points from a Locationforecast response, or None if the shape is not what we know.

    Returns {"model_updated_at": datetime (UTC) or None, "points": [{"t": datetime (UTC), "kn": float,
    "from_deg": float or None, "sky": "thunder", "showers" or None}, ...]} sorted by time. sky is the weather for the hour
    that starts at t, and is None for a point with no hourly summary (the 6-hourly ones). A point with a missing, negative or absurd wind speed is
    skipped. If the response says the wind speed is not in m/s, nothing is returned, because the numbers would be wrong.
    """
    if not isinstance(payload, dict):
        return None
    props = payload.get("properties")
    if not isinstance(props, dict) or not isinstance(props.get("timeseries"), list):
        return None
    meta = props.get("meta") if isinstance(props.get("meta"), dict) else {}
    units = meta.get("units") if isinstance(meta.get("units"), dict) else {}
    if units.get("wind_speed") not in (None, "m/s"):
        return None
    by_time = {}
    for entry in props["timeseries"]:
        if not isinstance(entry, dict):
            continue
        t = _utc(entry.get("time"))
        data = entry.get("data") if isinstance(entry.get("data"), dict) else {}
        instant = data.get("instant") if isinstance(data.get("instant"), dict) else {}
        details = instant.get("details") if isinstance(instant.get("details"), dict) else {}
        ms = _num(details.get("wind_speed"))
        if t is None or ms is None or ms < 0 or ms > MAX_PLAUSIBLE_MS:
            continue
        deg = _num(details.get("wind_from_direction"))
        n1 = data.get("next_1_hours") if isinstance(data.get("next_1_hours"), dict) else {}
        summary = n1.get("summary") if isinstance(n1.get("summary"), dict) else {}
        by_time[t] = {"t": t, "kn": ms * MS_TO_KN, "from_deg": deg if deg is not None and 0 <= deg <= 360 else None,
                      "sky": sky_of(summary.get("symbol_code"))}
    points = [by_time[t] for t in sorted(by_time)]
    if len(points) < 2:
        return None
    return {"model_updated_at": _utc(meta.get("updated_at")), "points": points}


def hourly_values(points, day: date) -> dict:
    """The model's wind at each whole hour of a Singapore day: {hour: {"kn": ..., "from_deg": ..., "sky": ...}}.

    Only points that fall exactly on the hour are used. A day whose later hours are only every-6-hours (beyond about
    2.7 days) simply has gaps, and the caller treats a gap as "no hourly forecast".
    """
    out = {}
    for p in points or []:
        local = p["t"].astimezone(SGT)
        if local.date() == day and local.minute == 0 and local.second == 0:
            out[local.hour] = {"kn": p["kn"], "from_deg": p["from_deg"], "sky": p.get("sky")}
    return out


def _expires(headers: dict, now: datetime) -> datetime:
    """When MET says we may ask again. Falls back to 30 minutes when the header is missing or makes no sense."""
    raw = (headers or {}).get("expires")
    when = None
    if isinstance(raw, str) and raw:
        try:
            when = parsedate_to_datetime(raw)
            when = when.astimezone(timezone.utc) if when.tzinfo is not None else when.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            when = None
    if when is None:
        return now + DEFAULT_EXPIRY
    return min(max(when, now + MIN_EXPIRY), now + MAX_EXPIRY)


Transport = Callable[[str, dict, float], Awaitable[tuple]]


async def httpx_transport(url: str, headers: dict, timeout: float) -> tuple:
    """The real HTTP call: (status, lower-cased response headers, parsed JSON or None). Kept this small on purpose."""
    import httpx
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(url, headers=headers)
    return r.status_code, {k.lower(): v for k, v in r.headers.items()}, (r.json() if r.status_code == 200 else None)


class MetFeed:
    """Asks MET for one spot at most once per Expires period, and keeps the answer.

    get(lat, lng) returns {"raw": <the response>, "fetched_at": datetime (UTC, when MET last confirmed it),
    "expires": datetime, "requested": whether this call really asked MET, "status": 200, 304 or None}.
    It raises MetUnavailable when there is nothing usable. After a failure it waits 5 minutes before asking again, and
    in the meantime serves the last good answer if there is one (the caller decides if that is too old).
    """

    def __init__(self, user_agent: str = DEFAULT_USER_AGENT, base_url: str = DEFAULT_URL,
                 transport: Optional[Transport] = None, clock: Optional[Callable[[], datetime]] = None,
                 timeout: float = 10.0):
        self.user_agent = user_agent
        self.base_url = base_url
        self._transport = transport or httpx_transport
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._timeout = timeout
        self._store: dict = {}
        self._locks: dict = {}

    @staticmethod
    def key(lat, lng) -> tuple:
        return (round(float(lat), 4), round(float(lng), 4))

    def _result(self, entry: dict, requested: bool, status) -> dict:
        return {"raw": entry["raw"], "fetched_at": entry["fetched_at"], "expires": entry["expires"],
                "requested": requested, "status": status}

    async def get(self, lat, lng) -> dict:
        key = self.key(lat, lng)
        async with self._locks.setdefault(key, asyncio.Lock()):   # one request per spot at a time
            return await self._get_locked(key)

    async def _get_locked(self, key) -> dict:
        now = self._clock()
        entry = self._store.get(key)
        has_data = bool(entry and entry.get("raw") is not None)
        if has_data and now < entry["expires"]:
            return self._result(entry, False, None)
        if entry and entry.get("retry_after") and now < entry["retry_after"]:
            if has_data:
                return self._result(entry, False, None)
            raise MetUnavailable(BACKOFF_MESSAGE)

        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        if has_data and entry.get("last_modified"):
            headers["If-Modified-Since"] = entry["last_modified"]
        url = f"{self.base_url}?lat={key[0]:.4f}&lon={key[1]:.4f}"
        try:
            status, resp_headers, body = await self._transport(url, headers, self._timeout)
        except Exception as e:
            self._failed(key, now)
            raise MetUnavailable(f"{type(e).__name__}: {e}"[:200]) from e

        if status == 304 and has_data:
            entry["expires"] = _expires(resp_headers, now)
            entry["fetched_at"] = now
            entry["retry_after"] = None
            return self._result(entry, True, 304)
        if status == 200 and isinstance(body, dict):
            entry = {"raw": body, "fetched_at": now, "expires": _expires(resp_headers, now),
                     "last_modified": (resp_headers or {}).get("last-modified"), "retry_after": None}
            self._store[key] = entry
            return self._result(entry, True, 200)
        self._failed(key, now)
        raise MetUnavailable(f"MET answered {status}")

    def _failed(self, key, now: datetime) -> None:
        entry = self._store.get(key) or {"raw": None, "fetched_at": None, "expires": now, "last_modified": None}
        entry["retry_after"] = now + RETRY_AFTER_FAILURE
        self._store[key] = entry
