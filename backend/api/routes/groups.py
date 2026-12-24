"""Groups (Phase 2A): reading. Signed-in pilot accounts only, like every account endpoint.

GET /api/groups?sport=kayak&spot=<spot slug>&day=YYYY-MM-DD
    Plan ahead: the groups you could join on that day, a count for each of the next 7 days, and your own groups.
GET /api/groups/{code}[?t=<invite token>]
    One session's page: the public details, or Not available, or everything a member sees.
GET /api/groups/find/{code}
    Find a session by a code someone shared, current or rescheduled.

Reading also applies the clock (the 24-hour prompt, the cut-off, completion) and saves what it changed, so a session
is never shown in a state its time has passed. The rules are in services/sessions/engine.py; what each person sees is
in services/sessions/views.py.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import current_user
from core.db import get_session
from models.user import User
from services.sessions import mapping, store, views

router = APIRouter()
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
