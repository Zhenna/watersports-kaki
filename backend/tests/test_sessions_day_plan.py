"""The day plan, the number to call on the day, the signed-out preview, and their emails. No database."""
import unittest
from datetime import datetime, time, timedelta

from services.sessions import day_plan as D
from services.sessions import emails as E
from services.sessions import outbox, views
from services.sessions.engine import World

SAT10 = datetime(2027, 1, 2, 10)


def group(**kw):
    w = World()
    for n, g in (("zhenna", "woman"), ("mei", "woman"), ("ben", "man")):
        w.person(n, g, None, {"zhenna": "Zhenna Lu", "mei": "Mei Tan", "ben": "Ben Ong"}[n])
    now = SAT10 - timedelta(days=2)
    s = w.create(now, "zhenna", start=SAT10, **kw)
    s.act(now, "mei", "join", sit_on_top_ok=True)
    s.act(now, "ben", "join", sit_on_top_ok=True)
    s.day_plan = None
    return s, now


def name_for(s, viewer):
    return lambda n: views._name(s, n, viewer)


class Phones(unittest.TestCase):
    def test_singapore_numbers_are_tidied(self):
        for raw in ("91234567", "9123 4567", "+65 9123-4567", "+6591234567", "0065 9123 4567", "(+65) 9123 4567"):
            self.assertEqual(D.normalise_phone(raw), "+65 9123 4567", raw)
        self.assertEqual(D.normalise_phone("61234567"), "+65 6123 4567")

    def test_other_countries_keep_their_code_and_blank_clears(self):
        self.assertEqual(D.normalise_phone("+60 12-345 6789"), "+60123456789")
        self.assertIsNone(D.normalise_phone("  "))
        for bad in ("12345", "71234567", "call me", "+1"):
            with self.assertRaises(D.PlanProblem):
                D.normalise_phone(bad)

    def test_meet_time(self):
        self.assertEqual(D.parse_meet_time("09:45"), time(9, 45))
        self.assertEqual(D.parse_meet_time("7:05"), time(7, 5))
        self.assertIsNone(D.parse_meet_time(""))
        with self.assertRaises(D.PlanProblem):
            D.parse_meet_time("9.45am")


class WhoPostsAndWhoSees(unittest.TestCase):
    def test_the_organiser_holds_it_until_someone_takes_it(self):
        s, now = group()
        p = D.page_part(s, now, "zhenna", name_for(s, "zhenna"))
        self.assertEqual((p["plan_by"], p["plan_by_organiser"], p["can_post_plan"]), ("You", True, True))
        self.assertEqual(p["meet_default"], "09:45")
        self.assertEqual(p["phone_role"], "organiser")
        self.assertFalse(D.page_part(s, now, "mei", name_for(s, "mei"))["can_post_plan"])
        s.act(now, "mei", "check_with_operator")
        p = D.page_part(s, now, "ben", name_for(s, "ben"))
        self.assertEqual((p["plan_by"], p["plan_by_organiser"], p["can_post_plan"]), ("Mei T.", False, False))
        self.assertTrue(D.page_part(s, now, "mei", name_for(s, "mei"))["can_post_plan"])
        self.assertEqual(D.page_part(s, now, "mei", name_for(s, "mei"))["phone_role"], "helper")
        self.assertTrue(D.may_post(s, now, "zhenna"))                    # the organiser still can

    def test_the_plan_shows_to_members_and_the_number_only_once_confirmed_to_people_going(self):
        s, now = group()
        s.day_plan = {"operator_name": "Bluefin Rentals", "meet_at": "Carpark E", "meet_time": time(9, 45),
                      "note": "Say WSK", "posted_by": "mei", "organiser_phone": "+65 9123 4567"}
        p = D.page_part(s, now, "ben", name_for(s, "ben"))
        self.assertEqual(p["day_plan"], {"operator": "Bluefin Rentals", "meet_at": "Carpark E", "meet_time": "09:45",
                                         "note": "Say WSK", "posted_by": "Mei T."})
        self.assertEqual(p["contact_later"], "Zhenna L.")
        self.assertNotIn("contact", p)
        t = SAT10 - timedelta(hours=20)
        s.act(t, "zhenna", "going")
        s.act(t, "mei", "going")
        self.assertEqual(s.status(t), "Group formed")
        self.assertEqual(D.page_part(s, t, "mei", name_for(s, "mei"))["contact"],
                         {"name": "Zhenna L.", "role": "organiser", "phone": "+65 9123 4567"})
        self.assertNotIn("contact", D.page_part(s, t, "ben", name_for(s, "ben")))      # Ben hasn't said I'm going

    def test_no_number_people_going_are_pointed_to_the_chat(self):
        s, now = group()
        s.day_plan = {"operator_name": "Bluefin Rentals", "meet_at": "Carpark E", "meet_time": time(9, 45)}
        p = D.page_part(s, now, "ben", name_for(s, "ben"))
        self.assertNotIn("contact_later", p)
        self.assertNotIn("contact_chat", p)                                          # not confirmed yet
        t = SAT10 - timedelta(hours=20)
        s.act(t, "zhenna", "going")
        s.act(t, "mei", "going")
        p = D.page_part(s, t, "mei", name_for(s, "mei"))
        self.assertNotIn("contact", p)
        self.assertTrue(p["contact_chat"])
        self.assertNotIn("contact_chat", D.page_part(s, t, "ben", name_for(s, "ben")))  # Ben hasn't said I'm going

    def test_organiser_not_going_the_helpers_number_instead(self):
        s, now = group()
        s.act(now, "mei", "check_with_operator")
        s.day_plan = {"operator_name": "Bluefin", "organiser_phone": "+65 9123 4567", "helper_phone": "+65 8111 2222",
                      "helper_id": "mei"}
        t = SAT10 - timedelta(hours=20)
        s.act(t, "mei", "going")
        s.act(t, "ben", "going")
        s.act(t, "zhenna", "out")
        c = D.page_part(s, t, "ben", name_for(s, "ben"))["contact"]
        self.assertEqual(c, {"name": "Mei T.", "role": "checks with the operator", "phone": "+65 8111 2222"})

    def test_what_the_alert_asks_for(self):
        s, now = group()
        self.assertEqual(D.missing(s, None), {"zhenna": ["plan"]})                  # the number is optional
        s.act(now, "mei", "check_with_operator")
        self.assertEqual(D.missing(s, {"organiser_phone": "+65 9123 4567"}), {"mei": ["plan"], "zhenna": ["plan"]})
        self.assertEqual(D.missing(s, {"operator_name": "B"}), {})                   # a plan, no number: nothing asked

    def test_the_page_carries_it(self):
        s, now = group()
        page = views.session_page(s, now, "zhenna")
        for k in ("day_plan", "plan_by", "can_post_plan"):
            self.assertIn(k, page)


class Preview(unittest.TestCase):
    def test_a_public_group_shows_its_basics_and_nothing_about_who_is_in_it(self):
        s, now = group()
        s.day_plan = {"operator_name": "Bluefin", "organiser_phone": "+65 9123 4567"}
        p = views.preview(s, now)
        self.assertEqual((p["available"], p["joined"], p["maximum"], p["started_by"], p["open_to_new"]),
                         (True, 3, 5, "Zhenna L.", True))
        text = repr(p)
        for secret in ("Mei", "Ben", "Bluefin", "9123", "members", "totals"):
            self.assertNotIn(secret, text)

    def test_an_invite_only_group_shows_nothing(self):
        s, now = group(visibility="invite_only")
        self.assertEqual(views.preview(s, now), {"code": s.code, "available": False, "invite_only": True})


BASE = {"first_name": "Ann", "app_url": "https://x/app/", "code": "KAYAK-0102-1000-K7P", "start": SAT10,
        "end": SAT10 + timedelta(hours=2), "opens": SAT10 - timedelta(hours=24), "cutoff": SAT10 - timedelta(hours=3),
        "kind": "recreational", "sport_name": "Kayak", "spot_name": "Pasir Ris Beach", "link": "https://x/app/?group=K",
        "going": 2, "organiser": "Zhenna L."}


class Emails(unittest.TestCase):
    def test_are_you_going_carries_the_plan(self):
        plan = {"operator": "Bluefin Rentals", "meet_at": "Carpark E", "meet_time": time(9, 45), "note": "Say WSK"}
        m = E.render("are_you_going", {**BASE, "plan": plan})
        self.assertIn("Day plan: Bluefin Rentals. Meet at Carpark E, 9:45am. Say WSK.", m["text"])
        self.assertNotIn("Day plan", E.render("are_you_going", BASE)["text"])

    def test_group_formed_points_to_the_number_or_the_chat(self):
        m = E.render("group_formed", {**BASE, "has_number": True})
        self.assertIn("the number to call is on the group's page", m["text"])
        m = E.render("group_formed", BASE)
        self.assertIn("message them in the group's chat", m["text"])
        self.assertNotIn("number", m["text"])

    def test_the_alert_words(self):
        m = E.render("day_plan_needed", {**BASE, "missing": ["plan", "number"]})
        self.assertEqual(m["subject"], "Post the day plan: Kayak, Sat 2 Jan, 10:00am")
        self.assertIn("isn't posted yet", m["text"])
        self.assertNotIn("number", m["text"])                    # an older email that asked for it: not any more

    def test_the_alert_is_dropped_once_the_plan_is_in(self):
        row = {"email": "a@x", "recipient_id": "zhenna", "payload": {"missing": ["plan", "number"]},
               "kind": "day_plan_needed", "dedupe_key": "k"}
        now = datetime(2027, 1, 1, 0)
        sess = {"stage": "open", "operator_name": None, "organiser_phone": None}
        members = {"zhenna": {"state": "joined"}}
        self.assertTrue(outbox.decide("day_plan_needed", row, sess, members, now).send)
        self.assertEqual(outbox.still_missing(row, sess), ["plan"])
        done = outbox.decide("day_plan_needed", row, {**sess, "operator_name": "B"}, members, now)
        self.assertFalse(done.send)                              # plan in, no number: dropped
        only_number = {**row, "payload": {"missing": ["number"]}}
        self.assertFalse(outbox.decide("day_plan_needed", only_number, sess, members, now).send)


if __name__ == "__main__":
    unittest.main()
