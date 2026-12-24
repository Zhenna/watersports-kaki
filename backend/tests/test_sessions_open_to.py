"""Open to: the stored days and parts of the day, and matching through the engine."""
import unittest
from datetime import datetime

from services.sessions import open_to as O
from services.sessions.engine import World


class Slots(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(O.slot("weekends", ["pm", "am"]), "weekends:am,pm")
        self.assertEqual(O.parse("weekends:am,pm"), ("weekends", ("am", "pm")))
        self.assertEqual(O.parse("weekdays:pm"), ("weekdays", ("pm",)))
        self.assertLessEqual(len(O.slot("weekdays", ["am", "pm"])), 30, "fits intents.time_slot")

    def test_refusals(self):
        for days, parts in (("sometimes", ["am"]), ("any", []), ("any", ["evening"])):
            with self.assertRaises(O.OpenToError):
                O.slot(days, parts)

    def test_unreadable_counts_as_any_time(self):
        self.assertEqual(O.parse(None), ("any", ("am", "pm")))
        self.assertEqual(O.parse("garbage"), ("any", ("am", "pm")))

    def test_view_and_engine_agree(self):
        row = {"id": "x1", "sport": "kayak", "spot": "pasir-ris", "time_slot": "weekends:am", "is_active": True}
        self.assertEqual(O.view(row), {"id": "x1", "sport": "kayak", "spot": "pasir-ris", "days": "weekends",
                                       "parts": ["am"], "active": True})
        w = World(); w.person("org"); w.person("ann")
        w.open_to.append(O.to_engine("ann", row))
        sat8 = w.create(datetime(2027, 1, 6, 9), "org", spot="pasir-ris", start=datetime(2027, 1, 9, 8))
        sat14 = w.create(datetime(2027, 1, 6, 9), "org", spot="pasir-ris", start=datetime(2027, 1, 9, 14))
        mon8 = w.create(datetime(2027, 1, 6, 9), "org", spot="pasir-ris", start=datetime(2027, 1, 11, 8))
        lines = [t for _, t in w.log if "open-to" in t]
        self.assertEqual(lines, [f"{sat8.code} fits ann's open-to → today's email"])
        paused = dict(row, is_active=False)
        self.assertTrue(O.to_engine("ann", paused).paused)


if __name__ == "__main__":
    unittest.main()
