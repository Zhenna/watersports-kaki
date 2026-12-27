"""Reading sessions from the database into the rules engine, and writing the result back.

Every function takes an open SQLAlchemy session `db` and never commits: the route commits once at the end, and the
rolled-back test (tests/test_sessions_store_db.py) wraps everything in a transaction it throws away.

Sessions are locked (SELECT ... FOR UPDATE, in id order) before anything is decided, so two people tapping at the
same moment are handled one after the other: a group can't overfill and the first I'm going is only one.

Before any decision the clock is applied (world.tick), so the 24-hour prompt, the cut-off and completion happen on
the first read after their time even without a scheduled job.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta

from sqlalchemy import text

from . import day_plan, mapping
from .engine import random_suffixes

SESSION_SQL = (
    "SELECT s.*, a.slug AS sport, sp.slug AS spot FROM activity_sessions s "
    "JOIN activities a ON a.id = s.activity_id JOIN spots sp ON sp.id = s.spot_id "
    "WHERE s.id = ANY(CAST(:ids AS uuid[])) ORDER BY s.id FOR UPDATE OF s"
)
IDS_BY_CODE_SQL = "SELECT session_id FROM session_codes WHERE code = :code"
IDS_FOR_DAYS_SQL = (
    "SELECT s.id FROM activity_sessions s JOIN activities a ON a.id = s.activity_id JOIN spots sp ON sp.id = s.spot_id "
    "WHERE a.slug = :sport AND sp.slug = :spot AND s.stage = 'open' AND s.starts_at >= :start AND s.starts_at < :end "
    "UNION SELECT m.session_id FROM session_members m JOIN activity_sessions s ON s.id = m.session_id "
    "WHERE m.user_id = CAST(:viewer AS uuid) AND m.state IN ('joined', 'going', 'waiting') AND s.stage = 'open'"
)
MEMBERS_SQL = "SELECT * FROM session_members WHERE session_id = ANY(CAST(:ids AS uuid[]))"
CODES_SQL = "SELECT session_id, code, status, created_at FROM session_codes WHERE session_id = ANY(CAST(:ids AS uuid[]))"
PEOPLE_SQL = "SELECT id, display_name, gender, birth_year FROM users WHERE id = ANY(CAST(:ids AS uuid[]))"
BLOCKS_SQL = ("SELECT blocker_id, blocked_id FROM user_blocks "
              "WHERE blocker_id = ANY(CAST(:ids AS uuid[])) OR blocked_id = ANY(CAST(:ids AS uuid[]))")
CHECKINS_SQL = "SELECT session_id, user_id FROM checkins WHERE session_id = ANY(CAST(:ids AS uuid[]))"
INVITATIONS_SQL = ("SELECT session_id, recipient_id, invited_by, revoked_at FROM session_invitations "
                   "WHERE session_id = ANY(CAST(:ids AS uuid[]))")
# People who checked in with this person at a group that went ahead, minus Remove and Block either way.
KAKIS_SQL = (
    "SELECT o.user_id, u.display_name, u.gender, count(DISTINCT s.id) AS times, max(s.starts_at) AS last_at, "
    "(array_agg(sp.name ORDER BY s.starts_at DESC))[1] AS last_spot "
    "FROM checkins mine JOIN activity_sessions s ON s.id = mine.session_id AND s.stage = 'completed' "
    "JOIN checkins o ON o.session_id = mine.session_id AND o.user_id <> mine.user_id "
    "JOIN session_members om ON om.session_id = o.session_id AND om.user_id = o.user_id AND om.state = 'going' "
    "JOIN users u ON u.id = o.user_id JOIN spots sp ON sp.id = s.spot_id "
    "WHERE mine.user_id = CAST(:u AS uuid) "
    "AND NOT EXISTS (SELECT 1 FROM kaki_removals k WHERE (k.remover_id = mine.user_id AND k.removed_id = o.user_id) "
    "OR (k.remover_id = o.user_id AND k.removed_id = mine.user_id)) "
    "AND NOT EXISTS (SELECT 1 FROM user_blocks b WHERE (b.blocker_id = mine.user_id AND b.blocked_id = o.user_id) "
    "OR (b.blocker_id = o.user_id AND b.blocked_id = mine.user_id)) "
    "GROUP BY o.user_id, u.display_name, u.gender ORDER BY max(s.starts_at) DESC")


def kakis(db, user: str) -> list[dict]:
    return _rows(db, KAKIS_SQL, u=user)


OUTBOX_SQL = "SELECT dedupe_key FROM email_outbox WHERE session_id = ANY(CAST(:ids AS uuid[]))"


def _rows(db, sql, **params):
    return [dict(r._mapping) for r in db.execute(text(sql), params)]


def session_ids_by_code(db, code: str) -> list[str]:
    return [str(r["session_id"]) for r in _rows(db, IDS_BY_CODE_SQL, code=code)]


def session_ids_for_days(db, *, sport: str, spot: str, viewer: str, start_utc: datetime, days: int) -> list[str]:
    return [str(r["id"]) for r in _rows(db, IDS_FOR_DAYS_SQL, sport=sport, spot=spot, viewer=viewer,
                                        start=start_utc, end=start_utc + timedelta(days=days))]


def load(db, ids: list[str], viewer: str, now_local: datetime, *, lock: bool = True):
    """Lock and load these sessions with everyone in them and the viewer, apply the clock, and return
    (world, {id: session}, {id: snapshot taken before the clock}). lock=False: read only, for pages that save
    nothing (the signed-out preview, Discover)."""
    ids = sorted(set(ids))
    sql = SESSION_SQL if lock else SESSION_SQL.replace(" FOR UPDATE OF s", "")
    sessions = _rows(db, sql, ids=ids) if ids else []
    ids = [str(r["id"]) for r in sessions]
    members = _rows(db, MEMBERS_SQL, ids=ids) if ids else []
    people_ids = sorted({str(m["user_id"]) for m in members} | {viewer} |
                        {str(r["organiser_id"]) for r in sessions if r.get("organiser_id")})
    world, by_id = mapping.world_from_rows(
        sessions=sessions, members=members,
        codes=_rows(db, CODES_SQL, ids=ids) if ids else [],
        people=_rows(db, PEOPLE_SQL, ids=people_ids),
        blocks=[(r["blocker_id"], r["blocked_id"]) for r in _rows(db, BLOCKS_SQL, ids=people_ids)],
        checkins=[(r["session_id"], r["user_id"]) for r in _rows(db, CHECKINS_SQL, ids=ids)] if ids else [],
        outbox_keys=[r["dedupe_key"] for r in _rows(db, OUTBOX_SQL, ids=ids)] if ids else [],
        invitations=_rows(db, INVITATIONS_SQL, ids=ids) if ids else [],
        suffixes=random_suffixes())
    day_plan.load_into(db, by_id)
    before = {sid: mapping.snapshot(s) for sid, s in by_id.items()}
    world.tick(now_local)
    return world, by_id, before


def _set(db, table, key, key_value, values: dict):
    if not values:
        return
    cols = ", ".join(f"{k} = :{k}" for k in values)
    db.execute(text(f"UPDATE {table} SET {cols} WHERE {key} = :_key"), {**values, "_key": key_value})


def save(db, s, before: dict, now_local: datetime, actor: str | None = None) -> None:
    """Write everything that changed on session s since `before` (from load). Doesn't commit."""
    ch = mapping.changes(s, before, now_local)
    sid, now_utc = s.id, mapping.to_utc(now_local)
    _set(db, "activity_sessions", "id", sid, ch["session"])

    for row in ch["members_new"]:
        token = secrets.token_urlsafe(18)       # their own invite link
        db.execute(text(
            "INSERT INTO session_members (session_id, user_id, state, level_statement, sit_on_top_ok, level_stated_at, "
            "is_lead, is_sweep, checks_with_operator, up_for_food, join_route, invited_by, invite_token, joined_at) "
            "VALUES (:session_id, :user_id, :state, :level_statement, :sit_on_top_ok, :at, :is_lead, :is_sweep, "
            ":checks_with_operator, :up_for_food, :join_route, CAST(:invited_by AS uuid), :token, :at)"),
            {**row, "session_id": sid, "at": now_utc, "token": token})
        s.member_tokens = getattr(s, "member_tokens", {})
        s.member_tokens[token] = row["user_id"]
    # roles being given up go first, so "one Lead (Sweep, operator contact) per session" holds at every step
    changed = sorted(ch["members_changed"], key=lambda r: (r["is_lead"], r["is_sweep"], r["checks_with_operator"]))
    old = before["members"]
    for row in changed:
        values = {k: row[k] for k in ("state", "level_statement", "sit_on_top_ok", "is_lead", "is_sweep",
                                      "checks_with_operator", "up_for_food")}
        was = old[row["user_id"]]["state"]
        if row["state"] != was:
            if row["state"] in ("going", "out"):
                values["answered_at"] = now_utc
            if row["state"] in ("out", "left", "removed", "dropped", "declined", "lapsed", "withdrawn"):
                values["left_at"] = now_utc
        cols = ", ".join(f"{k} = :{k}" for k in values) + ", invited_by = CAST(:invited_by AS uuid)"
        db.execute(text(f"UPDATE session_members SET {cols} WHERE session_id = :sid AND user_id = :uid"),
                   {**values, "invited_by": row["invited_by"], "sid": sid, "uid": row["user_id"]})

    for uid in ch["checkins_add"]:
        db.execute(text("INSERT INTO checkins (session_id, user_id, checked_in_at) VALUES (:s, :u, :at) "
                        "ON CONFLICT DO NOTHING"), {"s": sid, "u": uid, "at": now_utc})
    for uid in ch["checkins_remove"]:
        db.execute(text("DELETE FROM checkins WHERE session_id = :s AND user_id = :u"), {"s": sid, "u": uid})

    # A rescheduled code: retired pointing at itself, then the new one added as current, then pointed at it. That way
    # "one current code per session" and "a retired code names its replacement" hold at every step.
    for new, ret in zip(ch["codes_new"], ch["codes_retire"]):
        db.execute(text("UPDATE session_codes SET status = 'rescheduled', replaced_by = code, retired_at = :at "
                        "WHERE code = :code"), {"code": ret["code"], "at": now_utc})
        db.execute(text("INSERT INTO session_codes (code, session_id, status, starts_at, created_at) "
                        "VALUES (:code, :s, 'current', :starts, :at)"),
                   {"code": new["code"], "s": sid, "starts": new["starts_at"], "at": now_utc})
        db.execute(text("UPDATE session_codes SET replaced_by = :new WHERE code = :code"),
                   {"code": ret["code"], "new": new["code"]})

    for kind, subject, detail in ch["events"]:
        db.execute(text("INSERT INTO session_events (session_id, actor_id, subject_id, kind, detail, at) "
                        "VALUES (:s, :actor, :subject, :kind, CAST(:detail AS jsonb), :at)"),
                   {"s": sid, "actor": actor, "subject": subject, "kind": kind, "detail": json.dumps(detail),
                    "at": now_utc})
    for inv in ch.get("invitations_new", []):
        db.execute(text("INSERT INTO session_invitations (id, session_id, recipient_id, invited_by, expires_at) VALUES "
                        "(gen_random_uuid(), CAST(:s AS uuid), CAST(:r AS uuid), CAST(:by AS uuid), :exp) "
                        "ON CONFLICT ON CONSTRAINT uq_invitations_once DO NOTHING"),
                   {"s": sid, "r": inv["recipient_id"], "by": inv["invited_by"], "exp": inv["expires_at"]})
    for e in ch["emails"]:
        db.execute(text("INSERT INTO email_outbox (kind, recipient_id, session_id, dedupe_key, payload, send_after, "
                        "urgency, respond_by) VALUES (:kind, :to, :s, :key, CAST(:payload AS jsonb), :after, :urgency, "
                        ":respond_by) ON CONFLICT (dedupe_key) DO NOTHING"),
                   {"kind": e["kind"], "to": e["recipient_id"], "s": sid, "key": e["dedupe_key"],
                    "payload": json.dumps(e["payload"]), "after": e["send_after"], "urgency": e["urgency"],
                    "respond_by": e["respond_by"]})


def save_all(db, by_id: dict, before: dict, now_local: datetime, actor: str | None = None) -> None:
    for sid, s in by_id.items():
        save(db, s, before[sid], now_local, actor)


def insert_new(db, s, *, activity_id: str, spot_id: str, operator_id: str | None, created_by: str,
               invite_token: str, rules_snapshot: dict, now_local: datetime) -> str:
    """Write a session the engine has just created (World.create), with its organiser and its first code.
    Returns its id. Doesn't commit."""
    now_utc = mapping.to_utc(now_local)
    sid = str(db.execute(text(
        "INSERT INTO activity_sessions (activity_id, spot_id, operator_id, created_by, organiser_id, kind, route_slug, "
        "starts_at, ends_at, visibility, women_only, min_size, max_size, level_required, rules_snapshot, "
        "registration_open, invite_token, created_at, updated_at) VALUES (:activity, :spot, :operator, :by, :org, "
        ":kind, :route, :starts, :ends, :visibility, :women_only, :min, :max, :level, CAST(:rules AS jsonb), true, "
        ":token, :at, :at) RETURNING id"), {
        "activity": activity_id, "spot": spot_id, "operator": operator_id, "by": created_by, "org": s.organiser,
        "kind": s.kind, "route": s.route, "starts": mapping.to_utc(s.start), "ends": mapping.to_utc(s.end),
        "visibility": s.visibility, "women_only": s.women_only, "min": s.minimum, "max": s.maximum,
        "level": s.level_required, "rules": json.dumps(rules_snapshot), "token": invite_token, "at": now_utc,
    }).scalar())
    s.id = sid
    s.invite_token = invite_token
    s.member_tokens = {}
    m = s.members[s.organiser]
    db.execute(text(
        "INSERT INTO session_members (session_id, user_id, state, level_statement, sit_on_top_ok, level_stated_at, "
        "join_route, joined_at) VALUES (:s, :u, 'joined', :level, :sot, :at, 'organiser', :at)"),
        {"s": sid, "u": s.organiser, "level": m.level, "sot": m.sit_on_top_ok, "at": now_utc})
    db.execute(text("INSERT INTO session_codes (code, session_id, status, starts_at, created_at) "
                    "VALUES (:code, :s, 'current', :starts, :at)"),
               {"code": s.code, "s": sid, "starts": mapping.to_utc(s.start), "at": now_utc})
    db.execute(text("INSERT INTO session_events (session_id, actor_id, kind, detail, at) "
                    "VALUES (:s, :u, 'created', '{}'::jsonb, :at)"), {"s": sid, "u": s.organiser, "at": now_utc})
    return sid
