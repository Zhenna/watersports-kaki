"""Account rules for Phase 2, kept free of the web framework and the database so they can be tested on their own.

- Who may create an account while accounts are off, in pilot or on (the preview, enforced here, not only in the app).
- Display names: 2 to 30 characters after tidying, no control characters, no links or email addresses.
- Account status: only `active` accounts may use protected endpoints; `suspended` stops them on the very next request.
- Ban codes: a one-way code of the person's Google account id, so a ban outlives the report and the account.
- A small per-person rate limit for writes.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import threading
import time
import unicodedata
from collections import deque
from typing import Callable, Optional

ACCOUNT_MODES = ("off", "pilot", "on")
STATUSES = ("active", "suspended")
NAME_MIN, NAME_MAX = 2, 30
_LINKISH = re.compile(r"(https?://|www\.|@[^\s]+\.[a-z]{2,})", re.I)


class AccountRuleError(Exception):
    """A request breaks an account rule. The message is shown to the person."""


def accounts_mode(value: str) -> str:
    v = (value or "off").strip().lower()
    return v if v in ACCOUNT_MODES else "off"


def pilot_list(value: str) -> frozenset:
    return frozenset(e.strip().lower() for e in (value or "").split(",") if e.strip())


def accounts_enabled(mode: str) -> bool:
    """Whether account endpoints exist at all. Off: they answer 404, as if they weren't there."""
    return accounts_mode(mode) != "off"


def may_create_account(mode: str, email: Optional[str], pilot: frozenset) -> bool:
    """On: anyone. Pilot: only a verified email on the list. Off: nobody."""
    m = accounts_mode(mode)
    if m == "on":
        return True
    if m == "pilot":
        return bool(email) and email.lower() in pilot
    return False


def clean_display_name(raw) -> str:
    """The name to store, or AccountRuleError saying what to fix."""
    if not isinstance(raw, str):
        raise AccountRuleError("Enter a display name.")
    name = unicodedata.normalize("NFC", raw)
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs") for ch in name):
        raise AccountRuleError("Your display name has a character that can't be used.")
    name = " ".join(name.split())
    if len(name) < NAME_MIN:
        raise AccountRuleError(f"Your display name needs at least {NAME_MIN} characters.")
    if len(name) > NAME_MAX:
        raise AccountRuleError(f"Your display name can have at most {NAME_MAX} characters.")
    if _LINKISH.search(name):
        raise AccountRuleError("Your display name can't contain a link or an email address.")
    return name


def check_setup(adult_confirmed, terms_accepted) -> None:
    """The first-time form's two ticks must both be true, as real booleans."""
    if adult_confirmed is not True:
        raise AccountRuleError("Confirm that you're 18 or older.")
    if terms_accepted is not True:
        raise AccountRuleError("Agree to the terms and privacy notice to continue.")


def may_use(status: Optional[str]) -> bool:
    """Checked on every protected request, so a suspension applies to tokens issued before it."""
    return status == "active"


def ban_code(google_id: str, key: str) -> str:
    """A one-way code for a Google account id. Needs WSK_BAN_KEY; the same id and key always give the same code."""
    if not key:
        raise RuntimeError("WSK_BAN_KEY is not set")
    if not google_id:
        raise ValueError("google_id is empty")
    return hmac.new(key.encode(), f"google:{google_id}".encode(), hashlib.sha256).hexdigest()


def profile_view(user) -> dict:
    """What GET /api/me returns about the signed-in person. Their own data only; never another person's."""
    return {
        "id": str(user.id),
        "display_name": user.display_name,
        "adult_confirmed": user.adult_confirmed_at is not None,
        "terms_version": user.terms_version,
        "created_at": user.created_at.isoformat() if getattr(user, "created_at", None) else None,
    }


class RateLimiter:
    """At most `limit` actions per `window` seconds for each key. In memory: per server process, which is enough for
    one Render instance; it resets on deploy."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._hits: dict = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._hits) > 10000:                 # drop idle keys so memory stays small
                for k in [k for k, v in self._hits.items() if not v]:
                    del self._hits[k]
            return True
