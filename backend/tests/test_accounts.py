import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

from services import accounts as A
from services import supabase_admin as S

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Preview(unittest.TestCase):
    def test_off_pilot_on(self):
        pilot = A.pilot_list(" Zhenna@WSK.sg, friend@example.com ,")
        self.assertEqual(pilot, frozenset({"zhenna@wsk.sg", "friend@example.com"}))
        self.assertFalse(A.accounts_enabled("off"))
        self.assertFalse(A.accounts_enabled("nonsense"))          # anything unknown counts as off
        self.assertTrue(A.accounts_enabled("pilot"))
        self.assertFalse(A.may_create_account("off", "zhenna@wsk.sg", pilot))
        self.assertTrue(A.may_create_account("pilot", "ZHENNA@wsk.sg", pilot))
        self.assertFalse(A.may_create_account("pilot", "stranger@example.com", pilot))
        self.assertFalse(A.may_create_account("pilot", None, pilot))   # unverified email: not on any list
        self.assertTrue(A.may_create_account("on", None, frozenset()))


class Names(unittest.TestCase):
    def test_tidied(self):
        self.assertEqual(A.clean_display_name("  Zhenna   Lu "), "Zhenna Lu")
        self.assertEqual(A.clean_display_name("Jo"), "Jo")
        self.assertEqual(A.clean_display_name("陈 小明"), "陈 小明")

    def test_refused(self):
        for bad in (None, 5, "", " a ", "x" * 31, "bad​name", "bell\x07", "see www.spam.com", "me@mail.com",
                    "https://x.y"):
            with self.assertRaises(A.AccountRuleError, msg=repr(bad)):
                A.clean_display_name(bad)


class Setup(unittest.TestCase):
    def test_both_ticks_must_be_real_trues(self):
        A.check_setup(True, True)
        for a, t in ((False, True), (True, False), ("true", True), (True, 1)):
            with self.assertRaises(A.AccountRuleError):
                A.check_setup(a, t)


class Status(unittest.TestCase):
    def test_only_active_accounts(self):
        self.assertTrue(A.may_use("active"))
        for s in ("suspended", None, "", "ACTIVE"):
            self.assertFalse(A.may_use(s))


class Bans(unittest.TestCase):
    def test_one_way_stable_and_keyed(self):
        a = A.ban_code("1234567890", "k1")
        self.assertEqual(len(a), 64)
        self.assertEqual(a, A.ban_code("1234567890", "k1"))
        self.assertNotEqual(a, A.ban_code("1234567890", "k2"))
        self.assertNotEqual(a, A.ban_code("1234567891", "k1"))
        self.assertNotIn("1234567890", a)
        with self.assertRaises(RuntimeError):
            A.ban_code("1", "")


class Profile(unittest.TestCase):
    def test_own_fields_only(self):
        u = SimpleNamespace(id="u1", display_name="Zhenna", adult_confirmed_at=object(), terms_version="2026-12",
                            created_at=None, gender="woman", birth_year=1990, email="z@x.sg", phone="+65")
        v = A.profile_view(u)
        self.assertEqual(set(v), {"id", "display_name", "adult_confirmed", "terms_version", "created_at"})
        self.assertTrue(v["adult_confirmed"])


class Limits(unittest.TestCase):
    def test_window(self):
        t = [0.0]
        rl = A.RateLimiter(3, 60, clock=lambda: t[0])
        self.assertEqual([rl.allow("a") for _ in range(4)], [True, True, True, False])
        self.assertTrue(rl.allow("b"))
        t[0] = 60
        self.assertTrue(rl.allow("a"))


class SupabaseRecords(unittest.TestCase):
    def test_google_id_from_identities_not_metadata(self):
        user = {"email": "Z@X.SG", "email_confirmed_at": "2026-12-14T00:00:00Z",
                "user_metadata": {"provider_id": "forged"},
                "identities": [{"provider": "email", "id": "e"},
                               {"provider": "google", "id": "g-row", "identity_data": {"sub": "10987654321"}}]}
        u = S.parse_user(user)
        self.assertEqual((u.email, u.email_confirmed, u.google_id), ("z@x.sg", True, "10987654321"))
        self.assertIsNone(S.parse_user({"email": "a@b.c"}).google_id)
        self.assertFalse(S.parse_user({"email": "a@b.c"}).email_confirmed)


class Migration(unittest.TestCase):
    M = load("e5f2a8c1d934")

    def test_chain(self):
        self.assertEqual((self.M.revision, self.M.down_revision), ("e5f2a8c1d934", "b9c2e7d4f150"))

    def test_rls_on_every_table(self):
        self.assertEqual(self.M.rls_statements(["users", "bans"]),
                         ['ALTER TABLE public."users" ENABLE ROW LEVEL SECURITY',
                          'ALTER TABLE public."bans" ENABLE ROW LEVEL SECURITY'])
        with self.assertRaises(RuntimeError):
            self.M.rls_statements(['bad"name'])

    def test_checks(self):
        self.assertEqual(self.M.STATUS_CHECK, "account_status IN ('active', 'suspended')")
        self.assertEqual(self.M.CODE_CHECK, "char_length(code) = 64")

    def test_downgrade_keeps_bans(self):
        self.assertTrue(self.M.downgrade_allowed(0))
        with self.assertRaises(RuntimeError):
            self.M.downgrade_allowed(2)


if __name__ == "__main__":
    unittest.main()


class _Resp:
    def __init__(self, code, body=None):
        self.status_code, self._body = code, body or {}

    def json(self):
        return self._body


class _Client:
    def __init__(self, code, body=None):
        self.code, self.body, self.calls = code, body, []

    def get(self, url, headers=None):
        self.calls.append(("GET", url, headers))
        return _Resp(self.code, self.body)

    def delete(self, url, headers=None):
        self.calls.append(("DELETE", url, headers))
        return _Resp(self.code)


class AdminClient(unittest.TestCase):
    def test_calls_and_errors(self):
        c = _Client(200, {"email": "a@b.sg", "identities": [{"provider": "google", "identity_data": {"sub": "9"}}]})
        adm = S.SupabaseAdmin("https://p.supabase.co/", "svc", client=c)
        self.assertEqual(adm.get_user("u1").google_id, "9")
        self.assertEqual(c.calls[0][1], "https://p.supabase.co/auth/v1/admin/users/u1")
        self.assertEqual(c.calls[0][2]["Authorization"], "Bearer svc")
        S.SupabaseAdmin("https://p.supabase.co", "svc", client=_Client(404)).delete_user("gone")   # already gone: fine
        with self.assertRaises(S.SupabaseError):
            S.SupabaseAdmin("https://p.supabase.co", "svc", client=_Client(500)).delete_user("u1")
        with self.assertRaises(S.SupabaseError):
            S.SupabaseAdmin("https://p.supabase.co", "", client=_Client(200)).get_user("u1")       # no key: refuse
        with self.assertRaises(S.SupabaseError):
            S.SupabaseAdmin("", "svc")
