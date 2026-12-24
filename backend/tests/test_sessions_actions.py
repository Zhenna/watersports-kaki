"""plan_new: a new group's size, length and level, from the operator's rule or the route. Pure."""
import unittest
from datetime import timedelta

from services.sessions.actions import MAX_SIZE, Refusal, plan_new
from services.sessions.engine import H

EXP = {"routes": [{"slug": "ubin-via-ketam", "min_paddlers": 3, "window_hours": 5, "min_level": "star_2"},
                  {"slug": "round-ubin", "min_paddlers": 3, "window_hours": 7.5, "min_level": "star_3_plus"},
                  {"slug": "odd", "min_paddlers": 1, "window_hours": 2, "min_level": "intermediate"}]}
RULE = {"min_size": 2, "max_size": 5}


class PlanNew(unittest.TestCase):
    def test_recreational_uses_the_operators_rule_and_two_hours(self):
        p = plan_new(kind="recreational", route_slug=None, maximum=5, expedition_cfg=EXP, rule=RULE)
        self.assertEqual((p["minimum"], p["maximum"], p["operator_max"], p["duration"]), (2, 5, 5, 2 * H))
        self.assertIsNone(p["level_required"])

    def test_wsk_never_goes_below_two(self):
        p = plan_new(kind="recreational", route_slug=None, maximum=4, expedition_cfg=None, rule={"min_size": 1, "max_size": 8})
        self.assertEqual(p["minimum"], 2)
        self.assertEqual(plan_new(kind="recreational", route_slug=None, maximum=4, expedition_cfg=None, rule=None)["minimum"], 2)

    def test_an_expedition_takes_its_route(self):
        p = plan_new(kind="expedition", route_slug="round-ubin", maximum=5, expedition_cfg=EXP, rule=RULE)
        self.assertEqual((p["minimum"], p["duration"], p["level_required"], p["route"]),
                         (3, timedelta(hours=7.5), "star_3_plus", "round-ubin"))

    def test_refusals(self):
        bad = [dict(kind="canoe", route_slug=None, maximum=5),
               dict(kind="recreational", route_slug=None, maximum=1),
               dict(kind="recreational", route_slug=None, maximum=MAX_SIZE + 1),
               dict(kind="recreational", route_slug="ubin-via-ketam", maximum=5),
               dict(kind="expedition", route_slug="nowhere", maximum=5),
               dict(kind="expedition", route_slug=None, maximum=5),
               dict(kind="expedition", route_slug="odd", maximum=5)]
        for kw in bad:
            with self.assertRaises(Refusal, msg=str(kw)):
                plan_new(expedition_cfg=EXP, rule=RULE, **kw)


if __name__ == "__main__":
    unittest.main()
