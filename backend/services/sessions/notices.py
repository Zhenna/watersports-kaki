"""Notifications: what needs this person now, across their groups, for the banner above Conditions and Discover.

Things to do (urgency "action", yellow), in order of their deadline:
  going    "Are you going?" from when answers open until you answer or the cut-off (3 hours before).
  plan     "Post the day plan" to whoever checks with the operator and the organiser, from 2 days before answers
           open until the plan is posted or the cut-off.
  request  "<name> asked to join", to the organiser of an invite-only group, until approved, declined or lapsed.
  here     "Tap I'm here" from 1 hour before the start until midnight, until you check in.
Changes to a group (urgency "alert", red), which the person can dismiss (the app remembers that in the browser):
  moved      the organiser moved the group, for 7 days or until it starts (not shown to the organiser).
  cancelled  the organiser cancelled it, until the end of the group's day (not shown to the organiser).
  didnt_form too few were going, until the end of the group's day.

Nothing here changes a group: each item only points at an action the group page already has.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import text

from . import day_plan, mapping, store
from .views import _name, can

PLAN_FROM = timedelta(days=2)       # "Post the day plan" from 2 days before answers open
MOVED_FOR = timedelta(days=7)

# The groups worth looking at: ones this person is in (or asked to join) that haven't ended, and ones that were
# cancelled or didn't form today or later.
IDS_SQL = (
    "SELECT DISTINCT m.session_id FROM session_members m JOIN activity_sessions s ON s.id = m.session_id "
    "WHERE m.user_id = CAST(:viewer AS uuid) AND m.state IN ('joined', 'going', 'waiting') "
    "AND s.starts_at >= :since AND s.stage IN ('open', 'cancelled', 'didnt_form')"
)


def _midnight(s) -> datetime:
    return datetime.combine(s.start.date() + timedelta(days=1), datetime.min.time())


def _base(s, kind: str, urgency: str, due: datetime | None) -> dict:
    return {"kind": kind, "urgency": urgency, "code": s.code, "sport": s.sport, "spot": s.spot,
            "start": s.start.isoformat(), "due": due.isoformat() if due else None}


def for_viewer(s, when: datetime, viewer: str) -> list[dict]:
    """This group's notifications for one person."""
    m = s.members.get(viewer)
    if m is None:
        return []
    out = []
    if s.stage == "open":
        if m.state == "joined" and s.opens <= when < s.cutoff and can(s, when, viewer, "going"):
            out.append(dict(_base(s, "going", "action", s.cutoff), schedule_version=s.schedule_version))
        if (viewer in day_plan.missing(s, getattr(s, "day_plan", None))
                and s.opens - PLAN_FROM <= when < s.cutoff):
            out.append(dict(_base(s, "plan", "action", s.opens), opens=s.opens.isoformat()))
        if s.is_organiser(viewer):
            for n, r in s.members.items():
                if r.state == "waiting":
                    out.append(dict(_base(s, "request", "action", s.locked_at or s.cutoff), member=n,
                                    name=_name(s, n, viewer), invited_by=_name(s, r.invited_by, viewer)))
        if (m.state == "going" and not m.checked_in and s.start - timedelta(hours=1) <= when < _midnight(s)
                and can(s, when, viewer, "check_in")):
            plan = getattr(s, "day_plan", None) or {}
            meet = plan.get("meet_time")
            out.append(dict(_base(s, "here", "action", _midnight(s)), meet_at=plan.get("meet_at"),
                            meet_time=meet.strftime("%H:%M") if meet else None))
        if (m.active and viewer != s.organiser and s.changed_at and s.schedule_version > 1
                and when - s.changed_at < MOVED_FOR and when < s.start):
            out.append(dict(_base(s, "moved", "alert", None), key=f"moved:{s.code}"))
    elif s.stage == "cancelled" and m.active and viewer != s.organiser and when < _midnight(s):
        out.append(dict(_base(s, "cancelled", "alert", None), key=f"cancelled:{s.code}"))
    elif s.stage == "didnt_form" and m.active and when < _midnight(s):
        out.append(dict(_base(s, "didnt_form", "alert", None), key=f"didnt_form:{s.code}"))
    return out


def collect(sessions, when: datetime, viewer: str) -> list[dict]:
    """Everything for this person, things to do first (soonest deadline first), then changes (soonest group
    first)."""
    items = [i for s in sessions for i in for_viewer(s, when, viewer)]
    acts = sorted((i for i in items if i["urgency"] == "action"), key=lambda i: (i["due"], i["start"]))
    alerts = sorted((i for i in items if i["urgency"] != "action"), key=lambda i: i["start"])
    return acts + alerts


def for_user(db, viewer: str, now_local: datetime) -> list[dict]:
    """Load this person's groups (applying the clock, as every page does) and collect their notifications. The
    caller commits."""
    since = datetime.combine(now_local.date(), datetime.min.time())
    ids = [str(r[0]) for r in db.execute(text(IDS_SQL), {"viewer": viewer, "since": mapping.to_utc(since)}).all()]
    world, by_id, before = store.load(db, ids, viewer, now_local)
    store.save_all(db, by_id, before, now_local)
    return collect(by_id.values(), now_local, viewer)
