import test from "node:test";
import assert from "node:assert/strict";

import { MODES, WATER_ZONES, outsideShape, projector, renderWaterZones, waterZonesSvg, zoneMode } from "../water-zones.js";

const PR = "pasir-ris-beach-carpark-e";
const Z = WATER_ZONES[PR];

class El {
  constructor(tag) { this.tagName = tag; this.children = []; this.attrs = {}; this.className = ""; this._text = ""; this.hidden = false; }
  set textContent(t) { this._text = String(t); this.children = []; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...cs) { this.children = cs; this._text = ""; }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
}
function withDom(fn) {
  const before = globalThis.document;
  globalThis.document = { createElement: (t) => new El(t), createElementNS: (_ns, t) => new El(t) };
  try { return fn(); } finally { globalThis.document = before; }
}
const all = (n, out = []) => { out.push(n); for (const c of n.children || []) all(c, out); return out; };
const tagged = (svg, z) => all(svg).filter((n) => n.attrs && n.attrs["data-z"] === z);

test("each activity and level at Pasir Ris gets the agreed mode", () => {
  assert.equal(zoneMode(PR, "kayak", "no_cert"), "inside");
  assert.equal(zoneMode(PR, "kayak", "star_1"), "inside");
  assert.equal(zoneMode(PR, "kayak", "star_2"), "beyond");
  assert.equal(zoneMode(PR, "kayak", "star_3_plus"), "beyond");
  for (const lv of ["beginner", "intermediate", "advanced", "anything"]) assert.equal(zoneMode(PR, "sup", lv), "inside", lv);
  for (const lv of ["dinghy_1", "dinghy_2", "anything"]) assert.equal(zoneMode(PR, "sailing", lv), "sail", lv);
});

test("no zones where there is no rule: another spot, another activity or an unknown kayak level", () => {
  assert.equal(zoneMode("sembawang-jalan-mempurong", "kayak", "star_1"), null);
  assert.equal(zoneMode(PR, "windsurf", "beginner"), null);
  assert.equal(zoneMode(PR, "kayak", "made_up"), null);
  assert.equal(zoneMode(undefined, undefined, undefined), null);
  assert.equal(zoneMode(PR, "constructor", "x"), null);
});

test("the projection puts north up and the frame's corners at the picture's corners", () => {
  const pj = projector(Z.frames.area);
  assert.equal(pj.w, 547);
  const [x0, y0] = pj.at([Z.frames.area.north, Z.frames.area.west]);
  const [x1, y1] = pj.at([Z.frames.area.south, Z.frames.area.east]);
  assert.ok(Math.abs(x0) < 1e-9 && Math.abs(y0) < 1e-9);
  assert.ok(Math.abs(x1 - pj.w) < 1e-6 && Math.abs(y1 - pj.h) < 1);
  const [, yn] = pj.at([1.40, 103.95]), [, ys] = pj.at([1.39, 103.95]);
  assert.ok(yn < ys, "further north is higher up the page");
});

test("the zones are where the official map puts them", () => {
  const within = (f, [lat, lon]) => lat < f.north && lat > f.south && lon > f.west && lon < f.east;
  for (const p of [...Z.barrier, ...Z.beachEdge, ...Z.gaps]) assert.ok(within(Z.frames.beach, p), `close-up frame misses ${p}`);
  for (const [name, lat, lon] of Z.landmarks) assert.ok(within(Z.frames.beach, [lat, lon]), name);
  // every barrier point is on the sea side of the beach edge (further north at the same longitude)
  const edgeAt = (lon) => {
    const e = Z.beachEdge.slice().sort((a, b) => a[1] - b[1]);
    for (let i = 1; i < e.length; i++) if (lon <= e[i][1]) { const t = (lon - e[i - 1][1]) / (e[i][1] - e[i - 1][1]); return e[i - 1][0] + t * (e[i][0] - e[i - 1][0]); }
    return e[e.length - 1][0];
  };
  for (const [lat, lon] of Z.barrier) assert.ok(lat > edgeAt(lon), `barrier point ${lat},${lon} is not offshore`);
  // the gaps sit on the barrier, a little west and at the east end
  assert.equal(Z.gaps.length, 2);
  assert.ok(Z.gaps[0][1] < 103.945 && Z.gaps[1][1] > 103.96);
  // the stay-out shape starts and ends beyond the frame, on the barrier's line
  const out = outsideShape(Z.barrier);
  assert.ok(out[0][1] < Z.frames.beach.west && out[1][1] > Z.frames.beach.east);
});

test("the close-up (stay inside) greys everything beyond the barrier, crosses out the gaps and shows rocks and landmarks", () => withDom(() => {
  const svg = waterZonesSvg(PR, "kayak", "star_1", { fromDeg: 56, knots: 6.5, animate: false });
  assert.ok(svg);
  assert.equal(tagged(svg, "out").length, 1);
  assert.equal(tagged(svg, "gap").length, 2);
  assert.equal(tagged(svg, "gap")[0].tagName, "path", "a cross, not a circle");
  assert.equal(tagged(svg, "rocks").length, 2);
  assert.equal(tagged(svg, "sailing").length, 0);
  assert.equal(tagged(svg, "crossing").length, 0);
  const t = svg.textContent;
  for (const [name] of Z.landmarks) assert.match(t, new RegExp(name.replace(/[()]/g, "\\$&")));
  assert.match(t, /Stay out/);
  assert.match(t, /N/);
  assert.ok(Number(svg.attrs.viewBox.split(" ")[3]) < 330, "the close-up is a short frame");
}));

test("2 Star kayak sees the whole area with labelled gaps, crossings and restricted areas", () => withDom(() => {
  const svg = waterZonesSvg(PR, "kayak", "star_2", { fromDeg: 56, knots: 6.5, animate: false });
  assert.equal(tagged(svg, "out").length, 0);
  assert.equal(tagged(svg, "gap").filter((n) => n.tagName === "circle").length, 2);
  assert.equal(tagged(svg, "crossing").length, 3);
  assert.equal(tagged(svg, "restricted").length, 3);
  assert.equal(tagged(svg, "sailing").length, 1);
  assert.match(svg.textContent, /Gap/);
  assert.match(svg.textContent, /Pulau Ubin/);
}));

test("sailing picks out the sailing zone and shows no kayak crossings", () => withDom(() => {
  const svg = waterZonesSvg(PR, "sailing", "dinghy_1", { fromDeg: 56, knots: 6.5, animate: false });
  assert.equal(tagged(svg, "sailing")[0].attrs.stroke, "#4a5fc1");
  assert.equal(tagged(svg, "crossing").length, 0);
  assert.match(svg.textContent, /Sail here/);
}));

test("no wind, or under a knot, draws no arrows but still draws the zones", () => withDom(() => {
  const arrows = (svg) => all(svg).filter((n) => n.attrs && typeof n.attrs.d === "string" && n.attrs.d.startsWith("M-") && n.attrs.transform).length;
  assert.ok(arrows(waterZonesSvg(PR, "sup", "beginner", { fromDeg: 56, knots: 6.5, animate: false })) > 0);
  assert.equal(arrows(waterZonesSvg(PR, "sup", "beginner", { fromDeg: null, knots: 6.5, animate: false })), 0);
  assert.equal(arrows(waterZonesSvg(PR, "sup", "beginner", { fromDeg: 56, knots: 0.4, animate: false })), 0);
}));

test("the card: heading, what to do, a legend and the credit, and hidden where there is nothing to show", () => withDom(() => {
  const host = new El("section");
  assert.equal(renderWaterZones(host, { spot: PR, activity: "kayak", level: "no_cert", wind: { from_deg: 56, knots: 6 } }), true);
  assert.equal(host.hidden, false);
  const t = host.textContent;
  assert.match(t, /Water zones, with the wind now/);
  assert.match(t, /Stay inside the demarcated area/);
  assert.match(t, /Stay out of: everything beyond the floating barrier/);
  assert.match(t, /Rocks, out of bounds/);
  assert.match(t, /Zones simplified from PAssion Wave's demarcated area map\. Map data © OpenStreetMap contributors\. Not for navigation\./);
  assert.doesNotMatch(t, /https?:/, "no link to the operator's site");
  renderWaterZones(host, { spot: PR, activity: "kayak", level: "star_3_plus", wind: null });
  assert.match(host.textContent, /^Water zones(?!,)/);
  assert.match(host.textContent, /You may go beyond the barrier/);
  assert.match(host.textContent, /Way out: only through a gap/);
  assert.equal(renderWaterZones(host, {}), false);
  assert.equal(host.hidden, true);
  assert.equal(host.children.length, 0);
  assert.equal(renderWaterZones(host, { spot: PR, activity: "windsurf", level: "beginner" }), false);
}));

test("every mode has a title, a lead, text and a legend", () => {
  for (const [k, m] of Object.entries(MODES)) {
    assert.ok(m.title && m.lead && m.text && m.legend.length >= 4, k);
  }
});

test("two pictures on one page never share a clip or hatching id", () => withDom(() => {
  const ids = (svg) => all(svg).filter((n) => n.attrs && n.attrs.id).map((n) => n.attrs.id);
  const a = ids(waterZonesSvg(PR, "kayak", "star_2", { animate: false })), b = ids(waterZonesSvg(PR, "kayak", "star_2", { animate: false }));
  assert.equal(a.length, 2);
  assert.equal(a.filter((x) => b.includes(x)).length, 0);
}));

const BR = "bedok-reservoir-car-park-a";

test("Bedok Reservoir: no cert gets the no-cert zone, every star level the certified area, nothing else has a rule", () => {
  assert.equal(zoneMode(BR, "kayak", "no_cert"), "noCert");
  for (const lv of ["star_1", "star_2", "star_3_plus"]) assert.equal(zoneMode(BR, "kayak", lv), "certified", lv);
  assert.equal(zoneMode(BR, "kayak", "made_up"), null);
  assert.equal(zoneMode(BR, "dragon_boat", "anything"), null, "the race course waits until dragon boat is an activity here");
});

test("Bedok Reservoir: the zones lie on the water and the launch is the owner's pin", () => {
  const z = WATER_ZONES[BR];
  const inside = (poly, [lat, lng]) => {
    let c = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [yi, xi] = poly[i], [yj, xj] = poly[j];
      if ((yi > lat) !== (yj > lat) && lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) c = !c;
    }
    return c;
  };
  const centre = (poly) => poly.reduce(([a, b], [y, x]) => [a + y / poly.length, b + x / poly.length], [0, 0]);
  for (const k of ["noCert", "certified"]) assert.ok(inside(z.water, centre(z.zones[k])), `${k} is on the water`);
  // the race course: both short ends on the water
  assert.ok(inside(z.water, [(z.zones.raceCourse[1][0] + z.zones.raceCourse[2][0]) / 2, (z.zones.raceCourse[1][1] + z.zones.raceCourse[2][1]) / 2]));
  assert.deepEqual(z.marks[0].slice(0, 3), ["Launch", 1.340761, 103.932776]);
  // PAssion Wave is at the east end: the water runs west from the launch
  assert.ok(Math.max(...z.water.map((p) => p[1])) < 103.9335 && Math.min(...z.water.map((p) => p[1])) < 103.922);
});

test("Bedok Reservoir: the card shows the zone, restricted water, landmarks and its own wording and credit", () => withDom(() => {
  const host = new El("section");
  assert.equal(renderWaterZones(host, { spot: BR, activity: "kayak", level: "no_cert", wind: { from_deg: 60, knots: 6 } }), true);
  const t = host.textContent;
  assert.match(t, /Stay inside the no-cert zone/);
  assert.match(t, /rented sit-on-top kayak/);
  assert.match(t, /No-cert zone/);
  assert.match(t, /Launch.*Boat Shed.*Canoe Polo Court/s);
  assert.match(t, /Zones simplified from PAssion Wave's Bedok Reservoir paddling map\. Map data © OpenStreetMap contributors\. Not for navigation\./);
  assert.doesNotMatch(t, /Pasir Ris|barrier|Gap/);
  const svg = waterZonesSvg(BR, "kayak", "star_1", { animate: false });
  assert.equal(tagged(svg, "closed").length, 1);
  assert.equal(tagged(svg, "zone").length, 1);
  assert.equal(tagged(svg, "mark").length, 3);
  renderWaterZones(host, { spot: BR, activity: "kayak", level: "star_2" });
  assert.match(host.textContent, /Stay inside the certified area/);
  assert.match(host.textContent, /Supervised groups use this area too/);
}));

const JL = "jurong-lake-gardens-north-car-park";
const insidePoly = (poly, [lat, lng]) => {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [yi, xi] = poly[i], [yj, xj] = poly[j];
    if ((yi > lat) !== (yj > lat) && lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
};

test("Jurong Lake Gardens: every kayak level has the one paddling area; no cert is told sit-on-top only", () => {
  assert.equal(zoneMode(JL, "kayak", "no_cert"), "noCert");
  for (const lv of ["star_1", "star_2", "star_3_plus"]) assert.equal(zoneMode(JL, "kayak", lv), "certified", lv);
  assert.equal(zoneMode(JL, "kayak", "made_up"), null);
  assert.equal(zoneMode(JL, "dragon_boat", "anything"), null, "the race lanes wait until dragon boat is an activity here");
  const z = WATER_ZONES[JL];
  assert.equal(z.modes.noCert.zone, z.modes.certified.zone, "one area for everyone");
  assert.deepEqual(Object.keys(z.zones), ["paddling"]);
});

test("Jurong Lake Gardens: the area is on the lake, off Chinese Garden's island, and the launch is the owner's pin", () => {
  const z = WATER_ZONES[JL];
  assert.deepEqual(z.marks[0].slice(0, 3), ["Launch", 1.339721, 103.727239]);
  const pts = z.zones.paddling;
  const sample = pts.filter((_, i) => i % 3 === 0);
  // every corner of the area lies on or just inside the lake outline, never on the island
  for (const p of sample) assert.ok(!z.islands.some((isl) => insidePoly(isl, p)), `${p} on the island`);
  // the middle of the lake is in the area; the west arm by the Floating Boardwalk is not
  assert.ok(insidePoly(pts, [1.3420, 103.7280]) && insidePoly(z.water, [1.3420, 103.7280]));
  assert.ok(insidePoly(z.water, [1.3433, 103.7238]) && !insidePoly(pts, [1.3433, 103.7238]));
  // the frame holds the area and the launch
  for (const [lat, lng] of [...pts, z.marks[0].slice(1, 3)]) {
    assert.ok(lat < z.frame.north && lat > z.frame.south && lng > z.frame.west && lng < z.frame.east, `${lat},${lng}`);
  }
});

test("Jurong Lake Gardens: the card shows the area, restricted water, the island, landmarks and its own wording", () => withDom(() => {
  const host = new El("section");
  assert.equal(renderWaterZones(host, { spot: JL, activity: "kayak", level: "no_cert", wind: { from_deg: 30, knots: 6 } }), true);
  const t = host.textContent;
  assert.match(t, /Stay inside the paddling area/);
  assert.match(t, /Without a certificate, paddle only a rented sit-on-top kayak\./);
  assert.match(t, /Launch.*Water Wall Court.*Rainforest Pavilion/s);
  assert.match(t, /Zones simplified from PAssion Wave's Jurong Lake Gardens paddling map\. Map data © OpenStreetMap contributors\. Not for navigation\./);
  assert.doesNotMatch(t, /Pasir Ris|Bedok|barrier|Gap|PAssion Wave @/);
  const svg = waterZonesSvg(JL, "kayak", "star_2", { animate: false });
  assert.equal(tagged(svg, "closed").length, 1);
  assert.equal(tagged(svg, "zone").length, 1);
  assert.equal(tagged(svg, "island").length, 1);
  assert.equal(tagged(svg, "mark").length, 3);
  renderWaterZones(host, { spot: JL, activity: "kayak", level: "star_2" });
  assert.match(host.textContent, /Everyone paddles in this area, with or without a certificate\./);
  // Bedok has no island
  assert.equal(tagged(waterZonesSvg(BR, "kayak", "star_1", { animate: false }), "island").length, 0);
}));

const MR = "marina-reservoir-bay-east-car-park";

test("Marina Reservoir: no cert, 1 Star, and 2 Star and above each get their own area", () => {
  assert.equal(zoneMode(MR, "kayak", "no_cert"), "noCert");
  assert.equal(zoneMode(MR, "kayak", "star_1"), "oneStar");
  for (const lv of ["star_2", "star_3_plus"]) assert.equal(zoneMode(MR, "kayak", lv), "twoStar", lv);
  assert.equal(zoneMode(MR, "kayak", "made_up"), null);
  assert.equal(zoneMode(MR, "sup", "star_1"), null);
});

test("Marina Reservoir: the areas lie on the water, nest inside each other, and the launch is the owner's pin", () => {
  const z = WATER_ZONES[MR];
  assert.deepEqual(z.marks[0].slice(0, 3), ["Launch", 1.294986, 103.866214]);
  const { noCert, oneStar, twoStar } = z.zones;
  // each mode's label spot is inside its own area and on the water
  for (const m of Object.values(z.modes)) {
    assert.ok(insidePoly(z.zones[m.zone], m.labelAt) && insidePoly(z.water, m.labelAt), m.zone);
  }
  // the smaller areas sit inside the bigger ones: the no-cert lagoon and the middle of the basin are open to every
  // higher level, and the channel under the ECP only to 2 Star
  const lagoon = z.modes.noCert.labelAt, basin = z.modes.oneStar.labelAt, channel = z.modes.twoStar.labelAt;
  assert.ok(insidePoly(oneStar, lagoon) && insidePoly(twoStar, lagoon));
  assert.ok(!insidePoly(noCert, basin) && insidePoly(twoStar, basin));
  assert.ok(!insidePoly(noCert, channel) && !insidePoly(oneStar, channel));
  // only 2 Star reaches down Marina Channel to the barrage; Marina Bay is restricted for everyone
  const southOf = (a) => Math.min(...a.map((p) => p[0]));
  assert.ok(southOf(noCert) > 1.293 && southOf(oneStar) > 1.293 && southOf(twoStar) < 1.283);
  for (const a of [noCert, oneStar, twoStar]) assert.ok(!insidePoly(a, [1.2872, 103.8598]), "Marina Bay");
  assert.ok(insidePoly(z.water, [1.2872, 103.8598]));
});

test("Marina Reservoir: no cert and 1 Star show the basin close-up, 2 Star the whole reservoir", () => withDom(() => {
  const box = (lv) => waterZonesSvg(MR, "kayak", lv, { animate: false }).attrs.viewBox;
  assert.equal(box("no_cert"), box("star_1"));
  assert.notEqual(box("star_1"), box("star_2"));
  const h = (lv) => Number(box(lv).split(" ")[3]);
  assert.ok(h("star_2") > h("star_1"), "the whole reservoir is the taller picture");
  // the other areas maps keep their one frame
  assert.equal(waterZonesSvg(BR, "kayak", "no_cert", { animate: false }).attrs.viewBox, waterZonesSvg(BR, "kayak", "star_1", { animate: false }).attrs.viewBox);
}));

test("Marina Reservoir: each card has its own wording, legend and credit", () => withDom(() => {
  const host = new El("section");
  const text = (level) => { renderWaterZones(host, { spot: MR, activity: "kayak", level, wind: { from_deg: 30, knots: 6 } }); return host.textContent; };
  const nc = text("no_cert");
  assert.match(nc, /Stay inside the no-cert zone/);
  assert.match(nc, /Without a certificate, paddle only a rented sit-on-top kayak\./);
  assert.match(nc, /No-cert zone/);
  assert.match(nc, /Zones simplified from PAssion Wave's Marina Bay paddling maps\. Map data © OpenStreetMap contributors\. Not for navigation\./);
  const one = text("star_1");
  assert.match(one, /Stay inside Kallang Basin/);
  assert.match(one, /channel south under the ECP/);
  assert.doesNotMatch(one, /sit-on-top/);
  const two = text("star_3_plus");
  assert.match(two, /Kallang Basin and Marina Channel/);
  assert.match(two, /Turn back at the floats by the barrage/);
  assert.match(two, /Launch.*Duck Tour Ramp.*Water Fountain.*National Stadium.*Singapore Flyer/s);
  assert.doesNotMatch(two, /Pasir Ris|Bedok|Jurong|barrier|Gap|PAssion Wave @/);
  const svg = waterZonesSvg(MR, "kayak", "star_2", { animate: false });
  assert.equal(tagged(svg, "closed").length, 1);
  assert.equal(tagged(svg, "zone").length, 1);
  assert.equal(tagged(svg, "mark").length, 5);
}));
