"""Past kakis (Phase 2A, step 3c): people who checked in with you at a group that went ahead.

On a group's page, members can invite them (the rules engine's invite: not twice, 10 per member, women only only for
Female, no blocks). The invited person gets an email whose Join opens the Join questions directly: nothing about the
group beyond the email is shown before they join. Invite only: the organiser's invitations let people straight in;
another member's invitation is a request the organiser approves.

Account › My kakis lists them, with Remove: off each other's lists both ways, nobody told (kaki_removals).
The app never sees anyone's id: kakis are named by kaki_ref.
"""
from __future__ import annotations

import hashlib
from datetime import datetime

from sqlalchemy import text

from . import store
from .actions import Refusal, _attempt, _load_for
from .mapping import snapshot, to_local
from .views import short_name


def kaki_ref(me: str, other: str) -> str:
    return hashlib.sha256(f"k:{me}:{other}".encode()).hexdigest()[:16]


def _since(dt) -> str | None:
    return to_local(dt).date().isoformat() if dt else None


def my_kakis(db, viewer: str) -> list[dict]:
    return [{"ref": kaki_ref(viewer, str(r["user_id"])), "name": short_name(r["display_name"] or ""),
             "times": r["times"], "last": _since(r["last_at"]), "spot": r["last_spot"]}
            for r in store.kakis(db, viewer)]


def remove(db, viewer: str, ref: str) -> list[dict]:
    target = next((str(r["user_id"]) for r in store.kakis(db, viewer) if kaki_ref(viewer, str(r["user_id"])) == ref), None)
    if target is None:
        raise LookupError(ref)
    db.execute(text("INSERT INTO kaki_removals (remover_id, removed_id) VALUES (CAST(:a AS uuid), CAST(:b AS uuid)) "
                    "ON CONFLICT DO NOTHING"), {"a": viewer, "b": target})
    return my_kakis(db, viewer)


def for_group(db, code: str, viewer: str, now_local: datetime) -> dict:
    """The viewer's kakis to invite to this group: those who could join it, each with invited or not."""
    world, by_id, before, s = _load_for(db, code, viewer, now_local)
    store.save_all(db, by_id, before, now_local)
    me = s.members.get(viewer)
    if not me or not me.active:
        raise Refusal("Only members of this group can invite.")
    out = []
    for r in store.kakis(db, viewer):
        uid = str(r["user_id"])
        if uid in s.members and s.members[uid].state != "withdrawn":
            continue
        if s.women_only and r["gender"] != "woman":
            continue
        out.append({"ref": kaki_ref(viewer, uid), "name": short_name(r["display_name"] or ""), "last": _since(r["last_at"]),
                    "spot": r["last_spot"], "invited": uid in s.invitations})
    open_ = s.stage == "open" and not s.locked_at and s.registration_open and now_local < s.cutoff
    return {"kakis": out, "can_invite": open_}


def invite(db, code: str, viewer: str, ref: str, now_local: datetime) -> dict:
    rows = store.kakis(db, viewer)
    row = next((r for r in rows if kaki_ref(viewer, str(r["user_id"])) == ref), None)
    if row is None:
        raise Refusal("That person isn't someone you've paddled with.")
    target = str(row["user_id"])
    world, by_id, before, s = _load_for(db, code, viewer, now_local, also=target)
    store.save_all(db, by_id, before, now_local)
    before = {sid: snapshot(x) for sid, x in by_id.items()}
    world.kaki_sets[viewer] = {str(r["user_id"]) for r in rows}
    if target not in world.people:
        world.person(target, row["gender"] or "", None, row["display_name"] or "")
    _attempt(s, now_local, viewer, "invite", target)
    store.save(db, s, before[s.id], now_local, actor=viewer)
    return for_group(db, code, viewer, now_local)
