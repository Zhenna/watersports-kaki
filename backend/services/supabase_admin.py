"""The few Supabase Auth calls the backend makes, with the server-only service role key.

- jwks(): the project's public signing keys, for checking tokens.
- get_user(): the person's verified email and their Google account id. These come from Supabase's own records, not from
  the token's user_metadata, which a signed-in person can edit themselves.
- delete_user(): removes the sign-in when an account is deleted.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx

TIMEOUT = httpx.Timeout(10.0)


class SupabaseError(Exception):
    """Supabase didn't answer as expected. Safe to log; holds no keys."""


@dataclass(frozen=True)
class AuthUser:
    email: Optional[str]
    email_confirmed: bool
    google_id: Optional[str]


def google_identity(user: dict) -> Optional[str]:
    """The Google account id from a Supabase admin user record, or None."""
    for ident in (user or {}).get("identities") or []:
        if ident.get("provider") != "google":
            continue
        data = ident.get("identity_data") or {}
        gid = data.get("sub") or data.get("provider_id") or ident.get("id")
        if gid:
            return str(gid)
    return None


def parse_user(user: dict) -> AuthUser:
    email = user.get("email")
    return AuthUser(
        email=email.lower() if isinstance(email, str) and email else None,
        email_confirmed=bool(user.get("email_confirmed_at") or user.get("confirmed_at")),
        google_id=google_identity(user),
    )


class SupabaseAdmin:
    def __init__(self, url: str, service_key: str, client: Optional[httpx.Client] = None):
        if not url:
            raise SupabaseError("SUPABASE_URL is not set")
        self.base = url.rstrip("/") + "/auth/v1"
        self.key = service_key
        self.client = client or httpx.Client(timeout=TIMEOUT)

    def _headers(self) -> dict:
        if not self.key:
            raise SupabaseError("SUPABASE_SERVICE_ROLE_KEY is not set")
        return {"apikey": self.key, "Authorization": f"Bearer {self.key}"}

    def jwks(self, _url: str = "") -> dict:
        r = self.client.get(self.base + "/.well-known/jwks.json")
        if r.status_code != 200:
            raise SupabaseError(f"jwks: HTTP {r.status_code}")
        return r.json()

    def get_user(self, auth_user_id: str) -> AuthUser:
        r = self.client.get(f"{self.base}/admin/users/{auth_user_id}", headers=self._headers())
        if r.status_code != 200:
            raise SupabaseError(f"get_user: HTTP {r.status_code}")
        return parse_user(r.json())

    def delete_user(self, auth_user_id: str) -> None:
        r = self.client.delete(f"{self.base}/admin/users/{auth_user_id}", headers=self._headers())
        if r.status_code not in (200, 204, 404):        # 404: already gone, which is the goal
            raise SupabaseError(f"delete_user: HTTP {r.status_code}")
