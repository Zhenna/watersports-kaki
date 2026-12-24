"""Open to: "I'm open to any kayak at Pasir Ris on weekends". Stored in intents (intent_type "open_to"), one row per
person, sport and spot. Pure helpers; the routes do the database work.

time_slot holds the days and parts of the day as "weekends:am,pm" (days: weekends, weekdays or any; parts: am, pm).
It never joins anyone to anything: matching Public groups go into one email a day (step 3, emails).
"""
from __future__ import annotations

from .engine import OpenTo

INTENT_TYPE = "open_to"
DAYS = ("weekends", "weekdays", "any")
PARTS = ("am", "pm")
MAX_PER_PERSON = 10


class OpenToError(ValueError):
    """Not a valid Open to. str(e) says why."""


def clean(days, parts) -> tuple[str, tuple]:
    if days not in DAYS:
        raise OpenToError("Pick weekends, weekdays or any day.")
    parts = tuple(p for p in PARTS if p in set(parts or ()))
    if not parts:
        raise OpenToError("Pick morning, afternoon or both.")
    return days, parts


def slot(days, parts) -> str:
    days, parts = clean(days, parts)
    return f"{days}:{','.join(parts)}"


def parse(time_slot: str | None) -> tuple[str, tuple]:
    """The days and parts from a stored time_slot; anything unreadable counts as any day, morning and afternoon."""
    try:
        days, parts = (time_slot or "").split(":", 1)
        return clean(days, parts.split(","))
    except (ValueError, OpenToError):
        return "any", PARTS


def view(row: dict) -> dict:
    days, parts = parse(row.get("time_slot"))
    return {"id": str(row["id"]), "sport": row["sport"], "spot": row.get("spot"), "days": days, "parts": list(parts),
            "active": bool(row["is_active"])}


def to_engine(person: str, row: dict) -> OpenTo:
    """The engine's OpenTo for a stored row, so the daily email uses the same matching as the scenarios."""
    days, parts = parse(row.get("time_slot"))
    return OpenTo(person, row["sport"], row.get("spot"), days, parts, paused=not row["is_active"])


# ---------- database (each takes an open session; never commits) ----------
LIST_SQL = ("SELECT i.id, i.sport, sp.slug AS spot, i.time_slot, i.is_active FROM intents i "
            "LEFT JOIN spots sp ON sp.id = i.spot_id WHERE i.user_id = CAST(:u AS uuid) AND i.intent_type = 'open_to' "
            "ORDER BY i.created_at, i.id")
SPOT_SQL = ("SELECT a.id AS activity_id, sp.id AS spot_id, sp.is_public FROM spot_activities sa "
            "JOIN activities a ON a.id = sa.activity_id JOIN spots sp ON sp.id = sa.spot_id "
            "WHERE a.slug = :sport AND sp.slug = :spot")


def list_for(db, user_id) -> list:
    from sqlalchemy import text
    return [view(dict(r._mapping)) for r in db.execute(text(LIST_SQL), {"u": str(user_id)})]


def add(db, user_id, *, sport, spot, days, parts, allowed_sports, show_private=False) -> list:
    """Add an Open to, or update the one for the same sport and spot (and switch it back on)."""
    from sqlalchemy import text
    if sport not in allowed_sports:
        raise OpenToError("Groups are open for kayaking first.")
    s = slot(days, parts)
    row = db.execute(text(SPOT_SQL), {"sport": sport, "spot": spot}).mappings().one_or_none()
    if row is None or not (row["is_public"] or show_private):
        raise OpenToError("That spot isn't available for this sport.")
    found = db.execute(text("SELECT id FROM intents WHERE user_id = CAST(:u AS uuid) AND intent_type = 'open_to' "
                            "AND sport = :sport AND spot_id = :spot"),
                       {"u": str(user_id), "sport": sport, "spot": row["spot_id"]}).first()
    if found:
        db.execute(text("UPDATE intents SET time_slot = :slot, is_active = true WHERE id = :id"),
                   {"slot": s, "id": found[0]})
    else:
        n = db.execute(text("SELECT count(*) FROM intents WHERE user_id = CAST(:u AS uuid) AND intent_type = 'open_to'"),
                       {"u": str(user_id)}).scalar()
        if n >= MAX_PER_PERSON:
            raise OpenToError(f"You can be open to {MAX_PER_PERSON} at most.")
        db.execute(text("INSERT INTO intents (id, user_id, sport, activity_id, spot_id, intent_type, time_slot, "
                        "is_active) VALUES (gen_random_uuid(), CAST(:u AS uuid), :sport, :a, :spot, 'open_to', :slot, true)"),
                   {"u": str(user_id), "sport": sport, "a": row["activity_id"], "spot": row["spot_id"], "slot": s})
    return list_for(db, user_id)


def _own(db, user_id, oid):
    from sqlalchemy import text
    import uuid
    try:
        uuid.UUID(str(oid))
    except ValueError:
        raise LookupError(oid)
    row = db.execute(text("SELECT id, time_slot FROM intents WHERE id = CAST(:id AS uuid) AND "
                          "user_id = CAST(:u AS uuid) AND intent_type = 'open_to'"),
                     {"id": str(oid), "u": str(user_id)}).first()
    if row is None:
        raise LookupError(oid)
    return row


def change(db, user_id, oid, *, active=None, days=None, parts=None) -> list:
    from sqlalchemy import text
    row = _own(db, user_id, oid)
    d, p = parse(row.time_slot)
    values = {"slot": slot(days or d, parts if parts is not None else p), "id": row.id}
    sql = "UPDATE intents SET time_slot = :slot"
    if active is not None:
        sql += ", is_active = :active"
        values["active"] = bool(active)
    db.execute(text(sql + " WHERE id = :id"), values)
    return list_for(db, user_id)


def remove(db, user_id, oid) -> list:
    from sqlalchemy import text
    row = _own(db, user_id, oid)
    db.execute(text("DELETE FROM intents WHERE id = :id"), {"id": row.id})
    return list_for(db, user_id)
