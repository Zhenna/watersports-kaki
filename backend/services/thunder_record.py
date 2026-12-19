"""
The thunder and wind record: a quiet log, shown to nobody, of what MET Norway forecast (thunder and wind) and what NEA then
measured (lightning and wind).

Every 10 minutes the recorder asks NEA for the lightning strikes of the last 30 minutes and keeps, per public spot and per
hour, how many fell within 20 km (and the nearest). Once an hour it keeps, per public spot, MET Norway's sky for the hours
0 (this hour), 1, 3, 6, 12 and 24 hours ahead, and its wind for those hours, with whether NEA's 24-hour forecast named thunder
for that half-day. Every 10 minutes it also keeps each public spot's station wind, from the same station the card uses
(the mapped one, or the nearest). After a few weeks, scripts/thunder_report.py scores one against the other: thunder against
lightning, and the forecast wind against the measured wind, which is what a short-term correction would be built on.
wind_observations also takes readings from other sources (source "sensor"), at any time, for a sensor used now and then.

The pure parts are at the top (no network, no database, no clock of their own) and are what the tests cover. The loop at the
bottom only fetches, calls them and writes. It never raises: anything that goes wrong is logged and tried again next time.
Nothing here runs unless WSK_THUNDER_RECORDER is "1".
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Optional

from services import forecast, met_hourly
from services.conditions_rules import DEFAULT_LIGHTNING_RADIUS_KM
from services.conditions_rules import KMH_PER_KNOT
from services.conditions_service import SGT, build_observation, haversine_km, parse_iso

log = logging.getLogger(__name__)

LEADS = (0, 1, 3, 6, 12, 24)              # hours ahead that are kept from each hourly forecast; 0 is this hour
POLL_SECONDS = 600                        # how often lightning is checked: the feed keeps 30 minutes of strikes
FIRST_DELAY_SECONDS = 60                  # let the app finish starting first
MAX_FETCH_AGE = timedelta(hours=3)        # a MET answer older than this is not recorded
SOURCE = "met_norway"


def hour_floor(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _strike_time(t, now: datetime) -> datetime:
    """A strike's own time in UTC, or now when it has none we can read."""
    if isinstance(t, str) and t:
        try:
            dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                return dt.astimezone(timezone.utc)
        except ValueError:
            pass
    return now.astimezone(timezone.utc)


def lightning_rows(strikes, spots, now: datetime, radius_km: float = DEFAULT_LIGHTNING_RADIUS_KM) -> list:
    """What one lightning check adds, per spot and hour.

    Every spot gets a row for the current hour with polls 1, so an hour that was checked and had no strikes is known to be
    quiet. Strikes are put in the hour they happened (the feed holds 30 minutes, so some belong to the hour before); those
    earlier hours get polls 0, because they were counted when they were checked. strikes is the number seen in this check;
    the database keeps the largest seen, not a sum, because checks overlap.
    spots: [{"id", "lat", "lng"}]. Returns [{"spot_id", "hour_start", "polls", "strikes", "nearest_km"}]."""
    now_hour = hour_floor(now)
    out = []
    for spot in spots or []:
        by_hour: dict = {now_hour: {"strikes": 0, "nearest_km": None}}
        for s in strikes or []:
            try:
                d = haversine_km(float(spot["lat"]), float(spot["lng"]), float(s["lat"]), float(s["lng"]))
            except (KeyError, TypeError, ValueError):
                continue
            if d > radius_km:
                continue
            h = min(hour_floor(_strike_time(s.get("time"), now)), now_hour)
            row = by_hour.setdefault(h, {"strikes": 0, "nearest_km": None})
            row["strikes"] += 1
            row["nearest_km"] = d if row["nearest_km"] is None else min(row["nearest_km"], d)
        for h, row in by_hour.items():
            out.append({"spot_id": spot["id"], "hour_start": h, "polls": 1 if h == now_hour else 0,
                        "strikes": row["strikes"], "nearest_km": round(row["nearest_km"], 1) if row["nearest_km"] is not None else None})
    return out


def _nea_thundery(nea: Optional[dict], target: datetime, now: datetime) -> Optional[bool]:
    """Whether NEA's 24-hour forecast named thunder for the half-day holding the target hour. None when it does not cover it
    (another day, a night hour, or no forecast)."""
    if not nea or not nea.get("known"):
        return None
    local = target.astimezone(SGT)
    if local.date() != now.astimezone(SGT).date():
        return None
    for s in nea.get("slots") or []:
        if s.get("start_hour", 99) <= local.hour < s.get("end_hour", -1):
            return bool(s.get("thundery"))
    return None


def forecast_rows(spot_id, met: Optional[dict], fetched_at: Optional[datetime], now: datetime, nea: Optional[dict] = None) -> list:
    """MET Norway's sky for the hours LEADS ahead of this hour, for one spot. met is met_hourly.parse_met's output. Nothing is
    kept from a forecast fetched more than 3 hours ago, and an hour the forecast does not have is simply left out.
    Returns [{"spot_id", "source", "made_at", "target_hour", "lead_hours", "sky", "kn", "from_deg", "model_updated_at",
    "nea_thundery"}]."""
    if not met or not met.get("points") or fetched_at is None or now - fetched_at > MAX_FETCH_AGE:
        return []
    made = hour_floor(now)
    by_time = {p["t"]: p for p in met["points"]}
    out = []
    for lead in LEADS:
        target = made + timedelta(hours=lead)
        p = by_time.get(target)
        if p is None:
            continue
        out.append({"spot_id": spot_id, "source": SOURCE, "made_at": made, "target_hour": target, "lead_hours": lead,
                    "sky": p.get("sky"), "kn": round(p["kn"], 2) if p.get("kn") is not None else None,
                    "from_deg": round(p["from_deg"]) if p.get("from_deg") is not None else None,
                    "model_updated_at": met.get("model_updated_at"),
                    "nea_thundery": _nea_thundery(nea, target, now)})
    return out


def station_rows(wind, direction, spots, now: datetime) -> list:
    """Each spot's station wind right now, chosen exactly as the card chooses it (the mapped station first, else the nearest).
    A spot with no reading is left out. Returns [{"spot_id", "source", "station_id", "observed_at", "kn", "from_deg"}]."""
    out = []
    if not wind:
        return out
    for spot in spots or []:
        try:
            obs, meta = build_observation(wind, direction, None, float(spot["lat"]), float(spot["lng"]), now=now,
                                          preferred_station_id=spot.get("station_id"))
        except Exception:
            continue
        if obs.wind_kmh is None:
            continue
        at = parse_iso(meta.get("wind_observed_at")) or now
        out.append({"spot_id": spot["id"], "source": "nea_station",
                    "station_id": (meta.get("wind_station") or {}).get("station_id"),
                    "observed_at": at.astimezone(timezone.utc), "kn": round(obs.wind_kmh / KMH_PER_KNOT, 2),
                    "from_deg": round(obs.wind_from_deg) if obs.wind_from_deg is not None else None})
    return out


# ---------- the database ----------
LIGHTNING_SQL = """
INSERT INTO lightning_hours (spot_id, hour_start, polls, strikes, nearest_km)
VALUES (:spot_id, :hour_start, :polls, :strikes, :nearest_km)
ON CONFLICT (spot_id, hour_start) DO UPDATE SET
  polls = lightning_hours.polls + EXCLUDED.polls,
  strikes = GREATEST(lightning_hours.strikes, EXCLUDED.strikes),
  nearest_km = LEAST(COALESCE(lightning_hours.nearest_km, EXCLUDED.nearest_km), COALESCE(EXCLUDED.nearest_km, lightning_hours.nearest_km))
"""

FORECAST_SQL = """
INSERT INTO thunder_forecasts (spot_id, source, made_at, target_hour, lead_hours, sky, kn, from_deg, model_updated_at, nea_thundery)
VALUES (:spot_id, :source, :made_at, :target_hour, :lead_hours, :sky, :kn, :from_deg, :model_updated_at, :nea_thundery)
ON CONFLICT (spot_id, source, target_hour, lead_hours) DO NOTHING
"""

WIND_SQL = """
INSERT INTO wind_observations (spot_id, source, station_id, observed_at, kn, from_deg)
VALUES (:spot_id, :source, :station_id, :observed_at, :kn, :from_deg)
ON CONFLICT (spot_id, source, observed_at) DO NOTHING
"""


def db_load_spots() -> list:
    from sqlalchemy import text
    from core.db import get_session
    with get_session() as db:
        rows = db.execute(text("SELECT id, lat, lng, forecast_region, nea_station_id FROM spots WHERE is_public")).all()
    return [{"id": r[0], "lat": r[1], "lng": r[2], "region": r[3], "station_id": r[4]} for r in rows]


def db_write(sql: str, rows: list) -> None:
    if not rows:
        return
    from sqlalchemy import text
    from core.db import get_session
    with get_session() as db:
        db.execute(text(sql), rows)
        db.commit()


# ---------- the loop ----------
class ThunderRecorder:
    """get_lightning: async, NEA's lightning (services.nea.get_lightning). get_met(lat, lng): async, MetFeed's result dict
    ({"raw", "fetched_at"}) or None. get_24h: async, the raw 24-hour forecast or None. get_wind and get_direction: async, NEA's
    wind speed and direction (services.nea), or None to record no station wind. The database calls are passed in so the
    tests can watch them; by default they are the ones above."""

    def __init__(self, *, get_lightning: Callable[[], Awaitable[dict]], get_met: Callable[[float, float], Awaitable[Optional[dict]]],
                 get_24h: Callable[[], Awaitable[Optional[dict]]],
                 get_wind: Optional[Callable[[], Awaitable[dict]]] = None, get_direction: Optional[Callable[[], Awaitable[dict]]] = None,
                 load_spots: Callable[[], list] = db_load_spots,
                 write: Callable[[str, list], None] = db_write, clock: Optional[Callable[[], datetime]] = None):
        self.get_lightning, self.get_met, self.get_24h = get_lightning, get_met, get_24h
        self.get_wind, self.get_direction = get_wind, get_direction
        self.load_spots, self.write = load_spots, write
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.last_forecast_hour: Optional[datetime] = None

    async def tick(self) -> dict:
        """One check. Returns how many rows it wrote, for the logs and the tests. Never raises."""
        now = self.clock()
        done = {"lightning": 0, "forecasts": 0, "wind": 0}
        try:
            spots = await asyncio.to_thread(self.load_spots)
        except Exception:
            log.warning("thunder record: could not read the spots", exc_info=True)
            return done
        try:
            li = await self.get_lightning()
            rows = lightning_rows(li.get("strikes") if isinstance(li, dict) else None, spots, now)
            await asyncio.to_thread(self.write, LIGHTNING_SQL, rows)
            done["lightning"] = len(rows)
        except Exception:                    # no row at all: the hour stays unchecked, never "quiet"
            log.warning("thunder record: lightning check failed", exc_info=True)
        if self.get_wind is not None:
            try:
                wind = await self.get_wind()
                try:
                    direction = await self.get_direction() if self.get_direction else None
                except Exception:
                    direction = None
                rows = station_rows(wind, direction, spots, now)
                await asyncio.to_thread(self.write, WIND_SQL, rows)
                done["wind"] = len(rows)
            except Exception:
                log.warning("thunder record: station wind failed", exc_info=True)
        if self.last_forecast_hour == hour_floor(now):
            return done
        try:
            raw24 = await self.get_24h()
            h24 = forecast.parse_24h(raw24) if raw24 else None
        except Exception:
            h24 = None
        rows = []
        for spot in spots:
            try:
                res = await self.get_met(spot["lat"], spot["lng"])
                met = met_hourly.parse_met(res["raw"]) if res else None
                nea = forecast.today_thunder(h24, spot.get("region"), now)
                rows += forecast_rows(spot["id"], met, res["fetched_at"] if res else None, now, nea)
            except Exception:
                log.warning("thunder record: forecast for a spot failed", exc_info=True)
        try:
            await asyncio.to_thread(self.write, FORECAST_SQL, rows)
            done["forecasts"] = len(rows)
            if rows:                         # nothing usable: try again at the next check, not next hour
                self.last_forecast_hour = hour_floor(now)
        except Exception:
            log.warning("thunder record: could not save the forecasts", exc_info=True)
        return done

    async def run_forever(self) -> None:
        await asyncio.sleep(FIRST_DELAY_SECONDS)
        while True:
            try:
                await self.tick()
            except Exception:                # tick never raises, but the loop must not die if it ever does
                log.warning("thunder record: unexpected error", exc_info=True)
            await asyncio.sleep(POLL_SECONDS)
