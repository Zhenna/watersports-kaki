"""The groups' background job: the clock, the emails and the 6pm Open to digest.

Every minute:
  1. The clock. Every open session starting within the next day is loaded, which applies its clock (the 24-hour
     "Are you going?", the 3-hour cut-off, the start, the end), and saved. That is the same code a page load runs,
     so the rules happen on time even when nobody opens the group.
  1b. Day plans: a group 6 hours before its "Are you going?" with no day plan yet gets an
     alert to whoever checks with the operator (or the organiser) and the organiser. Once per schedule.
  2. Emails. The due rows in email_outbox are sent through Resend (outbox.py). Without RESEND_API_KEY nothing is sent:
     rows wait in the queue, and action rows lapse at their deadline.
  2b. Reports: each new report is emailed to WSK_REPORTS_TO, Reply-To the reporter (safety.py).
  3. At 6pm Singapore time, once a day: the Open to digest. For each active Open to, the public groups first offered
     since 6pm yesterday (a new group, or a moved one with its new code) that fit it: one email per person.
     Never joins anyone to anything.

Runs inside the API only when WSK_GROUPS_WORKER is "1" (on Render, like the thunder record). For a local one-off run:
    python -m services.sessions.worker once        (the clock and the digest; emails only logged)
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import text

from . import day_plan, open_to, outbox, store
from .mapping import SGT, to_local, to_utc

log = logging.getLogger("wsk.groups.worker")

POLL_SECONDS = 60
NOBODY = "00000000-0000-0000-0000-000000000000"        # the clock looks as no one in particular
FIRST_DELAY_SECONDS = 20
DIGEST_AT = time(18, 0)

CLOCK_SQL = ("SELECT id, organiser_id FROM activity_sessions WHERE stage = 'open' AND starts_at <= :horizon "
             "ORDER BY starts_at, id")
OFFERED_SQL = (
    "SELECT s.id, c.code, s.starts_at, s.ends_at, s.women_only, s.organiser_id, s.kind, s.route_slug, s.max_size, "
    "a.slug AS sport, sp.slug AS spot FROM session_codes c JOIN activity_sessions s ON s.id = c.session_id "
    "JOIN activities a ON a.id = s.activity_id JOIN spots sp ON sp.id = s.spot_id "
    "WHERE c.status = 'current' AND c.created_at > :since AND c.created_at <= :until AND s.stage = 'open' "
    "AND s.visibility = 'public' AND s.starts_at > :now")
OPEN_TO_SQL = (
    "SELECT i.user_id, i.sport, sp.slug AS spot, i.time_slot, i.is_active, u.gender FROM intents i "
    "JOIN spots sp ON sp.id = i.spot_id JOIN users u ON u.id = i.user_id "
    "WHERE i.intent_type = 'open_to' AND i.is_active")
IN_SQL = "SELECT session_id, user_id FROM session_members WHERE session_id = ANY(CAST(:ids AS uuid[]))"
BLOCKS_SQL = "SELECT blocker_id, blocked_id FROM user_blocks"
GROUP_SQL = (
    "SELECT s.id, c.code, s.starts_at, s.ends_at, s.kind, s.route_slug, s.max_size, s.stage, sp.name AS spot_name, "
    "sa.config, (SELECT count(*) FROM session_members m WHERE m.session_id = s.id AND m.state IN ('joined', 'going')) "
    "AS joined, EXISTS (SELECT 1 FROM session_members m WHERE m.session_id = s.id AND m.user_id = CAST(:u AS uuid)) "
    "AS mine FROM session_codes c JOIN activity_sessions s ON s.id = c.session_id JOIN spots sp ON sp.id = s.spot_id "
    "LEFT JOIN spot_activities sa ON sa.spot_id = s.spot_id AND sa.activity_id = s.activity_id "
    "WHERE c.code = :code AND c.status = 'current'")


# ---------- 1. the clock ----------
def run_clock(db, now_utc: datetime) -> int:
    """Apply the clock to every open session starting within a day (and any already started). One at a time, each
    committed, so a lock is never held long. Returns how many were looked at."""
    rows = db.execute(text(CLOCK_SQL), {"horizon": now_utc + timedelta(hours=24, minutes=5)}).all()
    now_local = to_local(now_utc)
    for sid, organiser in rows:
        _, by_id, before = store.load(db, [str(sid)], str(organiser or NOBODY), now_local)
        store.save_all(db, by_id, before, now_local)
        db.commit()
    return len(rows)


# ---------- 1b. day plan alerts ----------
PLAN_DUE_SQL = ("SELECT id, organiser_id FROM activity_sessions WHERE stage = 'open' AND starts_at > :opens_now "
                "AND starts_at <= :alert_now ORDER BY starts_at, id")


def plan_alerts(db, now_utc: datetime) -> int:
    """Queue "Post the day plan" for groups whose "Are you going?" is less than 6 hours away and still lack the plan.
    Returns how many emails were queued."""
    opens = timedelta(hours=24)
    rows = db.execute(text(PLAN_DUE_SQL), {"opens_now": now_utc + opens,
                                           "alert_now": now_utc + opens + day_plan.ALERT_BEFORE_OPENS}).all()
    now_local, queued = to_local(now_utc), 0
    for sid, organiser in rows:
        _, by_id, before = store.load(db, [str(sid)], str(organiser or NOBODY), now_local)
        store.save_all(db, by_id, before, now_local)
        s = by_id[str(sid)]
        for person, what in sorted(day_plan.missing(s, s.day_plan).items()):
            r = db.execute(text(
                "INSERT INTO email_outbox (kind, recipient_id, session_id, dedupe_key, payload, send_after, urgency, "
                "respond_by) VALUES ('day_plan_needed', CAST(:u AS uuid), CAST(:s AS uuid), :key, CAST(:payload AS jsonb), "
                ":now, 'action', :by) ON CONFLICT (dedupe_key) DO NOTHING"),
                {"u": person, "s": str(sid), "key": f"day_plan_needed:{sid}:{s.schedule_version}:{person}",
                 "payload": json.dumps({"code": s.code, "missing": what}), "now": now_utc, "by": to_utc(s.opens)})
            queued += r.rowcount or 0
        db.commit()
    return queued


# ---------- 3. the digest ----------
def digest_window(today: date) -> tuple[datetime, datetime]:
    """6pm yesterday to 6pm today, Singapore time, as instants."""
    until = datetime.combine(today, DIGEST_AT)
    return to_utc(until - timedelta(days=1)), to_utc(until)


def matches(offered: list[dict], interests: list[dict], members: set, blocks: set) -> dict:
    """{user_id: [codes]}: the same matching as the engine's World.offer (OpenTo.fits, not in it, no block with the
    organiser, women only only for Female). Pure, for tests."""
    out: dict = {}
    for row in interests:
        p = str(row["user_id"])
        o = open_to.to_engine(p, row)
        for s in offered:
            org = str(s["organiser_id"])
            if p == org or (str(s["id"]), p) in members or (p, org) in blocks or (org, p) in blocks:
                continue
            if s["women_only"] and row.get("gender") != "woman":
                continue
            if o.fits(SimpleNamespace(sport=s["sport"], spot=s["spot"], start=to_local(s["starts_at"]))):
                codes = out.setdefault(p, [])
                if s["code"] not in codes:
                    codes.append(s["code"])
    return out


def queue_digest(db, today: date, now_utc: datetime) -> int:
    """Queue today's Open to emails (one per person, at most once a day). Returns how many were queued."""
    since, until = digest_window(today)
    offered = [dict(r._mapping) for r in db.execute(text(OFFERED_SQL), {"since": since, "until": until, "now": now_utc})]
    if not offered:
        return 0
    interests = [dict(r._mapping) for r in db.execute(text(OPEN_TO_SQL))]
    members = {(str(a), str(b)) for a, b in db.execute(text(IN_SQL), {"ids": [str(s["id"]) for s in offered]})}
    blocks = {(str(a), str(b)) for a, b in db.execute(text(BLOCKS_SQL))}
    queued = 0
    for person, codes in sorted(matches(offered, interests, members, blocks).items()):
        r = db.execute(text(
            "INSERT INTO email_outbox (kind, recipient_id, session_id, dedupe_key, payload, send_after, urgency) "
            "VALUES ('open_to_digest', CAST(:u AS uuid), NULL, :key, CAST(:payload AS jsonb), :now, 'info') "
            "ON CONFLICT (dedupe_key) DO NOTHING"),
            {"u": person, "key": f"open_to_digest:{person}:{today.isoformat()}",
             "payload": json.dumps({"codes": codes, "date": today.isoformat()}), "now": now_utc})
        queued += r.rowcount or 0
    db.commit()
    return queued


def digest_groups(db, app_url: str, now_utc: datetime):
    """For outbox.send_due: the groups of a digest row that are still open, upcoming, not full and not yours."""
    def groups(row: dict) -> list[dict]:
        out = []
        for code in (row.get("payload") or {}).get("codes", []):
            g = db.execute(text(GROUP_SQL), {"code": code, "u": str(row["recipient_id"])}).mappings().one_or_none()
            if not g or g["stage"] != "open" or g["mine"] or g["starts_at"] <= now_utc or g["joined"] >= g["max_size"]:
                continue
            routes = (((g.get("config") or {}).get("expedition") or {}).get("routes") or [])
            route = next((r for r in routes if r.get("slug") == g["route_slug"]), None)
            out.append({"code": code, "start": to_local(g["starts_at"]), "end": to_local(g["ends_at"]),
                        "spot_name": g["spot_name"], "kind": g["kind"], "route_name": route.get("name") if route else None,
                        "joined": g["joined"], "maximum": g["max_size"], "link": outbox.group_link(app_url, code)})
        return out
    return groups


# ---------- the loop ----------
class GroupsWorker:
    def __init__(self, *, get_session, sender, app_url: str, reports_to: str = "",
                 clock=lambda: datetime.now(timezone.utc)):
        self.get_session, self.sender, self.app_url, self.clock = get_session, sender, app_url, clock
        self.reports_to = (reports_to or "").strip()
        self.digest_done: date | None = None

    def run_once(self) -> dict:
        """One pass: the clock, the digest if it's due, then the emails. Each step's failure is logged, never raised."""
        now = self.clock()
        out = {}
        for name, step in (("clock", self._clock), ("plans", self._plans), ("digest", self._digest), ("reports", self._reports), ("ideas", self._ideas), ("chat", self._chat),
                           ("numbers", self._numbers), ("email log", self._email_log), ("emails", self._emails)):
            try:
                out[name] = step(now)
            except Exception:  # noqa: BLE001  the loop must keep going
                log.warning("groups worker: %s failed", name, exc_info=True)
                out[name] = "failed"
        return out

    def _clock(self, now):
        with self.get_session() as db:
            return run_clock(db, now)

    def _plans(self, now):
        with self.get_session() as db:
            return plan_alerts(db, now)

    def _digest(self, now):
        local = now.astimezone(SGT)
        today = local.date()
        if local.time() < DIGEST_AT or self.digest_done == today:
            return None
        with self.get_session() as db:
            n = queue_digest(db, today, now)
        self.digest_done = today
        return n

    def _chat(self, now):
        from . import chat
        with self.get_session() as db:
            return chat.purge(db, now)

    def _numbers(self, now):
        with self.get_session() as db:
            return day_plan.purge_numbers(db, now)

    def _email_log(self, now):
        with self.get_session() as db:
            return outbox.purge(db, now)

    def _ideas(self, now):
        if self.sender is None or not self.reports_to:
            return None                       # notes wait until there's an address
        from . import ideas
        with self.get_session() as db:
            return ideas.email_notes(db, sender=self.sender, to=self.reports_to, now_utc=now)

    def _reports(self, now):
        if self.sender is None or not self.reports_to:
            return None                       # no email key or no address: reports wait (moderate.py reports)
        from . import safety
        with self.get_session() as db:
            return safety.email_reports(db, sender=self.sender, to=self.reports_to, now_utc=now)

    def _emails(self, now):
        if self.sender is None:
            return None                       # no email key: the queue waits
        with self.get_session() as db:
            return outbox.send_due(db, sender=self.sender, app_url=self.app_url, now_utc=now,
                                   digest_groups=digest_groups(db, self.app_url, now))

    async def run_forever(self) -> None:
        await asyncio.sleep(FIRST_DELAY_SECONDS)
        while True:
            result = await asyncio.to_thread(self.run_once)
            if any(v not in (None, 0) for v in result.values()):
                log.info("groups worker: %s", result)
            await asyncio.sleep(POLL_SECONDS)


def sender_from_settings(settings):
    """Resend when RESEND_API_KEY is set (WSK's provider); else Brevo when BREVO_API_KEY is; else none (emails wait)."""
    if str(getattr(settings, "WSK_EMAIL_MODE", "send")).strip() == "log":
        return None
    resend = str(getattr(settings, "RESEND_API_KEY", "") or "").strip()
    if resend:
        return outbox.Resend(resend, settings.WSK_EMAIL_FROM, settings.WSK_EMAIL_FROM_NAME)
    brevo = str(getattr(settings, "BREVO_API_KEY", "") or "").strip()
    if brevo:
        return outbox.Brevo(brevo, settings.WSK_EMAIL_FROM, settings.WSK_EMAIL_FROM_NAME)
    return None


def main(argv: list[str]) -> int:
    """python -m services.sessions.worker once: one pass, emails only logged (never sent from your Mac)."""
    if argv[1:] != ["once"]:
        print(__doc__)
        return 2
    logging.basicConfig(level=logging.INFO)
    from core.config import settings
    from core.db import get_session
    w = GroupsWorker(get_session=get_session, sender=None, app_url=settings.WSK_APP_URL)
    w.digest_done = None
    print(w.run_once())
    with get_session() as db:            # what would be sent, logged, nothing marked
        print(outbox.send_due(db, sender=None, app_url=settings.WSK_APP_URL,
                              digest_groups=digest_groups(db, settings.WSK_APP_URL, datetime.now(timezone.utc))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
