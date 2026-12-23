import test from "node:test";
import assert from "node:assert/strict";

import { GEO_ROUTES, demarcatedLabelAt, geoProjector, geoRouteSvg, isGeoRoute } from "../route-geo.js";
import { WATER_ZONES } from "../water-zones.js";
import { pointInPolygon, routeMapSvg } from "../route-maps.js";

const PR = WATER_ZONES["pasir-ris-beach-carpark-e"];
const LAUNCH = [1.385721, 103.944589];
const metres = (a, b) => Math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320);
const onLand = ([lat, lon]) => [...PR.land.coast, ...PR.land.islands].some((p) => pointInPolygon(p.map(([y, x]) => [x, y]), lon, lat));

class El {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this._t = ""; }
  set textContent(v) { this._t = String(v); }
  get textContent() { return this._t + this.children.map((c) => c.textContent).join(""); }
  appendChild(c) { this.children.push(c); return c; }
  setAttribute(k, v) { this.attrs[k] = v; }
}
const all = (n, f, out = []) => { if (f(n)) out.push(n); for (const c of n.children || []) all(c, f, out); return out; };
function withSvg(fn) {
  const before = globalThis.document;
  globalThis.document = { createElementNS: (_n, t) => new El(t) };
  try { return fn(); } finally { globalThis.document = before; }
}

test("the four Pasir Ris routes are drawn on the real coast; Sembawang keeps its picture", () => {
  for (const slug of ["pulau-ubin-via-pulau-ketam", "pasir-ris-round-pulau-ubin", "pasir-ris-to-changi-beach", "pasir-ris-to-punggol-jetty"]) assert.ok(isGeoRoute(slug), slug);
  assert.equal(isGeoRoute("sembawang-round-pulau-seletar"), false);
  assert.equal(isGeoRoute("constructor"), false);
});

test("every route starts and ends at the launch, keeps to the water and stays in its frame", () => {
  for (const [slug, r] of Object.entries(GEO_ROUTES)) {
    assert.equal(r.points[0][0], "A", slug);
    assert.ok(metres(r.points[0].slice(1), LAUNCH) < 120, `${slug}: A is the launch`);
    assert.ok(metres(r.line[0], r.line[r.line.length - 1]) < 1, `${slug}: back where it started`);
    for (const p of r.line) {
      assert.ok(!onLand(p), `${slug}: ${p} is on land`);
      assert.ok(p[0] < r.frame.north && p[0] > r.frame.south && p[1] > r.frame.west && p[1] < r.frame.east, `${slug}: ${p} outside the frame`);
    }
  }
});

test("each route uses the gaps: the line passes close to a gap on the way out and back", () => {
  const near = (line, g) => Math.min(...line.map((p) => metres(p, g)));
  for (const [slug, r] of Object.entries(GEO_ROUTES)) {
    assert.ok(Math.min(...PR.gaps.map((g) => near(r.line, g))) < 150, slug);
  }
});

test("the picture is north up, with the demarcated area, barrier, gaps, route and its points", () => withSvg(() => {
  const svg = routeMapSvg("pulau-ubin-via-pulau-ketam", { fromDeg: 56, knots: 6, seaDeg: 42, animate: false });
  assert.ok(svg);
  assert.match(svg.attrs["aria-label"], /north up, not for navigation/);
  const z = (k) => all(svg, (n) => n.attrs["data-z"] === k);
  assert.equal(z("demarcated").length, 1);
  assert.equal(z("gap").length, 2);
  assert.equal(z("barrier").length, 2);
  assert.equal(z("route").length, 1);
  assert.deepEqual(all(svg, (n) => n.tag === "text").map((t) => t.textContent).filter((t) => /^[A-D]$/.test(t)), ["A", "B", "C"]);
  assert.match(svg.textContent, /Demarcated area/);
  assert.match(svg.textContent, /N/);
  // the sea bearing no longer turns anything
  const again = routeMapSvg("pulau-ubin-via-pulau-ketam", { fromDeg: 56, knots: 6, animate: false });
  assert.equal(all(again, (n) => n.attrs["data-z"] === "route")[0].attrs.d, z("route")[0].attrs.d);
}));

test("north is up: a point further north is higher on the page", () => {
  const pj = geoProjector(GEO_ROUTES["pasir-ris-round-pulau-ubin"].frame);
  assert.ok(pj.at([1.42, 103.95])[1] < pj.at([1.39, 103.95])[1]);
  assert.ok(pj.at([1.40, 103.99])[0] > pj.at([1.40, 103.93])[0]);
});

test("no page, or no SVG, draws nothing", () => {
  const before = globalThis.document;
  globalThis.document = undefined;
  assert.equal(geoRouteSvg("pulau-ubin-via-pulau-ketam", {}), null);
  globalThis.document = before;
  assert.equal(geoRouteSvg("not-a-route", {}), null);
});

test("the Demarcated area label sits clear of the route points and the route line on every map", () => withSvg(() => {
  for (const slug of Object.keys(GEO_ROUTES)) {
    const svg = geoRouteSvg(slug, { fromDeg: 90, knots: 8, animate: false });
    const label = all(svg, (n) => n.tag === "text" && n.textContent === "Demarcated area")[0];
    assert.ok(label, slug);
    const lx = Number(label.attrs.x), ly = Number(label.attrs.y);
    const points = all(svg, (n) => n.tag === "circle" && n.attrs["data-z"] === "point");
    assert.ok(points.length >= 2, slug);
    for (const p of points) {
      const px = Number(p.attrs.cx), py = Number(p.attrs.cy);
      const overlaps = Math.abs(px - lx) < 48 + 10 && py > ly - 12 - 10 && py < ly + 10;
      assert.ok(!overlaps, `${slug}: label at ${lx},${ly} over a point at ${px},${py}`);
    }
    const pj = geoProjector(GEO_ROUTES[slug].frame);
    const line = GEO_ROUTES[slug].line.map((p) => pj.at(p));
    for (let i = 1; i < line.length; i++) for (let k = 0; k <= 20; k++) {
      const x = line[i - 1][0] + ((line[i][0] - line[i - 1][0]) * k) / 20, y = line[i - 1][1] + ((line[i][1] - line[i - 1][1]) * k) / 20;
      assert.ok(Math.abs(x - lx) > 48 || y < ly - 12 || y > ly + 3, `${slug}: route line through the label at ${x.toFixed(0)},${y.toFixed(0)}`);
    }
  }
}));

test("with a point in the way, the label moves along the beach; with no clear place it still shows", () => {
  const pj = { w: 400, h: 300, at: ([y, x]) => [x, y] };
  const beach = [[200, 40], [200, 120], [200, 200], [200, 280], [200, 360]];
  assert.deepEqual(demarcatedLabelAt(beach, [], pj), { x: "200.0", y: "214.0" });
  assert.deepEqual(demarcatedLabelAt(beach, [[200, 210]], pj), { x: "200.0", y: "176.0" });     // above the beach instead
  const moved = demarcatedLabelAt(beach, [[200, 210], [200, 180]], pj);                          // both ways blocked: along it
  assert.notEqual(moved.x, "200.0");
  assert.deepEqual(demarcatedLabelAt(beach, [], pj, [[150, 205], [250, 205]]), { x: "200.0", y: "176.0" });   // off the route line too
  const stuck = demarcatedLabelAt([[295, 200]], [[200, 280]], pj);
  assert.deepEqual(stuck, { x: "200.0", y: "271.0" });
});
