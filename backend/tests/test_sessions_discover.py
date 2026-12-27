"""Discover: which groups are listed and what each shows. No database."""
import unittest
from datetime import datetime, timedelta

from services.sessions import discover
from services.sessions.engine import World

SAT10 = datetime(2027, 1, 2, 10)


class Listing(unittest.TestCase):
    def setUp(self):
        w = World()
        for n, g in (("zhenna", "woman"), ("priya", "woman"), ("ken", "man"), ("ann", "woman"), ("bo", "man")):
            w.person(n, g, None, n.title() + " Tan")
        self.now = SAT10 - timedelta(days=2)
        self.a = w.create(self.now, "zhenna", start=SAT10)
        self.b = w.create(self.now, "priya", start=SAT10 + timedelta(days=1), women_only=True)
        self.c = w.create(self.now, "ken", start=SAT10 + timedelta(days=2), visibility="invite_only")
        self.d = w.create(self.now, "ann", start=SAT10 + timedelta(hours=4), maximum=2)
        self.d.act(self.now, "bo", "join", sit_on_top_ok=True)          # full
        for i, s in enumerate((self.a, self.b, self.c, self.d)):
            s.id = f"id{i}"
        self.by_id = {s.id: s for s in (self.a, self.b, self.c, self.d)}
        self.names = {"id0": {"spot_name": "Pasir Ris Beach (Carpark E)", "config": None}}

    def test_public_open_groups_soonest_first_women_only_labelled(self):
        out = discover.listing(self.by_id, self.now, self.names)
        self.assertEqual([c["code"] for c in out], [self.a.code, self.b.code])    # invite only and full aren't listed
        self.assertEqual(out[0]["spot_name"], "Pasir Ris Beach (Carpark E)")
        self.assertEqual(out[1]["spot_name"], "Pasir Ris")                          # no name row: the slug
        self.assertTrue(out[1]["women_only"])
        self.assertEqual(out[0]["started_by"], "Zhenna T.")
        for k in ("members", "totals", "day_plan", "contact"):
            self.assertNotIn(k, out[0])

    def test_started_groups_drop_off(self):
        out = discover.listing(self.by_id, SAT10 + timedelta(minutes=1), self.names)
        self.assertNotIn(self.a.code, [c["code"] for c in out])

    def test_route_name_from_the_spot_config(self):
        self.a.route = "ubin"
        names = {"id0": {"spot_name": "Pasir Ris", "config": {"expedition": {"routes": [{"slug": "ubin", "name": "Pulau Ubin"}]}}}}
        self.assertEqual(discover.card(self.a, self.now, names)["route_name"], "Pulau Ubin")


if __name__ == "__main__":
    unittest.main()
