import test from "node:test";
import assert from "node:assert/strict";
import { REF_W, arrowField, norm, compass, vec, angularSpread, diagramState, arrowSpeedPx, arrowLengthPx, createWindDiagram, shoreState, labelCorners, directionState } from "../wind-diagram.js";

// Shape copied from a real /api/spots/<slug>/conditions response.
const wind = (over = {}) => ({
  knots: 1.9, from_deg: 35, stale: false,
  direction_station: { station_id: "S43", station_name: "Kim Chuan Road" },
  readings: [
    { station_id: "S43", direction_deg: 35 },
    { station_id: "S108", direction_deg: 296 },
    { station_id: "S06", direction_deg: 306 },
  ],
  ...over,
});

test("compass names", () => {
  assert.equal(compass(0), "N");
  assert.equal(compass(35), "NE");
  assert.equal(compass(345), "NNW");
  assert.equal(compass(359), "N");
  assert.equal(compass(-10), "N");  // 350 is within 11.25 of north
  assert.equal(compass(-30), "NNW"); // 330
});

test("norm wraps", () => {
  assert.equal(norm(360), 0);
  assert.equal(norm(-90), 270);
});

test("vec points the way a compass does", () => {
  const [x, y] = vec(90);
  assert.ok(Math.abs(x - 1) < 1e-9 && Math.abs(y) < 1e-9); // east is right
  const [nx, ny] = vec(0);
  assert.ok(Math.abs(nx) < 1e-9 && Math.abs(ny + 1) < 1e-9); // north is up
});

test("angularSpread goes the short way round", () => {
  assert.equal(angularSpread([350, 10]), 20);
  assert.equal(angularSpread([35, 296, 306]), 99); // 35 to 296 the short way
  assert.equal(angularSpread([90]), 0);
});

test("arrows travel toward from + 180", () => {
  const s = diagramState(wind());
  assert.equal(s.status, "ok");
  assert.equal(s.fromDeg, 35);
  assert.equal(s.toDeg, 215);
  assert.match(s.main, /Wind from NE \(35\u00b0\)/);
  assert.match(s.sub, /toward SW \(215\u00b0\)/);
  assert.match(s.sub, /Kim Chuan Road/);
});

test("stations that disagree are flagged", () => {
  const s = diagramState(wind());
  assert.equal(s.disagree, true);
  assert.deepEqual(s.others, [296, 306]);
  assert.match(s.sub, /different directions/);
});

test("stations that agree are not flagged", () => {
  const s = diagramState(wind({ readings: [{ station_id: "S43", direction_deg: 35 }, { station_id: "S1", direction_deg: 50 }] }));
  assert.equal(s.disagree, false);
});

test("fails closed on missing, stale or invalid readings", () => {
  for (const bad of [null, undefined, "x", {}, wind({ from_deg: null }), wind({ from_deg: NaN }), wind({ from_deg: -5 }), wind({ from_deg: 400 }), wind({ from_deg: "35" })]) {
    const s = diagramState(bad);
    assert.equal(s.status, "unavailable");
    assert.equal(s.fromDeg, undefined);
  }
  const stale = diagramState(wind({ stale: true }));
  assert.equal(stale.status, "unavailable");
  assert.match(stale.main, /out of date/);
});

test("missing or negative speed shows direction but no arrows", () => {
  for (const knots of [null, undefined, NaN, -1]) {
    assert.equal(diagramState(wind({ knots })).status, "no_speed");
  }
});

test("calm shows no arrows", () => {
  assert.equal(diagramState(wind({ knots: 0.4 })).status, "calm");
  assert.equal(diagramState(wind({ knots: 1 })).status, "ok");
});

test("360 is treated as north", () => {
  assert.equal(diagramState(wind({ from_deg: 360 })).fromDeg, 0);
});

test("speed and length scale and stay bounded", () => {
  assert.ok(arrowSpeedPx(2) < arrowSpeedPx(15));
  assert.equal(arrowSpeedPx(500), 110);
  assert.ok(arrowLengthPx(2) < arrowLengthPx(15));
  assert.equal(arrowLengthPx(500), 34);
});

test("no wording about suitability appears in any output", () => {
  const banned = /safe|good to go|no-go|go\b|recommend|ideal|dangerous/i;
  for (const w of [wind(), wind({ stale: true }), wind({ knots: 0 }), null]) {
    const s = diagramState(w);
    assert.doesNotMatch(s.main + " " + s.sub, banned);
  }
});

test("a page with no usable DOM never breaks the app", () => {
  const saved = globalThis.document;
  try {
    for (const doc of [undefined, {}, { createElementNS: () => { throw new Error("boom"); }, createElement: () => ({}) }]) {
      globalThis.document = doc;
      const d = createWindDiagram({ hidden: false });
      assert.doesNotThrow(() => d.update(wind()));
      assert.doesNotThrow(() => d.update(null));
      assert.doesNotThrow(() => d.clear());
      assert.doesNotThrow(() => d.destroy());
    }
    globalThis.document = saved;
    assert.doesNotThrow(() => createWindDiagram(undefined).update(wind()));
  } finally {
    globalThis.document = saved;
  }
});

test("a missing host is ignored", () => {
  const d = createWindDiagram(null);
  assert.doesNotThrow(() => { d.update(wind()); d.clear(); d.destroy(); });
});

// Shape copied from the API's spot.launch_point.
const lp = (over = {}) => ({
  name: "PAssion WaVe @ East Coast launch", lat: 1.311285, lng: 103.952722,
  shore_bearing_deg: 75, sea_bearing_deg: 165, note: "n", review_status: "unreviewed", ...over,
});

test("a launch point gives a shoreline, labelled draft until reviewed", () => {
  const s = shoreState(lp());
  assert.equal(s.shoreDeg, 75);
  assert.equal(s.seaDeg, 165);
  assert.equal(s.draft, true);
  assert.equal(shoreState(lp({ review_status: "reviewed" })).draft, false);
  assert.match(diagramState(wind(), lp()).sub, /Shoreline about 75\u00b0, draft\./);
  assert.doesNotMatch(diagramState(wind(), lp({ review_status: "reviewed" })).sub, /draft/);
});

test("no launch point means no shoreline and the text is unchanged", () => {
  for (const none of [undefined, null, {}, "x"]) {
    assert.equal(diagramState(wind(), none).shore, null);
  }
  assert.equal(diagramState(wind()).sub, diagramState(wind(), null).sub);
  assert.doesNotMatch(diagramState(wind()).sub, /Shoreline/);
});

test("a launch point with odd numbers is ignored, not drawn", () => {
  for (const bad of [lp({ shore_bearing_deg: null }), lp({ sea_bearing_deg: NaN }), lp({ shore_bearing_deg: 400 }),
                     lp({ sea_bearing_deg: 75 }), lp({ sea_bearing_deg: 120 }), lp({ shore_bearing_deg: "75" })]) {
    assert.equal(shoreState(bad), null);
  }
});

test("the sea may be on either side of the shore", () => {
  assert.equal(shoreState(lp({ sea_bearing_deg: 345 })).seaDeg, 345);
});

test("the shoreline shows even when the wind reading is unavailable", () => {
  const s = diagramState(null, lp());
  assert.equal(s.status, "unavailable");
  assert.equal(s.shore.shoreDeg, 75);
});

test("Land and Sea labels go in opposite corners, land on the land side", () => {
  const { land, sea } = labelCorners(165);   // sea to the south-south-east
  assert.ok(land[1] < sea[1]);               // land is higher up the panel than sea
  assert.notDeepEqual(land, sea);
  const n = labelCorners(0);                 // sea to the north: land is at the bottom
  assert.ok(n.land[1] > n.sea[1]);
});

test("shoreline wording has no suitability language", () => {
  const banned = /safe|good to go|no-go|recommend|ideal|dangerous|offshore|onshore/i;
  assert.doesNotMatch(diagramState(wind(), lp()).sub, banned);
});

const dirBlock = (over = {}) => ({ class: "cross_shore", other_classes: ["offshore"], review_status: "unreviewed", ...over });

test("the class label names the class, with draft until reviewed", () => {
  assert.deepEqual(directionState(dirBlock()), { label: "Cross-shore", differ: ["offshore"], draft: true });
  assert.equal(directionState(dirBlock({ review_status: "reviewed" })).draft, false);
  assert.equal(directionState(dirBlock({ class: "onshore", other_classes: [] })).label, "Onshore");
  assert.equal(directionState(dirBlock({ class: "offshore" })).label, "Offshore");
});

test("stations in another class are named, and agreeing stations add nothing", () => {
  const s = diagramState(wind({ from_deg: 45 }), null, dirBlock());
  assert.match(s.sub, /Other stations read as offshore\./);
  const agree = diagramState(wind({ from_deg: 45 }), null, dirBlock({ other_classes: [] }));
  assert.doesNotMatch(agree.sub, /Other stations/);
});

test("no direction block means no label and unchanged text", () => {
  for (const none of [undefined, null, {}, "x", { class: "unknown" }, { class: 5 }]) {
    assert.equal(diagramState(wind(), null, none).dir, null);
  }
  assert.equal(diagramState(wind()).sub, diagramState(wind(), null, null).sub);
});

test("unknown classes in other_classes are dropped, and the primary class is not repeated", () => {
  assert.deepEqual(directionState(dirBlock({ other_classes: ["bogus", "cross_shore", "offshore"] })).differ, ["offshore"]);
  assert.deepEqual(directionState(dirBlock({ other_classes: "offshore" })).differ, []);
});

test("the label is hidden when the wind reading is missing or stale", () => {
  assert.equal(diagramState(null, null, dirBlock()).dir, null);
  assert.equal(diagramState(wind({ stale: true }), null, dirBlock()).dir, null);
  assert.equal(diagramState(wind({ from_deg: null }), null, dirBlock()).dir, null);
});

test("the label still shows in calm wind, where the direction is real but there are no arrows", () => {
  assert.equal(diagramState(wind({ knots: 0.4 }), null, dirBlock()).dir.label, "Cross-shore");
});

test("the class label adds no advice words", () => {
  const banned = /safe|good to go|no-go|recommend|ideal|dangerous|avoid|should/i;
  for (const c of ["onshore", "cross_shore", "offshore"]) {
    const s = diagramState(wind(), lp(), dirBlock({ class: c, other_classes: ["offshore", "onshore"].filter((k) => k !== c) }));
    assert.doesNotMatch(s.sub + " " + s.dir.label, banned);
  }
});

test("offshore cautions travel with the direction card, cleaned", async () => {
  const { cleanNotes, diagramState } = await import("../wind-diagram.js");
  const ok = { severity: "caution", label: "Caution", message: "Offshore wind: returning to shore can be harder." };
  assert.deepEqual(cleanNotes([ok, null, { severity: "caution", message: "" }, { severity: "odd", message: "x" },
    { severity: "advise_against", message: "Not recommended." }]),
    [ok, { severity: "advise_against", label: "Note", message: "Not recommended." }]);
  assert.deepEqual(cleanNotes(undefined), []);
  assert.deepEqual(diagramState(null, null, null, [ok]).notes, [ok]);
  assert.deepEqual(diagramState(null, null, null).notes, []);
});

test("how crowded the arrows look does not depend on the wind's direction", () => {
  // arrows per unit of area, from the north (down the short side) and from the ENE (across the long side)
  const density = (deg) => { const f = arrowField(480, 150, deg, 6); return f.arrows.length / ((f.cycle) * (f.arrows.length / f.perLane) * f.gap); };
  const n = density(180), ene = density(246);
  assert.ok(Math.abs(n - ene) / n < 0.25, `${n} vs ${ene}`);   // was three times as crowded from the north
  const along = (deg) => { const f = arrowField(480, 150, deg, 6); return f.cycle / f.perLane; };
  assert.ok(Math.abs(along(180) - along(246)) < 25, "about the same distance between arrows along a lane");
});

test("one reading looks the same on a 480-wide card and a 547-wide map shown at the same width", () => {
  const a = arrowField(480, 150, 200, 9), b = arrowField(547, 360, 200, 9);
  for (const key of ["len", "speed", "gap", "head"]) assert.ok(Math.abs(a[key] / 480 - b[key] / 547) < 1e-12, key);
  assert.equal(REF_W, 480);
});

test("another card's picture and words can take the wind card's place, and come out again", () => {
  class E {
    constructor(t) { this.tagName = t; this.children = []; this.attrs = {}; this.style = {}; this.hidden = false; this._t = ""; this.className = ""; this.classList = { add() {} }; }
    set textContent(v) { this._t = String(v); this.children = []; }
    get textContent() { return this._t + this.children.map((c) => c.textContent).join(""); }
    appendChild(c) { this.children.push(c); return c; }
    append(...cs) { for (const c of cs) this.children.push(c); }
    replaceChildren(...cs) { this.children = cs; this._t = ""; }
    setAttribute(k, v) { this.attrs[k] = v; }
    getAttribute(k) { return this.attrs[k]; }
    addEventListener() {}
  }
  const before = { document: globalThis.document, raf: globalThis.requestAnimationFrame, caf: globalThis.cancelAnimationFrame };
  globalThis.cancelAnimationFrame = () => {};
  globalThis.document = { createElement: (t) => new E(t), createElementNS: (_n, t) => new E(t), addEventListener() {}, hidden: false };
  globalThis.requestAnimationFrame = () => 0;
  try {
    const host = new E("section");
    const d = createWindDiagram(host);
    assert.equal(d.merge([new E("div")]), false, "nothing to merge into before the card is drawn");
    assert.equal(d.update({ from_deg: 66, knots: 6, kmh: 11, stale: false, readings: [] }, null, null, []), true);
    const all = (n, out = []) => { out.push(n); for (const c of n.children || []) all(c, out); return out; };
    const arrowsNow = () => all(host).filter((n) => n.attrs && n.attrs.class === "wd-arrow").length;
    assert.ok(arrowsNow() > 0);
    const pic = new E("div"); pic.textContent = "ZONES PICTURE";
    const words = new E("p"); words.textContent = "ZONES WORDS";
    assert.equal(d.merge([pic], [words]), true);
    const [tagrow, svg, top, live, bottom] = host.children;
    assert.equal(tagrow.hidden, true);
    assert.equal(tagrow.style.display, "none");
    assert.equal(svg.style.display, "none");
    assert.equal(top.textContent, "ZONES PICTURE");
    assert.equal(bottom.textContent, "ZONES WORDS");
    assert.match(live.textContent, /Wind from ENE \(66°\)/, "the wind's own words stay");
    assert.equal(arrowsNow(), 0, "the hidden picture draws no arrows");
    assert.equal(d.merge(null), false);
    assert.equal(tagrow.hidden, false);
    assert.equal(tagrow.style.display, "");
    assert.equal(svg.style.display, "");
    assert.equal(top.children.length + bottom.children.length, 0);
    assert.ok(arrowsNow() > 0, "back to its own picture");
  } finally { globalThis.document = before.document; globalThis.requestAnimationFrame = before.raf; globalThis.cancelAnimationFrame = before.caf; }
});
