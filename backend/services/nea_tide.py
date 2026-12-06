"""
Fetching NEA tide timings from neaweather.com, with the same failure rules as the other feeds.

get_tide_table downloads the JSON, reads it, checks it, and returns the table. Anything wrong raises, and
nothing here ever invents a tide. TideFeed keeps the last good table in memory and refetches at most every
few hours. If the feed is down or its format changes, it serves the last good table until the dates it covers
run out, and it waits a while before trying again so a broken feed cannot slow every request.

The feed only lists today and tomorrow, so TideFeed also keeps the last day and a half of earlier tides from
previous fetches. Without them the tide between midnight and the first tide of the day could not be placed.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from services.tide_table import SGT, TideTableError, parse_tide_json, tide_now, validate_extremes

TIDE_FEED_URL = "https://neaweather.com/api/v1/tides"
CREDIT_URL = "https://neaweather.com/"     # neaweather.com asks users to credit NEA Weather SG and link back
USER_AGENT = "WaterSportsKaki/0.1 (+https://www.watersportskaki.sg)"
HISTORY = timedelta(hours=36)


async def _http_get_json(url: str):
    import httpx   # imported here so the parser and its tests need no network library
    async with httpx.AsyncClient(timeout=8, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.json()


async def get_tide_table(http_get: Optional[Callable[[str], Awaitable[object]]] = None,
                         now: Optional[datetime] = None) -> dict:
    """Download, read and check the feed. Raises TideTableError (or a network error) if anything is off."""
    http_get = http_get or _http_get_json
    now = now or datetime.now(SGT)
    data = await http_get(TIDE_FEED_URL)
    extremes = parse_tide_json(data)
    problems = validate_extremes(extremes)
    if problems:
        raise TideTableError("table failed its checks: " + "; ".join(problems[:3]))
    # Not tide_now(): between midnight and the day's first tide the feed has no earlier tide to bracket now with.
    # TideFeed adds earlier tides from previous fetches, and build_tide_block says "unavailable" if still unbracketed.
    if extremes[-1].at <= now:
        raise TideTableError("the table does not reach the current time")
    return {"extremes": extremes, "fetched_at": now, "source_url": CREDIT_URL}


def _with_history(old: Optional[dict], new: dict) -> dict:
    """Add earlier tides from the previous table. The new table wins where they overlap."""
    if not old:
        return new
    cutoff = new["fetched_at"] - HISTORY
    first_new = new["extremes"][0].at
    kept = [e for e in old["extremes"] if cutoff <= e.at < first_new]
    return {**new, "extremes": kept + list(new["extremes"])}


class TideFeed:
    """get() returns (table_or_None, info), where info has the same keys as FeedCache.get."""

    def __init__(self, ttl_seconds: float = 21600, retry_after_seconds: float = 900,
                 fetcher: Optional[Callable[[], Awaitable[dict]]] = None,
                 clock: Callable[[], float] = time.monotonic):
        self.ttl = ttl_seconds
        self.retry_after = retry_after_seconds
        self._fetcher = fetcher or get_tide_table
        self._clock = clock
        self._entry = None            # (fetched at, table)
        self._retry_at = 0.0
        self._last_error = None

    async def get(self):
        now = self._clock()
        entry = self._entry
        if entry and now - entry[0] < self.ttl:
            return entry[1], {"ok": True, "cached": True, "served_stale": False, "error": None, "duration_ms": 0}
        if now < self._retry_at:
            # Failed recently: do not call the feed again yet, and report as cached so nothing is logged each request.
            return (entry[1] if entry else None), {"ok": False, "cached": True, "served_stale": bool(entry),
                                                   "error": self._last_error, "duration_ms": 0}
        start = self._clock()
        try:
            table = _with_history(entry[1] if entry else None, await self._fetcher())
        except Exception as e:                                   # any failure means "unknown", never "fine"
            self._last_error = f"{type(e).__name__}: {e}"[:300]
            self._retry_at = self._clock() + self.retry_after
            return (entry[1] if entry else None), {"ok": False, "cached": False, "served_stale": bool(entry),
                                                   "error": self._last_error,
                                                   "duration_ms": int((self._clock() - start) * 1000)}
        self._entry = (self._clock(), table)
        self._retry_at = 0.0
        self._last_error = None
        return table, {"ok": True, "cached": False, "served_stale": False, "error": None,
                       "duration_ms": int((self._clock() - start) * 1000)}
