"""The database store against the real database, inside a transaction that is always rolled back.

Skipped unless WSK_DB_TESTS=1. Run it from backend/ with your usual .env:

    WSK_DB_TESTS=1 python -m unittest tests.test_sessions_store_db -v

Nothing it writes is kept: every test runs inside one transaction that is rolled back at the end, even when a test
fails. It needs the kayak activity and the Pasir Ris spot to exist (they do).
"""
import os
import secrets
import unittest
import uuid
from datetime import datetime, timedelta

RUN = os.environ.get("WSK_DB_TESTS") == "1"


@unittest.skipUnless(RUN, "set WSK_DB_TESTS=1 to run against the database (rolled back)")
class StoreAgainstTheDatabase(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import text
        from sqlalchemy.orm import Session
        from core import db as core_db
        from services.sessions import mapping, store, views
        from services.sessions.engine import World
        self.text, self.mapping, self.store, self.views, self.World = text, mapping, store, views, World
        core_db.get_session().close()                                   # make sure the engine exists
        self.conn = core_db._engine.connect()
        self.trans = self.conn.begin()
        self.db = Session(bind=self.conn, join_transaction_mode="create_savepoint")
        q = lambda sql: self.db.execute(text(sql)).scalar()
        self.kayak = str(q("SELECT id FROM activities WHERE slug = 'kayak'"))
        self.spot = str(q("SELECT id FROM spots WHERE slug = 'pasir-ris-beach-carpark-e'"))
        self.org, self.ben = self.user("Test Organiser", "woman"), self.user("Test Ben", "man")
        # a session three days from now at 08:00, so every stage is still ahead
        today = mapping.to_local(datetime.now(mapping.SGT)).date()
        self.start = datetime.combine(today + timedelta(days=3), datetime.min.time()) + timedelta(hours=8)
        self.now = self.start - timedelta(days=2)

    def tearDown(self):
        self.db.close()
        self.trans.rollback()                                            # nothing is kept
        self.conn.close()

    def user(self, name, gender):
        uid = str(uuid.uuid4())
        self.db.execute(self.text(
            "INSERT INTO users (id, display_name, gender, account_status, sports_doing, sports_want_try, levels, "
            "preferred_spots, preferred_times, is_active) VALUES (:id, :n, :g, 'active', '{}', '{}', '{}', '{}', '{}', true)"),
            {"id": uid, "n": name, "g": gender})
        return uid

    def create(self, **kw):
        w = self.World()
        w.person(self.org, "woman", None, "Test Organiser")
        s = w.create(self.now, self.org, spot="pasir-ris-beach-carpark-e", start=kw.pop("start", self.start), **kw)
        self.store.insert_new(self.db, s, activity_id=self.kayak, spot_id=self.spot, operator_id=None,
                              created_by=self.org, invite_token=secrets.token_urlsafe(24),
                              rules_snapshot={"test": True}, now_local=self.now)
        return s.code

    def act(self, code, when, who, action, *args, **kw):
        ids = self.store.session_ids_by_code(self.db, code)
        w, by_id, before = self.store.load(self.db, ids, who, when)
        s = by_id[ids[0]]
        if action:
            s.act(when, who, action, *args, **kw)
        self.store.save(self.db, s, before[ids[0]], when, actor=who if action else None)
        self.db.flush()
        return s

    def count(self, sql, **p):
        return self.db.execute(self.text(sql), p).scalar()

    def test_a_group_from_creation_to_formed_and_the_cutoff(self):
        code = self.create()
        s = self.act(code, self.now, self.ben, "join", sit_on_top_ok=True)
        self.assertEqual(len(s.active()), 2)
        page = self.views.session_page(s, self.now, self.ben)
        self.assertEqual([m["name"] for m in page["members"]], ["Test O.", "You"])

        # the 24-hour prompt is queued once for each, even if read twice
        t = self.start - timedelta(hours=23)
        self.act(code, t, self.ben, None)
        self.act(code, t + timedelta(minutes=5), self.ben, None)
        self.assertEqual(self.count("SELECT count(*) FROM email_outbox WHERE kind = 'are_you_going' AND payload->>'code' = :c",
                                    c=code), 2)

        # the first I'm going locks; the organiser's makes it formed
        self.act(code, t + timedelta(hours=1), self.ben, "going")
        self.assertIsNotNone(self.count("SELECT roster_locked_at FROM activity_sessions s JOIN session_codes c "
                                        "ON c.session_id = s.id WHERE c.code = :c", c=code))
        s = self.act(code, t + timedelta(hours=2), self.org, "going")
        self.assertEqual(s.status(t + timedelta(hours=2)), "Group formed")
        self.assertEqual(self.count("SELECT count(*) FROM email_outbox WHERE kind = 'group_formed' AND payload->>'code' = :c",
                                    c=code), 2)

        # the cut-off is applied on the next read after it
        s = self.act(code, self.start - timedelta(hours=2), self.ben, None)
        self.assertTrue(s.cutoff_done)
        self.assertEqual(self.count("SELECT stage FROM activity_sessions s JOIN session_codes c ON c.session_id = s.id "
                                    "WHERE c.code = :c", c=code), "open")
        self.assertGreater(self.count("SELECT count(*) FROM session_events e JOIN session_codes c "
                                      "ON c.session_id = e.session_id WHERE c.code = :c", c=code), 4)

    def test_a_reschedule_keeps_the_old_code_pointing_at_the_new(self):
        code = self.create()
        s = self.act(code, self.now, self.org, "reschedule", self.start + timedelta(hours=2))
        new = s.code
        self.assertNotEqual(new, code)
        row = self.db.execute(self.text("SELECT status, replaced_by FROM session_codes WHERE code = :c"), {"c": code}).one()
        self.assertEqual((row.status, row.replaced_by), ("rescheduled", new))
        self.assertEqual(self.views.find(s.world, code, self.ben)["code"], new)

    def test_roles_move_between_people_without_breaking_one_per_group(self):
        code = self.create()
        self.act(code, self.now, self.ben, "join", sit_on_top_ok=True)
        self.act(code, self.now, self.ben, "check_with_operator")
        s = self.act(code, self.now + timedelta(minutes=1), self.org, "check_with_operator")
        holders = self.db.execute(self.text("SELECT user_id FROM session_members m JOIN session_codes c "
                                            "ON c.session_id = m.session_id WHERE c.code = :c AND checks_with_operator"),
                                  {"c": code}).all()
        self.assertEqual([str(h.user_id) for h in holders], [self.org])

    def test_the_day_list(self):
        self.create()
        ids = self.store.session_ids_for_days(self.db, sport="kayak", spot="pasir-ris-beach-carpark-e", viewer=self.ben,
                                              start_utc=self.mapping.to_utc(self.now.replace(hour=0)), days=7)
        w, by_id, before = self.store.load(self.db, ids, self.ben, self.now)
        out = self.views.day_list(w, self.now, self.ben, "kayak", "pasir-ris-beach-carpark-e", self.start.date())
        self.assertIn("Test O.", [g["started_by"] for g in out["groups"]])


if __name__ == "__main__":
    unittest.main()
