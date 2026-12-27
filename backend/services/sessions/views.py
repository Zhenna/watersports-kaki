"""What each person sees about groups: a day's list for Plan ahead, and one session's page. Pure: no database.

Every rule comes from engine.py. Whether a button shows is decided by trying the action on a copy of the world (can()),
so a screen can never offer something the rules would refuse.

Names are short everywhere ("Ann T."), members never see anyone's own gender or year of birth (only totals), and
people outside a group never see its totals or its members.
"""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta

from . import day_plan
from .engine import CUTOFF, LEVEL_NAMES, LEVELS, Refused, Session, World, equipment, operator_check

DAYS_AHEAD = 8                  # today (Right now) and the 7 days Plan ahead shows
STATUS_KEYS = {"Gathering": "gathering", "Confirming": "confirming", "Group formed": "formed",
               "Requirements unmet": "needs_lead", "Didn't form": "didnt_form", "Cancelled": "cancelled",
               "Completed": "completed"}


def short_name(display: str) -> str:
    """"Zhenna Lu" -> "Zhenna L."; one word stays as it is."""
    words = (display or "").split()
    if not words:
        return "A member"
    if len(words) == 1:
        return words[0]
    return f"{words[0]} {words[-1][0].upper()}."


def can(s: Session, when: datetime, who: str, action: str, *args, **kw) -> bool:
    """Would this action be allowed right now? Tried on a copy, so nothing changes."""
    w2 = copy.deepcopy(s.world)
    s2 = next(x for x in w2.sessions.values() if x.code == s.code)
    n = len(w2.log)
    s2.act(when, who, action, *args, **kw)
    return not any("refused —" in text for _, text in w2.log[n:])


def can_join(s: Session, when: datetime, who: str) -> bool:
    """Joinable by this person (with a yes to sit-on-top, or the level they'd need), via the listing."""
    if who in s.members:
        return False
    kw = {"level": s.level_required} if s.kind == "expedition" else {"sit_on_top_ok": True}
    return can(s, when, who, "join", **kw)


def card(s: Session, when: datetime, people_names: dict) -> dict:
    """One line in a list: enough to choose, nothing about who else is in it."""
    org = s.world.people.get(s.organiser)
    return {
        "code": s.code,
        "start": s.start.isoformat(), "end": s.end.isoformat(),
        "kind": s.kind, "route": s.route, "level_required": s.level_required,
        "women_only": s.women_only,
        "joined": len(s.active()), "maximum": s.maximum, "minimum": s.minimum,
        "started_by": short_name(org.display if org else ""),
        "status": STATUS_KEYS[s.status(when)],
    }


def day_list(world: World, when: datetime, viewer: str, sport: str, spot: str, day: date) -> dict:
    """Plan ahead: the groups this person could join on that day, a count for each of the next 7 days, and the
    groups they're already in."""
    mine, by_day = [], {}
    for s in world.sessions.values():
        if s.code != s.codes[-1] or s.sport != sport:
            continue
        m = s.members.get(viewer)
        if m and (m.active or m.state == "waiting") and s.stage == "open" and s.end > when:
            mine.append(s)
            continue
        if s.spot == spot and s.visibility == "public" and s.stage == "open" and can_join(s, when, viewer):
            by_day.setdefault(s.start.date(), []).append(s)
    days = [when.date() + timedelta(days=i) for i in range(DAYS_AHEAD)]
    return {
        "day": day.isoformat(),
        "groups": [card(s, when, {}) for s in sorted(by_day.get(day, []), key=lambda x: x.start)],
        "counts": [{"day": d.isoformat(), "groups": len(by_day.get(d, []))} for d in days],
        "mine": [dict(card(s, when, {}), spot=s.spot, **({"waiting": True} if s.members[viewer].state == "waiting" else {}))
                 for s in sorted(mine, key=lambda x: x.start)],
    }


def _totals(s: Session, when: datetime, names) -> dict:
    people = [s.world.people[n] for n in names]
    gender = {"female": sum(p.gender == "woman" for p in people), "male": sum(p.gender == "man" for p in people)}
    gender["not_specified"] = len(people) - gender["female"] - gender["male"]
    ages = {}
    for p in people:
        band = f"{(when.year - p.birth_year) // 10 * 10}s" if p.birth_year else "not specified"
        ages[band] = ages.get(band, 0) + 1
    levels = {}
    for n in names:
        m = s.members[n]
        key = LEVEL_NAMES[m.level] if m.level else "not specified"
        levels[key] = levels.get(key, 0) + 1
    return {"gender": gender, "ages": dict(sorted(ages.items())), "levels": dict(sorted(levels.items())),
            "up_for_food": sum(1 for n in names if s.members[n].up_for_food)}


def _name(s: Session, n: str | None, viewer: str) -> str | None:
    if not n:
        return None
    if n == viewer:
        return "You"
    p = s.world.people.get(n)
    return short_name(p.display if p else "")


def _said(s: Session, m) -> str:
    if m.level:
        return LEVEL_NAMES[m.level]
    return "Sit-on-top is fine" if m.sit_on_top_ok else "Not specified"


REPORT_DAYS = 7                     # Report and Block stay on a group's page until 7 days after it


def member_ref(s: Session, n: str) -> str:
    """A member's reference on one group's page, for Report and Block. Not their id; the same on every load."""
    import hashlib
    return hashlib.sha256(f"m:{getattr(s, 'id', None) or s.codes[0]}:{n}".encode()).hexdigest()[:12]


def own_token(s: Session, viewer: str) -> str | None:
    """This member's invite link token: the organiser's is the session's; everyone else has their own."""
    if viewer == s.organiser:
        return getattr(s, "invite_token", None)
    return next((t for t, n in getattr(s, "member_tokens", {}).items() if n == viewer), None)


def session_page(s: Session, when: datetime, viewer: str, *, via_link: bool = False, via: str | None = None) -> dict:
    """The session page for this person. Outsiders get the public details or Not available; members get the rest.
    via_link: they came with the organiser's link. via: they came with that member's own link."""
    me = s.members.get(viewer)
    member = bool(me and (me.active or (s.stage != "open" and me.state == "going")))
    org = s.world.people.get(s.organiser)
    base = {
        "code": s.code,
        "status": STATUS_KEYS[s.status(when)],
        "start": s.start.isoformat(), "end": s.end.isoformat(),
        "sport": s.sport, "spot": s.spot, "kind": s.kind, "route": s.route,
        "level_required": s.level_required, "level_name": LEVEL_NAMES.get(s.level_required or "", None),
        "women_only": s.women_only, "visibility": s.visibility,
        "joined": len(s.active()), "going": len(s.going()), "minimum": s.minimum, "maximum": s.maximum,
        "started_by": short_name(org.display if org else ""),
        "confirm_opens": s.opens.isoformat(), "cutoff": s.cutoff.isoformat(),
        "registration_open": s.registration_open and not s.locked_at, "locked": s.locked_at is not None,
        "equipment": equipment(s.sport), "operator_check": operator_check(s.sport),
    }
    sharer = s.members.get(via) if via else None
    via_ok = bool(sharer and sharer.active)
    if me is not None and me.state == "waiting" and s.stage == "open":
        base.update({"available": True, "request": {"waiting": True, "invited_by": _name(s, me.invited_by, viewer)},
                     "actions": {"withdraw": True}})
        return base
    invited_by = s.invitations.get(viewer) if viewer in s.invitations else None
    invited = viewer in s.invitations
    if not member:
        hidden = (s.visibility == "invite_only" and not via_link and not via_ok and not invited) \
            or (me is not None and me.state in ("removed", "declined", "lapsed")) \
            or (s.women_only and s.world.people.get(viewer) and s.world.people[viewer].gender != "woman")
        if hidden:
            return {"code": s.code, "available": False}
        base["available"] = True
        answer = {"level": s.level_required} if s.kind == "expedition" else {"sit_on_top_ok": True}
        if via_link:
            join = can(s, when, viewer, "join", route="link", **answer)
        elif via_ok:
            join = can(s, when, viewer, "join", route="member_link", via=via, **answer)
            asks = s.visibility == "invite_only" and not (via == s.organiser and not s.organiser_out)
            base["invited_by"] = _name(s, via, viewer)
            if asks:
                base["asks"] = True              # a request: the organiser approves
        elif invited:                            # invited as a past kaki
            join = can(s, when, viewer, "join", route="past_kaki_invite", **answer)
            base["invited_by"] = _name(s, invited_by, viewer)
            if s.visibility == "invite_only" and invited_by and not (invited_by == s.organiser and not s.organiser_out):
                base["asks"] = True
        else:
            join = can_join(s, when, viewer)
        base["actions"] = {"join": join}
        if not base["actions"]["join"] and s.stage == "open" and len(s.active()) >= s.maximum:
            base["full"] = True
        return base

    shown = s.active() if s.stage == "open" else s.going()
    def label(n, m):
        if m.state == "going":
            return "going"
        return "not_answered" if (s.opens <= when or s.locked_at) else "joined"
    members = []
    for n, m in sorted(shown.items(), key=lambda kv: (kv[0] != s.organiser, kv[1].state != "going")):
        p = s.world.people.get(n)
        members.append({
            "name": "You" if n == viewer else short_name(p.display if p else ""),
            "you": n == viewer, "state": label(n, m),
            "organiser": n == s.organiser and not s.organiser_out,
            "lead": m.lead, "sweep": m.sweep, "checks_with_operator": m.checks_with_operator,
        })
        if n != viewer:                    # what Report and Block send: never the person's id
            members[-1]["ref"] = member_ref(s, n)
        if viewer == s.organiser:          # only the organiser sees each member's level, to plan the kayaks,
            members[-1]["member"] = n      # and the key Remove needs
            members[-1]["level"] = LEVEL_NAMES.get(m.level) if m.level else (
                "Sit-on-top is fine" if m.sit_on_top_ok else "Not specified")
    def holder(attr):
        n = next((x for x, m in s.members.items() if m.active and getattr(m, attr)), None)
        if n is None:
            return None
        return "You" if n == viewer else short_name(s.world.people[n].display)
    roles = {"operator": holder("checks_with_operator")}
    if s.kind == "expedition":
        roles.update({"lead": holder("lead"), "sweep": holder("sweep"), "guide_booked": s.guide_booked})
    actions = {
        "going": can(s, when, viewer, "going"),
        "out": can(s, when, viewer, "out"),
        "leave": can(s, when, viewer, "leave"),
        "cancel": can(s, when, viewer, "cancel"),
        "check_in": can(s, when, viewer, "check_in"),
        "food": me.up_for_food if me else False,
        "take_operator": not me.checks_with_operator and can(s, when, viewer, "check_with_operator"),
    }
    if s.kind == "expedition":
        actions["lead"] = not me.lead and can(s, when, viewer, "lead")
        actions["sweep"] = not me.sweep and can(s, when, viewer, "sweep")
        actions["guide_booked"] = not s.guide_booked and can(s, when, viewer, "guide_booked")
    if viewer == s.organiser:
        actions["reschedule"] = not s.locked_at and s.stage == "open" and when < s.cutoff
        actions["close"] = can(s, when, viewer, "close") and s.registration_open
        actions["reopen"] = can(s, when, viewer, "reopen") and not s.registration_open
        actions["remove"] = ([{"member": n, "name": short_name(s.world.people[n].display)}
                              for n, m in shown.items() if n != viewer and m.state == "joined"]
                             if (not s.locked_at and s.stage == "open") else [])
    if s.visibility == "invite_only" and s.stage == "open" and not s.locked_at and me.active:
        base["invite_token"] = own_token(s, viewer)
        base["invite_needs_approval"] = viewer != s.organiser
    if viewer == s.organiser and s.stage == "open":
        base["requests"] = [{"member": n, "name": _name(s, n, viewer), "invited_by": _name(s, m.invited_by, viewer),
                             "said": _said(s, m)}
                            for n, m in s.members.items() if m.state == "waiting"]
    base["can_report"] = when <= s.end + timedelta(days=REPORT_DAYS)
    base.update(day_plan.page_part(s, when, viewer, lambda n: _name(s, n, viewer)))
    base.update({
        "available": True, "member": True, "you": me.state,
        "organiser_line": s.organiser_line(),
        "members": members, "roles": roles, "totals": _totals(s, when, list(shown)), "actions": actions,
        "checked_in": me.checked_in,
        "schedule_version": s.schedule_version,
    })
    return base


def preview(s: Session, when: datetime) -> dict:
    """What anyone sees before signing in, from a shared link: a public group's basics (when, where, how many have
    joined, who started it) and nothing about who is in it. An invite-only group shows nothing."""
    if s.visibility != "public":
        return {"code": s.code, "available": False, "invite_only": True}
    org = s.world.people.get(s.organiser)
    return {
        "code": s.code, "available": True, "preview": True,
        "status": STATUS_KEYS[s.status(when)],
        "start": s.start.isoformat(), "end": s.end.isoformat(),
        "sport": s.sport, "spot": s.spot, "kind": s.kind, "route": s.route,
        "level_required": s.level_required, "level_name": LEVEL_NAMES.get(s.level_required or "", None),
        "women_only": s.women_only, "visibility": s.visibility,
        "joined": len(s.active()), "going": len(s.going()), "minimum": s.minimum, "maximum": s.maximum,
        "started_by": short_name(org.display if org else ""),
        "confirm_opens": s.opens.isoformat(), "cutoff": s.cutoff.isoformat(),
        "open_to_new": s.stage == "open" and s.registration_open and not s.locked_at and len(s.active()) < s.maximum
        and when < s.cutoff,
    }


def find(world: World, code: str, viewer: str) -> dict:
    """Find a session by a code, current or rescheduled."""
    s = world.find_session(code)
    if s is None:
        return {"found": False}
    if s.visibility == "invite_only" and not (viewer in s.members and s.members[viewer].active):
        return {"found": True, "available": False}
    out = {"found": True, "available": True, "code": s.code}
    if code != s.code:
        out["moved_to"] = s.start.isoformat()
    return out
