"""What should we try next? Ideas people tap "I'd go" on.

Tapping never commits anyone.
  - A sport with groups (kayak): "I'll organise this" starts an ordinary group from the idea (Start a group, filled
    in), and everyone else who tapped I'd go gets "Someone's organising <idea>" by email (kind idea_organised).
  - Any other sport: "I'd be willing to start it" is counted beside "would go" (would_start), with no promise from
    WSK: it shows which activities could run peer-led. (The older "organise" note to WSK is no longer offered.)
"Suggest an idea" is a note to WSK. "Would go" counts show from 3 people, never who; "would start it" from 1.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from sqlalchemy import text

from .actions import GROUP_SPORTS

MIN_SHOWN = 3
NOTE_MAX = 500
SLUG_RE = re.compile(r"^[a-z0-9-]{1,60}$")


class IdeaProblem(ValueError):
    """str(e) is the sentence to show."""


# ---------- pure ----------
def public(row: dict, count: int, mine: bool = False, starters: int = 0, mine_start: bool = False) -> dict:
    """One idea as Discover shows it. count is hidden (0) under MIN_SHOWN; starters show from 1."""
    return {"slug": row["slug"], "title": row["title"], "emoji": row.get("emoji"), "sport": row["sport"],
            "spot": row.get("spot_slug"), "place": row.get("place"), "when": row.get("when_text"),
            "group_size": row.get("group_size"), "women_only": bool(row.get("women_only")), "abroad": row.get("abroad"),
            "level_tag": row.get("level_tag"), "count": count if count >= MIN_SHOWN else 0, "mine": bool(mine),
            "starters": int(starters or 0), "mine_start": bool(mine_start),
            "groups_open": row["sport"] in GROUP_SPORTS}


def clean_note(raw) -> str:
    s = " ".join(str(raw or "").split())
    if not s:
        raise IdeaProblem("Write a few words about your idea.")
    if len(s) > NOTE_MAX:
        raise IdeaProblem(f"Keep it to {NOTE_MAX} characters.")
    return s


# ---------- the database ----------
LIST_SQL = ("SELECT i.*, (SELECT count(*) FROM idea_interest x WHERE x.idea_id = i.id) AS n, "
            "(SELECT count(*) FROM idea_interest x WHERE x.idea_id = i.id AND x.would_start) AS starters FROM ideas i "
            "WHERE i.status = 'live' ORDER BY i.sort, i.id")
MINE_SQL = "SELECT idea_id, would_start FROM idea_interest WHERE user_id = CAST(:u AS uuid)"
BY_SLUG_SQL = "SELECT * FROM ideas WHERE slug = :slug AND status = 'live'"


def listing(db, viewer: str | None = None) -> list[dict]:
    mine = {r[0]: bool(r[1]) for r in db.execute(text(MINE_SQL), {"u": viewer})} if viewer else {}
    return [public(dict(r), int(r["n"]), r["id"] in mine, int(r["starters"]), mine.get(r["id"], False))
            for r in db.execute(text(LIST_SQL)).mappings()]


def _idea(db, slug: str) -> dict:
    if not SLUG_RE.match(slug or ""):
        raise IdeaProblem("That idea isn't listed any more.")
    row = db.execute(text(BY_SLUG_SQL), {"slug": slug}).mappings().first()
    if not row:
        raise IdeaProblem("That idea isn't listed any more.")
    return dict(row)


def set_interest(db, slug: str, viewer: str, on: bool, would_start: bool | None = None) -> list[dict]:
    """on: I'd go (or not). would_start: also willing to start it (True), or not (False); None leaves it."""
    idea = _idea(db, slug)
    if on:
        db.execute(text("INSERT INTO idea_interest (idea_id, user_id, would_start) VALUES (:i, CAST(:u AS uuid), :w) "
                        "ON CONFLICT (idea_id, user_id) DO UPDATE SET would_start = "
                        "CASE WHEN :keep THEN idea_interest.would_start ELSE EXCLUDED.would_start END"),
                   {"i": idea["id"], "u": viewer, "w": bool(would_start), "keep": would_start is None})
    else:
        db.execute(text("DELETE FROM idea_interest WHERE idea_id = :i AND user_id = CAST(:u AS uuid)"),
                   {"i": idea["id"], "u": viewer})
    return listing(db, viewer)


def note(db, viewer: str, kind: str, slug: str | None, words) -> None:
    """'organise' (an idea whose sport has no groups yet) or 'suggest' (a new idea). Emailed by the background job."""
    idea_id = None
    if kind == "organise":
        idea = _idea(db, slug)
        idea_id = idea["id"]
        words = " ".join(str(words or "").split())[:NOTE_MAX] or None
    elif kind == "suggest":
        words = clean_note(words)
    else:
        raise IdeaProblem("Unknown note.")
    db.execute(text("INSERT INTO idea_notes (kind, idea_id, user_id, note) VALUES (:k, :i, CAST(:u AS uuid), :n)"),
               {"k": kind, "i": idea_id, "u": viewer, "n": words})


def queue_organised(db, sid: str, slug: str, organiser: str, now_utc: datetime) -> int:
    """A group started from an idea: "Someone's organising <idea>" to everyone else who tapped I'd go."""
    try:
        idea = _idea(db, slug)
    except IdeaProblem:
        return 0
    rows = db.execute(text("SELECT user_id FROM idea_interest WHERE idea_id = :i AND user_id <> CAST(:o AS uuid)"),
                      {"i": idea["id"], "o": organiser}).all()
    n = 0
    for (uid,) in rows:
        r = db.execute(text(
            "INSERT INTO email_outbox (kind, recipient_id, session_id, dedupe_key, payload, send_after, urgency) "
            "VALUES ('idea_organised', :u, CAST(:s AS uuid), :key, CAST(:p AS jsonb), :now, 'info') "
            "ON CONFLICT (dedupe_key) DO NOTHING"),
            {"u": uid, "s": sid, "key": f"idea_organised:{sid}:{uid}", "p": json.dumps({"idea": idea["title"]}),
             "now": now_utc})
        n += r.rowcount or 0
    return n


# ---------- emailing notes to WSK_REPORTS_TO (the background job) ----------
UNSENT_SQL = ("SELECT n.id, n.kind, n.note, n.created_at, i.title AS idea_title, i.slug AS idea_slug, "
              "(SELECT count(*) FROM idea_interest x WHERE x.idea_id = n.idea_id) AS idea_count, "
              "u.display_name, u.email, n.user_id FROM idea_notes n LEFT JOIN ideas i ON i.id = n.idea_id "
              "LEFT JOIN users u ON u.id = n.user_id WHERE n.emailed_at IS NULL ORDER BY n.id LIMIT 20 "
              "FOR UPDATE OF n SKIP LOCKED")


def render_note(r: dict) -> dict:
    from html import escape
    who = f"{r.get('display_name') or 'a deleted account'} <{r.get('email') or 'no email'}>"
    if r["kind"] == "organise":
        subject = f"Idea #{r['id']}: {r.get('display_name') or 'Someone'} will organise {r.get('idea_title')}"
        body = (f"{who} tapped I'll organise this on \"{r.get('idea_title')}\" ({r.get('idea_slug')}).\n"
                f"People who said they'd go: {r.get('idea_count') or 0}.\n"
                f"Their words: {r.get('note') or '(none)'}\n\n"
                "Groups for this sport aren't open in the app yet. Reply to this email to plan it with them "
                "(Reply-To is their address).")
    else:
        subject = f"Idea #{r['id']}: a suggestion from {r.get('display_name') or 'someone'}"
        body = (f"{who} suggested an idea:\n\n{r.get('note')}\n\n"
                "Reply to this email to write to them (Reply-To is their address). To list it, add a row to ideas.")
    html = ('<!DOCTYPE html><html><body style="margin:0;padding:20px;font-family:-apple-system,Segoe UI,Roboto,'
            f'Helvetica,Arial,sans-serif"><h2 style="margin:0 0 12px;color:#0d2c5b">{escape(subject)}</h2>'
            f'<p style="white-space:pre-wrap;font-size:15px;color:#0d2c5b">{escape(body)}</p></body></html>')
    return {"subject": subject, "text": body + "\n", "html": html}


def email_notes(db, *, sender, to: str, now_utc: datetime | None = None) -> int:
    now_utc = now_utc or datetime.now(timezone.utc)
    sent = 0
    for r in db.execute(text(UNSENT_SQL)).mappings().all():
        try:
            sender.send(to, None, render_note(dict(r)), "idea_note", reply_to=r["email"])
        except Exception:  # noqa: BLE001  tried again next minute
            continue
        db.execute(text("UPDATE idea_notes SET emailed_at = :now WHERE id = :id"), {"now": now_utc, "id": r["id"]})
        sent += 1
    db.commit()
    return sent
