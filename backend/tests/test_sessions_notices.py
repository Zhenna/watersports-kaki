"""Notifications: what needs each person now. No database."""
import unittest
from datetime import datetime, time, timedelta

from services.sessions import notices as N
from services.sessions.engine import World

SAT10 = datetime(2027, 1, 2, 10)          # answers open Fri 10am, close Sat 7am


def group(**kw):
    w = World()
    for n, g in (("zhenna", "woman"), ("mei", "woman"), ("ben", "man"), ("dan", "man")):
        w.person(n, g, None, {"zhenna": "Zhenna Lu", "mei": "Mei Tan", "ben": "Ben Ong", "dan": "Dan Lim"}[n])
    now = SAT10 - timedelta(days=4)
    s = w.create(now, "zhenna", start=SAT10, **kw)
    s.act(now, "mei", "join", sit_on_top_ok=True)
    s.act(now, "ben", "join", sit_on_top_ok=True)
    s.day_plan = None
    return s, now


def kinds(s, when, who):
    return [i["kind"] for i in N.for_viewer(s, when, who)]


class TheDayPlan(unittest.TestCase):
    def test_from_two_days_before_answers_open_until_posted(self):
        s, now = group()
        self.assertEqual(kinds(s, SAT10 - timedelta(days=3, minutes=1), "zhenna"), [])       # Wed 9:59am
        self.assertEqual(kinds(s, SAT10 - timedelta(days=3), "zhenna"), ["plan"])            # Wed 10am
        self.assertEqual(kinds(s, SAT10 - timedelta(days=3), "mei"), [])                     # not hers
        s.act(now, "mei", "check_with_operator")
        t = SAT10 - timedelta(days=2)
        self.assertEqual(kinds(s, t, "mei"), ["plan"])
        self.assertEqual(kinds(s, t, "zhenna"), ["plan"])                                    # the organiser too
        s.day_plan = {"operator_name": "Bluefin Rentals"}
        self.assertEqual(kinds(s, t, "mei"), [])
        item = N.for_viewer(group()[0], t, "zhenna")[0]
        self.assertEqual((item["urgency"], item["due"], item["opens"]), ("action", "2027-01-01T10:00:00",
                                                                          "2027-01-01T10:00:00"))


class AreYouGoing(unittest.TestCase):
    def test_from_when_answers_open_until_you_answer_or_the_cut_off(self):
        s, _ = group()
        s.day_plan = {"operator_name": "B"}
        self.assertEqual(kinds(s, SAT10 - timedelta(hours=25), "ben"), [])
        t = SAT10 - timedelta(hours=24)
        item = N.for_viewer(s, t, "ben")[0]
        self.assertEqual((item["kind"], item["due"], item["schedule_version"]), ("going", "2027-01-02T07:00:00", 1))
        s.act(t, "ben", "going")
        self.assertEqual(kinds(s, t, "ben"), [])
        s.act(t, "mei", "out")
        self.assertEqual(kinds(s, t, "mei"), [])
        self.assertEqual(kinds(s, SAT10 - timedelta(hours=3), "zhenna"), [])                 # past the cut-off


class Requests(unittest.TestCase):
    def test_the_organiser_sees_each_request_until_answered(self):
        s, now = group(visibility="invite_only")
        s.act(now, "mei", "join", sit_on_top_ok=True, route="link")                         # the organiser's link
        s.act(now, "dan", "join", sit_on_top_ok=True, route="member_link", via="mei")
        items = [i for i in N.for_viewer(s, now, "zhenna") if i["kind"] == "request"]
        self.assertEqual([(i["member"], i["name"], i["invited_by"]) for i in items], [("dan", "Dan L.", "Mei T.")])
        self.assertEqual([i for i in N.for_viewer(s, now, "mei") if i["kind"] == "request"], [])
        s.act(now, "zhenna", "approve", "dan")
        self.assertEqual([i for i in N.for_viewer(s, now, "zhenna") if i["kind"] == "request"], [])


class CheckIn(unittest.TestCase):
    def test_from_an_hour_before_until_midnight_for_people_going(self):
        s, _ = group()
        s.day_plan = {"operator_name": "B", "meet_at": "Carpark E", "meet_time": time(9, 45)}
        t = SAT10 - timedelta(hours=20)
        for n in ("zhenna", "mei"):
            s.act(t, n, "going")
        self.assertEqual(kinds(s, SAT10 - timedelta(minutes=61), "mei"), [])
        item = N.for_viewer(s, SAT10 - timedelta(hours=1), "mei")[0]
        self.assertEqual((item["kind"], item["meet_at"], item["meet_time"]), ("here", "Carpark E", "09:45"))
        self.assertEqual(kinds(s, SAT10, "ben"), [])                                         # never answered
        s.act(SAT10, "mei", "check_in")
        self.assertEqual(kinds(s, SAT10, "mei"), [])
        self.assertEqual(kinds(s, datetime(2027, 1, 3, 0, 0), "zhenna"), [])                 # midnight


class Changes(unittest.TestCase):
    def test_moved_shows_to_members_for_a_week_not_to_the_organiser(self):
        s, now = group()
        s.day_plan = {"operator_name": "B"}
        s.act(now, "zhenna", "reschedule", SAT10 + timedelta(days=1))
        moved = N.for_viewer(s, now, "mei")
        self.assertEqual([(i["kind"], i["urgency"], i["key"]) for i in moved], [("moved", "alert", f"moved:{s.code}")])
        self.assertEqual(kinds(s, now, "zhenna"), [])
        self.assertEqual(kinds(s, now + timedelta(days=4), "mei"), ["going", "moved"])     # Sat 10am: answers open for Sun
        self.assertEqual(kinds(s, SAT10 + timedelta(days=1), "mei"), [])                     # it has started

    def test_cancelled_and_didnt_form_until_the_end_of_the_day(self):
        s, now = group()
        s.act(now, "zhenna", "cancel")
        self.assertEqual(kinds(s, now, "mei"), ["cancelled"])
        self.assertEqual(kinds(s, now, "zhenna"), [])
        self.assertEqual(kinds(s, datetime(2027, 1, 3), "mei"), [])
        s2, now = group()
        t = SAT10 - timedelta(hours=20)
        s2.act(t, "zhenna", "going")                                                         # locks the group
        for n in ("mei", "ben"):
            s2.act(t, n, "out")
        self.assertEqual(s2.stage, "didnt_form")
        self.assertEqual(kinds(s2, t, "zhenna"), ["didnt_form"])
        self.assertEqual(kinds(s2, t, "mei"), [])                                            # said I'm out


class Order(unittest.TestCase):
    def test_things_to_do_first_by_deadline_then_changes(self):
        a, now = group()
        b, _ = group()
        b.act(now, "zhenna", "cancel")
        t = SAT10 - timedelta(hours=24)
        items = N.collect([b, a], t, "mei")
        self.assertEqual([i["kind"] for i in items], ["going", "cancelled"])


if __name__ == "__main__":
    unittest.main()
