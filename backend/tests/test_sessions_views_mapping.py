"""The views (what each person sees) and the mapping between database rows and the engine."""
import unittest
from datetime import date, datetime, timedelta, timezone

from services.sessions import mapping as M
from services.sessions import views as V
from services.sessions.engine import H, World

SAT8 = datetime(2027, 1, 9, 8, 0)
def WED(h, m=0): return datetime(2027, 1, 6, h, m)
def FRI(h, m=0): return datetime(2027, 1, 8, h, m)


def world():
    w = World()
    for n, g, y, d in (("org", "woman", 1990, "Ann Tan"), ("ben", "man", 1985, "Ben Koh"), ("cat", "", None, "Cat"),
                       ("dan", "man", None, "Dan Lim"), ("fay", "woman", 2000, "Fay Ng")):
        w.person(n, g, y, d)
    return w


class ShortNames(unittest.TestCase):
    def test_first_name_and_last_initial(self):
        self.assertEqual(V.short_name("Zhenna Lu"), "Zhenna L.")
        self.assertEqual(V.short_name("Mary Ann  de souza"), "Mary S.")
        self.assertEqual(V.short_name("Cat"), "Cat")
        self.assertEqual(V.short_name(""), "A member")


class DayList(unittest.TestCase):
    def test_only_groups_you_can_join_and_your_own(self):
        w = world()
        a = w.create(WED(9), "org", spot="pasir-ris", start=SAT8)
        b = w.create(WED(9), "fay", spot="pasir-ris", start=datetime(2027, 1, 9, 14), women_only=True)
        c = w.create(WED(9), "org", spot="pasir-ris", start=datetime(2027, 1, 10, 9), visibility="invite_only")
        d = w.create(WED(9), "fay", spot="bedok", start=datetime(2027, 1, 9, 16))
        a.act(WED(10), "ben", "join", sit_on_top_ok=True)
        dan = V.day_list(w, WED(12), "dan", "kayak", "pasir-ris", date(2027, 1, 9))
        self.assertEqual([g["code"] for g in dan["groups"]], [a.code])          # not women only, not elsewhere
        self.assertEqual(dan["groups"][0]["started_by"], "Ann T.")
        self.assertEqual(dan["groups"][0]["joined"], 2)
        self.assertEqual(len(dan["counts"]), 8)       # today and the 7 days Plan ahead shows
        self.assertEqual({x["day"]: x["groups"] for x in dan["counts"]}["2027-01-09"], 1)
        self.assertEqual(dan["mine"], [])
        fay = V.day_list(w, WED(12), "cat", "kayak", "pasir-ris", date(2027, 1, 9))
        self.assertNotIn(b.code, [g["code"] for g in fay["groups"]])           # Cat hasn't said Female
        ben = V.day_list(w, WED(12), "ben", "kayak", "pasir-ris", date(2027, 1, 9))
        self.assertEqual([g["code"] for g in ben["mine"]], [a.code])
        self.assertEqual(ben["groups"], [])                                     # his own is under "mine"; b is women only
        self.assertNotIn(c.code, str(ben))                                      # invite only never listed
        self.assertNotIn(d.code, str(ben))


class SessionPage(unittest.TestCase):
    def setUp(self):
        self.w = world()
        self.s = self.w.create(WED(9), "org", spot="pasir-ris", start=SAT8, minimum=2)
        self.s.act(WED(10), "ben", "join", sit_on_top_ok=False, level="star_2")
        self.s.act(WED(11), "cat", "join", sit_on_top_ok=True)

    def test_an_outsider_sees_the_details_but_not_the_members(self):
        p = V.session_page(self.s, WED(12), "dan")
        self.assertTrue(p["available"])
        self.assertNotIn("members", p)
        self.assertNotIn("totals", p)
        self.assertTrue(p["actions"]["join"])
        self.assertEqual((p["joined"], p["minimum"], p["started_by"]), (3, 2, "Ann T."))
        self.assertIn("enough kayaks", p["operator_check"])

    def test_a_member_sees_short_names_states_and_totals(self):
        p = V.session_page(self.s, WED(12), "ben")
        self.assertEqual([m["name"] for m in p["members"]], ["Ann T.", "You", "Cat"])
        self.assertTrue(p["members"][0]["organiser"])
        self.assertEqual({m["state"] for m in p["members"]}, {"joined"})
        self.assertEqual(p["totals"]["gender"], {"female": 1, "male": 1, "not_specified": 1})
        self.assertEqual(p["totals"]["levels"], {"2 Star": 1, "not specified": 2})
        self.assertNotIn("1985", str(p))                                       # never a year of birth
        self.assertTrue(p["actions"]["leave"])
        self.assertFalse(p["actions"]["going"])                                # no button before the 24-hour mark
        self.assertTrue(p["actions"]["take_operator"])
        self.assertNotIn("reschedule", p["actions"])                           # organiser only
        self.assertFalse(any("level" in m or "member" in m for m in p["members"]))   # levels and keys: the organiser's alone

    def test_the_organiser_gets_their_own_actions(self):
        p = V.session_page(self.s, WED(12), "org")
        self.assertTrue(p["actions"]["reschedule"])
        self.assertEqual(p["actions"]["remove"], [{"member": "ben", "name": "Ben K."}, {"member": "cat", "name": "Cat"}])
        self.assertTrue(p["actions"]["close"])
        self.assertEqual([m["level"] for m in p["members"]], ["Sit-on-top is fine", "2 Star", "Sit-on-top is fine"])
        self.assertEqual([m["member"] for m in p["members"]], ["org", "ben", "cat"])

    def test_in_the_window_members_show_not_answered_and_can_answer(self):
        p = V.session_page(self.s, FRI(9), "ben")
        self.assertEqual(p["status"], "confirming")
        self.assertEqual({m["state"] for m in p["members"]}, {"not_answered"})
        self.assertTrue(p["actions"]["going"] and p["actions"]["out"])
        self.s.act(FRI(9, 5), "ben", "going")
        p = V.session_page(self.s, FRI(9, 10), "org")
        self.assertTrue(p["locked"])
        self.assertEqual(p["actions"]["remove"], [])                           # nobody can be removed after the lock

    def test_removed_women_only_and_invite_only_are_not_available(self):
        self.s.act(WED(12), "org", "remove", "cat")
        self.assertEqual(V.session_page(self.s, WED(13), "cat"), {"code": self.s.code, "available": False})
        wo = self.w.create(WED(9), "fay", spot="pasir-ris", start=datetime(2027, 1, 10, 9), women_only=True)
        self.assertFalse(V.session_page(wo, WED(13), "dan")["available"])
        self.assertTrue(V.session_page(wo, WED(13), "org")["available"])
        io = self.w.create(WED(9), "dan", spot="pasir-ris", start=datetime(2027, 1, 11, 9), visibility="invite_only")
        self.assertFalse(V.session_page(io, WED(13), "ben")["available"])
        self.assertTrue(V.session_page(io, WED(13), "ben", via_link=True)["actions"]["join"])

    def test_invite_only_shared_by_a_member_asks_and_the_organiser_approves(self):
        io = self.w.create(WED(9), "org", spot="pasir-ris", start=datetime(2027, 1, 11, 9), visibility="invite_only")
        io.invite_token = "org-tok"
        io.act(WED(10), "ben", "join", sit_on_top_ok=True, route="link")
        io.member_tokens = {"ben-tok": "ben"}
        ben = V.session_page(io, WED(11), "ben")
        self.assertEqual((ben["invite_token"], ben["invite_needs_approval"]), ("ben-tok", True))
        org = V.session_page(io, WED(11), "org")
        self.assertEqual((org["invite_token"], org["invite_needs_approval"]), ("org-tok", False))
        dan = V.session_page(io, WED(11), "dan", via="ben")                     # through Ben's link
        self.assertEqual((dan["available"], dan["asks"], dan["invited_by"], dan["actions"]["join"]), (True, True, "Ben K.", True))
        self.assertFalse(V.session_page(io, WED(11), "dan")["available"])        # no link: Not available
        io.act(WED(12), "dan", "join", sit_on_top_ok=False, level="star_1", route="member_link", via="ben")
        wait = V.session_page(io, WED(12), "dan")
        self.assertEqual((wait["request"], wait["actions"]), ({"waiting": True, "invited_by": "Ben K."}, {"withdraw": True}))
        self.assertNotIn("members", wait)
        org = V.session_page(io, WED(12), "org")
        self.assertEqual(org["requests"], [{"member": "dan", "name": "Dan L.", "invited_by": "Ben K.", "said": "1 Star"}])
        self.assertNotIn("requests", V.session_page(io, WED(12), "ben"))       # the organiser's alone
        mine = V.day_list(self.w, WED(12), "dan", "kayak", "pasir-ris", date(2027, 1, 11))["mine"]
        self.assertEqual([(g["code"], g.get("waiting")) for g in mine], [(io.code, True)])
        io.act(WED(13), "org", "decline", "dan")
        self.assertEqual(V.session_page(io, WED(13), "dan", via="ben"), {"code": io.code, "available": False})

    def test_an_invited_past_kaki_sees_join_and_a_members_invitation_asks(self):
        io = self.w.create(WED(9), "org", spot="pasir-ris", start=datetime(2027, 1, 12, 9), visibility="invite_only")
        io.act(WED(10), "ben", "join", sit_on_top_ok=True, route="link")
        io.invitations = {"dan": "org", "fay": "ben"}
        dan = V.session_page(io, WED(11), "dan")
        self.assertEqual((dan["available"], dan["invited_by"], dan.get("asks"), dan["actions"]["join"]), (True, "Ann T.", None, True))
        self.assertNotIn("members", dan)
        fay = V.session_page(io, WED(11), "fay")
        self.assertEqual((fay["invited_by"], fay["asks"]), ("Ben K.", True))
        self.assertFalse(V.session_page(io, WED(11), "cat")["available"])

    def test_trying_an_action_changes_nothing(self):
        before = (len(self.w.log), {n: m.state for n, m in self.s.members.items()})
        V.session_page(self.s, FRI(9), "ben")
        self.assertEqual(before, (len(self.w.log), {n: m.state for n, m in self.s.members.items()}))

    def test_find_by_code(self):
        self.assertEqual(V.find(self.w, "NOPE", "dan"), {"found": False})
        old = self.s.code
        self.s.act(WED(12), "org", "reschedule", datetime(2027, 1, 9, 10))
        self.assertEqual(V.find(self.w, old, "dan")["moved_to"], "2027-01-09T10:00:00")


class Mapping(unittest.TestCase):
    def rows(self):
        utc = lambda dt: M.to_utc(dt)
        sid = "s1"
        sessions = [{"id": sid, "sport": "kayak", "spot": "pasir-ris", "organiser_id": "org", "kind": "recreational",
                     "route_slug": None, "starts_at": utc(SAT8), "ends_at": utc(SAT8 + 2 * H), "visibility": "public",
                     "women_only": False, "min_size": 2, "max_size": 5, "level_required": None,
                     "registration_open": True, "roster_locked_at": None, "guide_booked_at": None, "stage": "open",
                     "cutoff_done_at": None, "schedule_version": 1, "created_at": utc(WED(9))}]
        members = [{"session_id": sid, "user_id": "org", "state": "joined", "join_route": "organiser",
                    "sit_on_top_ok": True},
                   {"session_id": sid, "user_id": "ben", "state": "joined", "join_route": "listing",
                    "sit_on_top_ok": True}]
        codes = [{"session_id": sid, "code": "KAYAK-0109-0800-K7P", "status": "current", "created_at": utc(WED(9))}]
        people = [{"id": "org", "display_name": "Ann Tan", "gender": "woman", "birth_year": 1990},
                  {"id": "ben", "display_name": "Ben Koh", "gender": "man", "birth_year": None}]
        return dict(sessions=sessions, members=members, codes=codes, people=people)

    def test_times_round_trip(self):
        t = datetime(2027, 1, 9, 8, 0)
        self.assertEqual(M.to_local(M.to_utc(t)), t)
        self.assertEqual(M.to_utc(t), datetime(2027, 1, 9, 0, 0, tzinfo=timezone.utc))

    def test_rows_become_the_same_session_the_engine_would_make(self):
        w, by_id = M.world_from_rows(**self.rows())
        s = by_id["s1"]
        self.assertEqual((s.start, s.end, s.code, s.organiser), (SAT8, SAT8 + 2 * H, "KAYAK-0109-0800-K7P", "org"))
        self.assertEqual(w.find_session("KAYAK-0109-0800-K7P"), s)
        self.assertEqual(V.short_name(w.people["org"].display), "Ann T.")

    def test_the_24_hour_prompt_becomes_one_email_each_and_is_not_repeated(self):
        w, by_id = M.world_from_rows(**self.rows())
        s = by_id["s1"]
        before = M.snapshot(s)
        w.tick(FRI(8, 30))
        ch = M.changes(s, before, FRI(8, 30))
        self.assertEqual(sorted(e["recipient_id"] for e in ch["emails"]), ["ben", "org"])
        self.assertEqual(ch["emails"][0]["kind"], "are_you_going")
        self.assertEqual(ch["emails"][0]["send_after"], M.to_utc(FRI(8)))
        keys = {e["dedupe_key"] for e in ch["emails"]}
        # loaded again with those emails queued, nothing is sent twice
        w2, by2 = M.world_from_rows(**self.rows(), outbox_keys=keys)
        b2 = M.snapshot(by2["s1"])
        w2.tick(FRI(9))
        self.assertEqual(M.changes(by2["s1"], b2, FRI(9))["emails"], [])

    def test_an_answer_locks_the_roster_and_records_it(self):
        w, by_id = M.world_from_rows(**self.rows())
        s = by_id["s1"]
        before = M.snapshot(s)
        s.act(FRI(9), "ben", "going")
        ch = M.changes(s, before, FRI(9))
        self.assertEqual(ch["session"]["roster_locked_at"], M.to_utc(FRI(9)))
        self.assertFalse(ch["session"]["registration_open"])
        self.assertEqual([m["user_id"] for m in ch["members_changed"]], ["ben"])
        self.assertIn(("going", "ben", {"from": "joined"}), ch["events"])
        self.assertIn(("locked", None, {}), ch["events"])

    def test_a_join_and_a_reschedule(self):
        w, by_id = M.world_from_rows(**self.rows())
        w.person("cat", "", None, "Cat")
        s = by_id["s1"]
        before = M.snapshot(s)
        s.act(WED(12), "cat", "join", sit_on_top_ok=True)
        s.act(WED(13), "org", "reschedule", datetime(2027, 1, 9, 10))
        ch = M.changes(s, before, WED(13))
        self.assertEqual([m["user_id"] for m in ch["members_new"]], ["cat"])
        self.assertEqual(ch["codes_retire"], [{"code": "KAYAK-0109-0800-K7P", "replaced_by": ch["codes_new"][0]["code"]}])
        self.assertTrue(ch["codes_new"][0]["code"].startswith("KAYAK-0109-1000-"))
        self.assertEqual(ch["session"]["starts_at"], M.to_utc(datetime(2027, 1, 9, 10)))
        self.assertEqual(ch["session"]["schedule_version"], 2)


if __name__ == "__main__":
    unittest.main()
