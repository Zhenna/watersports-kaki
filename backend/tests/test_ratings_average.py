import itertools
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import ratings  # noqa: E402
from services.conditions_rules import Rule  # noqa: E402

CFG = ratings.load_config()
K = ratings.KMH_PER_KN
WIND = Rule("windsurf", "beginner", "wind_speed_kmh", 8, 20, "draft-1")          # 4.3 to 10.8 kn
KAYAK = Rule("kayak", "star_1", "wind_speed_kmh", 0, 20.37, "draft-1")           # up to 11.0 kn
KAYAK_BANDS = ratings.bands_for(CFG, "kayak", "star_1")


def rate(low, high, rule=WIND, bands=None, **kw):
    return ratings.rate_slot(kmh_low=low, kmh_high=high, text="Fair", rule=rule, cfg=CFG, bands=bands, **kw)


def same(a, b):
    return (a["band"], a["reason"], a["rated"]) == (b["band"], b["reason"], b["rated"])


class TestAverageIsOptional(unittest.TestCase):
    def test_leaving_it_out_is_exactly_the_old_behaviour(self):
        """With the midpoint passed in, the answer never differs, so callers that do not pass it are untouched."""
        for low, high in itertools.product([0, 3, 8, 12, 20, 30], [0, 5, 10, 16, 20, 25, 40]):
            if high < low:
                continue
            for rule, bands in ((WIND, None), (KAYAK, KAYAK_BANDS)):
                self.assertTrue(same(rate(low, high, rule, bands), rate(low, high, rule, bands, average_kmh=(low + high) / 2)),
                                (low, high, rule.activity_slug))

    def test_the_true_average_decides_where_the_midpoint_would_mislead(self):
        # 6 to 14 km/h: the midpoint (10) is inside beginner's 8 to 20, but a calm window that only gusts to 14 is too light
        self.assertEqual(rate(6, 14)["band"], "good")
        slot = rate(6, 14, average_kmh=5)
        self.assertEqual((slot["band"], slot["reason"]), ("marginal", "Too light"))
        slot = rate(6, 14, average_kmh=21)
        self.assertEqual((slot["band"], slot["reason"]), ("marginal", "Above the upper limit"))

    def test_for_kayaking_the_average_decides_good_and_the_high_still_decides_not_suitable(self):
        self.assertEqual(rate(2, 10, KAYAK, KAYAK_BANDS)["band"], "good")                          # midpoint 6 km/h
        self.assertEqual(rate(2, 10, KAYAK, KAYAK_BANDS, average_kmh=14)["band"], "marginal")      # 7.6 kn: not below 7
        self.assertEqual(rate(2, 25, KAYAK, KAYAK_BANDS, average_kmh=3)["band"], "not_suitable")   # the high is over 11 kn

    def test_the_average_cannot_get_round_the_other_checks(self):
        self.assertFalse(rate(-1, 10, average_kmh=5)["rated"])
        self.assertFalse(rate(12, 10, average_kmh=11)["rated"])
        self.assertFalse(ratings.rate_slot(kmh_low=5, kmh_high=10, text="", rule=WIND, cfg=CFG, average_kmh=7)["rated"])
        self.assertEqual(ratings.rate_slot(kmh_low=5, kmh_high=10, text="Thundery Showers", rule=WIND, cfg=CFG,
                                           average_kmh=9)["band"], "not_suitable")

    def test_an_unusable_average_falls_back_to_the_midpoint(self):
        base = rate(6, 14)
        for bad in (None, float("nan"), float("inf"), -3, "x", True, [5]):
            self.assertTrue(same(base, rate(6, 14, average_kmh=bad)), bad)


if __name__ == "__main__":
    unittest.main()
