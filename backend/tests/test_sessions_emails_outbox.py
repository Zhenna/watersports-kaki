"""The group emails' words, when a queued email still makes sense, Brevo, and the worker's digest matching."""
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from services.sessions import emails as E
from services.sessions import outbox as O
from services.sessions import worker as W

SAT8 = datetime(2027, 1, 9, 8, 0)
BASE = {"first_name": "Ann", "app_url": "https://www.watersportskaki.sg/app/", "code": "KAYAK-0109-0800-K7P",
        "start": SAT8, "end": SAT8 + timedelta(hours=2), "opens": SAT8 - timedelta(hours=24),
        "cutoff": SAT8 - timedelta(hours=3), "kind": "recreational", "sport_name": "Kayak",
        "spot_name": "Pasir Ris Beach (Carpark E)", "route_name": None,
        "link": "https://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P", "going": 3, "organiser": "Zhenna L.",
        "operator_check": "Ben K.", "waiting": [{"name": "Dan L.", "invited_by": "Ben K."}]}


class Words(unittest.TestCase):
    def test_times(self):
        self.assertEqual(E.when(SAT8), "Sat 9 Jan, 8:00am")
        self.assertEqual(E.span(SAT8, SAT8 + timedelta(hours=2)), "Sat 9 Jan, 8:00\u201310:00am")
        self.assertEqual(E.span(datetime(2027, 1, 9, 11), datetime(2027, 1, 9, 13)), "Sat 9 Jan, 11:00am\u20131:00pm")

    def test_every_kind_has_words_and_none_names_the_operator(self):
        from services.sessions.mapping import EMAIL_KINDS
        self.assertEqual(set(E.KINDS), set(EMAIL_KINDS.values()))
        groups = [{"code": "KAYAK-0110-0900-M4R", "start": datetime(2027, 1, 10, 9), "end": datetime(2027, 1, 10, 11),
                   "spot_name": "Pasir Ris Beach (Carpark E)", "kind": "recreational", "joined": 2, "maximum": 5,
                   "link": "https://x/app/?group=KAYAK-0110-0900-M4R"}]
        for kind in E.KINDS:
            m = E.render(kind, {**BASE, "groups": groups, "why": "cancelled"})
            for part in ("subject", "text", "html"):
                self.assertNotIn("PAssion", m[part], kind)
            self.assertTrue(m["text"].startswith("Hi Ann,"), kind)
            self.assertIn("WaterSports Kaki", m["html"])

    def test_are_you_going(self):
        m = E.render("are_you_going", BASE)
        self.assertEqual(m["subject"], "Are you going? Kayak, Sat 9 Jan, 8:00am")
        self.assertIn("Your kayak group at Pasir Ris Beach (Carpark E) is on Sat 9 Jan, 8:00\u201310:00am (KAYAK-0109-0800-K7P).", m["text"])
        self.assertIn("Answer by Sat 9 Jan, 5:00am. No answer counts as not going.", m["text"])
        self.assertIn("Answer now: https://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P", m["text"])
        self.assertIn("Group emails can't be turned off while you're in one", m["text"])

    def test_change_and_didnt_form_say_why(self):
        self.assertEqual(E.render("change", {**BASE, "why": "cancelled"})["subject"], "Cancelled: Sat 9 Jan, 8:00am")
        ex = {**BASE, "kind": "expedition", "route_name": "Pulau Ubin via Pulau Ketam"}
        lead = E.render("change", {**ex, "why": "lead_lost"})
        self.assertEqual(lead["subject"], "Your expedition needs a Lead: Sat 9 Jan, 8:00am")
        self.assertIn("kayak expedition (Pulau Ubin via Pulau Ketam) from Pasir Ris Beach (Carpark E)", lead["text"])
        self.assertIn("Nobody going could lead", E.render("didnt_form", {**ex, "why": "no_lead"})["text"])
        self.assertIn("Not enough people said they were going", E.render("didnt_form", {**BASE, "why": "not_enough"})["text"])

    def test_requests_and_you_are_in(self):
        m = E.render("join_request", BASE)
        self.assertEqual(m["subject"], "Someone is waiting to join your group")
        self.assertIn("Dan L. (invited by Ben K.) is waiting to join", m["text"])
        two = E.render("join_request", {**BASE, "waiting": BASE["waiting"] + [{"name": "Eve S.", "invited_by": None}]})
        self.assertEqual(two["subject"], "2 people are waiting to join your group")
        self.assertIn("Dan L. (invited by Ben K.) and Eve S. are waiting", two["text"])
        ok = E.render("join_approved", BASE)
        self.assertIn("Zhenna L. approved you", ok["text"])
        self.assertIn("On Fri 8 Jan, 8:00am we'll ask whether you're going. Answer by Sat 9 Jan, 5:00am.", ok["text"])

    def test_a_past_kaki_invitation_joins_straight_from_the_email(self):
        m = E.render("kaki_invite", {**BASE, "inviter": "Zhenna L."})
        self.assertEqual(m["subject"], "Zhenna L. invited you: Kayak, Sat 9 Jan, 8:00am")
        self.assertIn("You've paddled together before. Zhenna L. is in a kayak group at Pasir Ris Beach (Carpark E)", m["text"])
        self.assertIn("Join: https://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P&join=1", m["text"])

    def test_digest_lists_each_group_and_how_to_stop(self):
        g = {"code": "C1", "start": datetime(2027, 1, 10, 9), "end": datetime(2027, 1, 10, 11), "spot_name": "Pasir Ris",
             "kind": "recreational", "joined": 2, "maximum": 5, "link": "https://x/?group=C1"}
        m = E.render("open_to_digest", {**BASE, "groups": [g]})
        self.assertEqual(m["subject"], "1 new group you're open to")
        self.assertIn("- Sun 10 Jan, 9:00\u201311:00am · Pasir Ris · Recreational · 2 of 5 joined\n  https://x/?group=C1", m["text"])
        self.assertIn("Pause or remove it there any time.", m["text"])

    def test_html_is_escaped(self):
        m = E.render("are_you_going", {**BASE, "first_name": "<b>Ann</b>"})
        self.assertIn("Hi &lt;b&gt;Ann&lt;/b&gt;,", m["html"])


NOW = datetime(2027, 1, 8, 9, 0, tzinfo=timezone.utc)


def row(kind, **kw):
    return {"kind": kind, "email": "ann@example.com", "recipient_id": "u1", "respond_by": None,
            "dedupe_key": f"{kind}:s1:2:u1" if kind == "are_you_going" else f"{kind}:s1:u1", **kw}


class Context(unittest.TestCase):
    def test_the_sport_is_named_by_its_slug_whatever_the_activity_is_called(self):
        session = {"starts_at": datetime(2027, 1, 9, 0, tzinfo=timezone.utc), "ends_at": datetime(2027, 1, 9, 2, tzinfo=timezone.utc),
                   "kind": "recreational", "route_slug": None, "config": {}, "sport": "kayak", "sport_name": "Kayaking",
                   "spot_name": "Pasir Ris", "code": "C1", "organiser_id": "org"}
        c = O.context({"display_name": "Ann Tan"}, session, {}, app_url="https://x/app/")
        self.assertEqual((c["sport_name"], c["first_name"], c["start"], c["link"]), ("Kayak", "Ann", SAT8, "https://x/app/?group=C1"))
        self.assertTrue(E.render("are_you_going", {**c, "waiting": []})["subject"].startswith("Are you going? Kayak, Sat 9 Jan"))


class StillMakesSense(unittest.TestCase):
    S = {"stage": "open", "schedule_version": 2}

    def d(self, kind, members=None, session=S, **kw):
        return O.decide(kind, row(kind, **kw), session, members if members is not None else {"u1": {"state": "joined"}}, NOW)

    def test_sent_when_it_still_applies(self):
        self.assertTrue(self.d("are_you_going").send)
        self.assertTrue(self.d("join_request", {"u1": {"state": "joined"}, "u2": {"state": "waiting"}}).send)
        self.assertTrue(self.d("group_formed", {"u1": {"state": "going"}}).send)
        self.assertTrue(self.d("didnt_form", session={"stage": "didnt_form", "schedule_version": 2}).send)

    def test_cancelled_with_a_reason(self):
        self.assertEqual(self.d("are_you_going", email=None).reason, "no email address")
        self.assertEqual(self.d("are_you_going", respond_by=NOW - timedelta(minutes=1)).reason, "past its deadline")
        self.assertEqual(self.d("are_you_going", session={"stage": "open", "schedule_version": 3}).reason, "the session moved since")
        self.assertEqual(self.d("are_you_going", {"u1": {"state": "going"}}).reason, "already answered or not in it")
        self.assertEqual(self.d("are_you_going", session={"stage": "cancelled", "schedule_version": 2}).reason, "the session stopped")
        self.assertEqual(self.d("join_request").reason, "nobody is waiting any more")
        self.assertEqual(self.d("join_approved", {"u1": {"state": "left"}}).reason, "not in the group any more, or it stopped")
        self.assertEqual(self.d("group_formed", session=None).reason, "the session is gone")
        self.assertTrue(self.d("kaki_invite", {}).send)
        self.assertEqual(self.d("kaki_invite", {}, session={"stage": "open", "schedule_version": 2, "roster_locked_at": NOW}).reason,
                         "closed to new people")
        self.assertEqual(self.d("kaki_invite", {"u1": {"state": "joined"}}).reason, "already in it, or was")


class FakeHttp:
    def __init__(self, status=201):
        self.status, self.calls = status, []

    def post(self, url, json, headers):
        self.calls.append((url, json, headers))
        return SimpleNamespace(status_code=self.status, text="nope", json=lambda: {"messageId": "<m1>"})


class BrevoClient(unittest.TestCase):
    def test_sends_one_email(self):
        http = FakeHttp()
        b = O.Brevo("key-1", "hello@watersportskaki.sg", "WaterSports Kaki", client=http)
        self.assertEqual(b.send("ann@example.com", "Ann Tan", {"subject": "S", "html": "<p>h</p>", "text": "t"}, "are_you_going"), "<m1>")
        url, body, headers = http.calls[0]
        self.assertEqual(url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(headers["api-key"], "key-1")
        self.assertEqual(body["sender"], {"email": "hello@watersportskaki.sg", "name": "WaterSports Kaki"})
        self.assertEqual(body["to"], [{"email": "ann@example.com", "name": "Ann Tan"}])
        self.assertEqual(body["tags"], ["groups", "are_you_going"])

    def test_a_refusal_raises(self):
        with self.assertRaises(RuntimeError):
            O.Brevo("k", "a@b", "n", client=FakeHttp(400)).send("x@y", None, {"subject": "", "html": "", "text": ""}, "x")

    def test_resend_sends_one_email(self):
        http = FakeHttp(200)
        r = O.Resend("re_key", "hello@watersportskaki.sg", "WaterSports Kaki", client=http)
        r.send("ann@example.com", "Ann Tan", {"subject": "S", "html": "<p>h</p>", "text": "t"}, "are_you_going", reply_to="ben@example.com")
        url, body, headers = http.calls[0]
        self.assertEqual(url, "https://api.resend.com/emails")
        self.assertEqual(headers["Authorization"], "Bearer re_key")
        self.assertEqual(body, {"from": "WaterSports Kaki <hello@watersportskaki.sg>", "to": ["ann@example.com"], "subject": "S",
                                "html": "<p>h</p>", "text": "t", "tags": [{"name": "kind", "value": "are_you_going"}],
                                "reply_to": "ben@example.com"})
        with self.assertRaises(RuntimeError):
            O.Resend("k", "a@b", "n", client=FakeHttp(422)).send("x@y", None, {"subject": "", "html": "", "text": ""}, "x")

    def test_resend_is_chosen_first(self):
        s = lambda **kw: SimpleNamespace(**{"RESEND_API_KEY": "", "BREVO_API_KEY": "", "WSK_EMAIL_MODE": "send",
                                            "WSK_EMAIL_FROM": "hello@watersportskaki.sg", "WSK_EMAIL_FROM_NAME": "WSK", **kw})
        self.assertIsInstance(W.sender_from_settings(s(RESEND_API_KEY="re", BREVO_API_KEY="b")), O.Resend)
        self.assertIsInstance(W.sender_from_settings(s(BREVO_API_KEY="b")), O.Brevo)
        self.assertIsNone(W.sender_from_settings(s()))
        self.assertIsNone(W.sender_from_settings(s(RESEND_API_KEY="re", WSK_EMAIL_MODE="log")))

    def test_no_key_or_log_mode_means_no_sender(self):
        self.assertIsNone(W.sender_from_settings(SimpleNamespace(RESEND_API_KEY="", BREVO_API_KEY="", WSK_EMAIL_MODE="send")))
        self.assertIsNone(W.sender_from_settings(SimpleNamespace(BREVO_API_KEY="k", WSK_EMAIL_MODE="log")))


class Digest(unittest.TestCase):
    def test_the_window_is_6pm_to_6pm_singapore_time(self):
        since, until = W.digest_window(date(2027, 1, 8))
        self.assertEqual((since, until), (datetime(2027, 1, 7, 10, tzinfo=timezone.utc), datetime(2027, 1, 8, 10, tzinfo=timezone.utc)))

    def test_matching_follows_the_engine(self):
        sat = datetime(2027, 1, 9, 0, tzinfo=timezone.utc)          # Sat 8am Singapore
        wed = datetime(2027, 1, 6, 0, tzinfo=timezone.utc)          # Wed 8am
        offered = [dict(id="s1", code="SAT", starts_at=sat, women_only=False, organiser_id="org", sport="kayak", spot="pr"),
                   dict(id="s2", code="WED", starts_at=wed, women_only=False, organiser_id="org", sport="kayak", spot="pr"),
                   dict(id="s3", code="WO", starts_at=sat, women_only=True, organiser_id="fay", sport="kayak", spot="pr"),
                   dict(id="s4", code="BED", starts_at=sat, women_only=False, organiser_id="org", sport="kayak", spot="bedok")]
        weekend = lambda u, g=None: {"user_id": u, "sport": "kayak", "spot": "pr", "time_slot": "weekends:am,pm", "is_active": True, "gender": g}
        interests = [weekend("ann", "woman"), weekend("ben", "man"), weekend("cat"), weekend("org"), weekend("dan")]
        out = W.matches(offered, interests, members={("s1", "cat")}, blocks={("dan", "org")})
        self.assertEqual(out, {"ann": ["SAT", "WO"], "ben": ["SAT"]})   # cat's in it, org's own, dan blocked the organiser


class Worker(unittest.TestCase):
    def test_the_digest_runs_once_a_day_from_6pm(self):
        calls = []
        orig = W.queue_digest
        W.queue_digest = lambda db, today, now: calls.append(today) or 1
        try:
            class Ctx:
                def __enter__(self): return None
                def __exit__(self, *a): return False
            w = W.GroupsWorker(get_session=Ctx, sender=None, app_url="x")
            self.assertIsNone(w._digest(datetime(2027, 1, 8, 9, 59, tzinfo=timezone.utc)))    # 5:59pm
            self.assertEqual(w._digest(datetime(2027, 1, 8, 10, 0, tzinfo=timezone.utc)), 1)  # 6pm
            self.assertIsNone(w._digest(datetime(2027, 1, 8, 12, 0, tzinfo=timezone.utc)))    # done today
            self.assertEqual(calls, [date(2027, 1, 8)])
            self.assertIsNone(w._emails(datetime(2027, 1, 8, 12, 0, tzinfo=timezone.utc)))    # no key: the queue waits
        finally:
            W.queue_digest = orig

    def test_a_failing_step_never_stops_the_others(self):
        w = W.GroupsWorker(get_session=None, sender=None, app_url="x", clock=lambda: datetime(2027, 1, 8, 1, tzinfo=timezone.utc))
        out = w.run_once()
        self.assertEqual(out["clock"], "failed")
        self.assertIsNone(out["digest"])


if __name__ == "__main__":
    unittest.main()


class Why(unittest.TestCase):
    def test_change_and_didnt_form_carry_the_reason(self):
        from services.sessions import mapping
        from services.sessions.engine import World
        w = World()
        for n in ("org", "ann"):
            w.person(n)
        s = w.create(datetime(2027, 1, 6, 9), "org", start=SAT8)
        s.id = "s1"
        s.act(datetime(2027, 1, 6, 10), "ann", "join", sit_on_top_ok=True)
        s.act(datetime(2027, 1, 8, 9), "ann", "going")                  # locks the roster
        before = mapping.snapshot(s)
        s.act(datetime(2027, 1, 8, 10), "org", "cancel")
        ch = mapping.changes(s, before, datetime(2027, 1, 8, 10))
        self.assertEqual([(e["kind"], e["payload"]["why"]) for e in ch["emails"]], [("change", "cancelled")])
