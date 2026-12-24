"""Groups (Phase 2A): reading. Signed-in pilot accounts only, like every account endpoint.

GET /api/groups?sport=kayak&spot=<spot slug>&day=YYYY-MM-DD
    Plan ahead: the groups you could join on that day, a count for each of the next 7 days, and your own groups.
GET /api/groups/{code}[?t=<invite token>]
    One session's page: the public details, or Not available, or everything a member sees.
GET /api/groups/find/{code}
    Find a session by a code someone shared, current or rescheduled.

POST /api/groups                      Start a group (returns its page, with the invite link's token)
POST /api/groups/{code}/join          Join: {sit_on_top_ok, level, t}
POST /api/groups/{code}/{action}      going, out, leave, cancel, check_in, undo_check_in, food {on}, lead, sweep,
                                      check_with_operator, step_down {role}, guide_booked, close, reopen,
                                      remove {member}, reschedule {start}
When the rules say no, the answer is 409 with the reason, and nothing about the action is written.

Reading also applies the clock (the 24-hour prompt, the cut-off, completion) and saves what it changed, so a session
is never shown in a state its time has passed. The rules are in services/sessions/engine.py; what each person sees is
in services/sessions/views.py.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from api.deps import current_user
from core.db import get_session
from models.user import User
from services.accounts import RateLimiter
from services.guidance_policy import preview_mode
from services.sessions import actions, mapping, store, views

router = APIRouter()
writes = RateLimiter(limit=30, window=60)        # per person
CODE_RE = re.compile(r"^[A-Z]{2,12}-\d{4}-\d{4}-[2-9A-HJKMNP-Z]{3}$")
SLUG_RE = re.compile(r"^[a-z0-9-]{1,60}$")


def now_local() -> datetime:
    """Singapore time, without a time zone, as the engine expects."""
    return mapping.to_local(datetime.now(mapping.SGT))


def _code(code: str) -> str:
    code = (code or "").strip().upper()
    if not CODE_RE.match(code):
        raise HTTPException(status_code=404, detail="Not found")
    return code


@router.get("/groups")
def day_groups(sport: str = Query(...), spot: str = Query(...), day: date | None = None,
               user: User = Depends(current_user)):
    if not SLUG_RE.match(sport) or not SLUG_RE.match(spot):
        raise HTTPException(status_code=422, detail="Unknown sport or spot.")
    now = now_local()
    day = day or now.date()
    if not (now.date() <= day < now.date() + timedelta(days=views.DAYS_AHEAD)):
        raise HTTPException(status_code=422, detail="Pick a day in the next week.")
    viewer = str(user.id)
    with get_session() as db:
        ids = store.session_ids_for_days(db, sport=sport, spot=spot, viewer=viewer,
                                         start_utc=mapping.to_utc(datetime.combine(now.date(), datetime.min.time())),
                                         days=views.DAYS_AHEAD)
        world, by_id, before = store.load(db, ids, viewer, now)
        store.save_all(db, by_id, before, now)
        db.commit()
        return views.day_list(world, now, viewer, sport, spot, day)


@router.get("/groups/{code}")
def session_page(code: str, t: str | None = None, user: User = Depends(current_user)):
    code = _code(code)
    now, viewer = now_local(), str(user.id)
    with get_session() as db:
        ids = store.session_ids_by_code(db, code)
        if not ids:
            raise HTTPException(status_code=404, detail="Not found")
        world, by_id, before = store.load(db, ids, viewer, now)
        store.save_all(db, by_id, before, now)
        db.commit()
        s = by_id[ids[0]]
        via_link = bool(t) and t == getattr(s, "invite_token", None)
        return views.session_page(s, now, viewer, via_link=via_link)


@router.get("/groups/find/{code}")
def find_session(code: str, user: User = Depends(current_user)):
    code = _code(code)
    now, viewer = now_local(), str(user.id)
    with get_session() as db:
        ids = store.session_ids_by_code(db, code)
        if not ids:
            return {"found": False}
        world, by_id, before = store.load(db, ids, viewer, now)
        store.save_all(db, by_id, before, now)
        db.commit()
        return views.find(world, code, viewer)


class CreateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sport: str
    spot: str
    start: datetime                       # Singapore time, e.g. 2027-01-09T08:00
    kind: str = "recreational"
    route: Optional[str] = None
    maximum: int = 5
    visibility: str = "public"
    women_only: bool = False
    sit_on_top_ok: Optional[bool] = True
    level: Optional[str] = None
    check_with_operator: bool = False


class JoinBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sit_on_top_ok: Optional[bool] = None
    level: Optional[str] = None
    t: Optional[str] = None


class ActionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: Optional[bool] = None
    role: Optional[str] = None
    member: Optional[str] = None
    start: Optional[datetime] = None
    seen_version: Optional[int] = None


def _local(dt: Optional[datetime]) -> Optional[datetime]:
    """A time from the page, as Singapore time without a zone (a time with a zone is converted)."""
    if dt is None or dt.tzinfo is None:
        return dt
    return mapping.to_local(dt)


def _limit(user: User) -> None:
    if not writes.allow(str(user.id)):
        raise HTTPException(status_code=429, detail="Too many changes in a short time. Wait a minute and try again.")


def _run(fn):
    """Commit on success; a refusal is 409 with its reason (the clock's changes are still kept)."""
    with get_session() as db:
        try:
            out = fn(db)
        except actions.Refusal as e:
            db.commit()
            raise HTTPException(status_code=409, detail=str(e))
        except LookupError:
            db.rollback()
            raise HTTPException(status_code=404, detail="Not found")
        db.commit()
        return out


@router.post("/groups")
def start_group(body: CreateBody, user: User = Depends(current_user)):
    _limit(user)
    data = body.model_dump()
    data["start"] = _local(body.start)
    now, viewer = now_local(), str(user.id)
    return _run(lambda db: actions.create(db, viewer, data, now, show_private=preview_mode()))


@router.post("/groups/{code}/join")
def join_group(code: str, body: JoinBody, user: User = Depends(current_user)):
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    return _run(lambda db: actions.join(db, code, viewer, body.model_dump(), now))


@router.post("/groups/{code}/{action}")
def group_action(code: str, action: str, body: ActionBody | None = None, user: User = Depends(current_user)):
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    if action not in actions.ACTIONS:
        raise HTTPException(status_code=404, detail="Not found")
    data = (body or ActionBody()).model_dump()
    data["start"] = _local(data.get("start"))
    return _run(lambda db: actions.act(db, code, viewer, action, data, now))
