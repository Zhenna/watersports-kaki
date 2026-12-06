import test from "node:test";
import assert from "node:assert/strict";
import { stationLine, buildView, degreesToCardinal } from "../lib.js";

const reading = (over = {}) => ({
  station_id: "S910", station_name: "East Coast Park Area G", distance_km: 4.7, selection: "nearest",
  kmh: 3.1, knots: 1.7, direction_deg: 128, ...over,
});

test("a named station shows its id after the name, then the distance and the reading", () => {
  const card = degreesToCardinal(128);
  assert.equal(stationLine(reading()), `East Coast Park Area G (S910), 4.7 km away: 1.7 kn (3.1 km/h), from ${card}`);
});

test("other stations get their id too", () => {
  assert.match(stationLine(reading({ station_id: "S43", station_name: "Kim Chuan Road", distance_km: 5.1 })), /^Kim Chuan Road \(S43\), 5\.1 km away: /);
});

test("a station whose name is just its id shows the id once", () => {
  const line = stationLine(reading({ station_id: "S199", station_name: "S199", distance_km: 7.1 }));
  assert.match(line, /^S199, 7\.1 km away: /);
  assert.doesNotMatch(line, /S199 \(S199\)/);
});

test("a station with no name shows its id, and with neither it shows Station", () => {
  assert.match(stationLine(reading({ station_name: null })), /^S910, 4\.7 km away: /);
  assert.match(stationLine(reading({ station_name: "" })), /^S910, /);
  assert.match(stationLine(reading({ station_id: null, station_name: null })), /^Station, /);
});

test("a name with no id shows the name only, with no empty brackets", () => {
  for (const id of [null, undefined, ""]) {
    const line = stationLine(reading({ station_id: id }));
    assert.match(line, /^East Coast Park Area G, 4\.7 km away: /);
    assert.doesNotMatch(line, /\(\)|undefined|null/);
  }
});

test("the distance, the direction and the mapped note are each left out when unknown", () => {
  assert.doesNotMatch(stationLine(reading({ distance_km: null })), /km away/);
  assert.doesNotMatch(stationLine(reading({ direction_deg: null })), /from /);
  assert.doesNotMatch(stationLine(reading()), /mapped to this spot/);
  assert.match(stationLine(reading({ selection: "mapped" })), /, mapped to this spot$/);
});

test("the reading still shows knots first, then km/h to one decimal", () => {
  assert.match(stationLine(reading({ knots: 5.94, kmh: 11 })), /: 5\.9 kn \(11\.0 km\/h\)/);
});

test("the page's Sources list carries the ids, for every station", () => {
  const payload = { spot: { name: "East Coast" }, level: "beginner", generated_at: "2026-12-06T12:00:00+08:00",
    observations: { wind: {
      kmh: 3.1, knots: 1.7, kmh_min: 3.1, kmh_max: 10.9, knots_min: 1.7, knots_max: 5.9, from_deg: 128,
      readings: [
        reading(),
        reading({ station_id: "S43", station_name: "Kim Chuan Road", distance_km: 5.1, kmh: 10.9, knots: 5.9, direction_deg: 210 }),
        reading({ station_id: "S108", station_name: "Marina Barrage", distance_km: 5.4, kmh: 3.9, knots: 2.1, direction_deg: 123 }),
      ],
      observed_at: "2026-12-06T12:00:00+08:00", age_min: 2, stale: false, note: null,
    }, lightning: null }, guidance: {}, sources: [], disclaimer: "x" };
  const stations = buildView(payload).wind.stations;
  assert.equal(stations.length, 3);
  assert.match(stations[0], /^East Coast Park Area G \(S910\)/);
  assert.match(stations[1], /^Kim Chuan Road \(S43\)/);
  assert.match(stations[2], /^Marina Barrage \(S108\)/);
});

test("the note sentence is untouched, so it still lists names only", () => {
  const view = buildView({ spot: { name: "x" }, level: "beginner", observations: { wind: {
    kmh: 3, knots: 1.6, readings: [reading()], observed_at: "2026-12-06T12:00:00+08:00", age_min: 1, stale: false,
    note: "Wind readings come from 3 nearby stations (East Coast Park Area G, Kim Chuan Road, Marina Barrage).",
  }, lightning: null }, guidance: {}, sources: [] });
  assert.doesNotMatch(view.wind.note, /\(S\d+\)/);
});
