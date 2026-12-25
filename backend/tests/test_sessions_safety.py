"""Report and Block: the migration, the page's references, the report email and the worker step."""
import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.sessions import emails as E
from services.sessions import views as V
from services.sessions import worker as W
from services.sessions.engine import World

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"
SAT8 = datetime(2027, 1, 9, 8)


def migration():
    path = next(VERSIONS.glob("e7a1c3f5b824_*.py"))
    spec = importlib.util.spec_from_file_location("mig_reports", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Migration(unittest.TestCase):
    def test_chain_reasons_and_rls(self):
        M = migration()
        self.assertEqual((M.revision, M.down_revision), ("e7a1c3f5b824", "d8e4a6c2b913"))
        from services.sessions.safety import REASONS
        self.assertEqual(set(M.REASONS), set(REASONS))
        fake_op, fake_sa = mock.MagicMock(), mock.MagicMock()
        fake_sa.text = lambda s: s
        with mock.patch.object(M, "op", new=fake_op), mock.patch.object(M, "sa", new=fake_sa):
            M.upgrade()
        self.assertEqual(fake_op.create_table.call_args.args[0], "reports")
        fake_op.execute.assert_called_once_with('ALTER TABLE public."reports" ENABLE ROW LEVEL SECURITY')
        with mock.patch.object(M, "op", new=fake_op):
            M.downgrade()
        fake_op.drop_table.assert_called_once_with("reports")


class PageRefs(unittest.TestCase):
    def setUp(self):
        self.w = World()
        for n, d in (("org", "Ann Tan"), ("ben", "Ben Koh"), ("cat", "Cat Lim")):
            self.w.person(n, None, None, d)
        self.s = self.w.create(datetime(2027, 1, 6, 9), "org", start=SAT8)
        self.s.id = "s1"
        for n in ("ben", "cat"):
            self.s.act(datetime(2027, 1, 6, 10), n, "join", sit_on_top_ok=True)

    def test_every_other_member_has_a_ref_that_is_not_their_id(self):
        p = V.session_page(self.s, datetime(2027, 1, 6, 11), "ben")
        refs = {m["name"]: m.get("ref") for m in p["members"]}
        self.assertIsNone(refs["You"])
        self.assertEqual(refs["Ann T."], V.member_ref(self.s, "org"))
        self.assertNotIn("org", refs["Ann T."])
        self.assertEqual(len(refs["Cat L."]), 12)
        self.assertTrue(p["can_report"])
        later = V.session_page(self.s, SAT8 + timedelta(days=8), "ben")
        self.assertFalse(later.get("can_report"))

    def test_refs_differ_between_groups(self):
        other = self.w.create(datetime(2027, 1, 6, 9), "org", start=SAT8 + timedelta(days=1))
        other.id = "s2"
        self.assertNotEqual(V.member_ref(self.s, "org"), V.member_ref(other, "org"))


class ReportEmail(unittest.TestCase):
    ROW = {"id": 12, "reason": "harassment", "reason_words": "Harassment or unwanted contact", "note": "Kept messaging <me>",
           "also_blocked": True, "reporter_name": "Ann Tan", "reporter_email": "ann@example.com", "reporter_id": "u1",
           "subject_name": "Ben Koh", "subject_email": "ben@example.com", "subject_id": "u2", "subject_reports": 2,
           "code": "KAYAK-0109-0800-K7P", "starts_at": datetime(2027, 1, 9, 0, tzinfo=timezone.utc), "spot_name": "Pasir Ris"}

    def test_everything_needed_to_act_and_follow_up(self):
        m = E.render_report(self.ROW)
        self.assertEqual(m["subject"], "Report #12: Harassment or unwanted contact · Ben Koh · KAYAK-0109-0800-K7P")
        for bit in ("About: Ben Koh <ben@example.com> · id u2", "Reports about them: 2",
                    "Group: KAYAK-0109-0800-K7P · Sat 9 Jan, 8:00am · Pasir Ris",
                    "From: Ann Tan <ann@example.com> · id u1", "Also blocked: yes", "Kept messaging <me>",
                    "python moderate.py report 12", "python moderate.py handled 12"):
            self.assertIn(bit, m["text"])
        self.assertIn("Kept messaging &lt;me&gt;", m["html"])

    def test_a_report_about_the_group(self):
        m = E.render_report({**self.ROW, "subject_id": None, "subject_name": None, "reason": "other", "reason_words": "Something else"})
        self.assertEqual(m["subject"], "Report #12: Something else · the group · KAYAK-0109-0800-K7P")
        self.assertIn("About: The group itself", m["text"])


class Worker(unittest.TestCase):
    def test_reports_wait_without_a_key_or_an_address(self):
        now = datetime(2027, 1, 8, 1, tzinfo=timezone.utc)
        self.assertIsNone(W.GroupsWorker(get_session=None, sender=None, app_url="x", reports_to="me@x")._reports(now))
        self.assertIsNone(W.GroupsWorker(get_session=None, sender=object(), app_url="x", reports_to="")._reports(now))

    def test_brevo_sets_reply_to(self):
        from services.sessions.outbox import Brevo
        calls = []
        http = SimpleNamespace(post=lambda url, json, headers: calls.append(json) or SimpleNamespace(status_code=201, json=lambda: {}))
        Brevo("k", "hello@watersportskaki.sg", "WSK", client=http).send("me@x", None, {"subject": "s", "html": "h", "text": "t"},
                                                                       "report", reply_to="ann@example.com")
        self.assertEqual(calls[0]["replyTo"], {"email": "ann@example.com"})


if __name__ == "__main__":
    unittest.main()
