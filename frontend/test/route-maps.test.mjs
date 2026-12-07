import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

import { arrowLengthPx, arrowSpeedPx } from "../wind-diagram.js";
import { LANE_GAP, PER_LANE, ROUTE_MAPS, STILL_AT, arrowPlan, arrowPose, bearing, orient, pointInPolygon, routeMapSvg, routePaths } from "../route-maps.js";

const SLUG = "pulau-ubin-via-pulau-ketam";
const ART = ROUTE_MAPS[SLUG];
const SEA = 42;
const here = dirname(fileURLToPath(import.meta.url));
const landOf = (o) => o.land.filter((l) => l.kind === "island").concat(o.land.filter((l) => l.kind === "coast"));
const onLand = (o, [x, y]) => landOf(o).some((l) => pointInPolygon(l.points, x, y));

test("a point is inside a shape or not, including a concave one", () => {
  const sq = [[0, 0], [10, 0], [10, 10], [0, 10]];
  assert.equal(pointInPolygon(sq, 5, 5), true);
  assert.equal(pointInPolygon(sq, 11, 5), false);
  const ell = [[0, 0], [10, 0], [10, 4], [4, 4], [4, 10], [0, 10]];
  assert.equal(pointInPolygon(ell, 2, 8), true);
  assert.equal(pointInPolygon(ell, 8, 8), false);
  assert.equal(pointInPolygon([], 1, 1), false);
});

test("a bearing is a compass bearing with north up the page", () => {
  for (const [q, want] of [[[0, -1], 0], [[1, 0], 90], [[0, 1], 180], [[-1, 0], 270], [[1, -1], 45]]) assert.ok(Math.abs(bearing([0, 0], q) - want) < 1e-9, String(want));
});

test("the lane spacing and arrows per lane are the wind direction card's own", () => {
  const src = readFileSync(join(here, "..", "wind-diagram.js"), "utf8");
  const m = /const LANE_GAP = (\d+), PER_LANE = (\d+);/.exec(src);
  assert.ok(m, "wind-diagram.js no longer declares LANE_GAP and PER_LANE the way this test reads them");
  assert.deepEqual([LANE_GAP, PER_LANE], [Number(m[1]), Number(m[2])]);
});

test("the flat picture is well formed: the route points are on the water and inside the frame", () => {
  const o = orient(ART, 0);
  const [w, h] = ART.viewBox;
  for (const [k, p] of Object.entries(o.points)) {
    assert.equal(onLand(o, p), false, `${k} is on land`);
    assert.ok(p[0] > 0 && p[0] < w && p[1] > 0 && p[1] < h);
  }
  assert.deepEqual(Object.keys(o.points), ["A", "B", "C"]);
  assert.equal(o.legs.length, 3);
  assert.match(ART.alt, /not to scale/);
});

test("a bearing of nothing or of rubbish leaves the picture as drawn", () => {
  for (const bad of [0, undefined, null, NaN, Infinity, "42", {}, 360]) {
    const o = orient(ART, bad);
    assert.equal(o.turn, 0, String(bad));
    assert.deepEqual(o.points.A, ART.points.A);
    assert.deepEqual(o.land[0].points, ART.land[0].points);
  }
});

test("turned by the sea bearing, every island, point and name stays inside the frame and the margin", () => {
  const o = orient(ART, SEA);
  const [w, h] = ART.viewBox;
  assert.equal(o.turn, SEA);
  assert.ok(o.scale <= 1 && o.scale > 0.5, String(o.scale));
  const inside = (p) => p[0] >= 20 && p[0] <= w - 20 && p[1] >= 20 && p[1] <= h - 20;
  for (const l of o.land.filter((x) => x.kind === "island")) for (const p of l.points) assert.ok(inside(p), `island corner ${p}`);
  for (const [k, p] of Object.entries(o.points)) assert.ok(inside(p), k);
  for (const t of o.labels) assert.ok(t.x >= 40 && t.x <= w - 40 && t.y >= 18 && t.y <= h - 8, t.text);
  for (const [k, p] of Object.entries(o.points)) assert.equal(onLand(o, p), false, `${k} is on land once turned`);
});

test("a name placed at the very edge is kept far enough in that it is not cut off, flat or turned", () => {
  const art = { viewBox: [547, 360], land: [], points: { A: [273, 180] }, legs: [], labels: [["Left", 0, 180, 14], ["Right", 547, 180, 14], ["Top", 273, 0, 14], ["Bottom", 273, 360, 14]] };
  for (const sea of [0, 42]) {
    const labels = orient(art, sea).labels;
    for (const t of labels) assert.ok(t.x >= 40 && t.x <= 507 && t.y >= 18 && t.y <= 352, `${t.text} at ${sea}: ${t.x},${t.y}`);
  }
  const flat = orient(art, 0).labels;
  assert.deepEqual(flat.map((t) => [t.x, t.y]), [[40, 180], [507, 180], [273, 18], [273, 352]]);
});

test("turning the picture adds the sea bearing to every leg's heading, so the legs agree with the shore data", () => {
  const flat = orient(ART, 0), turned = orient(ART, SEA);
  for (const [from, to] of [["A", "B"], ["B", "C"], ["C", "A"]]) {
    const a = bearing(flat.points[from], flat.points[to]), b = bearing(turned.points[from], turned.points[to]);
    assert.ok(Math.abs(((b - a - SEA + 540) % 360) - 180) < 0.5, `${from} to ${to}: ${a.toFixed(1)} -> ${b.toFixed(1)}`);
  }
  const want = { "A-B": 322, "B-C": 107, "C-A": 174 };      // the headings the settings carry
  for (const [k, v] of Object.entries(want)) {
    const [from, to] = k.split("-");
    assert.ok(Math.abs(bearing(turned.points[from], turned.points[to]) - v) < 1, k);
  }
});

test("turned, the sea lies to the north-east and the land to the south-west, as on the Wind direction card", () => {
  const o = orient(ART, SEA);
  const coast = o.land.find((l) => l.kind === "coast").points;
  assert.equal(pointInPolygon(coast, 2, 358), true, "the south-west corner is land");
  assert.equal(pointInPolygon(coast, 545, 2), false, "the north-east corner is sea");
  const [w, h] = ART.viewBox;
  assert.equal(pointInPolygon(coast, 2, 2), false, "the north-west corner is open sea: the coast is only the strip at the south-west");
  assert.equal(pointInPolygon(coast, w - 2, h - 2), false, "and so is the south-east");
  assert.equal(pointInPolygon(coast, 120, 330), true, "the south-west strip is land");
});

test("the route is one straight leg and two curves, as numbers a page can draw", () => {
  const paths = routePaths(orient(ART, SEA));
  assert.equal(paths.length, 3);
  assert.match(paths[0], /^M[\d. ]+ L[\d. ]+$/);
  assert.match(paths[1], /^M[\d. ]+ C[\d. ]+$/);
  assert.match(paths[2], /^M[\d. ]+ C[\d. ]+$/);
  for (const p of paths) for (const n of p.match(/-?[\d.]+/g)) assert.ok(Number.isFinite(Number(n)));
});

test("the arrow pool is the card's: lanes across the wind, three to a lane, their length and speed from the card's own rules", () => {
  const plan = arrowPlan(ART, 263, 2.2);
  assert.equal(plan.len, arrowLengthPx(2.2));
  assert.equal(plan.speed, arrowSpeedPx(2.2));
  assert.equal(plan.arrows.length % PER_LANE, 0);
  assert.ok(plan.arrows.length >= 20 * PER_LANE && plan.arrows.length <= 25 * PER_LANE, String(plan.arrows.length));   // a west-bound wind over 360 px of height
  assert.ok(Math.abs(plan.arrows[PER_LANE].offset - plan.arrows[0].offset - LANE_GAP) < 1e-9);
  assert.deepEqual([plan.cx, plan.cy], [273.5, 180]);
  assert.ok(arrowPlan(ART, 263, 8).speed > arrowPlan(ART, 263, 2).speed);          // stronger wind, faster arrows
  assert.ok(arrowPlan(ART, 263, 8).len > arrowPlan(ART, 263, 2).len);              // and longer
});

test("an arrow fades in, crosses the picture along the wind and fades out, and starts again", () => {
  const plan = arrowPlan(ART, 263, 2.2);
  const a = { offset: 0, phase: 0 };
  const at = (sec) => arrowPose(plan, a, sec);
  assert.ok(at(0).opacity < 0.001);                                              // new born, invisible
  const mid = (plan.cycle / plan.speed) / 2;
  assert.ok(at(mid).opacity > 0.9);                                              // brightest half way
  assert.ok(at(plan.cycle / plan.speed).opacity < 0.001 + 0.0001);               // gone at the end, back to the start
  assert.ok(Math.abs(at(plan.cycle / plan.speed + 0.001).x - at(0.001).x) < 1e-6);
  const dx = Math.sin((263 * Math.PI) / 180);                                    // west, so x falls over time
  assert.ok(dx < 0 && at(mid + 1).x < at(mid).x);
  assert.equal(at(1).rot, 263 - 90);
});

// ---- drawing, on a page that can make SVG elements ----
class El {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.children = []; this.textContent = ""; this.isConnected = true; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  appendChild(c) { this.children.push(c); return c; }
  getClientRects() { return [1]; }
}
const walk = (n, fn) => { fn(n); for (const c of n.children) walk(c, fn); };
const all = (n, pred) => { const out = []; walk(n, (x) => { if (pred(x)) out.push(x); }); return out; };
const withPage = (extra, fn) => {
  const saved = ["document", "requestAnimationFrame", "matchMedia"].map((k) => [k, globalThis[k]]);
  globalThis.document = { createElementNS: (_ns, t) => new El(t) };
  Object.assign(globalThis, extra);
  try { return fn(); } finally { for (const [k, v] of saved) { if (v === undefined) delete globalThis[k]; else globalThis[k] = v; } }
};
const queue = () => { const q = []; return { q, raf: (fn) => { q.push(fn); return q.length; }, run: (ts) => { const f = q.splice(0); f.forEach((fn) => fn(ts)); } }; };
const arrowNodes = (svg) => all(svg, (x) => x.tag === "path" && x.attrs["vector-effect"] === "non-scaling-stroke");

test("with no page that can draw SVG, or an unknown route, there is no picture and nothing fails", () => {
  assert.equal(routeMapSvg("no-such-route", { fromDeg: 90, knots: 3 }), null);
  for (const slug of ["__proto__", "constructor", "toString", "hasOwnProperty"]) assert.equal(withPage({}, () => routeMapSvg(slug, { fromDeg: 90, knots: 3 })), null);
  const saved = globalThis.document;
  globalThis.document = { createElement: () => new El("x") };
  assert.equal(routeMapSvg(SLUG, { fromDeg: 90, knots: 3 }), null);
  globalThis.document = undefined;
  assert.equal(routeMapSvg(SLUG, { fromDeg: 90, knots: 3 }), null);
  globalThis.document = saved;
  assert.equal(withPage({}, () => { globalThis.document = { createElementNS: () => { throw new Error("no svg"); } }; return routeMapSvg(SLUG, { fromDeg: 90, knots: 3 }); }), null);
});

test("the picture has the sea, the coast, both islands, the route, the three points, the names and north", () => {
  withPage({ requestAnimationFrame: undefined }, () => {
    const svg = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2, seaDeg: SEA });
    assert.equal(svg.tag, "svg");
    assert.equal(svg.attrs.viewBox, "0 0 547 360");
    assert.equal(svg.attrs.role, "img");
    assert.match(svg.attrs["aria-label"], /not to scale/);
    assert.equal(all(svg, (x) => x.tag === "polygon").length, 3);
    assert.equal(all(svg, (x) => x.tag === "circle").length, 3);
    const texts = all(svg, (x) => x.tag === "text").map((t) => t.textContent);
    assert.deepEqual(texts.sort(), ["A", "B", "C", "N", "Pasir Ris", "Pulau Ketam", "Pulau Ubin"].sort());
    assert.equal(arrowNodes(svg).length, arrowPlan(ART, 263, 2.2).arrows.length);
  });
});

test("the turned picture really is drawn turned, and the flat one as it was", () => {
  withPage({ requestAnimationFrame: undefined }, () => {
    const pointsOf = (svg) => all(svg, (x) => x.tag === "polygon")[1].attrs.points;
    const flat = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2 }), turned = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2, seaDeg: SEA });
    assert.notEqual(pointsOf(flat), pointsOf(turned));
    assert.match(pointsOf(flat), /^55\.0,112\.0 150\.0,88\.0/);
  });
});

test("with the page not moving, the arrows are drawn once, at the moment the card holds still at", () => {
  withPage({ requestAnimationFrame: undefined }, () => {
    const svg = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2, seaDeg: SEA });
    const plan = arrowPlan(ART, 263, 2.2);
    arrowNodes(svg).forEach((n, i) => {
      const p = arrowPose(plan, plan.arrows[i], STILL_AT);
      assert.equal(n.attrs.transform, `translate(${p.x.toFixed(1)} ${p.y.toFixed(1)}) rotate(${p.rot})`);
      assert.equal(n.attrs.opacity, p.opacity.toFixed(2));
    });
  });
});

test("the arrows move: each frame puts them somewhere new, and they keep moving", () => {
  const f = queue();
  withPage({ requestAnimationFrame: f.raf, matchMedia: () => ({ matches: false }) }, () => {
    const svg = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2, seaDeg: SEA });
    const snap = () => arrowNodes(svg).map((n) => n.attrs.transform).join("|");
    const first = snap();
    f.run(0);
    const t0 = snap();
    f.run(2000);
    const t2 = snap();
    f.run(4000);
    const t4 = snap();
    assert.notEqual(first, "", "the arrows are placed before the first frame");
    assert.notEqual(t0, t2);
    assert.notEqual(t2, t4);
    assert.equal(f.q.length, 1, "it keeps asking for the next frame");
  });
});

test("a stronger wind moves them faster", () => {
  const dist = (knots) => {
    const f = queue();
    return withPage({ requestAnimationFrame: f.raf, matchMedia: () => ({ matches: false }) }, () => {
      const svg = routeMapSvg(SLUG, { fromDeg: 83, knots });
      f.run(0); f.run(1000);
      const x1 = arrowNodes(svg).map((n) => Number(/translate\(([-\d.]+)/.exec(n.attrs.transform)[1]));
      return x1;
    });
  };
  const slow = dist(2), fast = dist(9);
  assert.notDeepEqual(slow, fast);
});

test("it stops for good when the page draws something else in its place", () => {
  const f = queue();
  withPage({ requestAnimationFrame: f.raf, matchMedia: () => ({ matches: false }) }, () => {
    const svg = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2 });
    f.run(0);
    assert.equal(f.q.length, 1);
    svg.isConnected = false;
    f.run(1000);
    assert.equal(f.q.length, 0, "a replaced picture must not keep a loop running");
  });
});

test("a hidden pane costs nothing: nothing is moved while it cannot be seen, and it picks up when it can", () => {
  const f = queue();
  withPage({ requestAnimationFrame: f.raf, matchMedia: () => ({ matches: false }) }, () => {
    const svg = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2 });
    f.run(0);
    const before = arrowNodes(svg).map((n) => n.attrs.transform).join("|");
    svg.getClientRects = () => [];
    f.run(3000);
    assert.equal(arrowNodes(svg).map((n) => n.attrs.transform).join("|"), before);
    assert.equal(f.q.length, 1, "but it still waits for the pane to come back");
    svg.getClientRects = () => [1];
    f.run(4000);
    assert.notEqual(arrowNodes(svg).map((n) => n.attrs.transform).join("|"), before);
  });
});

test("a reader who asks for reduced motion, or a call that asks for no animation, gets the arrows held still", () => {
  for (const [label, extra, opts] of [["reduced motion", { matchMedia: () => ({ matches: true }) }, {}], ["animate false", { matchMedia: () => ({ matches: false }) }, { animate: false }]]) {
    const f = queue();
    withPage({ requestAnimationFrame: f.raf, ...extra }, () => {
      const svg = routeMapSvg(SLUG, { fromDeg: 83, knots: 2.2, ...opts });
      assert.equal(f.q.length, 0, label);
      assert.ok(arrowNodes(svg).length > 20 && arrowNodes(svg).every((n) => n.attrs.transform), label);
    });
  }
});

test("a calm, missing or unusable reading draws the picture with no arrows", () => {
  for (const [label, opts] of [["calm", { fromDeg: 83, knots: 0.9 }], ["no speed", { fromDeg: 83 }], ["no direction", { knots: 3 }], ["NaN direction", { fromDeg: NaN, knots: 3 }], ["text speed", { fromDeg: 83, knots: "3" }], ["nothing", undefined]]) {
    const f = queue();
    withPage({ requestAnimationFrame: f.raf }, () => {
      const svg = routeMapSvg(SLUG, opts);
      assert.equal(arrowNodes(svg).length, 0, label);
      assert.equal(f.q.length, 0, label);
      assert.equal(all(svg, (x) => x.tag === "polygon").length, 3, label);
    });
  }
  const f = queue();
  withPage({ requestAnimationFrame: f.raf }, () => assert.ok(arrowNodes(routeMapSvg(SLUG, { fromDeg: 83, knots: 1 })).length > 0));    // exactly one knot is not calm
});
