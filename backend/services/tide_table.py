"""
Tide timings from NEA (via neaweather.com): read the JSON, check the numbers, and say where the tide is now.

No network and no database here, so every function is unit-testable. The feed lists the highs and lows for
today and tomorrow, from the Maritime and Port Authority (MPA). Heights are metres above Chart Datum, not
water depth. The feed does not name the station.

Anything unexpected fails closed: parse_tide_json raises TideTableError, validate_extremes returns a list of
problems, and tide_now returns None when it cannot bracket the time. Nothing here guesses.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

SGT = timezone(timedelta(hours=8))

MIN_GAP_H = 3.0          # consecutive extremes were 4.4 to 7.6 hours apart in Nov and Dec 2026
MAX_GAP_H = 9.0
MIN_HEIGHT_M = -0.5      # Chart Datum is the lowest recorded level, so heights sit near or above zero
MAX_HEIGHT_M = 5.0
# The feed usually gives today and tomorrow, but some mornings only today (15 Dec 2026). One full day is enough as long
# as it holds at least three tides; fewer means the table was cut short.
MIN_EXTREMES = 3


class TideTableError(Exception):
    pass


@dataclass(frozen=True)
class Extreme:
    at: datetime         # Singapore time
    height_m: float      # above Chart Datum
    kind: str            # "high" or "low"


def parse_tide_json(data) -> list:
    """All highs and lows in the feed ("today" and "upcoming" overlap), in time order.
    Raises TideTableError if the response is not what we expect. tide_time has no zone; it is Singapore time."""
    if not isinstance(data, dict):
        raise TideTableError("the response was not a JSON object")
    rows = []
    for key in ("today", "upcoming"):
        part = data.get(key) or []
        if not isinstance(part, list):
            raise TideTableError(f"'{key}' was not a list")
        rows.extend(part)
    found = {}
    for row in rows:
        try:
            at = datetime.fromisoformat(f"{row['date']}T{row['tide_time']}").replace(tzinfo=SGT)
            height = float(row["height_metres"])
            kind = str(row["tide_type"]).strip().lower()
        except (KeyError, TypeError, ValueError) as e:
            raise TideTableError(f"unexpected tide row {row!r}: {e}")
        if kind not in ("high", "low"):
            raise TideTableError(f"unknown tide type {kind!r}")
        found[at] = Extreme(at, height, kind)
    if not found:
        raise TideTableError("no tides in the response")
    return sorted(found.values(), key=lambda e: e.at)


def validate_extremes(extremes) -> list:
    """A list of problems, empty when the table looks right."""
    problems = []
    if not extremes:
        return ["no tide data"]
    if len(extremes) < MIN_EXTREMES:
        problems.append(f"only {len(extremes)} tides listed, expected at least {MIN_EXTREMES}")
    for e in extremes:
        if not (isinstance(e.height_m, float) and math.isfinite(e.height_m)) or not (MIN_HEIGHT_M <= e.height_m <= MAX_HEIGHT_M):
            problems.append(f"implausible height {e.height_m} at {e.at:%Y-%m-%d %H:%M}")
    for a, b in zip(extremes, extremes[1:]):
        gap = (b.at - a.at).total_seconds() / 3600
        if gap <= 0:
            problems.append(f"times are not increasing at {b.at:%Y-%m-%d %H:%M}")
        elif not (MIN_GAP_H <= gap <= MAX_GAP_H):
            problems.append(f"{gap:.1f} hours between tides at {a.at:%Y-%m-%d %H:%M}")
        if a.kind == b.kind:
            problems.append(f"two {a.kind}s in a row at {b.at:%Y-%m-%d %H:%M}")
        else:
            high, low = (a, b) if a.kind == "high" else (b, a)
            if high.height_m <= low.height_m:
                problems.append(f"a high is not above its neighbouring low at {high.at:%Y-%m-%d %H:%M}")
    return problems


def tide_now(extremes, now: Optional[datetime] = None) -> Optional[dict]:
    """Where the tide is at `now`, or None if the table does not bracket it. The height is an estimate:
    a smooth curve between the last and the next extreme, not a measurement."""
    now = now or datetime.now(SGT)
    prev = nxt = None
    for e in extremes or []:
        if e.at <= now:
            prev = e
        elif nxt is None:
            nxt = e
            break
    if prev is None or nxt is None or prev.kind == nxt.kind:
        return None
    span = (nxt.at - prev.at).total_seconds()
    if not (MIN_GAP_H * 3600 <= span <= MAX_GAP_H * 3600):
        return None
    f = (now - prev.at).total_seconds() / span
    height = prev.height_m + (nxt.height_m - prev.height_m) * (1 - math.cos(math.pi * f)) / 2
    return {
        "state": "rising" if prev.kind == "low" else "falling",
        "previous": prev,
        "next": nxt,
        "height_estimate_m": round(height, 1),
        "leg_height_m": round(abs(nxt.height_m - prev.height_m), 1),
        "leg_midpoint": prev.at + (nxt.at - prev.at) / 2,
        "minutes_to_next": round((nxt.at - now).total_seconds() / 60),
    }


def coverage_end(extremes) -> Optional[datetime]:
    return extremes[-1].at if extremes else None
