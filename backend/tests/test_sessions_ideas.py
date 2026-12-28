"""What should we try next? No database."""
import unittest
from datetime import datetime, timedelta

from services.sessions import emails as E
from services.sessions import ideas, outbox

ROW = {"slug": "surf-desaru", "title": "Surf trip to Desaru", "emoji": "x", "sport": "surf", "spot_slug": None, "place": None,
       "when_text": "A weekend", "group_size": 4, "women_only": True, "abroad": "Malaysia", "level_tag": None}


class Ideas(unittest.TestCase):
    def test_counts_only_from_three_and_whether_groups_are_open(self):
        self.assertEqual(ideas.public(ROW, 2)["count"], 0)
        p = ideas.public(ROW, 3, mine=True)
        self.assertEqual((p["count"], p["mine"], p["groups_open"], p["women_only"], p["when"]), (3, True, False, True, "A weekend"))
        self.assertTrue(ideas.public({**ROW, "sport": "kayak"}, 0)["groups_open"])
        p = ideas.public(ROW, 1, starters=1, mine_start=True)
        self.assertEqual((p["count"], p["starters"], p["mine_start"]), (0, 1, True))        # starters show from 1

    def test_notes(self):
        self.assertEqual(ideas.clean_note("  night   paddle  "), "night paddle")
        for bad in ("", "x" * 501):
            with self.assertRaises(ideas.IdeaProblem):
                ideas.clean_note(bad)
        m = ideas.render_note({"id": 3, "kind": "organise", "idea_title": "eFoil taster", "idea_slug": "efoil-taster",
                               "idea_count": 5, "display_name": "Brenda K", "email": "b@x", "note": None})
        self.assertEqual(m["subject"], "Idea #3: Brenda K will organise eFoil taster")
        self.assertIn("People who said they'd go: 5", m["text"])
        m = ideas.render_note({"id": 4, "kind": "suggest", "display_name": "Ann", "email": "a@x", "note": "Night kayak"})
        self.assertIn("Night kayak", m["text"])

    def test_the_email_to_people_who_would_go(self):
        c = {"first_name": "Ann", "app_url": "https://x/app/", "code": "K", "start": datetime(2027, 1, 9, 8),
             "end": datetime(2027, 1, 9, 10), "spot_name": "Pasir Ris Beach", "link": "https://x/app/?group=K",
             "organiser": "Zhenna L.", "idea": "Paddle and beach clean-up", "joined": 1, "maximum": 8}
        m = E.render("idea_organised", c)
        self.assertEqual(m["subject"], "Someone's organising Paddle and beach clean-up: Sat 9 Jan, 8:00am")
        self.assertIn("Zhenna L. has started a group", m["text"])
        self.assertIn("1 of 8 places are taken", m["text"])

    def test_not_sent_to_someone_already_in_it_or_once_it_closes(self):
        row = {"email": "a@x", "recipient_id": "u1", "dedupe_key": "k"}
        now = datetime(2027, 1, 1)
        sess = {"stage": "open", "roster_locked_at": None}
        self.assertTrue(outbox.decide("idea_organised", row, sess, {}, now).send)
        self.assertFalse(outbox.decide("idea_organised", row, sess, {"u1": {"state": "joined"}}, now).send)
        self.assertFalse(outbox.decide("idea_organised", row, {**sess, "roster_locked_at": now}, {}, now).send)


if __name__ == "__main__":
    unittest.main()
