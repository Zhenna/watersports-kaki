"""Group chat: members talk on the group's page, from joining until KEEP_DAYS after the group ends.

Who: members in the group now (joined or going, the organiser included). People waiting for approval, people who
left and everyone else see nothing. Messages from people you blocked are hidden from you.
What: text up to BODY_MAX characters; links can be tapped in the app. No photos yet, no email for chat.
System lines in the same thread: someone joined or left, the day plan was posted, the group was confirmed.
After KEEP_DAYS from the end the background job deletes the messages (purge); the day before, the page says so.
Reporting a message uses the ordinary Report (with the message quoted in the note), and Block the ordinary Block.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import text

from . import views
from .views import short_name

KEEP_DAYS = 7
BODY_MAX = 500
PAGE = 300


class ChatProblem(ValueError):
    """str(e) is the sentence to show."""


# ---------- pure ----------
def closes(s) -> datetime:
    return s.end + timedelta(days=KEEP_DAYS)


def may_use(s, viewer: str, when: datetime) -> bool:
    me = s.members.get(viewer)
    return bool(me and me.active) and when < closes(s)


def clean(raw) -> str:
    """Spaces tidied in each line, at most one empty line in a row."""
    lines = [" ".join(line.split()) for line in str(raw or "").strip().splitlines()]
    out = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    body = "\n".join(out).strip()
    if not body:
        raise ChatProblem("Write a message first.")
    if len(body) > BODY_MAX:
        raise ChatProblem(f"Keep it to {BODY_MAX} characters.")
    return body


def plan_line(values: dict) -> str:
    bits = [values.get("operator_name"), values.get("meet_at")]
    t = values.get("meet_time")
    if t is not None:
        h = t.hour % 12 or 12
        bits.append(f"{h}{'' if not t.minute else f':{t.minute:02d}'}{'am' if t.hour < 12 else 'pm'}")
    return "Day plan posted \u00b7 " + ", ".join(str(b) for b in bits if b)


def moved_line(s) -> str:
    """\U0001f551 Moved to Sun 3 Jan, 9:00\u201311:00am. New code KAYAK-0103-0900-JBR; old links still work."""
    from .emails import span
    return f"\U0001f551 The organiser moved this group to {span(s.start, s.end)}. New code {s.code}; old links still work."


# ---------- the database ----------
def system(db, sid: str, words: str) -> None:
    db.execute(text("INSERT INTO session_messages (session_id, user_id, kind, body) VALUES (CAST(:s AS uuid), NULL, "
                    "'system', :b)"), {"s": sid, "b": words[:BODY_MAX]})


def name_of(s, who: str) -> str:
    p = s.world.people.get(who)
    return short_name(p.display if p else "") or "Someone"


def post(db, s, viewer: str, body, when: datetime) -> None:
    if not may_use(s, viewer, when):
        raise ChatProblem("Only members can chat here." if when < closes(s) else "This chat has closed.")
    db.execute(text("INSERT INTO session_messages (session_id, user_id, kind, body) VALUES (CAST(:s AS uuid), "
                    "CAST(:u AS uuid), 'text', :b)"), {"s": s.id, "u": viewer, "b": clean(body)})


def read(db, s, viewer: str, when: datetime, after: int = 0) -> dict:
    """The messages after `after` (all, from 0), and how many were new before this read. Marks them read."""
    if not may_use(s, viewer, when):
        raise ChatProblem("Join the group to chat with it." if when < closes(s) else "This chat has closed.")
    blocked = {str(r[0]) for r in db.execute(text("SELECT blocked_id FROM user_blocks WHERE blocker_id = CAST(:u AS uuid)"),
                                             {"u": viewer})}
    last = db.execute(text("SELECT last_id FROM session_chat_reads WHERE session_id = CAST(:s AS uuid) "
                           "AND user_id = CAST(:u AS uuid)"), {"s": s.id, "u": viewer}).scalar() or 0
    rows = db.execute(text("SELECT id, user_id, kind, body, created_at FROM session_messages WHERE session_id = "
                           "CAST(:s AS uuid) AND id > :after ORDER BY id DESC LIMIT :n"),
                      {"s": s.id, "after": int(after or 0), "n": PAGE}).mappings().all()
    rows = list(reversed(rows))
    out, new = [], 0
    for r in rows:
        uid = str(r["user_id"]) if r["user_id"] else None
        if uid and uid in blocked:
            continue
        mine = uid == viewer
        if r["id"] > last and not mine:
            new += 1
        m = {"id": r["id"], "kind": r["kind"], "body": r["body"], "at": r["created_at"].isoformat() if r["created_at"] else None}
        if uid:
            m.update({"mine": mine, "who": "You" if mine else name_of(s, uid),
                      "ref": None if mine or uid not in s.members else views.member_ref(s, uid)})
        out.append(m)
    top = max([r["id"] for r in rows] + [last])
    if top > last:
        db.execute(text("INSERT INTO session_chat_reads (session_id, user_id, last_id) VALUES (CAST(:s AS uuid), "
                        "CAST(:u AS uuid), :l) ON CONFLICT (session_id, user_id) DO UPDATE SET last_id = "
                        "GREATEST(session_chat_reads.last_id, EXCLUDED.last_id)"), {"s": s.id, "u": viewer, "l": top})
    c = closes(s)
    return {"messages": out, "new": new, "closes": c.isoformat(), "remind": when >= c - timedelta(days=1),
            "started": when >= s.start}


def purge(db, now_utc: datetime) -> int:
    """Delete chats 7 days after their group ended."""
    r = db.execute(text("DELETE FROM session_messages m USING activity_sessions s WHERE m.session_id = s.id "
                        "AND s.ends_at < :cut"), {"cut": now_utc - timedelta(days=KEEP_DAYS)})
    db.execute(text("DELETE FROM session_chat_reads r USING activity_sessions s WHERE r.session_id = s.id "
                    "AND s.ends_at < :cut"), {"cut": now_utc - timedelta(days=KEEP_DAYS)})
    db.commit()
    return r.rowcount or 0
