"""The signed-in person's own account: read it, create it (the first-time form), rename, delete.

GET    /api/me   who you are; {"profile": null, "needs_setup": true} until the first-time form is done
POST   /api/me   the first-time form: display_name, adult_confirmed, terms_accepted. Safe to send twice.
PATCH  /api/me   change the display name
DELETE /api/me   delete the account and the Google sign-in link, at once

GET    /api/me/recent   your recent conditions choices, newest first (at most 5)
PUT    /api/me/recent   save the choice you just made (Done, or a recent chip); returns the list
DELETE /api/me/recent   clear them

Only your own data is ever returned here.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete as sa_delete
from sqlalchemy.exc import IntegrityError

from api.deps import admin, current_identity, current_user, find_user
from core.config import settings
from core.db import get_session
from models.ban import Ban
from models.saved_activity import SavedActivity
from models.user import User
from services.accounts import (AccountRuleError, RateLimiter, ban_code, check_setup, clean_display_name,
                               may_create_account, may_use, pilot_list, profile_view)
from services.auth import Identity
from services.recent import ChoiceError, beyond_limit, choice_view, clean_choice, same_key
from services.supabase_admin import SupabaseError

router = APIRouter()
log = logging.getLogger(__name__)
writes = RateLimiter(limit=10, window=60)        # per person: account writes are rare
choices = RateLimiter(limit=30, window=60)       # per person: one save per Done or chip tap


class SetupBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str
    adult_confirmed: bool
    terms_accepted: bool


class RenameBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str


def _limit(key: str) -> None:
    if not writes.allow(key):
        raise HTTPException(status_code=429, detail="Too many changes in a short time. Wait a minute and try again.")


def _rule(e: AccountRuleError):
    return HTTPException(status_code=422, detail=str(e))


@router.get("/me")
def read_me(ident: Identity = Depends(current_identity)):
    user = find_user(ident.auth_user_id)
    if user is None:
        return {"profile": None, "needs_setup": True}
    if not may_use(user.account_status):
        raise HTTPException(status_code=403, detail={"code": "suspended", "message": "This account is suspended."})
    return {"profile": profile_view(user), "needs_setup": False}


@router.post("/me")
def set_up_me(body: SetupBody, ident: Identity = Depends(current_identity)):
    _limit(ident.auth_user_id)
    try:
        name = clean_display_name(body.display_name)
        check_setup(body.adult_confirmed, body.terms_accepted)
    except AccountRuleError as e:
        raise _rule(e)

    existing = find_user(ident.auth_user_id)
    if existing is not None:                       # sent twice: same result, nothing new
        if not may_use(existing.account_status):
            raise HTTPException(status_code=403, detail={"code": "suspended", "message": "This account is suspended."})
        return {"profile": profile_view(existing), "needs_setup": False}

    try:
        who = admin().get_user(ident.auth_user_id)  # Supabase's own record, not the editable token metadata
    except SupabaseError:
        log.exception("Supabase get_user failed")
        raise HTTPException(status_code=503, detail="Sign-in is unavailable right now. Try again shortly.")
    if not who.google_id:
        raise HTTPException(status_code=403, detail="Sign in with Google to create an account.")
    if not may_create_account(settings.WSK_ACCOUNTS, who.email if who.email_confirmed else None,
                              pilot_list(settings.WSK_PILOT_EMAILS)):
        raise HTTPException(status_code=403, detail={"code": "not_in_pilot",
                                                     "message": "Accounts are open to pilot members only for now."})

    now = datetime.now(timezone.utc)
    with get_session() as db:
        code = ban_code(who.google_id, settings.WSK_BAN_KEY)
        if db.query(Ban).filter(Ban.code == code, Ban.lifted_at.is_(None)).first() is not None:
            raise HTTPException(status_code=403, detail={"code": "banned", "message": "This account can't be used."})
        user = User(display_name=name, auth_user_id=ident.auth_user_id, account_status="active",
                    adult_confirmed_at=now, terms_accepted_at=now, terms_version=settings.WSK_TERMS_VERSION,
                    signup_source="web", acquisition_product="watersportskaki")
        db.add(user)
        try:
            db.commit()
        except IntegrityError:                      # two first-time forms at once: keep the one that landed
            db.rollback()
            user = find_user(ident.auth_user_id)
            if user is None:
                raise HTTPException(status_code=409, detail="Try again.")
        return {"profile": profile_view(user), "needs_setup": False}


@router.patch("/me")
def rename_me(body: RenameBody, user: User = Depends(current_user)):
    _limit(str(user.auth_user_id))
    try:
        name = clean_display_name(body.display_name)
    except AccountRuleError as e:
        raise _rule(e)
    with get_session() as db:
        row = db.get(User, user.id)
        row.display_name = name
        db.commit()
        return {"profile": profile_view(row), "needs_setup": False}


@router.delete("/me", status_code=204)
def delete_me(ident: Identity = Depends(current_identity)):
    """Deletes the WSK account (its joins and other rows go with it) and the Supabase sign-in, together: if Supabase
    refuses, nothing is deleted. Works for a suspended account too, so anyone can always leave. Bans stay."""
    _limit(ident.auth_user_id)
    with get_session() as db:
        # A plain DELETE: the database's ON DELETE CASCADE removes the person's other rows in the same transaction.
        db.execute(sa_delete(User).where(User.auth_user_id == ident.auth_user_id))
        try:
            admin().delete_user(ident.auth_user_id)
        except SupabaseError:
            db.rollback()
            log.exception("Supabase delete_user failed")
            raise HTTPException(status_code=503, detail="Couldn't delete your account just now. Nothing was removed. "
                                                        "Try again shortly.")
        db.commit()
    return None


# ---------- recent conditions choices ----------
class ChoiceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity: str
    spot: str
    level: str
    trip: str = "rec"
    route: Optional[str] = None
    craft: Optional[str] = None
    label: str


def _recent(db, user_id) -> list:
    return (db.query(SavedActivity).filter(SavedActivity.user_id == user_id)
            .order_by(SavedActivity.last_used_at.desc()).all())


@router.get("/me/recent")
def get_recent(user: User = Depends(current_user)):
    with get_session() as db:
        return {"recent": [choice_view(r) for r in _recent(db, user.id)]}


@router.put("/me/recent")
def save_recent(body: ChoiceBody, user: User = Depends(current_user)):
    if not choices.allow(str(user.auth_user_id)):
        raise HTTPException(status_code=429, detail="Too many changes in a short time. Wait a minute and try again.")
    try:
        c = clean_choice(body.model_dump())
    except ChoiceError as e:
        raise HTTPException(status_code=422, detail=str(e))
    now = datetime.now(timezone.utc)
    with get_session() as db:
        rows = _recent(db, user.id)
        row = next((r for r in rows if same_key(choice_view_raw(r)) == same_key(c)), None)
        if row is None:
            row = SavedActivity(user_id=user.id, **c)
            db.add(row)
        else:
            row.level, row.label = c["level"], c["label"]
        row.last_used_at = now
        try:
            db.flush()
        except IntegrityError:                  # the same choice saved twice at once: the other one landed
            db.rollback()
        rows = _recent(db, user.id)
        for old in beyond_limit(rows):
            db.delete(old)
        db.commit()
        return {"recent": [choice_view(r) for r in _recent(db, user.id)]}


@router.delete("/me/recent", status_code=204)
def clear_recent(user: User = Depends(current_user)):
    with get_session() as db:
        db.execute(sa_delete(SavedActivity).where(SavedActivity.user_id == user.id))
        db.commit()
    return None


def choice_view_raw(row) -> dict:
    """A stored row in the shape same_key reads ("" for no route or craft)."""
    return {"activity": row.activity, "spot": row.spot, "trip": row.trip, "route": row.route or "", "craft": row.craft or ""}
