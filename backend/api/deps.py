"""Who is asking. Every protected endpoint depends on current_identity (a valid sign-in) or current_user (a valid
sign-in AND an active WSK account). The account's status is read from the database on every request, so a suspension
stops tokens that were issued before it.
"""
from __future__ import annotations

import threading
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException

from core.config import settings
from core.db import get_session
from models.user import User
from services.accounts import accounts_enabled, may_use
from services.auth import AuthError, Identity, KeySet, bearer_token, issuer_for, verify_token
from services.supabase_admin import SupabaseAdmin

_lock = threading.Lock()
_admin: Optional[SupabaseAdmin] = None
_keys: Optional[KeySet] = None


def admin() -> SupabaseAdmin:
    global _admin
    with _lock:
        if _admin is None:
            _admin = SupabaseAdmin(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
        return _admin


def _keyset() -> KeySet:
    global _keys
    with _lock:
        if _keys is None:
            a = SupabaseAdmin(settings.SUPABASE_URL, "")      # the keys are public: no service key needed
            _keys = KeySet(a.base + "/.well-known/jwks.json", a.jwks)
        return _keys


def require_accounts() -> None:
    """While WSK_ACCOUNTS is off, account endpoints don't exist (the preview is enforced here, not only in the app)."""
    if not accounts_enabled(settings.WSK_ACCOUNTS):
        raise HTTPException(status_code=404, detail="Not found")


def current_identity(authorization: Optional[str] = Header(None), _=Depends(require_accounts)) -> Identity:
    try:
        token = bearer_token(authorization)
        try:
            kid = jwt.get_unverified_header(token).get("kid")
        except jwt.PyJWTError:
            raise AuthError("Your sign-in isn't valid. Sign in again.")
        keys = _keyset().get(kid) if kid else {}
        issuers = [issuer_for(settings.SUPABASE_URL)]
        if settings.SUPABASE_AUTH_DOMAIN:
            issuers.append(issuer_for(settings.SUPABASE_AUTH_DOMAIN))
        return verify_token(token, keys=keys, issuer=issuers, hs_secret=settings.SUPABASE_JWT_SECRET)
    except AuthError as e:
        raise HTTPException(status_code=401, detail=str(e), headers={"WWW-Authenticate": "Bearer"})


def find_user(auth_user_id: str) -> Optional[User]:
    with get_session() as db:
        return db.query(User).filter(User.auth_user_id == auth_user_id).one_or_none()


def current_user(ident: Identity = Depends(current_identity)) -> User:
    user = find_user(ident.auth_user_id)
    if user is None:
        raise HTTPException(status_code=403, detail={"code": "needs_setup", "message": "Finish setting up your account."})
    if not may_use(user.account_status):
        raise HTTPException(status_code=403, detail={"code": "suspended", "message": "This account is suspended."})
    return user
