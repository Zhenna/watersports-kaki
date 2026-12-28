"""Sending the queued group emails (email_outbox) through Resend (or Brevo, if only its key is set).

Each run takes the due rows (send_after has come, not sent or cancelled, fewer than MAX_ATTEMPTS tries), looks at the
session as it is now, and either sends, or cancels the row with a reason when the email no longer makes sense:
  - past its respond_by deadline (an action email that would arrive too late)
  - Are you going?: the session moved since (schedule_version), the person already answered or isn't in it any more
  - Someone is waiting to join: nobody is waiting any more
  - You're in, Group formed: the person isn't in the group any more, or the session stopped
  - the person has no email address
A failed send is tried again on the next run, up to MAX_ATTEMPTS; the error is kept in last_error.

sender=None is a dry run: each email is logged, nothing is sent and nothing in the database changes.
The words are in emails.py. WSK never names the operator itself; a day plan carries the name a member typed.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from . import emails
from .mapping import to_local

log = logging.getLogger("wsk.groups.email")

MAX_ATTEMPTS = 5
BATCH = 50
BREVO_URL = "https://api.brevo.com/v3/smtp/email"

DUE_SQL = (
    "SELECT o.id, o.kind, o.recipient_id, o.session_id, o.dedupe_key, o.payload, o.respond_by, o.attempts, "
    "u.email, u.display_name FROM email_outbox o JOIN users u ON u.id = o.recipient_id "
    "WHERE o.sent_at IS NULL AND o.cancelled_at IS NULL AND o.send_after <= :now AND o.attempts < :max "
    "ORDER BY CASE o.urgency WHEN 'action' THEN 0 WHEN 'alert' THEN 1 ELSE 2 END, o.send_after, o.id "
    "LIMIT :batch FOR UPDATE OF o SKIP LOCKED")
SESSION_SQL = (
    "SELECT s.id, s.starts_at, s.ends_at, s.stage, s.roster_locked_at, s.kind, s.route_slug, s.schedule_version, s.min_size, s.max_size, "
    "s.organiser_id, a.slug AS sport, a.name AS sport_name, sp.name AS spot_name, sa.config, "
    "(SELECT code FROM session_codes c WHERE c.session_id = s.id AND c.status = 'current') AS code, "
    "dp.operator_name, dp.meet_at, dp.meet_time, dp.note AS plan_note, dp.organiser_phone, dp.helper_phone "
    "FROM activity_sessions s JOIN activities a ON a.id = s.activity_id JOIN spots sp ON sp.id = s.spot_id "
    "LEFT JOIN spot_activities sa ON sa.spot_id = s.spot_id AND sa.activity_id = s.activity_id "
    "LEFT JOIN session_day_plans dp ON dp.session_id = s.id "
    "WHERE s.id = CAST(:id AS uuid)")
MEMBERS_SQL = (
    "SELECT m.user_id, m.state, m.invited_by, m.checks_with_operator, u.display_name FROM session_members m "
    "JOIN users u ON u.id = m.user_id WHERE m.session_id = CAST(:id AS uuid)")
ACTIVE = ("joined", "going")


@dataclass
class Decision:
    send: bool
    reason: str = ""


def short_name(display: str | None) -> str:
    """Ann T. (the same as on the group's pages)."""
    from .views import short_name as views_short
    return views_short(display or "")


def first_name(display: str | None) -> str:
    return (display or "").strip().split(" ")[0] if (display or "").strip() else ""


def decide(kind: str, row: dict, session: dict | None, members: dict, now_utc: datetime) -> Decision:
    """Whether a due email still makes sense, from the row, the session now and its members ({user_id: row})."""
    if not row.get("email"):
        return Decision(False, "no email address")
    if row.get("respond_by") and row["respond_by"] <= now_utc:
        return Decision(False, "past its deadline")
    if kind == "open_to_digest":
        return Decision(True)
    if session is None:
        return Decision(False, "the session is gone")
    me = members.get(str(row["recipient_id"]))
    state = me["state"] if me else None
    if kind == "are_you_going":
        version = str(row["dedupe_key"]).split(":")[2] if str(row["dedupe_key"]).count(":") >= 3 else None
        if session["stage"] != "open":
            return Decision(False, "the session stopped")
        if version is not None and version != str(session["schedule_version"]):
            return Decision(False, "the session moved since")
        if state != "joined":
            return Decision(False, "already answered or not in it")
    elif kind == "join_request":
        if session["stage"] != "open" or not any(m["state"] == "waiting" for m in members.values()):
            return Decision(False, "nobody is waiting any more")
    elif kind in ("kaki_invite", "idea_organised"):
        if session["stage"] != "open" or session.get("roster_locked_at"):
            return Decision(False, "closed to new people")
        if me is not None and me["state"] not in ("withdrawn",):
            return Decision(False, "already in it, or was")
    elif kind == "day_plan_needed":
        if session["stage"] != "open" or state not in ACTIVE:
            return Decision(False, "not in the group any more, or it stopped")
        if not still_missing(row, session):
            return Decision(False, "the plan is in now")
    elif kind in ("join_approved", "group_formed"):
        if session["stage"] != "open" or state not in ACTIVE:
            return Decision(False, "not in the group any more, or it stopped")
    return Decision(True)


def still_missing(row: dict, session: dict) -> list[str]:
    """What a "Post the day plan" email asked for that still isn't there. The number is optional now, so an older
    email that also asked for it asks only for the plan."""
    asked = [m for m in ((row.get("payload") or {}).get("missing") or []) if m != "number"]
    have = {"plan": bool(session.get("operator_name"))}
    return [m for m in asked if not have.get(m)]


def context(row: dict, session: dict | None, members: dict, *, app_url: str, extra: dict | None = None) -> dict:
    """What emails.render needs for one row."""
    c = {"first_name": first_name(row.get("display_name")), "app_url": app_url}
    payload = row.get("payload") or {}
    c["why"] = payload.get("why")
    if session:
        start, end = to_local(session["starts_at"]), to_local(session["ends_at"])
        routes = (((session.get("config") or {}).get("expedition") or {}).get("routes") or [])
        route = next((r for r in routes if r.get("slug") == session.get("route_slug")), None)
        from datetime import timedelta
        c.update({
            "code": session["code"], "start": start, "end": end, "kind": session["kind"],
            "opens": start - timedelta(hours=24), "cutoff": start - timedelta(hours=3),
            "sport_name": emails.SPORT_NAMES.get(session["sport"], session["sport_name"]), "spot_name": session["spot_name"],
            "route_name": route.get("name") if route else None,
            "link": group_link(app_url, session["code"]),
            "going": sum(1 for m in members.values() if m["state"] == "going"),
            "joined": sum(1 for m in members.values() if m["state"] in ACTIVE),
            "maximum": session.get("max_size") or session.get("maximum"),
            "organiser": short_name((members.get(str(session["organiser_id"])) or {}).get("display_name")),
            "operator_check": next((short_name(m["display_name"]) for m in members.values()
                                    if m.get("checks_with_operator") and m["state"] in ACTIVE), None),
            "plan": ({"operator": session.get("operator_name"), "meet_at": session.get("meet_at"),
                      "meet_time": session.get("meet_time"), "note": session.get("plan_note")}
                     if session.get("operator_name") else None),
            "has_number": bool(session.get("organiser_phone") or session.get("helper_phone")),
            "missing": still_missing(row, session) if row.get("kind") == "day_plan_needed" else [],
            "waiting": [{"name": short_name(m["display_name"]),
                         "invited_by": short_name((members.get(str(m["invited_by"])) or {}).get("display_name"))
                         if m.get("invited_by") else None}
                        for m in members.values() if m["state"] == "waiting"],
        })
    if payload.get("idea"):
        c["idea"] = payload["idea"]
    if payload.get("invited_by"):
        c["inviter"] = short_name((members.get(str(payload["invited_by"])) or {}).get("display_name"))
    c.update(extra or {})
    return c


def group_link(app_url: str, code: str) -> str:
    return f"{app_url.rstrip('/')}/?group={code}"


RESEND_URL = "https://api.resend.com/emails"


class Resend:
    """Sends one email through Resend's API (the provider WSK uses). client: an httpx.Client (a fake in tests)."""

    def __init__(self, api_key: str, sender_email: str, sender_name: str, client=None):
        import httpx
        self.api_key, self.sender = api_key, f"{sender_name} <{sender_email}>"
        self.client = client or httpx.Client(timeout=15)

    def send(self, to_email: str, to_name: str | None, message: dict, tag: str, reply_to: str | None = None) -> str:
        body = {"from": self.sender, "to": [to_email], "subject": message["subject"], "html": message["html"],
                "text": message["text"], "tags": [{"name": "kind", "value": tag}]}
        if reply_to:
            body["reply_to"] = reply_to
        r = self.client.post(RESEND_URL, json=body, headers={"Authorization": f"Bearer {self.api_key}",
                                                            "Content-Type": "application/json"})
        if r.status_code >= 300:
            raise RuntimeError(f"Resend {r.status_code}: {r.text[:300]}")
        return (r.json() or {}).get("id", "")


class Brevo:
    """Brevo's API, kept in case it's ever wanted; WSK sends through Resend."""
    """Sends one email through Brevo's transactional API. client: an httpx.Client (a fake in tests)."""

    def __init__(self, api_key: str, sender_email: str, sender_name: str, client=None):
        import httpx
        self.api_key, self.sender = api_key, {"email": sender_email, "name": sender_name}
        self.client = client or httpx.Client(timeout=15)

    def send(self, to_email: str, to_name: str | None, message: dict, tag: str, reply_to: str | None = None) -> str:
        body = {"sender": self.sender, "to": [{"email": to_email, **({"name": to_name} if to_name else {})}],
                "subject": message["subject"], "htmlContent": message["html"], "textContent": message["text"],
                "tags": ["groups", tag]}
        if reply_to:
            body["replyTo"] = {"email": reply_to}
        r = self.client.post(BREVO_URL, json=body, headers={"api-key": self.api_key, "accept": "application/json"})
        if r.status_code >= 300:
            raise RuntimeError(f"Brevo {r.status_code}: {r.text[:300]}")
        return (r.json() or {}).get("messageId", "")


def send_due(db, *, sender, app_url: str, now_utc: datetime | None = None, digest_groups=None) -> dict:
    """Send (or cancel) the due rows, then commit. sender: a Brevo, or None to only log. Returns counts.
    digest_groups(row) → the groups for an open_to_digest row (worker.digest_groups)."""
    now_utc = now_utc or datetime.now(timezone.utc)
    rows = [dict(r._mapping) for r in db.execute(text(DUE_SQL), {"now": now_utc, "max": MAX_ATTEMPTS, "batch": BATCH})]
    counts = {"sent": 0, "cancelled": 0, "failed": 0, "logged": 0}
    for row in rows:
        session, members = None, {}
        if row.get("session_id"):
            s = db.execute(text(SESSION_SQL), {"id": str(row["session_id"])}).mappings().one_or_none()
            session = dict(s) if s else None
            members = {str(m["user_id"]): dict(m) for m in db.execute(text(MEMBERS_SQL), {"id": str(row["session_id"])}).mappings()}
        d = decide(row["kind"], row, session, members, now_utc)
        if not d.send:
            db.execute(text("UPDATE email_outbox SET cancelled_at = :now, last_error = :why WHERE id = :id"),
                       {"now": now_utc, "why": d.reason, "id": row["id"]})
            counts["cancelled"] += 1
            continue
        extra = None
        if row["kind"] == "open_to_digest":
            groups = digest_groups(row) if digest_groups else []
            if not groups:
                db.execute(text("UPDATE email_outbox SET cancelled_at = :now, last_error = :why WHERE id = :id"),
                           {"now": now_utc, "why": "none of the groups is still open", "id": row["id"]})
                counts["cancelled"] += 1
                continue
            extra = {"groups": groups}
        message = emails.render(row["kind"], context(row, session, members, app_url=app_url, extra=extra))
        if sender is None:
            log.info("email (not sent: no Brevo key) %s → %s: %s", row["kind"], row["email"], message["subject"])
            counts["logged"] += 1
            continue
        try:
            sender.send(row["email"], row.get("display_name"), message, row["kind"])
        except Exception as e:  # noqa: BLE001  kept for the next run
            db.execute(text("UPDATE email_outbox SET attempts = attempts + 1, last_error = :e WHERE id = :id"),
                       {"e": str(e)[:500], "id": row["id"]})
            counts["failed"] += 1
            continue
        db.execute(text("UPDATE email_outbox SET sent_at = :now, attempts = attempts + 1, last_error = NULL WHERE id = :id"),
                   {"now": now_utc, "id": row["id"]})
        counts["sent"] += 1
    if sender is None:
        db.rollback()                         # a dry run changes nothing
    else:
        db.commit()
    return counts


KEEP_LOG_DAYS = 365


def purge(db, now_utc: datetime) -> int:
    """Delete the record of emails sent (or cancelled, or never sent) more than 12 months ago."""
    r = db.execute(text("DELETE FROM email_outbox WHERE COALESCE(sent_at, cancelled_at, send_after) < :cut"),
                   {"cut": now_utc - timedelta(days=KEEP_LOG_DAYS)})
    db.commit()
    return r.rowcount or 0
