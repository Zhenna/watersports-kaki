"""Group chat rules. No database."""
import unittest
from datetime import datetime, time, timedelta

from services.sessions import chat
from services.sessions.engine import World

SAT10 = datetime(2027, 1, 2, 10)


class Chat(unittest.TestCase):
    def setUp(self):
        w = World()
        for n in ("zhenna", "mei", "ben"):
            w.person(n, "woman", None, n.title() + " Tan")
        self.now = SAT10 - timedelta(days=2)
        self.s = w.create(self.now, "zhenna", start=SAT10)
        self.s.act(self.now, "mei", "join", sit_on_top_ok=True)

    def test_members_only_until_7_days_after_the_end(self):
        self.assertTrue(chat.may_use(self.s, "zhenna", self.now))
        self.assertTrue(chat.may_use(self.s, "mei", self.now))
        self.assertFalse(chat.may_use(self.s, "ben", self.now))
        self.assertEqual(chat.closes(self.s), self.s.end + timedelta(days=7))
        self.assertTrue(chat.may_use(self.s, "mei", self.s.end + timedelta(days=6, hours=23)))
        self.assertFalse(chat.may_use(self.s, "mei", self.s.end + timedelta(days=7)))
        self.s.act(self.now, "mei", "leave")
        self.assertFalse(chat.may_use(self.s, "mei", self.now))

    def test_messages_are_tidied_and_limited(self):
        self.assertEqual(chat.clean("  hi   all \n\n\n\n see   you "), "hi all\n\nsee you")
        for bad in ("", "   \n ", "x" * 501):
            with self.assertRaises(chat.ChatProblem):
                chat.clean(bad)
        self.assertEqual(len(chat.clean("x" * 500)), 500)

    def test_the_moved_line(self):
        line = chat.moved_line(self.s)
        self.assertTrue(line.startswith("\U0001f551 The organiser moved this group to Sat 2 Jan, 10:00am"))
        self.assertIn(f"New code {self.s.code}; old links still work.", line)

    def test_the_day_plan_line(self):
        self.assertEqual(chat.plan_line({"operator_name": "PAssion WaVe", "meet_at": "Carpark E", "meet_time": time(9, 45)}),
                         "Day plan posted \u00b7 PAssion WaVe, Carpark E, 9:45am")
        self.assertEqual(chat.plan_line({"operator_name": "B", "meet_time": time(14, 0)}), "Day plan posted \u00b7 B, 2pm")


if __name__ == "__main__":
    unittest.main()
