"""Discover: the public groups anyone can join in the next 7 days, across every sport and spot.

What each group shows is the same as a shared link's preview (views.preview): when, where, how full, who started
it, its level. Nothing about who is in it. Women-only groups are listed for everyone, labelled; only women can open
and join them, as before.

No sign-in, so nothing is locked and nothing is saved: the clock is applied in memory for the answer only.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import text

from . import mapping, store, views

DAYS = 7
NOBODY = "00000000-0000-0000-0000-000000000000"

IDS_SQL = ("SELECT s.id FROM activity_sessions s WHERE s.stage = 'open' AND s.visibility = 'public' "
           "AND s.starts_at > :now AND s.starts_at < :until ORDER BY s.starts_at, s.id")
NAMES_SQL = ("SELECT s.id, sp.name AS spot_name, sa.config FROM activity_sessions s JOIN spots sp ON sp.id = s.spot_id "
             "LEFT JOIN spot_activities sa ON sa.spot_id = s.spot_id AND sa.activity_id = s.activity_id "
             "WHERE s.id = ANY(CAST(:ids AS uuid[]))")


# ---------- Good days to go: how many people are open to a sport at each spot ----------
MIN_SHOWN = 3            # fewer than this: no number at all, so nobody can be picked out
OPEN_TO_SQL = ("SELECT sp.slug AS spot, i.time_slot FROM intents i JOIN spots sp ON sp.id = i.spot_id "
               "WHERE i.intent_type = 'open_to' AND i.is_active AND i.sport = :sport")


def open_to_counts(rows: list[dict]) -> dict:
    """{spot: {"weekend": {"am": n, "pm": n}, "weekday": {...}}} from Open to rows, each count 0 when under MIN_SHOWN.
    "Any day" counts for both. Pure, for tests."""
    from .open_to import parse
    raw: dict = {}
    for r in rows:
        days, parts = parse(r.get("time_slot"))
        spot = raw.setdefault(r["spot"], {"weekend": {"am": 0, "pm": 0}, "weekday": {"am": 0, "pm": 0}})
        for kind in ("weekend", "weekday"):
            if days == "any" or days == kind + "s":
                for part in parts:
                    spot[kind][part] += 1
    return {sp: {k: {p: (n if n >= MIN_SHOWN else 0) for p, n in v.items()} for k, v in d.items()} for sp, d in raw.items()}


def open_to_for(db, sport: str) -> dict:
    return {"sport": sport, "spots": open_to_counts([dict(r) for r in db.execute(text(OPEN_TO_SQL), {"sport": sport}).mappings()])}


def card(s, when: datetime, names: dict) -> dict:
    """One group on Discover: the preview's basics, with the spot's and route's names."""
    out = views.preview(s, when)
    n = names.get(getattr(s, "id", None)) or {}
    routes = (((n.get("config") or {}).get("expedition") or {}).get("routes") or [])
    route = next((r for r in routes if r.get("slug") == s.route), None)
    out.update({"spot_name": n.get("spot_name") or s.spot, "route_name": route.get("name") if route else None})
    return out


def listing(by_id: dict, when: datetime, names: dict) -> list[dict]:
    """The groups to show, soonest first: public, still open to new people, not started. Pure, for tests."""
    cards = [card(s, when, names) for s in by_id.values()
             if s.visibility == "public" and s.stage == "open" and s.start > when]
    return sorted((c for c in cards if c.get("open_to_new")), key=lambda c: (c["start"], c["code"]))


def groups(db, now_local: datetime) -> dict:
    now_utc = mapping.to_utc(now_local)
    ids = [str(r[0]) for r in db.execute(text(IDS_SQL), {"now": now_utc, "until": now_utc + timedelta(days=DAYS)})]
    if not ids:
        return {"groups": [], "days": DAYS}
    _, by_id, _ = store.load(db, ids, NOBODY, now_local, lock=False)
    names = {str(r["id"]): dict(r) for r in db.execute(text(NAMES_SQL), {"ids": ids}).mappings()}
    return {"groups": listing(by_id, now_local, names), "days": DAYS}
