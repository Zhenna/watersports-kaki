"""Between database rows and the rules engine. Pure: rows are plain dicts, so this is tested without a database.

load:  world_from_rows(...) builds a World from the rows store.py read.
save:  changes(...) compares a session after an action with the snapshot taken when it was loaded, and returns the
       rows to write: the session's own fields, memberships, check-ins, new codes, events and emails.

The engine works in Singapore time without a time zone; the database stores instants. to_local and to_utc convert.
Members are known to the engine by their user id (as text).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .engine import Member, Person, Session, World

SGT = timezone(timedelta(hours=8))

EMAIL_KINDS = {"Are you going?": "are_you_going", "Group formed": "group_formed", "Didn't form": "didnt_form",
               "Change to your session": "change", "Sessions you're open to": "open_to_digest",
               "Someone is waiting to join": "join_request", "You're in": "join_approved",
               "You're invited": "kaki_invite",
               "Post the day plan": "day_plan_needed",
               "Someone's organising": "idea_organised"}       # queued by the background job, not the engine

# How urgent each email is. action: needs a reply before a deadline (respond_by). alert: plans changed, go or don't.
# info: can wait. Email is the only channel for now; these decide push and in-app behaviour after the app's release.
URGENCY = {"are_you_going": "action", "join_request": "action", "kaki_invite": "action",
           "group_formed": "alert", "didnt_form": "alert", "change": "alert",
           "join_approved": "info", "open_to_digest": "info", "day_plan_needed": "action", "idea_organised": "info"}


def why(s) -> str:
    """Why a Change or Didn't form email: cancelled, no_lead (enough going, but no Lead or guide), lead_lost (still
    open, the Lead left) or not_enough."""
    if s.stage == "cancelled":
        return "cancelled"
    if s.stage == "open":
        return "lead_lost"
    if s.kind == "expedition" and len(s.going()) >= s.minimum:
        return "no_lead"
    return "not_enough"


def respond_by(kind: str, s) -> datetime | None:
    """The deadline of an action email, as an instant: answers and approvals end at the cut-off at the latest."""
    return to_utc(s.cutoff) if URGENCY.get(kind) == "action" and s is not None else None


def to_local(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(SGT).replace(tzinfo=None)


def to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=SGT).astimezone(timezone.utc)


def dedupe_key(kind: str, session_id: str, to: str, schedule_version: int, when: datetime) -> str:
    """One email per event and person: Are you going? once per schedule, Group formed and Didn't form once,
    each change once."""
    if kind == "are_you_going":
        return f"{kind}:{session_id}:{schedule_version}:{to}"
    if kind in ("group_formed", "didnt_form", "join_approved", "kaki_invite"):
        return f"{kind}:{session_id}:{to}"
    return f"{kind}:{session_id}:{to}:{when.isoformat()}"


def world_from_rows(*, sessions, members, codes, people, blocks=(), checkins=(), outbox_keys=(), suffixes=None,
                    invitations=()):
    """sessions: rows of activity_sessions (with sport and spot as slugs). members: session_members rows.
    codes: session_codes rows. people: {id, display_name, gender, birth_year}. blocks: (blocker, blocked) pairs.
    checkins: (session_id, user_id) pairs. outbox_keys: dedupe keys already queued. Returns (world, {id: session})."""
    w = World(suffixes=suffixes)
    for p in people:
        pid = str(p["id"])
        w.people[pid] = Person(pid, p.get("gender") or "", p.get("birth_year"), p.get("display_name") or "")
    w.blocks = {(str(a), str(b)) for a, b in blocks}
    checked = {(str(a), str(b)) for a, b in checkins}
    keys = set(outbox_keys)
    by_id = {}
    for r in sessions:
        sid = str(r["id"])
        start, end = to_local(r["starts_at"]), to_local(r["ends_at"])
        s = Session(w, organiser=str(r["organiser_id"]) if r.get("organiser_id") else "", sport=r["sport"],
                    spot=r["spot"], start=start, duration=end - start, kind=r["kind"], route=r.get("route_slug"),
                    level_required=r.get("level_required"), minimum=r["min_size"], maximum=r["max_size"],
                    visibility=r["visibility"], women_only=bool(r["women_only"]),
                    guide_booked=r.get("guide_booked_at") is not None,
                    registration_open=bool(r["registration_open"]), locked_at=to_local(r.get("roster_locked_at")),
                    stage=r["stage"], cutoff_done=r.get("cutoff_done_at") is not None,
                    schedule_version=r["schedule_version"], created_at=to_local(r.get("created_at")))
        s.id = sid
        s.invite_token = r.get("invite_token")
        s.member_tokens = {}                     # a member's own invite link → that member
        mine = sorted((c for c in codes if str(c["session_id"]) == sid), key=lambda c: (c["status"] == "current",
                                                                                          c["created_at"]))
        s.codes = [c["code"] for c in mine]
        if s.schedule_version > 1 and mine:
            s.changed_at = to_local(mine[-1]["created_at"])
        for m in members:
            if str(m["session_id"]) != sid:
                continue
            uid = str(m["user_id"])
            s.members[uid] = Member(uid, state=m["state"], level=m.get("level_statement"),
                                    sit_on_top_ok=m.get("sit_on_top_ok"), lead=bool(m.get("is_lead")),
                                    sweep=bool(m.get("is_sweep")), checks_with_operator=bool(m.get("checks_with_operator")),
                                    route=m.get("join_route") or "listing", checked_in=(sid, uid) in checked,
                                    up_for_food=bool(m.get("up_for_food")),
                                    invited_by=str(m["invited_by"]) if m.get("invited_by") else None)
            if m.get("invite_token"):
                s.member_tokens[m["invite_token"]] = uid
        om = s.members.get(s.organiser)
        s.organiser_out = bool(s.locked_at and om and om.state in ("out", "left"))
        s.prompted = {u for u in s.members if dedupe_key("are_you_going", sid, u, s.schedule_version, start) in keys}
        s.announced = {u for u in s.members if dedupe_key("group_formed", sid, u, 0, start) in keys}
        for c in s.codes:
            w.sessions[c] = s
        by_id[sid] = s
    for r in invitations:                        # session_invitations rows still standing
        s = by_id.get(str(r["session_id"]))
        if s is not None and not r.get("revoked_at"):
            s.invitations[str(r["recipient_id"])] = str(r["invited_by"]) if r.get("invited_by") else ""
    return w, by_id


MEMBER_FIELDS = ("state", "level", "sit_on_top_ok", "lead", "sweep", "checks_with_operator", "up_for_food", "route")


def snapshot(s: Session) -> dict:
    """What a session looks like now, to compare with after an action."""
    return {
        "session": {k: getattr(s, k) for k in ("start", "duration", "registration_open", "locked_at", "stage",
                                                 "cutoff_done", "guide_booked", "schedule_version", "maximum")},
        "members": {n: {f: getattr(m, f) for f in MEMBER_FIELDS} | {"checked_in": m.checked_in}
                    for n, m in s.members.items()},
        "codes": list(s.codes),
        "invitations": dict(s.invitations),
        "outbox": len(s.world.outbox),
    }


def changes(s: Session, before: dict, when: datetime) -> dict:
    """The rows to write after an action on s. `when` is local time."""
    after = snapshot(s)
    sid = s.id
    out = {"session": {}, "members_new": [], "members_changed": [], "checkins_add": [], "checkins_remove": [],
           "codes_new": [], "codes_retire": [], "events": [], "emails": [], "invitations_new": []}
    for target, inviter in after["invitations"].items():
        if target not in before.get("invitations", {}):
            out["invitations_new"].append({"recipient_id": target, "invited_by": inviter, "expires_at": to_utc(s.cutoff)})
    b, a = before["session"], after["session"]
    if a != b:
        out["session"] = {
            "starts_at": to_utc(s.start), "ends_at": to_utc(s.end), "registration_open": s.registration_open,
            "roster_locked_at": to_utc(s.locked_at), "stage": s.stage,
            "schedule_version": s.schedule_version, "max_size": s.maximum,
            "updated_at": to_utc(when),
        }
        if a["cutoff_done"] and not b["cutoff_done"]:
            out["session"]["cutoff_done_at"] = to_utc(s.cutoff)
        if a["stage"] != b["stage"]:
            out["session"]["stage_changed_at"] = to_utc(when)
            out["events"].append(("stage", None, {"from": b["stage"], "to": a["stage"]}))
        if a["locked_at"] and not b["locked_at"]:
            out["events"].append(("locked", None, {}))
        if a["guide_booked"] and not b["guide_booked"]:
            out["session"]["guide_booked_at"] = to_utc(when)
            out["events"].append(("guide_booked", None, {}))
    for n, m in after["members"].items():
        old = before["members"].get(n)
        row = {"user_id": n, "state": m["state"], "level_statement": m["level"], "sit_on_top_ok": m["sit_on_top_ok"],
               "is_lead": m["lead"], "is_sweep": m["sweep"], "checks_with_operator": m["checks_with_operator"],
               "up_for_food": m["up_for_food"], "join_route": m["route"], "invited_by": s.members[n].invited_by}
        if old is None:
            out["members_new"].append(row)
            out["events"].append(("joined", n, {"route": m["route"]}))
            continue
        diff = {f: (old[f], m[f]) for f in MEMBER_FIELDS if old[f] != m[f]}
        if diff:
            out["members_changed"].append(row)
            if "state" in diff:
                out["events"].append((m["state"], n, {"from": diff["state"][0]}))
            for role in ("lead", "sweep", "checks_with_operator"):
                if role in diff:
                    out["events"].append((role if m[role] else f"{role}_off", n, {}))
        if m["checked_in"] != old["checked_in"]:
            (out["checkins_add"] if m["checked_in"] else out["checkins_remove"]).append(n)
            out["events"].append(("check_in" if m["checked_in"] else "check_in_undone", n, {}))
    for old_code, new_code in zip(after["codes"], after["codes"][1:]):
        if new_code not in before["codes"]:
            out["codes_new"].append({"code": new_code, "starts_at": to_utc(s.start)})
            out["codes_retire"].append({"code": old_code, "replaced_by": new_code})
            out["events"].append(("rescheduled", None, {"from": old_code, "to": new_code}))
    for t, kind, to, _code in s.world.outbox[before["outbox"]:]:
        k = EMAIL_KINDS.get(kind, kind)
        payload = {"code": s.code, "start": s.start.isoformat()}
        if k in ("change", "didnt_form"):         # what happened, for the email's words
            payload["why"] = why(s)
        if k == "kaki_invite":
            payload["invited_by"] = s.invitations.get(to)
        if k == "join_request":                  # who is waiting, and whose link they came through
            payload["waiting"] = [{"user_id": n, "invited_by": m.invited_by} for n, m in s.members.items()
                                  if m.state == "waiting"]
        out["emails"].append({"kind": k, "recipient_id": to, "send_after": to_utc(t),
                              "dedupe_key": dedupe_key(k, sid, to, s.schedule_version, t),
                              "urgency": URGENCY.get(k, "info"), "respond_by": respond_by(k, s),
                              "payload": payload})
    return out
