"""Report and Block (Phase 2A, step 3b).

Report: a member reports another member of the group, or the group itself, from the group's page, from joining until
REPORT_DAYS after it. A reason, an optional note, and "Also block" (on by default in the app). Stored in reports and
emailed to WSK_REPORTS_TO by the background job within a minute, with Reply-To set to the reporter so a reply reaches
them. The person reported is never told. At most MAX_PER_DAY reports a day per person.

Block: neither can join the other's groups or see them in lists, and Open to emails leave out their groups (the rules
engine already checks blocks). Nobody is told. Groups both are already in stay as they are. Account › Blocked people
lists them, with Unblock.

The app never sees anyone's id here: members are named by views.member_ref, blocks by block_ref.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from . import store, views
from .actions import Refusal, _load_for
from .views import short_name

REASONS = {"unsafe": "Unsafe on the water, or put others at risk",
           "harassment": "Harassment or unwanted contact",
           "not_who_they_say": "Not who they say they are (name, gender, level)",
           "money": "Asked for money, or a payment problem",
           "other": "Something else"}
MAX_PER_DAY = 5
NOTE_MAX = 1000


def block_ref(blocker: str, blocked: str) -> str:
    return hashlib.sha256(f"b:{blocker}:{blocked}".encode()).hexdigest()[:16]


def _member(s, viewer: str, ref: str | None, when: datetime) -> str | None:
    """Check the viewer may report or block on this group's page, and find whom ref names (None: the group)."""
    me = s.members.get(viewer)
    if not me or not me.active:
        raise Refusal("Only members of this group can do that.")
    if when > s.end + timedelta(days=views.REPORT_DAYS):
        raise Refusal("This group was more than a week ago.")
    if ref is None:
        return None
    for n in s.members:
        if n != viewer and views.member_ref(s, n) == ref:
            return n
    raise Refusal("That person isn't in this group.")


def _block(db, blocker: str, blocked: str) -> None:
    db.execute(text("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES (CAST(:a AS uuid), CAST(:b AS uuid)) "
                    "ON CONFLICT DO NOTHING"), {"a": blocker, "b": blocked})


def report(db, code: str, viewer: str, body: dict, now_local: datetime, now_utc: datetime | None = None) -> dict:
    """body: member (a ref, or absent for the group), reason, note, block (bool). Doesn't commit."""
    reason = body.get("reason")
    if reason not in REASONS:
        raise Refusal("Choose what happened.")
    note = (body.get("note") or "").strip()[:NOTE_MAX] or None
    world, by_id, before, s = _load_for(db, code, viewer, now_local)
    store.save_all(db, by_id, before, now_local)                     # the clock, whatever happens next
    subject = _member(s, viewer, body.get("member"), now_local)
    now_utc = now_utc or datetime.now(timezone.utc)
    recent = db.execute(text("SELECT count(*) FROM reports WHERE reporter_id = CAST(:u AS uuid) AND created_at > :since"),
                        {"u": viewer, "since": now_utc - timedelta(days=1)}).scalar()
    if recent >= MAX_PER_DAY:
        raise Refusal(f"You've sent {MAX_PER_DAY} reports today. If someone is in danger, call 999.")
    also_block = bool(body.get("block")) and subject is not None
    db.execute(text("INSERT INTO reports (reporter_id, subject_id, session_id, reason, note, also_blocked) VALUES "
                    "(CAST(:r AS uuid), CAST(:s AS uuid), CAST(:sid AS uuid), :reason, :note, :b)"),
               {"r": viewer, "s": subject, "sid": s.id, "reason": reason, "note": note, "b": also_block})
    if also_block:
        _block(db, viewer, subject)
    return {"reported": True, "blocked": also_block}


def block(db, code: str, viewer: str, ref: str, now_local: datetime) -> dict:
    world, by_id, before, s = _load_for(db, code, viewer, now_local)
    store.save_all(db, by_id, before, now_local)
    subject = _member(s, viewer, ref, now_local)
    _block(db, viewer, subject)
    p = s.world.people.get(subject)
    return {"blocked": True, "name": short_name(p.display if p else "")}


def list_blocks(db, viewer: str) -> list[dict]:
    rows = db.execute(text("SELECT b.blocked_id, b.created_at, u.display_name FROM user_blocks b JOIN users u "
                           "ON u.id = b.blocked_id WHERE b.blocker_id = CAST(:u AS uuid) ORDER BY b.created_at DESC"),
                      {"u": viewer}).all()
    return [{"ref": block_ref(viewer, str(r.blocked_id)), "name": short_name(r.display_name or ""),
             "since": r.created_at.isoformat() if r.created_at else None} for r in rows]


def unblock(db, viewer: str, ref: str) -> list[dict]:
    rows = db.execute(text("SELECT blocked_id FROM user_blocks WHERE blocker_id = CAST(:u AS uuid)"), {"u": viewer}).all()
    target = next((str(r.blocked_id) for r in rows if block_ref(viewer, str(r.blocked_id)) == ref), None)
    if target is None:
        raise LookupError(ref)
    db.execute(text("DELETE FROM user_blocks WHERE blocker_id = CAST(:a AS uuid) AND blocked_id = CAST(:b AS uuid)"),
               {"a": viewer, "b": target})
    return list_blocks(db, viewer)


# ---------- emailing reports to WSK_REPORTS_TO (the background job) ----------
UNSENT_SQL = (
    "SELECT r.id, r.reason, r.note, r.also_blocked, r.created_at, "
    "rp.display_name AS reporter_name, rp.email AS reporter_email, r.reporter_id, "
    "sb.display_name AS subject_name, sb.email AS subject_email, r.subject_id, "
    "(SELECT code FROM session_codes c WHERE c.session_id = r.session_id AND c.status = 'current') AS code, "
    "s.starts_at, sp.name AS spot_name, "
    "(SELECT count(*) FROM reports x WHERE x.subject_id = r.subject_id AND r.subject_id IS NOT NULL) AS subject_reports "
    "FROM reports r LEFT JOIN users rp ON rp.id = r.reporter_id LEFT JOIN users sb ON sb.id = r.subject_id "
    "LEFT JOIN activity_sessions s ON s.id = r.session_id LEFT JOIN spots sp ON sp.id = s.spot_id "
    "WHERE r.emailed_at IS NULL ORDER BY r.id LIMIT 20 FOR UPDATE OF r SKIP LOCKED")


def email_reports(db, *, sender, to: str, now_utc: datetime | None = None) -> int:
    """Email each report not yet emailed to `to`, Reply-To the reporter. Commits. Returns how many were sent."""
    from . import emails
    now_utc = now_utc or datetime.now(timezone.utc)
    sent = 0
    for r in db.execute(text(UNSENT_SQL)).mappings().all():
        m = emails.render_report({**dict(r), "reason_words": REASONS.get(r["reason"], r["reason"])})
        try:
            sender.send(to, None, m, "report", reply_to=r["reporter_email"])
        except Exception:  # noqa: BLE001  tried again next minute
            continue
        db.execute(text("UPDATE reports SET emailed_at = :now WHERE id = :id"), {"now": now_utc, "id": r["id"]})
        sent += 1
    db.commit()
    return sent
