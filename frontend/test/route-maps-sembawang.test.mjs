import test from "node:test";
import assert from "node:assert/strict";
import { ROUTE_MAPS, bearing, orient, pointInPolygon, routePaths } from "../route-maps.js";

// The Sembawang launch's sea bearing (migrations a9d3c7e1b524 and b6e2d8f4a173).
const SEA = 33;
const SLUGS = ["sembawang-round-pulau-seletar", "sembawang-sungei-khatib-bongsu"];
// The lettered points each route shows, matching the legs in migration b6e2d8f4a173 (the loop has no legs, so only its launch).
const LETTERS = { "sembawang-round-pulau-seletar": ["A"], "sembawang-sungei-khatib-bongsu": ["A", "B"] };
// The true bearings of the legs in that migration, from the stops' coordinates.
const HEADINGS = { "sembawang-sungei-khatib-bongsu": [["A", "B", 152], ["B", "A", 332]] };

const gap = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
const visible = (o) => Object.keys(o.points).filter((k) => !k.startsWith("_"));

test("both Sembawang routes have a picture", () => {
  for (const slug of SLUGS) assert.ok(ROUTE_MAPS[slug], slug);
});

test("each picture shows the lettered points its legs use, and no others", () => {
  for (const slug of SLUGS) assert.deepEqual(visible(ROUTE_MAPS[slug]).sort(), LETTERS[slug], slug);
});

test("every leg joins points that exist, and every point is on some leg", () => {
  for (const slug of SLUGS) {
    const art = ROUTE_MAPS[slug];
    const used = new Set();
    for (const l of art.legs) {
      assert.ok(art.points[l.from] && art.points[l.to], `${slug} ${l.from}->${l.to}`);
      assert.ok(l.c1 && l.c2, `${slug} ${l.from}->${l.to} has no curve`);
      used.add(l.from); used.add(l.to);
    }
    for (const k of Object.keys(art.points)) assert.ok(used.has(k), `${slug}: ${k} is on no leg`);
  }
});

test("each route starts and ends at the launch, as one connected line", () => {
  for (const slug of SLUGS) {
    const art = ROUTE_MAPS[slug];
    assert.equal(art.legs[0].from, "A", slug);
    assert.equal(art.legs[art.legs.length - 1].to, "A", slug);
    for (let i = 1; i < art.legs.length; i++) assert.equal(art.legs[i].from, art.legs[i - 1].to, `${slug} leg ${i}`);
    assert.equal(routePaths(orient(art, SEA)).length, art.legs.length, slug);
  }
});

test("the route's waypoints are on the water, not on the coast or the island", () => {
  for (const slug of SLUGS) {
    const art = ROUTE_MAPS[slug];
    for (const [k, p] of Object.entries(art.points)) {
      if (k === "A") continue;                      // the launch sits on the shore line
      for (const l of art.land) assert.ok(!pointInPolygon(l.points, p[0], p[1]), `${slug} ${k} is on the ${l.kind}`);
    }
  }
});

test("turned to the sea bearing, the islands, points and names stay inside the frame, at full size", () => {
  for (const slug of SLUGS) {
    const o = orient(ROUTE_MAPS[slug], SEA);
    const [w, h] = o.viewBox;
    const inside = ([x, y]) => x >= 0 && x <= w && y >= 0 && y <= h;
    for (const l of o.land) if (l.kind === "island") for (const p of l.points) assert.ok(inside(p), `${slug} island ${p}`);
    for (const [k, p] of Object.entries(o.points)) assert.ok(inside(p), `${slug} point ${k}`);
    for (const t of o.labels) assert.ok(inside([t.x, t.y]), `${slug} label ${t.text}`);
    assert.equal(o.scale, 1, `${slug} had to be shrunk to fit`);
  }
});

test("the picture's launch-to-stop directions agree with the leg headings in the data", () => {
  for (const slug of Object.keys(HEADINGS)) {
    const o = orient(ROUTE_MAPS[slug], SEA);
    for (const [from, to, want] of HEADINGS[slug]) {
      const got = bearing(o.points[from], o.points[to]);
      assert.ok(gap(got, want) <= 3, `${slug} ${from}->${to}: picture ${got.toFixed(1)}, data ${want}`);
    }
  }
});

test("turned, Pulau Seletar lies south-east of the launch, as on a map", () => {
  for (const slug of SLUGS) {
    const o = orient(ROUTE_MAPS[slug], SEA);
    const isl = o.land.find((l) => l.kind === "island").points;
    const c = [isl.reduce((s, p) => s + p[0], 0) / isl.length, isl.reduce((s, p) => s + p[1], 0) / isl.length];
    assert.ok(gap(bearing(o.points.A, c), 133) <= 8, `${slug}: ${bearing(o.points.A, c).toFixed(1)}`);
  }
});

test("the alt text and the names are well formed", () => {
  for (const slug of SLUGS) {
    const art = ROUTE_MAPS[slug];
    assert.match(art.alt, /^Conceptual route map, not to scale:/);
    for (const [text] of art.labels) assert.ok(text.trim() === text && text.length > 0 && text.length <= 20, text);
  }
});

test("the Pasir Ris pictures are untouched", () => {
  for (const slug of ["pulau-ubin-via-pulau-ketam", "pasir-ris-to-changi-beach", "pasir-ris-to-punggol-jetty", "pasir-ris-round-pulau-ubin"]) {
    assert.ok(ROUTE_MAPS[slug], slug);
  }
  assert.deepEqual(Object.keys(ROUTE_MAPS["pulau-ubin-via-pulau-ketam"].points), ["A", "B", "C"]);
});
