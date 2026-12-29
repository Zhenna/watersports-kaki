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
        from services.sessions import actions, mapping, store, views
        from services.sessions.engine import World
        self.text, self.mapping, self.store, self.views, self.World = text, mapping, store, views, World
        self.actions = actions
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
            {"id": uid, "n": name, "g": gender or None})          # blank is stored as NULL, never ""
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


    # ---------- the write side (services/sessions/actions.py), as the routes call it ----------
    def start_group(self, who=None, **body):
        data = {"sport": "kayak", "spot": "pasir-ris-beach-carpark-e", "start": self.start, **body}
        return self.actions.create(self.db, who or self.org, data, self.now)

    def test_start_a_group_with_the_operators_rule_and_a_role(self):
        page = self.start_group(check_with_operator=True)
        self.assertEqual((page["minimum"], page["maximum"]), (2, 5))
        self.assertEqual(page["roles"]["operator"], "You")
        self.assertTrue(page["invite_token"])
        self.assertTrue(page["code"].startswith("KAYAK-"))
        rule = self.db.execute(self.text("SELECT operator_id, rules_snapshot FROM activity_sessions s JOIN session_codes c "
                                         "ON c.session_id = s.id WHERE c.code = :c"), {"c": page["code"]}).one()
        self.assertIsNotNone(rule.operator_id)
        self.assertEqual(rule.rules_snapshot["minimum"], 2)

    def test_an_expedition_needs_the_level_tick(self):
        with self.assertRaises(self.actions.Refusal):
            self.start_group(kind="expedition", route="pulau-ubin-via-pulau-ketam")
        page = self.start_group(kind="expedition", route="pulau-ubin-via-pulau-ketam", level="star_2")
        self.assertEqual((page["minimum"], page["level_required"]), (3, "star_2"))
        with self.assertRaises(self.actions.Refusal):
            self.actions.join(self.db, page["code"], self.ben, {"level": "star_1"}, self.now)
        page = self.actions.join(self.db, page["code"], self.ben, {"level": "star_3_plus"}, self.now)
        self.assertEqual(page["joined"], 2)

    def test_join_refusals_and_the_invite_link(self):
        women = self.start_group(women_only=True, start=self.start + timedelta(hours=3))
        with self.assertRaises(self.actions.Refusal):
            self.actions.join(self.db, women["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        private = self.start_group(visibility="invite_only")
        with self.assertRaises(self.actions.Refusal):
            self.actions.join(self.db, private["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        page = self.actions.join(self.db, private["code"], self.ben, {"sit_on_top_ok": True,
                                                                     "t": private["invite_token"]}, self.now)
        self.assertEqual(page["joined"], 2)
        route = self.count("SELECT join_route FROM session_members WHERE user_id = :u", u=self.ben)
        self.assertEqual(route, "link")

    def test_a_members_link_asks_the_organiser_approves_and_emails_carry_urgency(self):
        cat = self.user("Test Cat", "woman")
        private = self.start_group(visibility="invite_only")
        ben = self.actions.join(self.db, private["code"], self.ben, {"sit_on_top_ok": True, "t": private["invite_token"]},
                                self.now)
        self.assertTrue(ben["invite_token"] and ben["invite_token"] != private["invite_token"])
        self.assertTrue(ben["invite_needs_approval"])
        asked = self.actions.join(self.db, private["code"], cat, {"sit_on_top_ok": True, "t": ben["invite_token"]}, self.now)
        self.assertEqual(asked["request"], {"waiting": True, "invited_by": "Test B."})
        row = self.db.execute(self.text("SELECT state, join_route, invited_by FROM session_members WHERE user_id = :u"),
                              {"u": cat}).one()
        self.assertEqual((row.state, row.join_route, str(row.invited_by)), ("waiting", "member_link", self.ben))
        mail = self.db.execute(self.text("SELECT kind, urgency, respond_by FROM email_outbox WHERE recipient_id = :u"),
                               {"u": self.org}).all()
        self.assertEqual([(m.kind, m.urgency, m.respond_by is not None) for m in mail], [("join_request", "action", True)])
        org = self.views.session_page(*self._session(private["code"]), self.org)
        self.assertEqual([r["name"] for r in org["requests"]], ["Test C."])
        page = self.actions.act(self.db, private["code"], self.org, "approve", {"member": cat}, self.now)
        self.assertEqual(page["joined"], 3)
        self.assertEqual(self.count("SELECT state FROM session_members WHERE user_id = :u", u=cat), "joined")
        self.assertEqual(self.count("SELECT urgency FROM email_outbox WHERE recipient_id = :u", u=cat), "info")

    # ---------- step 3: the clock, the sender and the digest (services/sessions/worker.py, outbox.py) ----------
    def email(self, uid):
        addr = f"wsk-test-{uuid.uuid4().hex}@example.com"
        self.db.execute(self.text("UPDATE users SET email = :e WHERE id = :u"), {"e": addr, "u": uid})
        return addr

    def test_the_day_plan_the_number_and_the_preview(self):
        from services.sessions import outbox, worker
        page = self.start_group(phone="9123 4567")
        code = page["code"]
        self.assertEqual(page["day_plan"], None)
        self.assertTrue(page["can_post_plan"])
        self.assertEqual(page["my_phone"], "+65 9123 4567")
        self.assertEqual(page["plan_by"], "You")
        self.assertTrue(page["plan_by_organiser"])
        # a member can't post it until they check with the operator
        self.actions.join(self.db, code, self.ben, {"sit_on_top_ok": True}, self.now)
        with self.assertRaises(self.actions.Refusal):
            self.actions.post_plan(self.db, code, self.ben, {"operator_name": "X", "meet_at": "Y", "meet_time": "07:45"}, self.now)
        self.actions.act(self.db, code, self.ben, "check_with_operator", {}, self.now)
        p = self.actions.post_plan(self.db, code, self.ben, {"operator_name": "Test Rentals", "meet_at": "Carpark E",
                                                            "meet_time": "07:45", "note": "Say WSK"}, self.now)
        self.assertEqual(p["day_plan"], {"operator": "Test Rentals", "meet_at": "Carpark E", "meet_time": "07:45",
                                         "note": "Say WSK", "posted_by": "You"})
        self.assertEqual(p["contact_later"], "Test O.")                 # not confirmed yet: no number
        self.assertNotIn("contact", p)
        # confirmed: going members see the organiser's number
        t = self.start - timedelta(hours=20)
        self.actions.act(self.db, code, self.org, "going", {}, t)
        p = self.actions.act(self.db, code, self.ben, "going", {}, t)
        self.assertEqual(p["status"], "formed")
        self.assertEqual(p["contact"], {"name": "Test O.", "role": "organiser", "phone": "+65 9123 4567"})
        # the preview: no sign-in, no members, no plan, no number
        ids = self.store.session_ids_by_code(self.db, code)
        _, by_id, _ = self.store.load(self.db, ids, "00000000-0000-0000-0000-000000000000", t)
        pv = self.views.preview(by_id[ids[0]], t)
        self.assertEqual((pv["available"], pv["started_by"], pv["joined"]), (True, "Test O.", 2))
        for k in ("members", "day_plan", "contact", "totals"):
            self.assertNotIn(k, pv)
        # the alert: a second group with no plan and no number, 5 hours before its "Are you going?"
        later = self.start + timedelta(days=1)
        other = self.actions.create(self.db, self.org, {"sport": "kayak", "spot": "pasir-ris-beach-carpark-e",
                                                        "start": later}, self.now)
        n = worker.plan_alerts(self.db, self.mapping.to_utc(later - timedelta(hours=29)))
        self.assertGreaterEqual(n, 1)
        row = self.db.execute(self.text(
            "SELECT o.kind, o.payload, o.urgency FROM email_outbox o JOIN session_codes c ON c.session_id = o.session_id "
            "WHERE c.code = :c AND o.kind = 'day_plan_needed'"), {"c": other["code"]}).one()
        self.assertEqual((row.payload["missing"], row.urgency), (["plan"], "action"))
        self.assertEqual(worker.plan_alerts(self.db, self.mapping.to_utc(later - timedelta(hours=28))), 0)   # once

    def test_discover_lists_public_groups_without_locking_or_saving(self):
        from services.sessions import discover
        pub = self.start_group()
        later = self.start + timedelta(days=1)
        priv = self.actions.create(self.db, self.org, {"sport": "kayak", "spot": "pasir-ris-beach-carpark-e",
                                                       "start": later, "visibility": "invite_only"}, self.now)
        out = discover.groups(self.db, self.now)
        codes = [g["code"] for g in out["groups"]]
        self.assertIn(pub["code"], codes)
        self.assertNotIn(priv["code"], codes)
        mine = next(g for g in out["groups"] if g["code"] == pub["code"])
        self.assertTrue(mine["spot_name"].startswith("Pasir Ris"))
        self.assertEqual((mine["joined"], mine["started_by"]), (1, "Test O."))
        counts = discover.open_to_for(self.db, "kayak")              # runs against the real table; numbers vary
        self.assertEqual(counts["sport"], "kayak")
        for spot in counts["spots"].values():
            for n in (spot["weekend"]["am"], spot["weekday"]["pm"]):
                self.assertTrue(n == 0 or n >= 3)

    def test_ideas_interest_organise_and_notes(self):
        from services.sessions import ideas
        listed = ideas.listing(self.db, self.ben)
        slugs = [i["slug"] for i in listed]
        self.assertEqual(slugs[:5], ["efoil-taster", "surf-desaru", "sup-yoga", "paddle-clean-up", "learn-keelboat"])
        out = ideas.set_interest(self.db, "paddle-clean-up", self.ben, True)
        self.assertTrue(next(i for i in out if i["slug"] == "paddle-clean-up")["mine"])
        ideas.set_interest(self.db, "paddle-clean-up", self.ben, True)                       # twice is fine
        page = self.actions.create(self.db, self.org, {"sport": "kayak", "spot": "pasir-ris-beach-carpark-e",
                                                       "start": self.start, "idea": "paddle-clean-up"}, self.now)
        row = self.db.execute(self.text("SELECT kind, payload FROM email_outbox WHERE dedupe_key LIKE 'idea_organised:%' "
                                        "AND recipient_id = CAST(:u AS uuid)"), {"u": self.ben}).one()
        self.assertEqual((row.kind, row.payload["idea"]), ("idea_organised", "Paddle and beach clean-up"))
        self.assertTrue(page["code"])
        out = ideas.set_interest(self.db, "efoil-taster", self.ben, True, would_start=True)
        e = next(i for i in out if i["slug"] == "efoil-taster")
        self.assertEqual((e["mine"], e["mine_start"], e["starters"] >= 1), (True, True, True))
        out = ideas.set_interest(self.db, "efoil-taster", self.ben, True)                # I'd go again: still would start
        self.assertTrue(next(i for i in out if i["slug"] == "efoil-taster")["mine_start"])
        out = ideas.set_interest(self.db, "efoil-taster", self.ben, True, would_start=False)
        self.assertFalse(next(i for i in out if i["slug"] == "efoil-taster")["mine_start"])
        out = ideas.set_interest(self.db, "paddle-clean-up", self.ben, False)
        self.assertFalse(next(i for i in out if i["slug"] == "paddle-clean-up")["mine"])
        ideas.note(self.db, self.ben, "organise", "efoil-taster", "I know an instructor")
        ideas.note(self.db, self.ben, "suggest", None, "Night kayak at Pasir Ris")
        with self.assertRaises(ideas.IdeaProblem):
            ideas.note(self.db, self.ben, "suggest", None, "  ")

        class Sender:
            sent = []

            def send(self, to, name, m, tag, reply_to=None):
                self.sent.append((to, m["subject"], reply_to))
        snd = Sender()
        self.assertGreaterEqual(ideas.email_notes(self.db, sender=snd, to="wsk@x"), 2)
        self.assertTrue(any("will organise eFoil taster" in sub for _, sub, _ in snd.sent))

    def test_the_group_chat(self):
        from services.sessions import chat
        page = self.start_group()
        code = page["code"]
        self.actions.join(self.db, code, self.ben, {"sit_on_top_ok": True}, self.now)
        ids = self.store.session_ids_by_code(self.db, code)
        load = lambda who: self.store.load(self.db, ids, who, self.now, lock=False)[1][ids[0]]
        chat.post(self.db, load(self.ben), self.ben, "  Parking at Carpark E?  ", self.now)
        out = chat.read(self.db, load(self.org), self.org, self.now)
        bodies = [(m["kind"], m["body"]) for m in out["messages"]]
        self.assertEqual(bodies[-2:], [("system", "Test B. joined"), ("text", "Parking at Carpark E?")])
        self.assertEqual(out["new"], 2)                                  # the joined line and Ben's message
        last = out["messages"][-1]
        self.assertEqual((last["mine"], last["ref"] is not None), (False, True))
        self.assertEqual(chat.read(self.db, load(self.org), self.org, self.now)["new"], 0)   # read now
        mine = chat.read(self.db, load(self.ben), self.ben, self.now)["messages"][-1]
        self.assertEqual((mine["who"], mine["mine"], mine["ref"]), ("You", True, None))
        ann = self.user("Test Ann", "woman")
        with self.assertRaises(chat.ChatProblem):
            chat.read(self.db, load(ann), ann, self.now)                     # not a member
        self.db.execute(self.text("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES (CAST(:a AS uuid), CAST(:b AS uuid))"),
                        {"a": self.org, "b": self.ben})
        self.assertNotIn("Parking at Carpark E?", [m["body"] for m in chat.read(self.db, load(self.org), self.org, self.now)["messages"]])
        n = chat.purge(self.db, self.mapping.to_utc(self.start + timedelta(days=8)))
        self.assertGreaterEqual(n, 2)

    def test_i_cant_make_it_after_going_tells_the_chat_and_can_stop_the_group(self):
        from services.sessions import chat
        code = self.start_group()["code"]
        self.actions.join(self.db, code, self.ben, {"sit_on_top_ok": True}, self.now)
        t = self.start - timedelta(hours=20)
        self.actions.act(self.db, code, self.org, "going", {}, t)
        p = self.actions.act(self.db, code, self.ben, "going", {}, t)
        self.assertEqual(p["status"], "formed")
        self.assertTrue(p["actions"]["out"])                              # the button shows for someone going
        p = self.actions.act(self.db, code, self.ben, "out", {}, t + timedelta(hours=1))
        self.assertEqual(p["status"], "didnt_form")                       # 1 left, minimum 2
        ids = self.store.session_ids_by_code(self.db, code)
        s = self.store.load(self.db, ids, self.org, t, lock=False)[1][ids[0]]
        bodies = [m["body"] for m in chat.read(self.db, s, self.org, t + timedelta(hours=1))["messages"]]
        self.assertEqual(bodies[-2:], ["Test B. can't make it \u00b7 1 going",
                                       "\u26a0\ufe0f Not enough people are going now, so this group won't go ahead."])

    def test_numbers_and_the_email_log_are_cleared_later(self):
        from services.sessions import day_plan, outbox
        page = self.start_group()
        sid = str(self.count("SELECT session_id FROM session_codes WHERE code = :c", c=page["code"]))
        self.db.execute(self.text(
            "INSERT INTO session_day_plans (session_id, organiser_phone, updated_at) VALUES (CAST(:s AS uuid), "
            "'+65 9123 4567', now()) ON CONFLICT (session_id) DO UPDATE SET organiser_phone = EXCLUDED.organiser_phone"),
            {"s": sid})
        self.db.execute(self.text(
            "INSERT INTO email_outbox (kind, recipient_id, session_id, dedupe_key, send_after, sent_at) VALUES "
            "('group_formed', CAST(:u AS uuid), CAST(:s AS uuid), :k, :t, :t)"),
            {"u": self.org, "s": sid, "k": f"test-old:{sid}", "t": self.mapping.to_utc(self.start - timedelta(days=1))})
        phone = "SELECT organiser_phone FROM session_day_plans WHERE session_id = CAST(:s AS uuid)"
        day_plan.purge_numbers(self.db, self.mapping.to_utc(self.start + timedelta(days=6)))
        self.assertEqual(self.count(phone, s=sid), "+65 9123 4567")                 # 6 days on: kept
        day_plan.purge_numbers(self.db, self.mapping.to_utc(self.start + timedelta(days=8)))
        self.assertIsNone(self.count(phone, s=sid))                                 # 8 days on: gone
        old = "SELECT count(*) FROM email_outbox WHERE dedupe_key = :k"
        outbox.purge(self.db, self.mapping.to_utc(self.start + timedelta(days=300)))
        self.assertEqual(self.count(old, k=f"test-old:{sid}"), 1)                   # under 12 months: kept
        outbox.purge(self.db, self.mapping.to_utc(self.start + timedelta(days=370)))
        self.assertEqual(self.count(old, k=f"test-old:{sid}"), 0)

    def test_the_clock_queues_are_you_going_and_the_sender_sends_it(self):
        from services.sessions import outbox, worker
        ben_email = self.email(self.ben)
        page = self.start_group()
        self.actions.join(self.db, page["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        sid = str(self.count("SELECT session_id FROM session_codes WHERE code = :c", c=page["code"]))
        t = self.mapping.to_utc(self.start - timedelta(hours=23))              # an hour into the window
        worker.run_clock(self.db, t)
        rows = self.db.execute(self.text("SELECT kind, recipient_id, urgency, respond_by FROM email_outbox "
                                         "WHERE session_id = CAST(:s AS uuid) ORDER BY recipient_id"), {"s": sid}).all()
        self.assertEqual(sorted((r.kind, str(r.recipient_id)) for r in rows),
                         sorted([("are_you_going", self.org), ("are_you_going", self.ben)]))
        self.assertTrue(all(r.urgency == "action" and r.respond_by is not None for r in rows))
        sent = []

        class Fake:
            def send(self, to, name, message, tag):
                sent.append((to, message["subject"], tag))
                return "m"
        outbox.send_due(self.db, sender=Fake(), app_url="https://example.com/app/", now_utc=t + timedelta(minutes=1))
        mine = [x for x in sent if x[0] == ben_email]
        self.assertEqual(len(mine), 1)
        self.assertTrue(mine[0][1].startswith("Are you going? Kayak, "), mine[0][1])
        state = {str(r.recipient_id): (r.sent_at is not None, r.cancelled_at is not None, r.last_error) for r in self.db.execute(
            self.text("SELECT recipient_id, sent_at, cancelled_at, last_error FROM email_outbox WHERE session_id = CAST(:s AS uuid)"),
            {"s": sid})}
        self.assertEqual(state[self.ben], (True, False, None))
        self.assertEqual(state[self.org], (False, True, "no email address"))     # the test organiser has none

    def test_the_6pm_digest_queues_one_email_for_a_matching_open_to(self):
        from services.sessions import open_to, worker
        ann = self.user("Test Ann", "woman")
        open_to.add(self.db, ann, sport="kayak", spot="pasir-ris-beach-carpark-e", days="any", parts=["am", "pm"],
                    allowed_sports=("kayak",))
        page = self.start_group()                                               # offered at self.now (8am)
        worker.queue_digest(self.db, self.now.date(), self.mapping.to_utc(self.now))
        row = self.db.execute(self.text("SELECT kind, urgency, payload FROM email_outbox WHERE recipient_id = :u"),
                              {"u": ann}).one()
        self.assertEqual((row.kind, row.urgency), ("open_to_digest", "info"))
        self.assertIn(page["code"], row.payload["codes"])
        worker.queue_digest(self.db, self.now.date(), self.mapping.to_utc(self.now))      # again: still one
        self.assertEqual(self.count("SELECT count(*) FROM email_outbox WHERE recipient_id = :u", u=ann), 1)

    # ---------- step 3b: Report and Block (services/sessions/safety.py) ----------
    def test_report_also_block_unblock_and_the_report_email(self):
        from services.sessions import safety
        page = self.start_group()
        self.actions.join(self.db, page["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        ben_page = self.views.session_page(*self._session(page["code"]), self.ben)
        org_ref = next(m["ref"] for m in ben_page["members"] if m["name"] == "Test O.")
        out = safety.report(self.db, page["code"], self.ben, {"member": org_ref, "reason": "harassment",
                                                             "note": "test", "block": True}, self.now)
        self.assertEqual(out, {"reported": True, "blocked": True})
        row = self.db.execute(self.text("SELECT subject_id, reason, also_blocked, status FROM reports WHERE reporter_id = :u"),
                              {"u": self.ben}).one()
        self.assertEqual((str(row.subject_id), row.reason, row.also_blocked, row.status), (self.org, "harassment", True, "open"))
        blocks = safety.list_blocks(self.db, self.ben)
        self.assertEqual([b["name"] for b in blocks], ["Test O."])
        with self.assertRaises(self.actions.Refusal):                  # a ref from nowhere
            safety.block(self.db, page["code"], self.ben, "nobody", self.now)
        with self.assertRaises(self.actions.Refusal):                  # not a reason
            safety.report(self.db, page["code"], self.ben, {"reason": "spam"}, self.now)
        safety.report(self.db, page["code"], self.ben, {"reason": "other"}, self.now)          # the group itself
        self.assertEqual(safety.unblock(self.db, self.ben, blocks[0]["ref"]), [])
        sent = []

        class Fake:
            def send(self, to, name, message, tag, reply_to=None):
                sent.append((to, message["subject"], reply_to))
        self.db.execute(self.text("UPDATE users SET email = :e WHERE id = :u"), {"e": f"wsk-test-{uuid.uuid4().hex}@example.com", "u": self.ben})
        safety.email_reports(self.db, sender=Fake(), to="moderator@example.com")
        mine = [x for x in sent if page["code"] in x[1]]
        self.assertEqual(sorted(x[1].split(": ")[1].split(" · ")[:2] for x in mine), [["Harassment or unwanted contact", "Test Organiser"], ["Something else", "the group"]])
        self.assertTrue(all(x[0] == "moderator@example.com" and x[2] and x[2].startswith("wsk-test-") for x in mine))
        self.assertEqual(self.count("SELECT count(*) FROM reports WHERE reporter_id = :u AND emailed_at IS NULL", u=self.ben), 0)

    # ---------- step 3c: past kakis (services/sessions/kakis.py) ----------
    def test_past_kakis_invite_join_and_remove(self):
        from services.sessions import kakis
        past = self.start_group(start=self.start - timedelta(days=1), check_with_operator=False)
        self.actions.join(self.db, past["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        sid = str(self.count("SELECT session_id FROM session_codes WHERE code = :c", c=past["code"]))
        self.db.execute(self.text("UPDATE session_members SET state = 'going' WHERE session_id = CAST(:s AS uuid)"), {"s": sid})
        self.db.execute(self.text("UPDATE activity_sessions SET stage = 'completed' WHERE id = CAST(:s AS uuid)"), {"s": sid})
        for u in (self.org, self.ben):
            self.db.execute(self.text("INSERT INTO checkins (session_id, user_id) VALUES (CAST(:s AS uuid), CAST(:u AS uuid))"),
                            {"s": sid, "u": u})
        mine = kakis.my_kakis(self.db, self.org)
        self.assertEqual([(k["name"], k["times"]) for k in mine], [("Test B.", 1)])
        group = self.start_group(visibility="invite_only", start=self.start + timedelta(hours=4))
        listed = kakis.for_group(self.db, group["code"], self.org, self.now)
        self.assertEqual([(k["name"], k["invited"]) for k in listed["kakis"]], [("Test B.", False)])
        self.assertTrue(listed["can_invite"])
        after = kakis.invite(self.db, group["code"], self.org, mine[0]["ref"], self.now)
        self.assertEqual([k["invited"] for k in after["kakis"]], [True])
        gid = str(self.count("SELECT session_id FROM session_codes WHERE code = :c", c=group["code"]))
        mail = self.db.execute(self.text("SELECT kind, urgency FROM email_outbox WHERE session_id = CAST(:s AS uuid) "
                                         "AND recipient_id = :u"), {"s": gid, "u": self.ben}).all()
        self.assertEqual([(m.kind, m.urgency) for m in mail], [("kaki_invite", "action")])
        ids = self.store.session_ids_by_code(self.db, group["code"])
        _, by_id, _ = self.store.load(self.db, ids, self.ben, self.now)
        seen = self.views.session_page(by_id[ids[0]], self.now, self.ben)
        self.assertEqual((seen["available"], seen["invited_by"], seen.get("asks")), (True, "Test O.", None))
        page = self.actions.join(self.db, group["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        self.assertEqual(page["joined"], 2)
        self.assertEqual(self.count("SELECT join_route FROM session_members WHERE session_id = CAST(:s AS uuid) "
                                    "AND user_id = :u", s=gid, u=self.ben), "past_kaki_invite")
        self.assertEqual(kakis.remove(self.db, self.org, mine[0]["ref"]), [])
        self.assertEqual(kakis.my_kakis(self.db, self.ben), [])                  # both ways

    def test_one_group_at_a_time(self):
        a = self.start_group()
        b = self.start_group(who=self.user("Test Pat", "man"), start=self.start + timedelta(hours=1))
        self.actions.join(self.db, a["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        with self.assertRaises(self.actions.Refusal) as e:
            self.actions.join(self.db, b["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        self.assertIn("overlaps", str(e.exception))

    def test_answers_the_lock_and_removal(self):
        page = self.start_group()
        code = page["code"]
        cat = self.user("Test Cat", "")
        self.actions.join(self.db, code, self.ben, {"sit_on_top_ok": True}, self.now)
        self.actions.join(self.db, code, cat, {"sit_on_top_ok": False, "level": "star_1"}, self.now)
        org_page = self.views.session_page(*self._session(code), self.org)
        self.assertEqual({m["name"] for m in org_page["actions"]["remove"]}, {"Test B.", "Test C."})
        self.actions.act(self.db, code, self.org, "remove", {"member": cat}, self.now)
        with self.assertRaises(self.actions.Refusal):
            self.actions.join(self.db, code, cat, {"sit_on_top_ok": True}, self.now)
        with self.assertRaises(self.actions.Refusal):                          # no button before the 24-hour mark
            self.actions.act(self.db, code, self.ben, "going", {}, self.now)
        t = self.start - timedelta(hours=20)
        page = self.actions.act(self.db, code, self.ben, "going", {"seen_version": 1}, t)
        self.assertTrue(page["locked"])
        page = self.actions.act(self.db, code, self.ben, "food", {"on": True}, t)
        self.assertEqual(page["totals"]["up_for_food"], 1)
        page = self.actions.act(self.db, code, self.org, "going", {}, t)
        self.assertEqual(page["status"], "formed")
        with self.assertRaises(self.actions.Refusal):                          # locked: cancel instead
            self.actions.act(self.db, code, self.org, "reschedule", {"start": self.start + timedelta(hours=1)}, t)

    def test_notifications_for_each_person(self):
        from services.sessions import notices
        page = self.start_group()
        self.actions.join(self.db, page["code"], self.ben, {"sit_on_top_ok": True}, self.now)
        kinds = lambda who, t: [i["kind"] for i in notices.for_user(self.db, who, t)]
        self.assertEqual(kinds(self.ben, self.now), [])                                   # 2 days ahead: nothing yet
        self.assertEqual(kinds(self.org, self.now), ["plan"])                             # inside 2 days of answers
        t = self.start - timedelta(hours=24)
        self.assertEqual(kinds(self.ben, t), ["going"])
        self.actions.act(self.db, page["code"], self.ben, "going", {}, t)
        self.assertEqual(kinds(self.ben, t), [])
        self.actions.act(self.db, page["code"], self.org, "going", {}, t)
        self.assertEqual(kinds(self.ben, self.start - timedelta(minutes=30)), ["here"])

    def test_reschedule_through_the_api(self):
        page = self.start_group()
        page = self.actions.act(self.db, page["code"], self.org, "reschedule",
                                {"start": self.start + timedelta(hours=2)}, self.now)
        self.assertIn(self.start.strftime("%m%d") + "-1000", page["code"])

    # ---------- Open to ----------
    def test_open_to_add_update_pause_and_remove(self):
        from services.sessions import open_to
        add = lambda **kw: open_to.add(self.db, self.ben, sport="kayak", spot="pasir-ris-beach-carpark-e",
                                       allowed_sports=("kayak",), **kw)
        rows = add(days="weekends", parts=["am", "pm"])
        self.assertEqual([(r["spot"], r["days"], r["parts"], r["active"]) for r in rows],
                         [("pasir-ris-beach-carpark-e", "weekends", ["am", "pm"], True)])
        rows = add(days="any", parts=["pm"])                                   # the same spot again: updated, not added
        self.assertEqual([(r["days"], r["parts"]) for r in rows], [("any", ["pm"])])
        rows = open_to.change(self.db, self.ben, rows[0]["id"], active=False)
        self.assertFalse(rows[0]["active"])
        with self.assertRaises(LookupError):                                   # someone else's
            open_to.change(self.db, self.org, rows[0]["id"], active=True)
        with self.assertRaises(open_to.OpenToError):
            open_to.add(self.db, self.ben, sport="sup", spot="pasir-ris-beach-carpark-e", days="any", parts=["am"],
                        allowed_sports=("kayak",))
        self.assertEqual(open_to.remove(self.db, self.ben, rows[0]["id"]), [])

    def _session(self, code):
        ids = self.store.session_ids_by_code(self.db, code)
        w, by_id, before = self.store.load(self.db, ids, self.org, self.now)
        return by_id[ids[0]], self.now


if __name__ == "__main__":
    unittest.main()
