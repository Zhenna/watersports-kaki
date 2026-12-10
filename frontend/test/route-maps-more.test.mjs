import test from "node:test";
import assert from "node:assert/strict";
import { ROUTE_MAPS, bearing, orient, routePaths } from "../route-maps.js";

const SEA = 42;
const SLUGS = ["pasir-ris-to-changi-beach", "pasir-ris-to-punggol-jetty", "pasir-ris-round-pulau-ubin"];
// The lettered points each route shows, matching the legs in migration f4c1b7d2a986 (round Pulau Ubin has no legs, so only its launch).
const LETTERS = { "pasir-ris-to-changi-beach": ["A", "B"], "pasir-ris-to-punggol-jetty": ["A", "B", "C"], "pasir-ris-round-pulau-ubin": ["A"] };
// The true bearings of the legs in that migration, from the stops' coordinates.
const HEADINGS = { "pasir-ris-to-changi-beach": [["A", "B", 83]], "pasir-ris-to-punggol-jetty": [["A", "B", 325], ["B", "C", 309]] };

const gap = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
const visible = (o) => Object.keys(o.points).filter((k) => !k.startsWith("_"));

test("every new route has a picture", () => {
  for (const slug of SLUGS) assert.ok(ROUTE_MAPS[slug], slug);
});

test("each picture shows the lettered points its legs use, and no others", () => {
  for (const slug of SLUGS) {
    const art = ROUTE_MAPS[slug];
    assert.deepEqual(visible(art).sort(), LETTERS[slug], slug);
  }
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

test("a hidden waypoint has no circle and the route is still one connected line", () => {
  for (const slug of SLUGS) {
    const art = ROUTE_MAPS[slug];
    const o = orient(art, SEA);
    assert.equal(routePaths(o).length, art.legs.length, slug);
  }
});

test("turned to the sea bearing, the islands, points and names stay inside the frame", () => {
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

test("the first route's picture is untouched", () => {
  const art = ROUTE_MAPS["pulau-ubin-via-pulau-ketam"];
  assert.deepEqual(Object.keys(art.points), ["A", "B", "C"]);
  assert.equal(art.legs.length, 3);
});

test("the alt text and the names are well formed", () => {
  for (const slug of SLUGS) {
    const art = ROUTE_MAPS[slug];
    assert.match(art.alt, /^Conceptual route map, not to scale:/);
    for (const [text] of art.labels) assert.ok(text.trim() === text && text.length > 0 && text.length <= 20, text);
  }
});
