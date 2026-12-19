"""The thunder record, and MET Norway's hourly sky that feeds it and the page."""
import asyncio
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from services import met_hourly, outlook, thunder_record as tr
from services.conditions_service import SGT

FIX = Path(__file__).parent / "fixtures" / "met_pasir_ris.json"
UTC = timezone.utc


def met_with(skies: dict, day=datetime(2026, 12, 19, tzinfo=SGT)):
    """A small MET answer: every hour of the day, with the given symbol codes by Singapore hour."""
    series = []
    for h in range(0, 24):
        t = day.replace(hour=h).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        series.append({"time": t, "data": {"instant": {"details": {"wind_speed": 4.0, "wind_from_direction": 30}},
                                           "next_1_hours": {"summary": {"symbol_code": skies.get(h, "cloudy")}}}})
    return {"properties": {"meta": {"updated_at": "2026-12-19T00:00:00Z", "units": {"wind_speed": "m/s"}}, "timeseries": series}}


class TestSky(unittest.TestCase):
    def test_symbols(self):
        self.assertEqual(met_hourly.sky_of("rainshowersandthunder_day"), "thunder")
        self.assertEqual(met_hourly.sky_of("heavyrainandthunder"), "thunder")
        self.assertEqual(met_hourly.sky_of("lightrainshowers_night"), "showers")
        self.assertEqual(met_hourly.sky_of("rain"), "showers")
        self.assertIsNone(met_hourly.sky_of("partlycloudy_day"))
        self.assertIsNone(met_hourly.sky_of("fog"))
        self.assertIsNone(met_hourly.sky_of(None))
        self.assertIsNone(met_hourly.sky_of(42))

    def test_the_real_sample_carries_the_sky(self):
        met = met_hourly.parse_met(json.loads(FIX.read_text()))
        by_t = {p["t"]: p["sky"] for p in met["points"]}
        self.assertEqual(by_t[datetime(2026, 12, 8, 9, 0, tzinfo=UTC)], "showers")       # "rain"
        self.assertIsNone(by_t[datetime(2026, 12, 8, 8, 0, tzinfo=UTC)])               # "partlycloudy_day"
        vals = met_hourly.hourly_values(met["points"], datetime(2026, 12, 9).date())
        self.assertEqual(vals[12]["sky"], "showers")                                     # 04:00Z "heavyrain"

    def test_model_thunder_hours_from_now_on(self):
        met = met_hourly.parse_met(met_with({10: "rainshowersandthunder_day", 14: "rainshowersandthunder_day",
                                             15: "heavyrainandthunder", 17: "rainandthunder"}))
        details = met_hourly.hourly_values(met["points"], datetime(2026, 12, 19).date())
        self.assertEqual(outlook.model_thunder_hours(details, 12.2), [14, 15])         # 10 has gone, 17 is after 5pm
        self.assertEqual(outlook.model_thunder_hours(details, None), [10, 14, 15])


class TestLightningRows(unittest.TestCase):
    NOW = datetime(2026, 12, 19, 7, 5, tzinfo=UTC)
    SPOTS = [{"id": "a", "lat": 1.30, "lng": 103.93}, {"id": "b", "lat": 1.45, "lng": 103.82}]

    def test_a_quiet_check_still_marks_the_hour_as_checked(self):
        rows = tr.lightning_rows([], self.SPOTS, self.NOW)
        self.assertEqual(rows, [
            {"spot_id": "a", "hour_start": datetime(2026, 12, 19, 7, tzinfo=UTC), "polls": 1, "strikes": 0, "nearest_km": None},
            {"spot_id": "b", "hour_start": datetime(2026, 12, 19, 7, tzinfo=UTC), "polls": 1, "strikes": 0, "nearest_km": None}])

    def test_strikes_go_in_their_own_hour_and_only_near_the_spot(self):
        strikes = [{"lat": 1.31, "lng": 103.94, "time": "2026-12-19T14:58:00+08:00"},     # 06:58Z, near a
                   {"lat": 1.30, "lng": 103.93, "time": "2026-12-19T07:02:00Z"},          # near a, this hour
                   {"lat": 1.31, "lng": 103.95, "time": "garbage"}]                        # near a, counted now
        rows = {(r["spot_id"], r["hour_start"].hour): r for r in tr.lightning_rows(strikes, self.SPOTS, self.NOW)}
        self.assertEqual((rows[("a", 7)]["strikes"], rows[("a", 7)]["polls"]), (2, 1))
        self.assertEqual((rows[("a", 6)]["strikes"], rows[("a", 6)]["polls"]), (1, 0))
        self.assertEqual(rows[("a", 7)]["nearest_km"], 0.0)
        self.assertEqual((rows[("b", 7)]["strikes"], rows[("b", 7)]["polls"]), (0, 1))   # about 20 km away: outside
        self.assertNotIn(("b", 6), rows)

    def test_a_bad_strike_is_skipped(self):
        rows = tr.lightning_rows([{"lat": None, "lng": 103.9}], self.SPOTS[:1], self.NOW)
        self.assertEqual(rows[0]["strikes"], 0)


class TestForecastRows(unittest.TestCase):
    NOW = datetime(2026, 12, 19, 13, 20, tzinfo=SGT)

    def met(self):
        return met_hourly.parse_met(met_with({14: "rainshowersandthunder_day", 16: "rain"}))

    def test_leads_and_sky(self):
        nea = {"known": True, "slots": [{"start_hour": 12, "end_hour": 18, "thundery": False}]}
        rows = tr.forecast_rows("a", self.met(), self.NOW - timedelta(minutes=10), self.NOW, nea)
        got = {r["lead_hours"]: (r["target_hour"].astimezone(SGT).hour, r["sky"], r["nea_thundery"]) for r in rows}
        self.assertEqual(got[0], (13, None, False))           # this hour too, for comparing with the stations
        self.assertEqual(got[1], (14, "thunder", False))
        self.assertEqual(got[3], (16, "showers", False))
        self.assertEqual(got[6], (19, None, None))            # a night hour: NEA's half-days do not cover it
        self.assertNotIn(12, got)                             # the sample day ends at 23:00 SGT
        self.assertTrue(all(r["made_at"] == datetime(2026, 12, 19, 5, tzinfo=UTC) for r in rows))
        self.assertTrue(all(r["kn"] == round(4.0 * met_hourly.MS_TO_KN, 2) and r["from_deg"] == 30 for r in rows))

    def test_an_old_forecast_is_not_kept(self):
        self.assertEqual(tr.forecast_rows("a", self.met(), self.NOW - timedelta(hours=4), self.NOW), [])
        self.assertEqual(tr.forecast_rows("a", None, self.NOW, self.NOW), [])


class TestRecorder(unittest.TestCase):
    def test_one_tick_writes_both_and_the_forecast_once_an_hour(self):
        writes = []
        now = [datetime(2026, 12, 19, 13, 20, tzinfo=SGT)]
        raw = met_with({14: "rainshowersandthunder_day"})

        async def lightning():
            return {"strikes": [{"lat": 1.30, "lng": 103.93, "time": None}]}

        async def met(lat, lng):
            return {"raw": raw, "fetched_at": now[0]}

        async def h24():
            return None

        rec = tr.ThunderRecorder(get_lightning=lightning, get_met=met, get_24h=h24,
                                 load_spots=lambda: [{"id": "a", "lat": 1.30, "lng": 103.93, "region": "east"}],
                                 write=lambda sql, rows: writes.append((sql, rows)), clock=lambda: now[0])
        done = asyncio.run(rec.tick())
        self.assertEqual(done, {"lightning": 1, "forecasts": 4, "wind": 0})              # no station feed given
        now[0] += timedelta(minutes=10)
        self.assertEqual(asyncio.run(rec.tick()), {"lightning": 1, "forecasts": 0, "wind": 0})     # same hour: lightning only
        now[0] += timedelta(minutes=40)
        self.assertEqual(asyncio.run(rec.tick())["forecasts"], 4)                        # 14:00 on: 14, 15, 17, 20

    def test_failures_never_raise_and_never_mark_an_hour_quiet(self):
        writes = []

        async def broken():
            raise RuntimeError("down")

        rec = tr.ThunderRecorder(get_lightning=broken, get_met=lambda a, b: broken(), get_24h=broken,
                                 load_spots=lambda: [{"id": "a", "lat": 1.3, "lng": 103.9, "region": None}],
                                 write=lambda sql, rows: writes.append(rows), clock=lambda: datetime(2026, 12, 19, 5, tzinfo=UTC))
        self.assertEqual(asyncio.run(rec.tick()), {"lightning": 0, "forecasts": 0, "wind": 0})
        self.assertEqual([w for w in writes if w], [])
        self.assertIsNone(rec.last_forecast_hour)


class TestStationWind(unittest.TestCase):
    NOW = datetime(2026, 12, 19, 7, 15, tzinfo=UTC)
    WIND = {"timestamp": "2026-12-19T15:14:00+08:00", "readings": [
        {"station_id": "S107", "station_name": "East Coast Parkway", "lat": 1.3135, "lng": 103.9625, "value_kmh": 3.0},
        {"station_id": "S24", "station_name": "Changi", "lat": 1.3678, "lng": 103.9826, "value_kmh": 9.0}]}
    DIR = {"timestamp": "2026-12-19T15:14:00+08:00", "readings": [{"station_id": "S107", "lat": 1.3135, "lng": 103.9625, "degrees": 110}]}

    def test_the_card_station_in_knots(self):
        spots = [{"id": "a", "lat": 1.30, "lng": 103.93, "station_id": "S107"},
                 {"id": "b", "lat": 1.37, "lng": 103.98, "station_id": None}]
        rows = {r["spot_id"]: r for r in tr.station_rows(self.WIND, self.DIR, spots, self.NOW)}
        self.assertEqual((rows["a"]["station_id"], rows["a"]["kn"], rows["a"]["from_deg"]), ("S107", 1.62, 110))
        self.assertEqual(rows["a"]["observed_at"], datetime(2026, 12, 19, 7, 14, tzinfo=UTC))
        self.assertEqual(rows["a"]["source"], "nea_station")
        self.assertEqual(rows["b"]["station_id"], "S24")                                 # no mapped station: the nearest

    def test_no_feed_no_rows(self):
        self.assertEqual(tr.station_rows(None, None, [{"id": "a", "lat": 1.3, "lng": 103.9}], self.NOW), [])

    def test_the_tick_writes_station_wind(self):
        writes = []

        async def wind():
            return TestStationWind.WIND

        async def nothing():
            return None

        rec = tr.ThunderRecorder(get_lightning=lambda: nothing(), get_met=lambda a, b: nothing(), get_24h=nothing,
                                 get_wind=wind, get_direction=nothing,
                                 load_spots=lambda: [{"id": "a", "lat": 1.30, "lng": 103.93, "station_id": "S107"}],
                                 write=lambda sql, rows: writes.append((sql, rows)), clock=lambda: self.NOW)
        self.assertEqual(asyncio.run(rec.tick())["wind"], 1)
        self.assertTrue(any(sql is tr.WIND_SQL and rows[0]["from_deg"] is None for sql, rows in writes))


if __name__ == "__main__":
    unittest.main()
