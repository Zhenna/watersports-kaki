import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.forecast import parse_24h, today_thunder  # noqa: E402

SGT = timezone(timedelta(hours=8))
ISSUED = "2026-11-16T05:00:00+08:00"
NOW = datetime(2026, 11, 16, 10, 0, tzinfo=SGT)


def h24(issued=ISSUED):
    def period(start, end, **regions):
        return {"timePeriod": {"start": start, "end": end, "text": "x"},
                "regions": {k: {"code": "X", "text": v} for k, v in regions.items()}}
    return parse_24h({"code": 0, "data": {"records": [{
        "updatedTimestamp": issued, "timestamp": issued,
        "general": {"forecast": {"code": "TL", "text": "Thundery Showers"},
                    "validPeriod": {"start": "2026-11-15T18:00:00+08:00", "end": "2026-11-16T18:00:00+08:00"},
                    "wind": {"speed": {"low": 10, "high": 20}, "direction": "NE"}},
        "periods": [
            period("2026-11-15T18:00:00+08:00", "2026-11-16T06:00:00+08:00", east="Fair (Night)", west="Cloudy"),
            period("2026-11-16T06:00:00+08:00", "2026-11-16T12:00:00+08:00", east="Fair (Day)", west="Cloudy"),
            period("2026-11-16T12:00:00+08:00", "2026-11-16T18:00:00+08:00", east="Thundery Showers", west="Showers"),
        ]}]}})


class TestTodayThunder(unittest.TestCase):
    def test_morning_and_afternoon_for_the_spots_region(self):
        t = today_thunder(h24(), "east", NOW)
        self.assertTrue(t["known"])
        self.assertEqual(t["slots"], [
            {"slot": "AM", "start_hour": 6, "end_hour": 12, "text": "Fair (Day)", "thundery": False},
            {"slot": "PM", "start_hour": 12, "end_hour": 18, "text": "Thundery Showers", "thundery": True}])

    def test_another_region_and_an_unknown_region(self):
        self.assertEqual(today_thunder(h24(), "west", NOW)["slots"][1]["text"], "Showers")
        self.assertEqual([s["text"] for s in today_thunder(h24(), None, NOW)["slots"]], ["Thundery Showers"] * 2)
        self.assertEqual([s["text"] for s in today_thunder(h24(), "nowhere", NOW)["slots"]], ["Thundery Showers"] * 2)

    def test_the_night_period_is_not_a_slot(self):
        self.assertEqual([s["slot"] for s in today_thunder(h24(), "east", NOW)["slots"]], ["AM", "PM"])

    def test_no_forecast_or_an_old_one_is_unknown_not_fair(self):
        self.assertEqual(today_thunder(None, "east", NOW), {"known": False, "region": "east", "slots": []})
        old = h24(issued="2026-11-15T22:00:00+08:00")                       # 12 hours old
        self.assertEqual(today_thunder(old, "east", NOW), {"known": False, "region": "east", "slots": []})

    def test_the_edge_of_the_six_hour_limit(self):
        self.assertTrue(today_thunder(h24(), "east", datetime(2026, 11, 16, 11, 0, tzinfo=SGT))["known"])        # exactly 6 h
        self.assertFalse(today_thunder(h24(), "east", datetime(2026, 11, 16, 11, 1, tzinfo=SGT))["known"])

    def test_a_forecast_with_nothing_for_today_is_unknown(self):
        t = today_thunder(h24(issued="2026-11-17T05:00:00+08:00"), "east", datetime(2026, 11, 17, 10, 0, tzinfo=SGT))
        self.assertEqual((t["known"], t["slots"]), (False, []))


if __name__ == "__main__":
    unittest.main()
