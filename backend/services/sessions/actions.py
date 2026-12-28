"""Doing things to groups: start one, join one, and every answer, role and organiser action.

Each function takes an open database session `db` and never commits (the route commits; the rolled-back test throws
it away). Each one: locks and loads what the rules need (the session, and the person's other groups for the overlap
rule), applies the clock, tries the action in the engine, and writes the result. If the rules refuse, it raises
Refusal with the reason and writes nothing about the action (the clock's changes are still saved).
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from sqlalchemy import text

from . import chat, day_plan, mapping, store, views
from .engine import H, LEVELS

GROUP_SPORTS = ("kayak",)            # the pilot; other public sports switch on with their own settings
DAYS_AHEAD = views.DAYS_AHEAD
RECREATIONAL_HOURS = 2
MAX_SIZE = 12


class Refusal(Exception):
    """The rules said no. str(e) is the reason, for the page to show."""


SPOT_SQL = (
    "SELECT a.id AS activity_id, sp.id AS spot_id, sp.is_public, sa.config "
    "FROM spot_activities sa JOIN activities a ON a.id = sa.activity_id JOIN spots sp ON sp.id = sa.spot_id "
    "WHERE a.slug = :sport AND sp.slug = :spot"
)
RULE_SQL = ("SELECT operator_id, min_size, max_size, version FROM operator_rules "
            "WHERE activity_id = :a AND spot_id = :s ORDER BY (kind = :kind) DESC, updated_at DESC LIMIT 1")
VIEWER_SESSIONS_SQL = ("SELECT m.session_id FROM session_members m JOIN activity_sessions s ON s.id = m.session_id "
                       "WHERE m.user_id = CAST(:u AS uuid) AND m.state IN ('joined', 'going') AND s.stage = 'open'")


def plan_new(*, kind: str, route_slug, maximum: int, expedition_cfg, rule) -> dict:
    """Size, length and level for a new session, from the operator's rule or the route. Pure."""
    if kind not in ("recreational", "expedition"):
        raise Refusal("Pick Recreational or Expedition.")
    if not isinstance(maximum, int) or not 2 <= maximum <= MAX_SIZE:
        raise Refusal(f"The group size must be between 2 and {MAX_SIZE}.")
    op_max = rule["max_size"] if rule else None
    if kind == "recreational":
        if route_slug:
            raise Refusal("A recreational group has no route.")
        return {"minimum": max(2, (rule or {}).get("min_size") or 2), "maximum": maximum, "operator_max": op_max,
                "duration": RECREATIONAL_HOURS * H, "level_required": None, "route": None}
    routes = {r["slug"]: r for r in ((expedition_cfg or {}).get("routes") or [])}
    r = routes.get(route_slug or "")
    if r is None:
        raise Refusal("Pick one of this spot's routes.")
    if r.get("min_level") not in LEVELS:
        raise Refusal("This route has no level WSK can check yet.")
    return {"minimum": max(2, int(r["min_paddlers"])), "maximum": maximum, "operator_max": op_max,
            "duration": timedelta(hours=float(r["window_hours"])), "level_required": r["min_level"],
            "route": route_slug}


def _attempt(s, when, who, action, *args, **kw):
    """Run one engine action; raise Refusal if the rules refused it."""
    n = len(s.world.log)
    s.act(when, who, action, *args, **kw)
    for _, line in s.world.log[n:]:
        if "refused —" in line:
            raise Refusal(line.split("refused —", 1)[1].strip())


def _viewer_ids(db, viewer):
    return [str(r[0]) for r in db.execute(text(VIEWER_SESSIONS_SQL), {"u": viewer})]


def create(db, viewer: str, body: dict, now: datetime, *, show_private: bool = False) -> dict:
    """Start a group. body: sport, spot, start (local), kind, route, maximum, visibility, women_only,
    sit_on_top_ok or level, check_with_operator. Returns the new session's page."""
    sport, spot = body.get("sport"), body.get("spot")
    if sport not in GROUP_SPORTS:
        raise Refusal("Groups are open for kayaking first.")
    row = db.execute(text(SPOT_SQL), {"sport": sport, "spot": spot}).mappings().one_or_none()
    if row is None or not (row["is_public"] or show_private):
        raise Refusal("That spot isn't available for this sport.")
    start = body.get("start")
    if not isinstance(start, datetime) or start.minute % 15 or start.second:
        raise Refusal("Pick a start time on the quarter hour.")
    if not (now.date() <= start.date() < now.date() + timedelta(days=DAYS_AHEAD)):
        raise Refusal("Pick a day in the next week.")
    kind = body.get("kind", "recreational")
    rule = db.execute(text(RULE_SQL), {"a": row["activity_id"], "s": row["spot_id"], "kind": kind}).mappings().one_or_none()
    plan = plan_new(kind=kind, route_slug=body.get("route"), maximum=body.get("maximum", 5),
                    expedition_cfg=(row["config"] or {}).get("expedition"), rule=dict(rule) if rule else None)
    visibility = body.get("visibility", "public")
    if visibility not in ("public", "invite_only"):
        raise Refusal("Pick Public or Invite only.")
    try:
        phone = day_plan.normalise_phone(body.get("phone"))
    except day_plan.PlanProblem as e:
        raise Refusal(str(e))

    world, by_id, before = store.load(db, _viewer_ids(db, viewer), viewer, now)
    store.save_all(db, by_id, before, now)
    n = len(world.log)
    s = world.create(now, viewer, sport=sport, spot=spot, start=start, kind=kind, route=plan["route"],
                     level_required=plan["level_required"], duration=plan["duration"], minimum=plan["minimum"],
                     maximum=plan["maximum"], operator_max=plan["operator_max"], visibility=visibility,
                     women_only=bool(body.get("women_only")), level=body.get("level"),
                     sit_on_top_ok=body.get("sit_on_top_ok", True))
    if s is None:
        reason = next((l.split("refused —", 1)[1].strip() for _, l in world.log[n:] if "refused —" in l), "Not allowed.")
        raise Refusal(reason)
    rules_snapshot = {"operator_rule": {k: (str(v) if k == "operator_id" else v) for k, v in dict(rule).items()}
                      if rule else None, "route": plan["route"], "minimum": plan["minimum"],
                      "maximum": plan["maximum"]}
    sid = store.insert_new(db, s, activity_id=str(row["activity_id"]), spot_id=str(row["spot_id"]),
                           operator_id=str(rule["operator_id"]) if rule else None, created_by=viewer,
                           invite_token=secrets.token_urlsafe(24), rules_snapshot=rules_snapshot, now_local=now)
    s.day_plan = None
    if phone:
        day_plan.set_organiser_phone(db, sid, phone, mapping.to_utc(now))
        s.day_plan = {"organiser_phone": phone}
    if body.get("check_with_operator"):
        snap = mapping.snapshot(s)
        _attempt(s, now, viewer, "check_with_operator")
        store.save(db, s, snap, now, actor=viewer)
    if body.get("idea"):                       # started from "What should we try next?": tell the others who'd go
        from . import ideas
        ideas.queue_organised(db, sid, str(body["idea"]), viewer, mapping.to_utc(now))
    page = views.session_page(s, now, viewer)
    page["invite_token"] = s.invite_token
    return page


def _uuid_or_none(v):
    import uuid
    try:
        return str(uuid.UUID(str(v)))
    except (ValueError, TypeError):
        return None


def _load_for(db, code: str, viewer: str, now: datetime, *, with_viewer_sessions=False, also=None):
    """also: another person whose sessions are needed too (approve checks the requester's overlaps)."""
    ids = store.session_ids_by_code(db, code)
    if not ids:
        raise LookupError(code)
    extra = _viewer_ids(db, viewer) if with_viewer_sessions else []
    if also:
        extra += _viewer_ids(db, also)
    world, by_id, before = store.load(db, ids + extra, viewer, now)
    return world, by_id, before, by_id[ids[0]]


def join(db, code: str, viewer: str, body: dict, now: datetime) -> dict:
    """Join a group: from the listing, or with the invite link's token. body: sit_on_top_ok or level, t."""
    world, by_id, before, s = _load_for(db, code, viewer, now, with_viewer_sessions=True)
    store.save_all(db, by_id, before, now)                    # the clock, whatever happens next
    before = {sid: mapping.snapshot(x) for sid, x in by_id.items()}
    route, via = link_route(s, body.get("t"))
    if route == "listing" and viewer in s.invitations:          # invited as a past kaki
        route, via = "past_kaki_invite", s.invitations[viewer] or None
    kw = {"route": route, "via": via}
    if s.kind == "expedition":
        kw["level"] = body.get("level")
    else:
        kw["sit_on_top_ok"] = body.get("sit_on_top_ok")
        if body.get("sit_on_top_ok") is False:
            kw["level"] = body.get("level") if body.get("level") in LEVELS else None
            if kw["level"] is None:
                raise Refusal("Say your level, or that a sit-on-top is fine.")
    _attempt(s, now, viewer, "join", **kw)
    store.save(db, s, before[s.id], now, actor=viewer)
    if s.members.get(viewer) and s.members[viewer].active:
        chat.system(db, s.id, f"{chat.name_of(s, viewer)} joined")
    return views.session_page(s, now, viewer, via_link=route == "link", via=via)


def post_plan(db, code: str, viewer: str, body: dict, now: datetime) -> dict:
    """Post or change the day plan, and/or the poster's number. body: operator_name, meet_at, meet_time, note, phone
    (only the keys sent are changed)."""
    world, by_id, before, s = _load_for(db, code, viewer, now)
    store.save_all(db, by_id, before, now)                    # the clock, whatever happens next
    try:
        day_plan.post(db, s, now, viewer, body, mapping.to_utc(now))
    except day_plan.PlanProblem as e:
        raise Refusal(str(e))
    if body.get("operator_name"):
        chat.system(db, s.id, chat.plan_line(s.day_plan or {}))
    return views.session_page(s, now, viewer)


def link_route(s, token):
    """Which link was used: the organiser's (route link), a member's own (member_link, via them) or none (listing)."""
    if token and token == getattr(s, "invite_token", None):
        return "link", None
    member = getattr(s, "member_tokens", {}).get(token) if token else None
    if member:
        return "member_link", member
    return "listing", None


ACTIONS = {"going", "out", "leave", "cancel", "check_in", "undo_check_in", "food", "lead", "sweep",
           "approve", "decline", "withdraw",
           "check_with_operator", "step_down", "guide_booked", "close", "reopen", "remove", "reschedule"}


def act(db, code: str, viewer: str, action: str, body: dict, now: datetime) -> dict:
    """Any other action on a session. body carries what an action needs: on (food), role (step_down),
    member (remove: the member's key from the page), start (reschedule), seen_version (going)."""
    if action not in ACTIONS:
        raise Refusal("Unknown action.")
    also = _uuid_or_none(body.get("member")) if action == "approve" else None
    world, by_id, before, s = _load_for(db, code, viewer, now, with_viewer_sessions=(action == "reschedule"),
                                        also=also or None)
    store.save_all(db, by_id, before, now)
    before = mapping.snapshot(s)
    args, kw = (), {}
    if action == "food":
        kw["on"] = bool(body.get("on", True))
    elif action == "step_down":
        if body.get("role") not in ("lead", "sweep", "operator"):
            raise Refusal("Which role?")
        args = (body["role"],)
    elif action in ("remove", "approve", "decline"):
        target = str(body.get("member") or "")
        if target not in s.members:
            raise Refusal("That person isn't in this group.")
        args = (target,)
    elif action == "reschedule":
        start = body.get("start")
        if not isinstance(start, datetime) or start.minute % 15 or start.second:
            raise Refusal("Pick a start time on the quarter hour.")
        if not (now.date() <= start.date() < now.date() + timedelta(days=DAYS_AHEAD)):
            raise Refusal("Pick a day in the next week.")
        args = (start,)
    elif action == "going" and body.get("seen_version") is not None:
        kw["seen_version"] = int(body["seen_version"])
    status_before = s.status(now)
    was_going = bool(s.members.get(viewer) and s.members[viewer].state == "going")
    _attempt(s, now, viewer, action, *args, **kw)
    store.save(db, s, before, now, actor=viewer)
    if action in ("leave", "withdraw") and not (s.members.get(viewer) and s.members[viewer].active):
        chat.system(db, s.id, f"{chat.name_of(s, viewer)} left")
    elif action == "remove":
        chat.system(db, s.id, f"{chat.name_of(s, args[0])} is no longer in the group")
    elif action == "reschedule" and s.start == args[0]:
        chat.system(db, s.id, chat.moved_line(s))
    elif action == "out" and was_going and s.members[viewer].state == "out":
        chat.system(db, s.id, f"{chat.name_of(s, viewer)} can't make it \u00b7 {len(s.going())} going")
        if s.stage == "didnt_form":
            chat.system(db, s.id, "\u26a0\ufe0f Not enough people are going now, so this group won't go ahead.")
    elif action == "cancel" and s.stage == "cancelled":
        chat.system(db, s.id, "\u274c The organiser cancelled this group. You can still chat here for 7 days.")
    if status_before != "Group formed" and s.status(now) == "Group formed":
        chat.system(db, s.id, f"\u2705 Group confirmed \u00b7 {len(s.going())} going")
    return views.session_page(s, now, viewer)
