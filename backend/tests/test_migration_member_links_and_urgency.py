import importlib.util
import unittest
from pathlib import Path
from unittest import mock

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("d8e4a6c2b913")


class MemberLinksAndUrgency(unittest.TestCase):
    def test_the_chain(self):
        self.assertEqual((M.revision, M.down_revision), ("d8e4a6c2b913", "c9e4b2a7f638"))

    def test_the_engine_uses_the_same_states_and_routes(self):
        from services.sessions.engine import JOIN_ROUTES, REQUEST_STATES
        self.assertEqual(set(M.NEW_ROUTES), set(JOIN_ROUTES))
        self.assertEqual(set(M.NEW_STATES) - set(M.OLD_STATES), set(REQUEST_STATES))

    def test_every_email_kind_has_an_urgency_and_the_backfill_agrees(self):
        from services.sessions.mapping import EMAIL_KINDS, URGENCY
        self.assertEqual(set(URGENCY), set(EMAIL_KINDS.values()))
        self.assertTrue(set(URGENCY.values()) <= set(M.URGENCIES))
        for kind, level in M.BACKFILL.items():
            self.assertEqual(URGENCY[kind], level)
        self.assertEqual(M.backfill_sql(),
                         "UPDATE email_outbox SET urgency = CASE kind WHEN 'are_you_going' THEN 'action' "
                         "WHEN 'group_formed' THEN 'alert' WHEN 'didnt_form' THEN 'alert' WHEN 'change' THEN 'alert' "
                         "WHEN 'open_to_digest' THEN 'info' ELSE 'info' END")

    def test_upgrade(self):
        fake_op, fake_sa = mock.MagicMock(), mock.MagicMock()
        fake_sa.text = lambda s: s
        with mock.patch.object(M, "op", new=fake_op), mock.patch.object(M, "sa", new=fake_sa):
            M.upgrade()
        checks = {c.args[0]: c.args[2] for c in fake_op.create_check_constraint.call_args_list}
        self.assertIn("'waiting', 'declined', 'lapsed', 'withdrawn'", checks["ck_members_state"])
        self.assertIn("'member_link'", checks["ck_members_join_route"])
        self.assertEqual(checks["ck_outbox_urgency"], "urgency IN ('action', 'alert', 'info')")
        added = sorted((c.args[0], c.args[1].name if hasattr(c.args[1], "name") else None) for c in fake_op.add_column.call_args_list)
        self.assertEqual([t for t, _ in added], ["email_outbox", "email_outbox", "session_members"])
        args, kw = fake_op.create_index.call_args
        self.assertEqual(args, ("uq_session_members_invite_token", "session_members", ["invite_token"]))
        self.assertEqual((kw["unique"], kw["postgresql_where"]), (True, "invite_token IS NOT NULL"))
        fake_op.execute.assert_called_once_with(M.backfill_sql())

    def test_downgrade_stops_if_anything_uses_the_new_states(self):
        with self.assertRaises(RuntimeError):
            M.downgrade_allowed(3)
        self.assertTrue(M.downgrade_allowed(0))
        fake_op = mock.MagicMock()
        fake_op.get_bind.return_value.execute.return_value.scalar.return_value = 0
        with mock.patch.object(M, "op", new=fake_op):
            M.downgrade()
        self.assertEqual(sorted(c.args[1] for c in fake_op.drop_column.call_args_list), ["invite_token", "respond_by", "urgency"])


class OutboxRows(unittest.TestCase):
    def test_action_emails_carry_a_deadline_and_the_rest_do_not(self):
        from datetime import datetime
        from services.sessions import mapping
        from services.sessions.engine import World
        w = World()
        for n in ("org", "ann", "ben"):
            w.person(n)
        s = w.create(datetime(2027, 1, 6, 9), "org", start=datetime(2027, 1, 9, 8), visibility="invite_only")
        s.id = "s1"
        before = mapping.snapshot(s)
        s.act(datetime(2027, 1, 6, 10), "ann", "join", sit_on_top_ok=True, route="link")
        s.act(datetime(2027, 1, 6, 11), "ben", "join", sit_on_top_ok=True, route="member_link", via="ann")
        ch = mapping.changes(s, before, datetime(2027, 1, 6, 11))
        (req,) = ch["emails"]
        self.assertEqual((req["kind"], req["recipient_id"], req["urgency"]), ("join_request", "org", "action"))
        self.assertEqual(req["respond_by"], mapping.to_utc(datetime(2027, 1, 9, 5)))
        self.assertEqual(req["payload"]["waiting"], [{"user_id": "ben", "invited_by": "ann"}])
        self.assertEqual([(m["user_id"], m["state"], m["join_route"], m["invited_by"]) for m in ch["members_new"]],
                         [("ann", "joined", "link", None), ("ben", "waiting", "member_link", "ann")])
        before = mapping.snapshot(s)
        s.act(datetime(2027, 1, 6, 12), "org", "approve", "ben")
        ch = mapping.changes(s, before, datetime(2027, 1, 6, 12))
        (ok,) = ch["emails"]
        self.assertEqual((ok["kind"], ok["urgency"], ok["respond_by"]), ("join_approved", "info", None))
        self.assertEqual(ok["dedupe_key"], "join_approved:s1:ben")


if __name__ == "__main__":
    unittest.main()
