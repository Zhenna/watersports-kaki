"""The day plan: which operator, where and when to meet, and a number to call on the day.

Whoever checks with the operator posts it (the organiser can too, and holds that job until someone takes it).
Members see it as soon as it's posted; it goes in the "Are you going?" email, so people decide knowing the plan.

The organiser's number is optional: members can reach them in the group chat. If they give one, it's shown only to
members who are going, and only once the group is confirmed (Group formed): it's for someone who can't find the group
on the day. If the organiser isn't going, the number of the member who checks with the operator is shown instead, if
they gave one. Without a number, people going are pointed to the chat. Numbers are deleted 7 days after the group's
day (purge_numbers), the same as the chat.

The rules engine (engine.py) doesn't know about any of this: the plan never changes who is in a group or whether it
goes ahead, so the scenario transcripts stay as they are.
"""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta

from sqlalchemy import text

OPERATOR_MAX, MEET_AT_MAX, NOTE_MAX = 80, 120, 200
ALERT_BEFORE_OPENS = timedelta(hours=6)     # still no plan 6 hours before "Are you going?": an alert
KEEP_NUMBERS_DAYS = 7                       # numbers go 7 days after the group's day, with the chat

PLANS_SQL = ("SELECT session_id, operator_name, meet_at, meet_time, note, posted_by, organiser_phone, helper_phone, "
             "helper_id FROM session_day_plans WHERE session_id = ANY(CAST(:ids AS uuid[]))")


class PlanProblem(ValueError):
    """Something in the form isn't right. str(e) is the sentence to show."""


# ---------- pure ----------
def normalise_phone(raw) -> str | None:
    """"91234567", "9123 4567", "+65 9123-4567" -> "+65 9123 4567". Other countries: "+" and 8 to 15 digits.
    Blank -> None (clears it)."""
    s = re.sub(r"[\s\-().]", "", str(raw or ""))
    if not s:
        return None
    if s.startswith("0065"):
        s = "+65" + s[4:]
    if s.startswith("+65"):
        s = s[3:]
    if re.fullmatch(r"[3689]\d{7}", s):
        return f"+65 {s[:4]} {s[4:]}"
    if re.fullmatch(r"\+\d{8,15}", s):
        return s
    raise PlanProblem("Enter a phone number, like 9123 4567 (or with + and the country code).")


def parse_meet_time(raw) -> time | None:
    """"09:45" (from the page's time picker) -> 09:45. Blank -> None."""
    s = str(raw or "").strip()
    if not s:
        return None
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", s)
    if not m:
        raise PlanProblem("Pick a meeting time.")
    return time(int(m.group(1)), int(m.group(2)))


def clean_text(raw, limit: int, what: str) -> str | None:
    s = " ".join(str(raw or "").split())
    if len(s) > limit:
        raise PlanProblem(f"{what} can be up to {limit} characters.")
    return s or None


def checker(s) -> str | None:
    """The member who checks with the operator, if anyone has taken it."""
    return next((n for n, m in s.members.items() if m.active and m.checks_with_operator), None)


def may_post(s, when: datetime, viewer: str) -> bool:
    """The organiser, or whoever checks with the operator, while the group is still to come."""
    me = s.members.get(viewer)
    if s.stage != "open" or when >= s.end or not me or not me.active:
        return False
    return s.is_organiser(viewer) or me.checks_with_operator


def confirmed(s, when: datetime) -> bool:
    return s.stage == "open" and when < s.end and s.status(when) == "Group formed"


def contact(s, plan: dict | None, pool: dict | None = None) -> tuple[str, str, str] | None:
    """(who, role, number) to call on the day: the organiser if they're going and gave a number, else whoever checks
    with the operator, if they're going and gave theirs. pool: who counts (default: the members going)."""
    plan = plan or {}
    going = s.going() if pool is None else pool
    if s.organiser in going and not s.organiser_out and plan.get("organiser_phone"):
        return s.organiser, "organiser", plan["organiser_phone"]
    helper = str(plan["helper_id"]) if plan.get("helper_id") else None
    if helper and helper in going and plan.get("helper_phone"):
        return helper, "checks with the operator", plan["helper_phone"]
    return None


def page_part(s, when: datetime, viewer: str, name) -> dict:
    """What a member's page carries about the plan. name(user_id) -> "You" / "Ann T."."""
    plan = getattr(s, "day_plan", None) or {}
    me = s.members.get(viewer)
    out: dict = {"day_plan": None}
    if plan.get("operator_name") or plan.get("meet_at") or plan.get("meet_time"):
        mt = plan.get("meet_time")
        out["day_plan"] = {"operator": plan.get("operator_name"), "meet_at": plan.get("meet_at"),
                           "meet_time": mt.strftime("%H:%M") if mt else None, "note": plan.get("note"),
                           "posted_by": name(str(plan["posted_by"])) if plan.get("posted_by") else None}
    who = checker(s)
    org_active = s.organiser in s.active() and not s.organiser_out
    out["plan_by"] = name(who) if who else (name(s.organiser) if org_active else None)
    out["plan_by_organiser"] = not who
    can_post = may_post(s, when, viewer)
    out["can_post_plan"] = can_post
    if can_post:                                      # their own number, to show in the form
        if s.is_organiser(viewer):
            out["my_phone"], out["phone_role"] = plan.get("organiser_phone"), "organiser"
        else:
            mine = plan.get("helper_phone") if str(plan.get("helper_id") or "") == viewer else None
            out["my_phone"], out["phone_role"] = mine, "helper"
        out["meet_default"] = (s.start - timedelta(minutes=15)).strftime("%H:%M")
    c = contact(s, plan)
    if c and me and me.state == "going" and confirmed(s, when):
        out["contact"] = {"name": name(c[0]), "role": c[1], "phone": c[2]}
    elif me and me.state == "going" and confirmed(s, when):
        out["contact_chat"] = True                    # no number: "Can't find the group? Message them in the chat."
    elif s.stage == "open" and when < s.end:
        later = c or contact(s, plan, s.active())
        if later:                                     # "Zhenna's number shows here once the group is confirmed"
            out["contact_later"] = name(later[0])
    return out


def missing(s, plan: dict | None) -> dict:
    """{user_id: ["plan"]} for the alert 6 hours before "Are you going?": to whoever checks with the operator, and the
    organiser. The number is optional, so it's never asked for."""
    plan = plan or {}
    out: dict = {}
    org = s.organiser if (s.organiser in s.active() and not s.organiser_out) else None
    if not plan.get("operator_name"):
        who = checker(s) or org
        if who:
            out.setdefault(who, []).append("plan")
        if org and org != who:
            out.setdefault(org, []).append("plan")
    return out


# ---------- the database ----------
def purge_numbers(db, now_utc: datetime) -> int:
    """Clear the numbers of groups that ended more than 7 days ago. Returns how many plans were cleared."""
    r = db.execute(text(
        "UPDATE session_day_plans p SET organiser_phone = NULL, helper_phone = NULL, helper_id = NULL "
        "FROM activity_sessions s WHERE p.session_id = s.id AND s.ends_at < :cut "
        "AND (p.organiser_phone IS NOT NULL OR p.helper_phone IS NOT NULL)"),
        {"cut": now_utc - timedelta(days=KEEP_NUMBERS_DAYS)})
    db.commit()
    return r.rowcount or 0

def load_into(db, by_id: dict) -> None:
    """Attach each session's plan (s.day_plan) from session_day_plans."""
    if not by_id:
        return
    rows = db.execute(text(PLANS_SQL), {"ids": list(by_id)}).mappings().all()
    for s in by_id.values():
        s.day_plan = None
    for r in rows:
        s = by_id.get(str(r["session_id"]))
        if s is not None:
            s.day_plan = dict(r)


def _upsert(db, sid: str, values: dict, now_utc: datetime) -> None:
    cols = list(values)
    db.execute(text(
        f"INSERT INTO session_day_plans (session_id, {', '.join(cols)}, updated_at) "
        f"VALUES (CAST(:sid AS uuid), {', '.join(':' + c for c in cols)}, :now) "
        f"ON CONFLICT (session_id) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in cols)}, updated_at = :now"),
        {**values, "sid": sid, "now": now_utc})


def set_organiser_phone(db, sid: str, phone: str | None, now_utc: datetime) -> None:
    _upsert(db, sid, {"organiser_phone": phone}, now_utc)


def post(db, s, when: datetime, viewer: str, body: dict, now_utc: datetime) -> None:
    """Save the plan and/or the poster's number. body: operator_name, meet_at, meet_time ("HH:MM"), note, phone.
    A key left out is left as it is. Raises PlanProblem."""
    if not may_post(s, when, viewer):
        raise PlanProblem("Only the organiser, or whoever checks with the operator, can post the day plan.")
    values: dict = {}
    fields = ("operator_name", "meet_at", "meet_time", "note")
    if any(k in body for k in fields):
        values["operator_name"] = clean_text(body.get("operator_name"), OPERATOR_MAX, "The operator's name")
        values["meet_at"] = clean_text(body.get("meet_at"), MEET_AT_MAX, "Where to meet")
        values["meet_time"] = parse_meet_time(body.get("meet_time"))
        values["note"] = clean_text(body.get("note"), NOTE_MAX, "The note")
        if not values["operator_name"]:
            raise PlanProblem("Say which operator, or the name they go by.")
        if not values["meet_at"] or not values["meet_time"]:
            raise PlanProblem("Say where and when to meet.")
        values["posted_by"] = viewer
        values["posted_at"] = now_utc
    if "phone" in body:
        phone = normalise_phone(body.get("phone"))
        if s.is_organiser(viewer):
            values["organiser_phone"] = phone
        else:
            values["helper_phone"], values["helper_id"] = phone, (viewer if phone else None)
    if values:
        _upsert(db, s.id, values, now_utc)
        plan = dict(getattr(s, "day_plan", None) or {})
        plan.update(values)
        s.day_plan = plan
