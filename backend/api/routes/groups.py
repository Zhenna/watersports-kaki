"""Groups (Phase 2A): reading. Signed-in pilot accounts only, like every account endpoint.

GET /api/groups?sport=kayak&spot=<spot slug>&day=YYYY-MM-DD
    Plan ahead: the groups you could join on that day, a count for each of the next 7 days, and your own groups.
GET /api/groups/{code}[?t=<invite token>]
    One session's page: the public details, or Not available, or everything a member sees.
GET /api/groups/find/{code}
    Find a session by a code someone shared, current or rescheduled.

POST /api/groups                      Start a group (returns its page, with the invite link's token)
POST /api/groups/{code}/join          Join: {sit_on_top_ok, level, t}
POST /api/groups/{code}/plan          The day plan {operator_name, meet_at, meet_time, note} and/or {phone}
GET  /api/groups/{code}/preview       No sign-in: a public group's basics, for a link opened from Instagram or chat
GET  /api/discover                    No sign-in: every public group in the next 7 days still open to new people
GET  /api/discover/open-to?sport=     No sign-in: how many are open to the sport at each spot (only from 3)
GET  /api/ideas, /api/me/ideas        What should we try next? (counts only from 3; /me adds which are yours)
POST /api/ideas/{slug}/interest       I'd go {on}, and willing to start it {would_start}
POST /api/ideas/organise, /suggest    Notes to WSK {idea, note}
GET  /api/groups/{code}/chat?after=   Members: the group chat (marks read); POST sends {body}
POST /api/groups/{code}/{action}      going, out, leave, cancel, check_in, undo_check_in, food {on}, lead, sweep,
                                      check_with_operator, step_down {role}, guide_booked, close, reopen,
                                      remove {member}, reschedule {start}, approve {member}, decline {member},
                                      withdraw
Invite only: ?t= is the organiser's link (join at once) or a member's own link (ask to join; the organiser
approves or declines). Members see their own link on the page as invite_token.
When the rules say no, the answer is 409 with the reason, and nothing about the action is written.

GET  /api/me/details                  your year of birth and gender (Female, Male or blank)
PUT  /api/me/details                  {birth_year, gender}: both optional; blank clears
GET  /api/me/open-to                  your Open to list
POST /api/me/open-to                  {sport, spot, days, parts}: the same sport and spot again updates that one
PATCH  /api/me/open-to/{id}           {active, days, parts}
DELETE /api/me/open-to/{id}

Reading also applies the clock (the 24-hour prompt, the cut-off, completion) and saves what it changed, so a session
is never shown in a state its time has passed. The rules are in services/sessions/engine.py; what each person sees is
in services/sessions/views.py.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from api.deps import current_user
from core.db import get_session
from models.user import User
from services.accounts import RateLimiter
from services.profile import GENDERS, birth_year_allowed
from services.sessions import open_to
from services.guidance_policy import preview_mode
from services.sessions import actions, chat, discover, ideas, kakis, mapping, notices, safety, store, views

router = APIRouter()
writes = RateLimiter(limit=30, window=60)        # per person
CODE_RE = re.compile(r"^[A-Z]{2,12}-\d{4}-\d{4}-[2-9A-HJKMNP-Z]{3}$")
SLUG_RE = re.compile(r"^[a-z0-9-]{1,60}$")
NOBODY = "00000000-0000-0000-0000-000000000000"   # a preview is looked at by no one in particular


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


@router.get("/me/notifications")
def my_notifications(user: User = Depends(current_user)):
    """The banner above Conditions and Discover: what needs this person now, across their groups."""
    with get_session() as db:
        items = notices.for_user(db, str(user.id), now_local())
        db.commit()
        return {"items": items}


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
        route, via = actions.link_route(s, t)
        return views.session_page(s, now, viewer, via_link=route == "link", via=via)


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
    phone: Optional[str] = Field(default=None, max_length=30)
    idea: Optional[str] = Field(default=None, max_length=60)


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


class PlanBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operator_name: Optional[str] = Field(default=None, max_length=200)
    meet_at: Optional[str] = Field(default=None, max_length=300)
    meet_time: Optional[str] = Field(default=None, max_length=10)
    note: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = Field(default=None, max_length=30)


@router.post("/groups/{code}/plan")
def post_day_plan(code: str, body: PlanBody, user: User = Depends(current_user)):
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    return _run(lambda db: actions.post_plan(db, code, viewer, body.model_dump(exclude_unset=True), now))


previews = RateLimiter(limit=60, window=60)      # per address: no sign-in here


@router.get("/groups/{code}/preview")
def group_preview(code: str, request: Request):
    """What a shared link shows before signing in. Reads only: nothing is saved."""
    if not previews.allow(request.client.host if request.client else "?"):
        raise HTTPException(status_code=429, detail="Too many requests. Wait a minute and try again.")
    code, now = _code(code), now_local()
    with get_session() as db:
        ids = store.session_ids_by_code(db, code)
        if not ids:
            raise HTTPException(status_code=404, detail="Not found")
        world, by_id, _ = store.load(db, ids, NOBODY, now, lock=False)
        db.rollback()                             # the clock is applied for the answer, not saved
        return views.preview(by_id[ids[0]], now)


@router.get("/discover")
def discover_groups(request: Request):
    """Discover: every public group in the next 7 days that's still open to new people, across sports and spots.
    No sign-in. Reads only: nothing is saved."""
    if not previews.allow(request.client.host if request.client else "?"):
        raise HTTPException(status_code=429, detail="Too many requests. Wait a minute and try again.")
    now = now_local()
    with get_session() as db:
        out = discover.groups(db, now)
        db.rollback()
        return out


@router.get("/discover/open-to")
def discover_open_to(request: Request, sport: str = Query(...)):
    """How many people are open to this sport at each spot, weekend or weekday, morning or afternoon. Totals only,
    and only from 3 people. No sign-in."""
    if not SLUG_RE.match(sport):
        raise HTTPException(status_code=422, detail="Unknown sport.")
    if not previews.allow(request.client.host if request.client else "?"):
        raise HTTPException(status_code=429, detail="Too many requests. Wait a minute and try again.")
    with get_session() as db:
        return discover.open_to_for(db, sport)


# ---------- What should we try next? ----------
@router.get("/ideas")
def list_ideas(request: Request):
    """The ideas, with how many would go (only from 3). No sign-in."""
    if not previews.allow(request.client.host if request.client else "?"):
        raise HTTPException(status_code=429, detail="Too many requests. Wait a minute and try again.")
    with get_session() as db:
        return {"ideas": ideas.listing(db)}


@router.get("/me/ideas")
def my_ideas(user: User = Depends(current_user)):
    """The same, with which ones you said you'd go to."""
    with get_session() as db:
        return {"ideas": ideas.listing(db, str(user.id))}


class InterestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool = True
    would_start: Optional[bool] = None


@router.post("/ideas/{slug}/interest")
def idea_interest(slug: str, body: InterestBody, user: User = Depends(current_user)):
    """I'd go (on), or not any more (off). Never commits anyone."""
    _limit(user)
    try:
        with get_session() as db:
            out = ideas.set_interest(db, slug, str(user.id), body.on, body.would_start)
            db.commit()
            return {"ideas": out}
    except ideas.IdeaProblem as e:
        raise HTTPException(status_code=409, detail=str(e))


class IdeaNoteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idea: Optional[str] = Field(default=None, max_length=60)
    note: Optional[str] = Field(default=None, max_length=1000)


@router.post("/ideas/organise")
def idea_organise(body: IdeaNoteBody, user: User = Depends(current_user)):
    """I'll organise this, for an idea whose sport has no groups yet: a note to WSK, who replies to set it up."""
    _limit(user)
    try:
        with get_session() as db:
            ideas.note(db, str(user.id), "organise", body.idea, body.note)
            db.commit()
            return {"ok": True}
    except ideas.IdeaProblem as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/ideas/suggest")
def idea_suggest(body: IdeaNoteBody, user: User = Depends(current_user)):
    """Suggest an idea: a note to WSK."""
    _limit(user)
    try:
        with get_session() as db:
            ideas.note(db, str(user.id), "suggest", None, body.note)
            db.commit()
            return {"ok": True}
    except ideas.IdeaProblem as e:
        raise HTTPException(status_code=409, detail=str(e))


# ---------- group chat ----------
class ChatBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(..., max_length=2000)


def _chat_session(db, code: str, viewer: str, now):
    ids = store.session_ids_by_code(db, code)
    if not ids:
        raise HTTPException(status_code=404, detail="Not found")
    _, by_id, _ = store.load(db, ids, viewer, now, lock=False)
    return by_id[ids[0]]


@router.get("/groups/{code}/chat")
def get_chat(code: str, after: int = Query(0, ge=0), user: User = Depends(current_user)):
    """Members only: the messages after `after`, and how many were new. Marks them read."""
    code, now, viewer = _code(code), now_local(), str(user.id)
    with get_session() as db:
        s = _chat_session(db, code, viewer, now)
        try:
            out = chat.read(db, s, viewer, now, after)
        except chat.ChatProblem as e:
            raise HTTPException(status_code=403, detail=str(e))
        db.commit()
        return out


@router.post("/groups/{code}/chat")
def post_chat(code: str, body: ChatBody, after: int = Query(0, ge=0), user: User = Depends(current_user)):
    """Send a message; returns the messages after `after`, the new one included."""
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    with get_session() as db:
        s = _chat_session(db, code, viewer, now)
        try:
            chat.post(db, s, viewer, body.body, now)
            out = chat.read(db, s, viewer, now, after)
        except chat.ChatProblem as e:
            raise HTTPException(status_code=409, detail=str(e))
        db.commit()
        return out


class ReportBody(BaseModel):
    member: Optional[str] = Field(default=None, max_length=40)     # a member's ref from the page; none: the group
    reason: str = Field(max_length=20)
    note: Optional[str] = Field(default=None, max_length=safety.NOTE_MAX)
    block: bool = False


class BlockBody(BaseModel):
    member: str = Field(max_length=40)


@router.post("/groups/{code}/report")
def report_group_or_member(code: str, body: ReportBody, user: User = Depends(current_user)):
    """Report a member (body.member) or the group. Emailed to WSK_REPORTS_TO by the background job; nobody is told."""
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    return _run(lambda db: safety.report(db, code, viewer, body.model_dump(), now))


@router.post("/groups/{code}/block")
def block_member(code: str, body: BlockBody, user: User = Depends(current_user)):
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    return _run(lambda db: safety.block(db, code, viewer, body.member, now))


@router.get("/me/blocks")
def my_blocks(user: User = Depends(current_user)):
    return _run(lambda db: {"blocks": safety.list_blocks(db, str(user.id))})


@router.delete("/me/blocks/{ref}")
def unblock(ref: str, user: User = Depends(current_user)):
    _limit(user)
    return _run(lambda db: {"blocks": safety.unblock(db, str(user.id), ref[:40])})


class InviteBody(BaseModel):
    kaki: str = Field(max_length=40)


@router.get("/groups/{code}/kakis")
def kakis_to_invite(code: str, user: User = Depends(current_user)):
    """Your past kakis who could join this group, each marked invited or not."""
    code, now, viewer = _code(code), now_local(), str(user.id)
    return _run(lambda db: kakis.for_group(db, code, viewer, now))


@router.post("/groups/{code}/invite")
def invite_kaki(code: str, body: InviteBody, user: User = Depends(current_user)):
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    return _run(lambda db: kakis.invite(db, code, viewer, body.kaki, now))


@router.get("/me/kakis")
def my_kakis(user: User = Depends(current_user)):
    return _run(lambda db: {"kakis": kakis.my_kakis(db, str(user.id))})


@router.delete("/me/kakis/{ref}")
def remove_kaki(ref: str, user: User = Depends(current_user)):
    _limit(user)
    return _run(lambda db: {"kakis": kakis.remove(db, str(user.id), ref[:40])})


@router.post("/groups/{code}/{action}")
def group_action(code: str, action: str, body: ActionBody | None = None, user: User = Depends(current_user)):
    _limit(user)
    code, now, viewer = _code(code), now_local(), str(user.id)
    if action not in actions.ACTIONS:
        raise HTTPException(status_code=404, detail="Not found")
    data = (body or ActionBody()).model_dump()
    data["start"] = _local(data.get("start"))
    return _run(lambda db: actions.act(db, code, viewer, action, data, now))


# ---------- My details ----------
class DetailsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    birth_year: Optional[int] = None
    gender: Optional[str] = None          # woman | man | None (not specified)


def _details(row) -> dict:
    return {"birth_year": row.birth_year, "gender": row.gender if row.gender in GENDERS else None}


@router.get("/me/details")
def read_details(user: User = Depends(current_user)):
    return _details(user)


@router.put("/me/details")
def save_details(body: DetailsBody, user: User = Depends(current_user)):
    _limit(user)
    if body.gender not in (None, *GENDERS):
        raise HTTPException(status_code=422, detail="Gender is Female, Male or blank.")
    if body.birth_year is not None and not birth_year_allowed(body.birth_year, now_local().year):
        raise HTTPException(status_code=422, detail="That year of birth isn't possible for an adult account.")
    with get_session() as db:
        row = db.get(User, user.id)
        row.birth_year, row.gender = body.birth_year, body.gender
        db.commit()
        return _details(row)


# ---------- Open to ----------
class OpenToBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sport: str
    spot: str
    days: str = "weekends"
    parts: list[str] = ["am", "pm"]


class OpenToPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: Optional[bool] = None
    days: Optional[str] = None
    parts: Optional[list[str]] = None


def _open_to(fn):
    with get_session() as db:
        try:
            out = fn(db)
        except open_to.OpenToError as e:
            db.rollback()
            raise HTTPException(status_code=422, detail=str(e))
        except LookupError:
            db.rollback()
            raise HTTPException(status_code=404, detail="Not found")
        db.commit()
        return {"open_to": out}


@router.get("/me/open-to")
def list_open_to(user: User = Depends(current_user)):
    return _open_to(lambda db: open_to.list_for(db, user.id))


@router.post("/me/open-to")
def add_open_to(body: OpenToBody, user: User = Depends(current_user)):
    _limit(user)
    return _open_to(lambda db: open_to.add(db, user.id, sport=body.sport, spot=body.spot, days=body.days,
                                           parts=body.parts, allowed_sports=actions.GROUP_SPORTS,
                                           show_private=preview_mode()))


@router.patch("/me/open-to/{oid}")
def change_open_to(oid: str, body: OpenToPatch, user: User = Depends(current_user)):
    _limit(user)
    return _open_to(lambda db: open_to.change(db, user.id, oid, active=body.active, days=body.days, parts=body.parts))


@router.delete("/me/open-to/{oid}")
def remove_open_to(oid: str, user: User = Depends(current_user)):
    _limit(user)
    return _open_to(lambda db: open_to.remove(db, user.id, oid))
