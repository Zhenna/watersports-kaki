import json
import time
import unittest

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from services import auth

URL = "https://abcd1234.supabase.co"
ISS = auth.issuer_for(URL)
NOW = 1_800_000_000

EC_KEY = ec.generate_private_key(ec.SECP256R1())
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_EC = ec.generate_private_key(ec.SECP256R1())


def jwk(private, alg, kid):
    algo = ECAlgorithm if alg == "ES256" else RSAAlgorithm
    d = json.loads(algo.to_jwk(private.public_key()))
    d.update({"kid": kid, "alg": alg, "use": "sig"})
    return d


JWKS = {"keys": [jwk(EC_KEY, "ES256", "ec1"), jwk(RSA_KEY, "RS256", "rs1"),
                 {"kty": "oct", "kid": "sym", "alg": "HS256", "k": "c2VjcmV0"}]}
KEYS = auth.parse_jwks(JWKS)


def claims(**over):
    c = {"sub": "11111111-2222-3333-4444-555555555555", "aud": "authenticated", "iss": ISS, "exp": NOW + 3600,
         "iat": NOW - 10, "role": "authenticated", "email": "Zhenna@Example.com"}
    c.update(over)
    return {k: v for k, v in c.items() if v is not None}


def token(alg="ES256", kid="ec1", key=EC_KEY, **over):
    return jwt.encode(claims(**over), key, algorithm=alg, headers={"kid": kid} if kid else None)


def check(tok, **kw):
    return auth.verify_token(tok, keys=KEYS, issuer=ISS, now=NOW, **kw)


class Valid(unittest.TestCase):
    def test_es256_and_rs256_from_the_published_keys(self):
        ident = check(token())
        self.assertEqual(ident.auth_user_id, "11111111-2222-3333-4444-555555555555")
        self.assertEqual(ident.email, "zhenna@example.com")
        self.assertEqual(check(token("RS256", "rs1", RSA_KEY)).auth_user_id, ident.auth_user_id)

    def test_hs256_only_when_the_project_secret_is_set(self):
        tok = jwt.encode(claims(), "project-secret-at-least-32-bytes-long!!", algorithm="HS256")
        self.assertEqual(check(tok, hs_secret="project-secret-at-least-32-bytes-long!!").auth_user_id,
                         "11111111-2222-3333-4444-555555555555")
        with self.assertRaises(auth.AuthError):
            check(tok)

    def test_small_clock_differences_are_allowed(self):
        check(token(exp=NOW - 20))
        check(token(nbf=NOW + 20))


class Refused(unittest.TestCase):
    def assertRefused(self, tok, **kw):
        with self.assertRaises(auth.AuthError) as e:
            check(tok, **kw)
        self.assertNotIn(tok, str(e.exception))
        return str(e.exception)

    def test_expired(self):
        self.assertIn("expired", self.assertRefused(token(exp=NOW - 120)))

    def test_not_yet_valid(self):
        self.assertRefused(token(nbf=NOW + 600))

    def test_wrong_audience_issuer_or_role(self):
        self.assertRefused(token(aud="anon"))
        self.assertRefused(token(iss="https://evil.supabase.co/auth/v1"))
        self.assertRefused(token(role="service_role"))

    def test_a_custom_auth_domain_is_accepted_only_when_listed(self):
        custom = "https://auth.watersportskaki.sg/auth/v1"
        tok = token(iss=custom)
        self.assertRefused(tok)                                          # one issuer: the project's own
        got = auth.verify_token(tok, keys=KEYS, issuer=[ISS, custom], now=NOW)
        self.assertTrue(got.auth_user_id)
        self.assertTrue(auth.verify_token(token(), keys=KEYS, issuer=[ISS, custom], now=NOW).auth_user_id)
        with self.assertRaises(auth.AuthError):
            auth.verify_token(token(iss="https://evil.supabase.co/auth/v1"), keys=KEYS, issuer=[ISS, custom], now=NOW)
        with self.assertRaises(auth.AuthError):
            auth.verify_token(token(), keys=KEYS, issuer=[], now=NOW)    # no issuer configured: nothing passes

    def test_missing_claims(self):
        self.assertRefused(token(sub=None))
        self.assertRefused(token(exp=None))

    def test_signed_by_a_key_that_is_not_published(self):
        self.assertRefused(token(key=OTHER_EC))
        self.assertRefused(token(kid="unknown"))
        self.assertRefused(token(kid=None))

    def test_algorithm_must_match_the_key(self):
        # An RS256 header naming the EC key, or HS256 signed with a public key as the secret, never pass.
        self.assertRefused(token("RS256", "ec1", RSA_KEY))
        # The classic trick: HS256, "signed" with the published public key as if it were a shared secret.
        public_pem = RSA_KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                                       serialization.PublicFormat.SubjectPublicKeyInfo)
        import hashlib, hmac, base64
        b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=")
        head = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": "rs1"}).encode())
        body = b64(json.dumps(claims()).encode())
        sig = b64(hmac.new(public_pem, head + b"." + body, hashlib.sha256).digest())
        self.assertRefused((head + b"." + body + b"." + sig).decode())
        self.assertRefused((head + b"." + body + b"." + sig).decode(), hs_secret="")

    def test_unsigned_tokens(self):
        none = jwt.encode(claims(), None, algorithm="none")
        self.assertRefused(none)

    def test_garbage(self):
        self.assertRefused("not-a-token")


class Header(unittest.TestCase):
    def test_bearer(self):
        self.assertEqual(auth.bearer_token("Bearer abc.def.ghi"), "abc.def.ghi")
        self.assertEqual(auth.bearer_token("bearer  abc.def.ghi "), "abc.def.ghi")
        for bad in (None, "", "Basic abc", "Bearer", "Bearer a b"):
            with self.assertRaises(auth.AuthError):
                auth.bearer_token(bad)


class Keys(unittest.TestCase):
    def test_only_signing_keys_of_accepted_kinds(self):
        self.assertEqual(sorted(KEYS), ["ec1", "rs1"])
        self.assertEqual(auth.parse_jwks({"keys": [{"kid": "x", "alg": "ES256", "kty": "EC"}]}), {})
        self.assertEqual(auth.parse_jwks(None), {})

    def test_cached_then_refreshed(self):
        calls, t = [], [0.0]
        def fetch(url):
            calls.append(url)
            return JWKS
        ks = auth.KeySet("u", fetch, clock=lambda: t[0])
        ks.get("ec1"); ks.get("ec1")
        self.assertEqual(len(calls), 1)
        t[0] = 10; ks.get("new-kid")                    # unknown key, but fetched 10 s ago: wait
        self.assertEqual(len(calls), 1)
        t[0] = 40; ks.get("new-kid")                    # 40 s on: look again for the new key
        self.assertEqual(len(calls), 2)
        t[0] = 40 + auth.KEYS_TTL_SECONDS + 1; ks.get("ec1")
        self.assertEqual(len(calls), 3)

    def test_keeps_old_keys_if_supabase_is_down(self):
        state = {"up": True}
        def fetch(url):
            if not state["up"]:
                raise OSError("down")
            return JWKS
        t = [0.0]
        ks = auth.KeySet("u", fetch, clock=lambda: t[0])
        ks.get()
        state["up"] = False
        t[0] = auth.KEYS_TTL_SECONDS + 5
        self.assertIn("ec1", ks.get())
        with self.assertRaises(auth.AuthError):
            auth.KeySet("u", fetch).get()


if __name__ == "__main__":
    unittest.main()
