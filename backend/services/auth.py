"""Checking a Supabase sign-in token. The app sends it as `Authorization: Bearer <token>`; identity comes only from it.

Supabase signs tokens with a key pair (ES256 or RS256) whose public keys it publishes at
<SUPABASE_URL>/auth/v1/.well-known/jwks.json. Older projects sign with a shared secret (HS256) instead; that is allowed
only when SUPABASE_JWT_SECRET is set, and a token never chooses its own way of being checked: the algorithm is fixed by
the key it names, so a token can't pass a public key off as a shared secret.

verify_token() is pure: it takes the keys, the time and the expected issuer. KeySet fetches and caches the public keys.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import jwt
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

AUDIENCE = "authenticated"
ASYMMETRIC = {"ES256": ECAlgorithm, "RS256": RSAAlgorithm}
LEEWAY_SECONDS = 30
KEYS_TTL_SECONDS = 600
REFETCH_GAP_SECONDS = 30          # an unknown key id fetches again, but not more often than this


class AuthError(Exception):
    """The request has no usable sign-in. The message is safe to show: it never repeats the token."""


@dataclass(frozen=True)
class Identity:
    auth_user_id: str             # Supabase's user id (the token's sub): links to users.auth_user_id
    email: Optional[str]          # as Supabase states it in the token; only for display and the pilot list


def issuer_for(supabase_url: str) -> str:
    return supabase_url.rstrip("/") + "/auth/v1"


def bearer_token(header: Optional[str]) -> str:
    """The token from an Authorization header, or AuthError."""
    if not header:
        raise AuthError("Sign in to do this.")
    scheme, _, token = header.strip().partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token or " " in token:
        raise AuthError("Sign in to do this.")
    return token


def parse_jwks(doc: dict) -> dict:
    """{kid: (algorithm, public key)} for the keys this app accepts. Other keys are ignored."""
    keys = {}
    for k in (doc or {}).get("keys", []):
        alg, kid = k.get("alg"), k.get("kid")
        if not kid or alg not in ASYMMETRIC or k.get("use", "sig") != "sig":
            continue
        try:
            keys[kid] = (alg, ASYMMETRIC[alg].from_jwk(json.dumps(k)))
        except Exception:
            continue
    return keys


def verify_token(token: str, *, keys: dict, issuer, now: Optional[float] = None,
                 hs_secret: str = "") -> Identity:
    """The Identity in a valid token, or AuthError. keys = parse_jwks(); hs_secret only for HS256 projects.
    issuer: one issuer, or several (a custom auth domain issues tokens under its own name, the project's address under
    the default one; both are the same project, with the same keys)."""
    issuers = (issuer,) if isinstance(issuer, str) else tuple(i for i in issuer if i)
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise AuthError("Your sign-in isn't valid. Sign in again.")
    alg, kid = header.get("alg"), header.get("kid")
    if alg in ASYMMETRIC:
        found = keys.get(kid)
        if not found or found[0] != alg:
            raise AuthError("Your sign-in isn't valid. Sign in again.")
        key = found[1]
    elif alg == "HS256" and hs_secret:
        key = hs_secret
    else:
        raise AuthError("Your sign-in isn't valid. Sign in again.")
    # Signature, issuer and audience are PyJWT's; the times are checked below against one clock, so tests can set it.
    # The issuer is checked here, against the list, so it works the same on every PyJWT version.
    options = {"require": ["exp", "sub", "iss", "aud"], "verify_exp": False, "verify_nbf": False, "verify_iat": False,
               "verify_iss": False}
    try:
        claims = jwt.decode(token, key=key, algorithms=[alg], audience=AUDIENCE, options=options)
    except jwt.PyJWTError:
        raise AuthError("Your sign-in isn't valid. Sign in again.")
    if not issuers or claims.get("iss") not in issuers:
        raise AuthError("Your sign-in isn't valid. Sign in again.")
    t = time.time() if now is None else now
    try:
        exp = float(claims["exp"])
        nbf = float(claims.get("nbf", t))
    except (TypeError, ValueError):
        raise AuthError("Your sign-in isn't valid. Sign in again.")
    if exp + LEEWAY_SECONDS < t:
        raise AuthError("Your sign-in has expired. Sign in again.")
    if nbf - LEEWAY_SECONDS > t:
        raise AuthError("Your sign-in isn't valid. Sign in again.")
    if claims.get("role") not in (None, "authenticated"):
        raise AuthError("Your sign-in isn't valid. Sign in again.")
    sub = str(claims["sub"])
    email = claims.get("email")
    return Identity(auth_user_id=sub, email=email.lower() if isinstance(email, str) and email else None)


class KeySet:
    """The project's public keys, fetched on first use, kept for 10 minutes, and fetched again early for a new key id."""

    def __init__(self, url: str, fetch: Callable[[str], dict], clock: Callable[[], float] = time.monotonic):
        self._url, self._fetch, self._clock = url, fetch, clock
        self._keys: dict = {}
        self._at = None
        self._lock = threading.Lock()

    def get(self, kid: Optional[str] = None) -> dict:
        with self._lock:
            now = self._clock()
            stale = self._at is None or now - self._at > KEYS_TTL_SECONDS
            unknown = kid is not None and kid not in self._keys and (self._at is None or now - self._at > REFETCH_GAP_SECONDS)
            if stale or unknown:
                try:
                    self._keys = parse_jwks(self._fetch(self._url))
                    self._at = now
                except Exception:
                    if not self._keys:
                        raise AuthError("Sign-in is unavailable right now. Try again shortly.")
            return self._keys
