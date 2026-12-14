"""Moderation from the command line, run from backend/ with the same .env as alembic.

    python moderate.py find <part of a display name>
    python moderate.py suspend <user id> "<reason>"
    python moderate.py unsuspend <user id>
    python moderate.py ban <user id> "<reason>"      suspends now, and blocks that Google account from signing up again
    python moderate.py bans                          lists bans
    python moderate.py lift <ban id>                 ends a ban (the account stays suspended until unsuspended)

A suspension takes effect on the person's next request, even with a sign-in they already have.
`ban` needs SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and WSK_BAN_KEY in backend/.env (the same values as on Render).
Write each decision in your moderation log as well: what was reported, what you decided, and why.
"""
from __future__ import annotations

import sys
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from core.config import settings
from core.db import get_session
from models.ban import Ban
from models.user import User
from services.accounts import ban_code
from services.supabase_admin import SupabaseAdmin

USAGE = __doc__.split("\n\n")[1]


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise SystemExit(f"Not an id: {value!r}. Use `find` to look one up.")


def _reason(args, i) -> str:
    reason = " ".join(args[i:]).strip()
    if not reason:
        raise SystemExit("Give a short reason in quotes.")
    if len(reason) > 200:
        raise SystemExit("Keep the reason under 200 characters.")
    return reason


def _set_status(user_id: str, status: str) -> None:
    with get_session() as db:
        user = db.get(User, _uuid(user_id))
        if user is None:
            raise SystemExit("No such user.")
        user.account_status = status
        user.status_changed_at = datetime.now(timezone.utc)
        db.commit()
        print(f"{user.display_name} ({user.id}) is now {status}.")


def main(args) -> None:
    if not args:
        raise SystemExit(USAGE)
    cmd = args[0]
    if cmd == "find" and len(args) >= 2:
        with get_session() as db:
            rows = db.execute(select(User).where(User.display_name.ilike(f"%{' '.join(args[1:])}%"))
                              .order_by(User.created_at.desc()).limit(20)).scalars().all()
            for u in rows:
                print(f"{u.id}  {u.display_name:<30}  {u.account_status:<9}  joined {u.created_at:%Y-%m-%d}")
            if not rows:
                print("Nobody matches.")
    elif cmd == "suspend" and len(args) >= 3:
        _reason(args, 2)
        _set_status(args[1], "suspended")
    elif cmd == "unsuspend" and len(args) == 2:
        _set_status(args[1], "active")
    elif cmd == "ban" and len(args) >= 3:
        reason = _reason(args, 2)
        with get_session() as db:
            user = db.get(User, _uuid(args[1]))
            if user is None or not user.auth_user_id:
                raise SystemExit("No such user, or they have no sign-in.")
            who = SupabaseAdmin(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY).get_user(str(user.auth_user_id))
            if not who.google_id:
                raise SystemExit("Couldn't find their Google account id; suspend them instead.")
            code = ban_code(who.google_id, settings.WSK_BAN_KEY)
            ban = db.execute(select(Ban).where(Ban.code == code)).scalar_one_or_none()
            if ban is None:
                db.add(Ban(code=code, reason=reason))
            else:
                ban.lifted_at, ban.reason = None, reason
            user.account_status = "suspended"
            user.status_changed_at = datetime.now(timezone.utc)
            db.commit()
            print(f"Banned and suspended {user.display_name} ({user.id}).")
    elif cmd == "bans" and len(args) == 1:
        with get_session() as db:
            for b in db.execute(select(Ban).order_by(Ban.banned_at.desc())).scalars():
                state = f"lifted {b.lifted_at:%Y-%m-%d}" if b.lifted_at else "active"
                print(f"{b.id}  {b.banned_at:%Y-%m-%d}  {state:<17}  {b.reason}")
    elif cmd == "lift" and len(args) == 2:
        with get_session() as db:
            ban = db.get(Ban, _uuid(args[1]))
            if ban is None:
                raise SystemExit("No such ban.")
            ban.lifted_at = datetime.now(timezone.utc)
            db.commit()
            print("Ban lifted. If their account still exists, unsuspend it separately.")
    else:
        raise SystemExit(USAGE)


if __name__ == "__main__":
    main(sys.argv[1:])
