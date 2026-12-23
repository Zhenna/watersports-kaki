import asyncio
import logging
import re
import time
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Response
from starlette.concurrency import run_in_threadpool

from core.config import settings
from services import conditions_repo as repo
from services import outlook_service
from services.conditions_rules import evaluate
from services.conditions_rules import WIND_STALE_MIN
from services.conditions_service import build_observation, build_payload
from services.shore_direction import shore_direction
from services.feed_cache import FeedCache
from services.levels import KNOWN_KEYS
from services.forecast import (
    build_days, build_forecast_payload, parse_24h, parse_four_day, rules_reviewed,
)
from services.nea import get_wind_speed, get_wind_direction, get_lightning
from services.met_hourly import MetFeed
from services.nea_forecast import get_24h_forecast, get_four_day_outlook, get_two_hour_forecast
from services.nea_tide import TideFeed
from services.expedition import add_expedition_to_forecast, add_expedition_tide_to_forecast
from services.ratings import add_ratings_to_forecast
from services.tide_forecast import add_tide_to_forecast
from services.tide_payload import build_tide_block

router = APIRouter()
log = logging.getLogger(__name__)

# A quick check that turns junk away before any database work. Which levels an activity really accepts is data
# (activities.config.levels), checked when the spot's context is loaded.
LEVELS = set(KNOWN_KEYS)
CRAFT_RE = re.compile(r"^[a-z][a-z0-9_]{0,19}$")      # a boat's key, as services/spot_config.py cleans them
cache = FeedCache(ttl_seconds=60)
forecast_cache = FeedCache(ttl_seconds=900)   # the 4-day outlook updates every 12 hours
tide_feed = TideFeed()                        # NEA lists whole months, so twice a day is plenty
met_cache = FeedCache(ttl_seconds=60)         # MET's own Expires rule is kept inside MetFeed, per spot
met_feed = MetFeed(settings.MET_USER_AGENT, settings.MET_BASE_URL)


@router.get("/{slug}/conditions")
async def spot_conditions(
    slug: str,
    background: BackgroundTasks,
    response: Response,
    activity: str = Query(..., min_length=1, max_length=30),
    level: str = Query("beginner"),
    craft: Optional[str] = Query(None, max_length=20),
):
    if level not in LEVELS:
        raise HTTPException(status_code=422, detail=f"level must be one of {sorted(LEVELS)}")
    if craft is not None and not CRAFT_RE.match(craft):
        raise HTTPException(status_code=422, detail="craft must be a short lowercase name")
    by_craft = {"craft": craft} if craft else {}          # the boat, when one is asked for; the spot's first otherwise
    preview = repo.preview_mode()
    provisional = repo.provisional_guidance()

    # Timing only: the three stages are reported in the Server-Timing response header
    # (ctx = database context, feeds = NEA and tide fetches, build = assembling the payload).
    t0 = time.perf_counter()
    try:
        ctx = await run_in_threadpool(repo.load_context, slug, activity, level, preview, provisional, **by_craft)
    except repo.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except repo.NotSupported as e:
        raise HTTPException(status_code=422, detail=str(e))
    t1 = time.perf_counter()

    (wind, wind_info), (direction, dir_info), (lightning, li_info), (tide_table, tide_info), outlook_feeds = await asyncio.gather(
        cache.get("wind", get_wind_speed),
        cache.get("wind-direction", get_wind_direction),
        cache.get("lightning", get_lightning),
        tide_feed.get(),
        # Off by default (WSK_HOURLY_OUTLOOK). When off this returns None at once and nothing is fetched.
        outlook_service.fetch_feeds(
            outlook_service.enabled(settings), ctx.lat, ctx.lng, met_cache=met_cache, forecast_cache=forecast_cache,
            met_feed=met_feed, get_24h=get_24h_forecast, get_two_hour=get_two_hour_forecast),
    )
    t2 = time.perf_counter()

    obs, meta = build_observation(
        wind, direction, lightning, ctx.lat, ctx.lng,
        preferred_station_id=ctx.nea_station_id,
    )
    # With WSK_WIND_SOURCE=model, MET Norway's value for the nearest hour is the wind the rating uses and the card shows, and
    # the stations stand beside it. With the setting off, no model, or no stations to compare it with, nothing changes.
    model = outlook_service.model_wind_from_feeds(outlook_feeds) if outlook_service.model_drives_wind(settings) else None
    rated_obs = outlook_service.observation_with_model(obs, model)
    model = model if rated_obs is not obs else None
    assessment = evaluate(
        ctx.activity_slug, level, rated_obs, ctx.rules,
        wind_dependent=ctx.wind_dependent, sectors=ctx.sectors,
        single_subject="The forecast model gives" if model else "Wind is",
        level_name=getattr(ctx, "level_name", None),
    )
    publish = preview or provisional or assessment.review_status != "unreviewed"

    log_entries = [
        {"source": "nea", "feed": feed, "ok": info["ok"], "error": info["error"],
         "duration_ms": info["duration_ms"]}
        for feed, info in (("wind", wind_info), ("wind-direction", dir_info), ("lightning", li_info), ("tide-timings", tide_info))
        if not info["cached"]
    ]
    log_entries += outlook_service.log_entries(outlook_feeds)
    background.add_task(repo.log_fetches, log_entries)

    spot = {"slug": ctx.slug, "name": ctx.name, "lat": ctx.lat, "lng": ctx.lng}
    if publish and ctx.launch_point:
        # Same gate as the guidance: a draft shoreline is shown only while provisional guidance is on.
        spot["launch_point"] = ctx.launch_point
    payload = build_payload(spot, ctx.activity_slug, level, obs, meta, assessment, publish)
    outlook_service.add_model_wind(payload, model)      # the station readings above stay as they are, as facts
    tide = build_tide_block(tide_table, tide_info)
    payload["observations"]["tide"] = tide
    payload["observations"]["tide_message"] = None if tide else "Tide data unavailable."
    if publish and ctx.wind_dependent and obs.wind_age_min is not None and obs.wind_age_min <= WIND_STALE_MIN:
        dir_id = (meta.get("direction_station") or {}).get("station_id")
        others = [s["direction_deg"] for s in meta.get("wind_stations") or []
                  if s.get("direction_deg") is not None and s.get("station_id") != dir_id]
        block = shore_direction(obs.wind_from_deg, others, ctx.sectors, ctx.sectors_reviewed)
        if block:
            payload["guidance"]["direction"] = block   # same gate as the sectors it comes from
    # The hourly wind outlook: only with the switch on, rated under the same gate as the guidance. Never raises.
    outlook_service.add_outlook(
        payload, outlook_feeds, lat=ctx.lat, lng=ctx.lng, region=ctx.forecast_region, rules=ctx.rules,
        activity_slug=ctx.activity_slug, level=level, wind_dependent=ctx.wind_dependent, publish=publish, model=model)

    t3 = time.perf_counter()
    response.headers["Server-Timing"] = (
        f"ctx;dur={(t1 - t0) * 1000:.0f}, "
        f"feeds;dur={(t2 - t1) * 1000:.0f}, "
        f"build;dur={(t3 - t2) * 1000:.0f}"
    )
    return payload


async def _expedition_settings(ctx, preview):
    """The cleaned expedition settings for this sport at this spot, from the catalog the page already uses (remembered
    briefly), or None. It never raises: the forecast must not break because of this."""
    try:
        items = await run_in_threadpool(repo.list_spots_for_activity, ctx.activity_slug, preview)
        for item in items:
            if item.get("slug") == ctx.slug:
                return (item.get("config") or {}).get("expedition")
    except Exception:
        log.warning("could not read the expedition settings", exc_info=True)
    return None


@router.get("/{slug}/forecast")
async def spot_forecast(
    slug: str,
    background: BackgroundTasks,
    activity: str = Query(..., min_length=1, max_length=30),
    level: str = Query("beginner"),
    craft: Optional[str] = Query(None, max_length=20),
):
    """Island-wide NEA forecast for the next 4 days, assessed against the same reference ranges."""
    if level not in LEVELS:
        raise HTTPException(status_code=422, detail=f"level must be one of {sorted(LEVELS)}")
    if craft is not None and not CRAFT_RE.match(craft):
        raise HTTPException(status_code=422, detail="craft must be a short lowercase name")
    by_craft = {"craft": craft} if craft else {}          # the boat, when one is asked for; the spot's first otherwise
    preview = repo.preview_mode()
    provisional = repo.provisional_guidance()

    try:
        ctx = await run_in_threadpool(repo.load_context, slug, activity, level, preview, provisional, **by_craft)
    except repo.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except repo.NotSupported as e:
        raise HTTPException(status_code=422, detail=str(e))

    (four_raw, four_info), (h24_raw, h24_info), (tide_table, tide_info), met_fetched = await asyncio.gather(
        forecast_cache.get("four-day-outlook", get_four_day_outlook),
        forecast_cache.get("twenty-four-hr-forecast", get_24h_forecast),
        tide_feed.get(),
        # MET Norway's wind for the days ahead, whenever the hourly outlook is on. Stations can't forecast, so this doesn't
        # depend on WSK_WIND_SOURCE, which only decides the wind Right now shows. Off: None at once.
        outlook_service.fetch_met(outlook_service.enabled(settings), ctx.lat, ctx.lng, met_cache=met_cache, met_feed=met_feed),
    )
    four = parse_four_day(four_raw) if four_raw else None
    h24 = parse_24h(h24_raw) if h24_raw else None

    publish = preview or provisional or (not ctx.wind_dependent) or rules_reviewed(ctx.rules, ctx.activity_slug, level)
    days = build_days(four, h24, ctx.forecast_region, ctx.rules, ctx.activity_slug, level,
                      ctx.wind_dependent, ctx.sectors, publish, level_name=getattr(ctx, "level_name", None))

    log_entries = []
    for feed, raw, parsed, info in (("four-day-outlook", four_raw, four, four_info),
                                    ("twenty-four-hr-forecast", h24_raw, h24, h24_info)):
        if info["cached"]:
            continue
        ok = info["ok"] and (raw is None or parsed is not None)
        error = info["error"] or (None if ok else "response shape not recognised")
        log_entries.append({"source": "nea", "feed": feed, "ok": ok, "error": error,
                            "duration_ms": info["duration_ms"]})
    if not tide_info["cached"]:
        log_entries.append({"source": "nea", "feed": "tide-timings", "ok": tide_info["ok"], "error": tide_info["error"],
                            "duration_ms": tide_info["duration_ms"]})
    log_entries += outlook_service.met_log_entries(met_fetched)
    background.add_task(repo.log_fetches, log_entries)

    spot = {"slug": ctx.slug, "name": ctx.name, "lat": ctx.lat, "lng": ctx.lng}
    payload = build_forecast_payload(spot, ctx.activity_slug, level, days, available=bool(four or h24))
    add_tide_to_forecast(payload, tide_table)    # AM and PM tide for each day, from the same table as the tide card
    # A band for each day and slot from the same reference range, shown under the same gate as the guidance
    add_ratings_to_forecast(payload, ctx.rules, ctx.activity_slug, level, ctx.wind_dependent, publish)
    # With the model driving the wind: its value in each card of the days after today, and the ratings made again from it
    outlook_service.add_model_wind_to_forecast(payload, met_fetched, rules=ctx.rules, activity_slug=ctx.activity_slug, level=level,
                                               wind_dependent=ctx.wind_dependent, publish=publish)
    # Where the spot offers an expedition for this level, a band for each kind of window, after the day's own ratings
    expedition = await _expedition_settings(ctx, preview)
    add_expedition_to_forecast(payload, expedition, ctx.levels, level)
    add_expedition_tide_to_forecast(payload, expedition, ctx.levels, level, tide_table)    # the tide at each time the slider can mean
    return payload
