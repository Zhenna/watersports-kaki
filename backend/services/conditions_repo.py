"""
Database reads and writes for the conditions endpoint. Synchronous, so call these
through starlette's run_in_threadpool from async routes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from core.db import get_session
from models import Spot, Activity, ActivityConditionRule, FeedFetchLog
from services.conditions_rules import Rule, WindSector
from services.launch_points import select_launch_point
from services.levels import DEFAULT_KEYS, is_custom, level_keys, level_phrase
from services.ttl_cache import TtlCache


from services.guidance_policy import preview_mode, provisional_guidance, select_sectors  # noqa: E402,F401


def _cache_seconds() -> float:
    """How long a spot's rules, sectors and the catalog lists are remembered. 0 turns it off. Default 2 minutes."""
    try:
        return max(0.0, float(os.getenv("WSK_CONTEXT_CACHE_SECONDS", "120")))
    except ValueError:
        return 120.0


# These rarely change, and each lookup costs several database round trips, so they are remembered briefly.
# An edit to a rule, sector or launch point shows up within the time above.
_context_cache = TtlCache(_cache_seconds())
_catalog_cache = TtlCache(_cache_seconds())


class NotFound(Exception):
    pass


class NotSupported(Exception):
    pass


@dataclass
class SpotContext:
    slug: str
    name: str
    lat: float
    lng: float
    activity_slug: str
    wind_dependent: bool
    rules: list
    sectors: list
    nea_station_id: Optional[str] = None
    forecast_region: Optional[str] = None
    launch_point: Optional[dict] = None
    sectors_reviewed: bool = False
    levels: list = field(default_factory=lambda: list(DEFAULT_KEYS))   # the level keys this activity accepts
    level_name: Optional[str] = None   # the level and sport in words ("Level 1 dinghy"), for an activity with its own levels
    craft: Optional[str] = None        # the boat the rules are for: the one asked for if the spot offers it, else its first


def load_context(slug: str, activity_slug: str, level: str, include_private: bool = False,
                 include_unreviewed: bool = False, craft: Optional[str] = None) -> SpotContext:
    """Remembered briefly. NotFound and NotSupported are never remembered, so they are checked again each time."""
    key = ("context", slug, activity_slug, level, bool(include_private), bool(include_unreviewed), craft)
    by_craft = {"craft": craft} if craft else {}      # passed only when asked for, so callers that know no boat are unchanged
    return _context_cache.get(key, lambda: _load_context_uncached(slug, activity_slug, level, include_private, include_unreviewed, **by_craft))


def _load_context_uncached(slug: str, activity_slug: str, level: str, include_private: bool = False,
                           include_unreviewed: bool = False, craft: Optional[str] = None) -> SpotContext:
    """Load a spot, its activity, the level's rules and the wind sectors.
    include_private (preview mode) also allows non-public spots and unreviewed sectors.
    include_unreviewed (provisional guidance) allows unreviewed sectors, and nothing else."""
    with get_session() as db:
        spot = db.execute(
            select(Spot).where(Spot.slug == slug)
            .options(selectinload(Spot.wind_sectors), selectinload(Spot.activities),
                     selectinload(Spot.launch_points))
        ).scalar_one_or_none()
        if spot is None or (not spot.is_public and not include_private):
            raise NotFound("Spot not found")

        act = db.execute(
            select(Activity).where(Activity.slug == activity_slug, Activity.is_active.is_(True))
        ).scalar_one_or_none()
        if act is None:
            raise NotFound("Activity not found")
        if not any(a.id == act.id for a in spot.activities):
            raise NotSupported(f"{activity_slug} is not supported at this spot")
        # Levels are data, per activity (activities.config.levels). A level the activity does not have is refused here,
        # and NotSupported is never remembered, so a stray value cannot fill the cache.
        keys = level_keys(act.config or {})
        if level not in keys:
            raise NotSupported(f"level must be one of {sorted(keys)}")

        # The boats this sport offers here (spot_activities.config.crafts) decide which boat's rules apply.
        from models.activity import spot_activities
        from services.spot_config import clean_crafts, resolve_craft, rules_for_craft
        link_config = db.execute(
            select(spot_activities.c.config).where(spot_activities.c.spot_id == spot.id,
                                                   spot_activities.c.activity_id == act.id)
        ).scalar_one_or_none()
        resolved_craft = resolve_craft(craft, clean_crafts((link_config or {}).get("crafts")) if isinstance(link_config, dict) else None)

        rule_rows = rules_for_craft(db.execute(
            select(ActivityConditionRule).where(
                ActivityConditionRule.activity_id == act.id,
                ActivityConditionRule.level == level,
            )
        ).scalars().all(), resolved_craft)
        rules = [
            Rule(
                activity_slug=act.slug,
                level=r.level,
                condition_type=r.condition_type,
                min_value=r.min_value,
                max_value=r.max_value,
                rule_version=r.rule_version,
                reviewed_by=r.reviewed_by,
                reviewed_at=r.reviewed_at.isoformat() if r.reviewed_at else None,
                craft=getattr(r, "craft", None),
            )
            for r in rule_rows
        ]

        sectors = select_sectors(spot.wind_sectors, act.id, include_private or include_unreviewed)

        # Every sector for this activity must be reviewed for the page to drop the draft label.
        applicable = [x for x in spot.wind_sectors if x.activity_id is None or x.activity_id == act.id]
        sectors_reviewed = bool(applicable) and all(x.reviewed_by for x in applicable)

        launch_point = select_launch_point(spot.launch_points, act.id, include_private or include_unreviewed)

        config = act.config or {}
        return SpotContext(
            slug=spot.slug,
            name=spot.name,
            lat=spot.lat,
            lng=spot.lng,
            activity_slug=act.slug,
            wind_dependent=bool(config.get("wind_dependent", True)),  # unknown means dependent
            rules=rules,
            sectors=sectors,
            nea_station_id=spot.nea_station_id,
            forecast_region=spot.forecast_region,
            launch_point=launch_point,
            sectors_reviewed=sectors_reviewed,
            levels=keys,
            level_name=level_phrase(config, level, act.name),
            craft=resolved_craft,
        )


def log_fetches(entries: list) -> None:
    """Record fetch attempts. Never raises: logging must not break the response."""
    if not entries:
        return
    try:
        with get_session() as db:
            for e in entries:
                db.add(FeedFetchLog(
                    source=e["source"], feed=e["feed"], ok=e["ok"],
                    error=e.get("error"), duration_ms=e.get("duration_ms"),
                ))
            db.commit()
    except Exception:
        pass


def list_conditions_activities(include_private: bool = False) -> list:
    """Remembered briefly. include_private is preview mode only. The public path is exactly as it was."""
    if include_private:
        return _catalog_cache.get(("activities", "preview"), lambda: _list_conditions_activities_uncached(True))
    return _catalog_cache.get(("activities",), _list_conditions_activities_uncached)


def _list_conditions_activities_uncached(include_private: bool = False) -> list:
    """Activities that have a conditions view, driven by activities.config.conditions_enabled. An activity that sets
    its own skill levels (activities.config.levels) carries them, so the page can build its picker from them."""
    from services.levels import level_hint_for, levels_for
    from services.spot_config import activity_listed
    with get_session() as db:
        rows = db.execute(select(Activity).where(Activity.is_active.is_(True))).scalars().all()
        out = []
        for a in rows:
            if not activity_listed(a.config, include_private):
                continue
            item = {"slug": a.slug, "name": a.name}
            if is_custom(a.config):
                item["levels"] = levels_for(a.config)
                hint = level_hint_for(a.config)
                if hint:
                    item["level_hint"] = hint
            out.append(item)
        return sorted(out, key=lambda r: r["name"])


def list_spots_for_activity(activity_slug: str, include_private: bool = False) -> list:
    """Remembered briefly. NotFound is never remembered."""
    return _catalog_cache.get(("spots", activity_slug, bool(include_private)),
                              lambda: _list_spots_for_activity_uncached(activity_slug, include_private))


def _list_spots_for_activity_uncached(activity_slug: str, include_private: bool = False) -> list:
    """Public spots that support the activity, each with what is true of this activity there (lessons, rental,
    self-launch, which levels see conditions). include_private is preview mode only."""
    # Imported here, not at the top, so this module still loads when a test supplies its own stand-ins for models.
    from models.activity import spot_activities
    from services.spot_config import activity_listed, catalog_item
    with get_session() as db:
        act = db.execute(
            select(Activity).where(Activity.slug == activity_slug, Activity.is_active.is_(True))
        ).scalar_one_or_none()
        if act is None or not activity_listed(act.config, include_private):
            raise NotFound("Activity not found")
        spots = db.execute(select(Spot).options(selectinload(Spot.activities))).scalars().all()
        configs = {
            row[0]: row[1]
            for row in db.execute(
                select(spot_activities.c.spot_id, spot_activities.c.config)
                .where(spot_activities.c.activity_id == act.id)
            ).all()
        }
        out = [
            catalog_item(sp.slug, sp.name, configs.get(sp.id), level_keys(act.config) if is_custom(act.config) else None)
            for sp in spots
            if sp.slug and (sp.is_public or include_private)
            and any(a.id == act.id for a in sp.activities)
        ]
        return sorted(out, key=lambda r: r["name"])
