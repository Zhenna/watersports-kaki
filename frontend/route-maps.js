// Pictures of routes, drawn in code, one for each route slug. They are conceptual illustrations: not to scale, not a chart,
// and not for navigation, and the page says so beside them. A route without a picture simply has no map.
//
// THE ART IS JUST NUMBERS, so it is easy to tune. Each route's picture is drawn "flat", with the sea straight up the page
// and the coast along the bottom, in a 547 x 360 frame:
//   land    the islands and the coast, as lists of [x, y] corners
//   points  A, B and C, the launch and the two sectors
//           (a name that starts with an underscore is a hidden waypoint: it shapes the route but has no circle or letter)
//   legs    which point to which, with the two control points of the curve where it bends
//   labels  the names, as [text, x, y, size]
// The page then turns the whole picture by the route's sea_bearing_deg (the sea's compass bearing at the launch), so the
// coast and the islands sit the way the Wind direction card draws the shore. The wind arrows are always true compass
// directions. Leg headings are true bearings in the turned picture.
//
// The wind arrows are the wind direction card's arrows (wind-diagram.js): thin arrows that drift along the wind in lanes
// across the whole picture, fade in and out, and move faster and longer in a stronger wind. They use that card's own helpers
// for speed and length. They hold still when the reader asks for reduced motion, and a calm or missing reading draws none.
//
// The shapes are hand-drawn to show what a route looks like (an island, a beach, a loop), not where anything is. When the
// route is confirmed, outlines from open map data, with the licence checked, would replace them.

import { arrowLengthPx, arrowSpeedPx, norm, vec } from "./wind-diagram.js";

const SEA = "#e3f2fd", ISLAND = "#d9efd6", ISLAND_EDGE = "#7cae86", COAST = "#f6ead2";
const ROUTE = "#1565c0", ARROW = "#2a6fdb", LABEL = "#5b6b86", INK = "#0d2c5b";

// The wind direction card's own lane spacing and arrows per lane (LANE_GAP and PER_LANE in wind-diagram.js). They are not
// exported there, so they are repeated here, and a test fails if they ever stop matching.
export const LANE_GAP = 18, PER_LANE = 3;
export const STILL_AT = 0.35;      // the moment the card holds still at for reduced motion
const MARGIN = 26;                 // how far in from the frame the islands, points and names stay

export const ROUTE_MAPS = {
  "pulau-ubin-via-pulau-ketam": {
    viewBox: [547, 360],
    land: [
      { kind: "island", points: [[55, 112], [150, 88], [215, 100], [330, 95], [440, 118], [467, 143], [440, 178], [405, 177], [300, 160], [190, 190], [120, 160]] },
      { kind: "island", points: [[45, 210], [70, 196], [108, 205], [130, 228], [125, 242], [88, 244], [62, 232]] },
      // the coast reaches far past the frame on every side, so turning it never leaves a gap in a corner
      { kind: "coast", points: [[-700, 330], [0, 330], [60, 318], [140, 312], [230, 300], [300, 288], [380, 296], [470, 308], [547, 300], [1250, 300], [1250, 1000], [-700, 1000]] },
    ],
    points: { A: [290, 286], B: [92, 252], C: [198, 202] },
    legs: [{ from: "A", to: "B" }, { from: "B", to: "C", c1: [140, 252], c2: [172, 228] }, { from: "C", to: "A", c1: [270, 190], c2: [306, 236] }],
    labels: [["Pulau Ubin", 268, 136, 15], ["Pulau Ketam", 70, 292, 14], ["Pasir Ris", 180, 346, 15]],
    alt: "Conceptual route map, not to scale: a loop from the Pasir Ris coast to Pulau Ketam, to the south coast of Pulau Ubin and back, with the wind shown by moving arrows",
  },
  "pasir-ris-to-changi-beach": {
    viewBox: [547, 360],
    land: [
      { kind: "island", points: [[84, 228], [92, 179], [125, 134], [210, 57], [282, -16], [331, -41], [379, -19], [375, 18], [317, 60], [267, 120], [225, 169], [166, 197], [122, 222]] },
      { kind: "island", points: [[140, 258], [148, 241], [168, 237], [174, 249], [159, 264]] },
      // the coast reaches far past the frame on every side, so turning it never leaves a gap in a corner
      { kind: "coast", points: [[-229, 454], [-162, 360], [-147, 334], [-131, 333], [-93, 407], [-44, 438], [2, 415], [62, 366], [134, 362], [208, 364], [257, 362], [312, 338], [371, 299], [417, 244], [430, 185], [423, 117], [438, 89], [475, 93], [521, 136], [567, 188], [2441, 2269], [-225, 4670], [-2323, 2339]] },
    ],
    points: { A: [208, 364], B: [423, 117], _o1: [240, 342], _o2: [292, 316], _o3: [349, 274], _o4: [395, 220], _o5: [409, 157], _r1: [249, 346], _r2: [301, 320], _r3: [358, 278], _r4: [404, 224], _r5: [418, 161] },
    legs: [
      { from: "A", to: "_o1", c1: [213, 361], c2: [226, 350] },
      { from: "_o1", to: "_o2", c1: [254, 334], c2: [274, 327] },
      { from: "_o2", to: "_o3", c1: [310, 305], c2: [332, 290] },
      { from: "_o3", to: "_o4", c1: [366, 258], c2: [385, 239] },
      { from: "_o4", to: "_o5", c1: [405, 200], c2: [404, 174] },
      { from: "_o5", to: "B", c1: [414, 140], c2: [420, 123] },
      { from: "B", to: "_r5", c1: [422, 124], c2: [421, 143] },
      { from: "_r5", to: "_r4", c1: [415, 179], c2: [414, 204] },
      { from: "_r4", to: "_r3", c1: [394, 243], c2: [375, 262] },
      { from: "_r3", to: "_r2", c1: [341, 294], c2: [319, 309] },
      { from: "_r2", to: "_r1", c1: [283, 331], c2: [264, 339] },
      { from: "_r1", to: "A", c1: [233, 354], c2: [215, 361] },
    ],
    labels: [["Pulau Ubin", 223, 103, 15], ["Pulau Ketam", 140, 300, 13], ["Serangoon Harbour", 281, 188, 13], ["Pasir Ris", 210, 425, 15], ["Changi", 477, 185, 15]],
    alt: "Conceptual route map, not to scale: out and back along the coast from Pasir Ris to Changi Beach, with Pulau Ubin to the north and the wind shown by moving arrows",
  },
  "pasir-ris-to-punggol-jetty": {
    viewBox: [547, 360],
    land: [
      { kind: "island", points: [[180, 184], [189, 154], [224, 118], [269, 108], [289, 113], [287, 128], [235, 166], [202, 184]] },
      // the coast reaches far past the frame on every side, so turning it never leaves a gap in a corner
      { kind: "coast", points: [[28, 240], [92, 152], [106, 127], [121, 126], [157, 196], [204, 225], [247, 204], [304, 157], [373, 154], [443, 156], [490, 154], [542, 131], [598, 94], [641, 42], [654, -14], [647, -79], [661, -106], [696, -102], [740, -61], [784, -11], [2563, 1964], [32, 4243], [-1960, 2030]] },
    ],
    points: { A: [443, 156], B: [287, 121], C: [118, 132], _o1: [388, 145], _r1: [408, 144], _p1: [252, 174], _p2: [210, 207], _p3: [159, 181], _q1: [150, 180], _q2: [212, 216], _q3: [257, 179] },
    legs: [
      { from: "A", to: "_o1", c1: [434, 154], c2: [414, 151] },
      { from: "_o1", to: "B", c1: [362, 139], c2: [310, 116] },
      { from: "B", to: "_p1", c1: [264, 126], c2: [264, 159] },
      { from: "_p1", to: "_p2", c1: [239, 188], c2: [225, 206] },
      { from: "_p2", to: "_p3", c1: [194, 208], c2: [174, 193] },
      { from: "_p3", to: "C", c1: [144, 168], c2: [125, 140] },
      { from: "C", to: "_q1", c1: [123, 140], c2: [135, 166] },
      { from: "_q1", to: "_q2", c1: [166, 194], c2: [194, 217] },
      { from: "_q2", to: "_q3", c1: [230, 216], c2: [244, 195] },
      { from: "_q3", to: "B", c1: [269, 164], c2: [262, 127] },
      { from: "B", to: "_r1", c1: [312, 115], c2: [382, 139] },
      { from: "_r1", to: "A", c1: [434, 150], c2: [437, 154] },
    ],
    labels: [["Coney Island", 229, 138, 15], ["Pasir Ris", 445, 214, 15], ["Punggol", 106, 207, 14]],
    alt: "Conceptual route map, not to scale: out and back from Pasir Ris past Coney Island to Punggol Jetty, with the wind shown by moving arrows",
  },
  "pasir-ris-round-pulau-ubin": {
    viewBox: [547, 360],
    land: [
      { kind: "island", points: [[109, 249], [116, 206], [145, 169], [217, 102], [280, 39], [321, 18], [363, 37], [359, 69], [310, 105], [266, 156], [231, 198], [179, 222], [142, 244]] },
      { kind: "island", points: [[157, 275], [164, 260], [182, 257], [187, 267], [174, 280]] },
      // the coast reaches far past the frame on every side, so turning it never leaves a gap in a corner
      { kind: "coast", points: [[-160, 443], [-102, 363], [-90, 340], [-76, 339], [-43, 403], [-1, 430], [38, 410], [90, 368], [152, 364], [216, 366], [258, 364], [305, 344], [356, 310], [395, 263], [406, 212], [400, 153], [413, 129], [445, 133], [485, 170], [525, 215], [2136, 2005], [-157, 4070], [-1962, 2065]] },
    ],
    points: { A: [216, 366], _w1: [193, 238], _w2: [72, 258], _w3: [109, 144], _w4: [255, 8], _w5: [386, 4], _w6: [380, 119], _w7: [283, 210] },
    legs: [
      { from: "A", to: "_w1", c1: [201, 371], c2: [217, 256] },
      { from: "_w1", to: "_w2", c1: [169, 220], c2: [86, 273] },
      { from: "_w2", to: "_w3", c1: [58, 242], c2: [78, 186] },
      { from: "_w3", to: "_w4", c1: [139, 102], c2: [209, 31] },
      { from: "_w4", to: "_w5", c1: [301, -15], c2: [365, -15] },
      { from: "_w5", to: "_w6", c1: [407, 22], c2: [397, 84] },
      { from: "_w6", to: "_w7", c1: [362, 153], c2: [310, 169] },
      { from: "_w7", to: "A", c1: [255, 252], c2: [230, 362] },
    ],
    labels: [["Pulau Ubin", 227, 139, 16], ["Pulau Ketam", 155, 305, 13], ["Pasir Ris", 217, 419, 15], ["Serangoon Harbour", 348, 192, 13]],
    alt: "Conceptual route map, not to scale: a loop from Pasir Ris round Pulau Ubin and back, with the wind shown by moving arrows",
  },
  "sembawang-round-pulau-seletar": {
    viewBox: [547, 360],
    land: [
      { kind: "island", points: [[431, 171], [419, 168], [404, 174], [389, 187], [379, 204], [367, 222], [364, 240], [375, 245], [386, 248], [400, 244], [415, 233], [430, 217], [434, 199], [432, 186]] },
      // the coast reaches far past the frame on every side, so turning it never leaves a gap in a corner
      { kind: "coast", points: [[-848, 165], [-127, 166], [17, 167], [151, 167], [228, 167], [278, 175], [315, 204], [336, 251], [351, 279], [342, 311], [328, 351], [316, 390], [314, 402], [324, 399], [338, 359], [353, 317], [370, 280], [412, 270], [460, 250], [499, 209], [510, 157], [493, 100], [544, 39], [1153, -340], [1695, 495], [56, 1559]] },
    ],
    points: { A: [151, 167], _w1: [246, 151], _w2: [326, 208], _w3: [377, 267], _w4: [456, 227], _w5: [445, 149], _w6: [380, 170], _w7: [245, 142] },
    legs: [
      { from: "A", to: "_w1", c1: [167, 164], c2: [217, 144] },
      { from: "_w1", to: "_w2", c1: [275, 158], c2: [304, 189] },
      { from: "_w2", to: "_w3", c1: [348, 227], c2: [355, 264] },
      { from: "_w3", to: "_w4", c1: [399, 270], c2: [445, 247] },
      { from: "_w4", to: "_w5", c1: [467, 207], c2: [458, 158] },
      { from: "_w5", to: "_w6", c1: [432, 140], c2: [413, 171] },
      { from: "_w6", to: "_w7", c1: [347, 169], c2: [283, 142] },
      { from: "_w7", to: "A", c1: [207, 142], c2: [167, 163] },
    ],
    labels: [["Pulau Seletar", 402, 210, 13], ["Sembawang", 129, 253, 15], ["Johor Strait", 172, 80, 13]],
    alt: "Conceptual route map, not to scale: a loop from the Sembawang pier along the coast and round Pulau Seletar, with the wind shown by moving arrows",
  },
  "sembawang-sungei-khatib-bongsu": {
    viewBox: [547, 360],
    land: [
      { kind: "island", points: [[398, 147], [388, 144], [376, 149], [363, 160], [355, 174], [345, 188], [343, 203], [352, 208], [361, 210], [373, 207], [385, 198], [398, 185], [400, 170], [399, 159]] },
      // the coast reaches far past the frame on every side, so turning it never leaves a gap in a corner
      { kind: "coast", points: [[-655, 142], [-61, 143], [58, 143], [167, 143], [231, 143], [272, 150], [302, 174], [320, 213], [332, 236], [325, 262], [313, 295], [303, 327], [301, 337], [310, 335], [321, 302], [334, 267], [348, 237], [382, 228], [422, 212], [454, 178], [463, 135], [449, 88], [491, 38], [992, -274], [1438, 413], [90, 1289]] },
    ],
    points: { A: [167, 143], _o1: [246, 131], _o2: [307, 167], _o3: [330, 211], B: [340, 237], _u1: [327, 265], _u2: [309, 322], _u3: [331, 265], _r3: [337, 211], _r2: [312, 163], _r1: [250, 124] },
    legs: [
      { from: "A", to: "_o1", c1: [180, 141], c2: [223, 127] },
      { from: "_o1", to: "_o2", c1: [269, 135], c2: [293, 154] },
      { from: "_o2", to: "_o3", c1: [321, 180], c2: [324, 199] },
      { from: "_o3", to: "B", c1: [336, 223], c2: [340, 228] },
      { from: "B", to: "_u1", c1: [340, 246], c2: [332, 251] },
      { from: "_u1", to: "_u2", c1: [322, 279], c2: [308, 322] },
      { from: "_u2", to: "_u3", c1: [310, 322], c2: [326, 279] },
      { from: "_u3", to: "B", c1: [336, 251], c2: [339, 246] },
      { from: "B", to: "_r3", c1: [341, 228], c2: [342, 223] },
      { from: "_r3", to: "_r2", c1: [332, 199], c2: [326, 178] },
      { from: "_r2", to: "_r1", c1: [298, 148], c2: [274, 127] },
      { from: "_r1", to: "A", c1: [226, 121], c2: [181, 140] },
    ],
    labels: [["Pulau Seletar", 374, 179, 13], ["Sembawang", 149, 214, 15], ["Khatib Bongsu", 281, 284, 13], ["Johor Strait", 185, 72, 13]],
    alt: "Conceptual route map, not to scale: out and back from the Sembawang pier along the coast and up Sungei Khatib Bongsu, past Pulau Seletar, with the wind shown by moving arrows",
  },
};

// Ray casting: is the point inside the shape?
export function pointInPolygon(poly, x, y) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// The compass bearing from one point to another on the page, with north up.
export function bearing(p, q) {
  return (Math.atan2(q[0] - p[0], -(q[1] - p[1])) * 180 / Math.PI + 360) % 360;
}

// The picture turned clockwise by seaDeg, so the sea that was straight up now lies at that compass bearing. The turned
// islands, points and names are moved to the middle of the frame, and shrunk only if they would not fit inside the margin.
// A bearing of 0, or none, leaves the picture as drawn.
export function orient(art, seaDeg) {
  const [w, h] = art.viewBox;
  const cx = w / 2, cy = h / 2;
  const turn = typeof seaDeg === "number" && Number.isFinite(seaDeg) ? norm(seaDeg) : 0;
  const th = (turn * Math.PI) / 180, cos = Math.cos(th), sin = Math.sin(th);
  const rot = ([x, y]) => [cx + (x - cx) * cos - (y - cy) * sin, cy + (x - cx) * sin + (y - cy) * cos];
  let place = (p) => [p[0], p[1]], scale = 1;
  if (turn !== 0) {
    const keys = [];
    for (const l of art.land) if (l.kind === "island") keys.push(...l.points);
    keys.push(...Object.values(art.points), ...art.labels.map((t) => [t[1], t[2]]));
    const r = keys.map(rot);
    const xs = r.map((p) => p[0]), ys = r.map((p) => p[1]);
    const bx = (Math.min(...xs) + Math.max(...xs)) / 2, by = (Math.min(...ys) + Math.max(...ys)) / 2;
    const bw = Math.max(...xs) - Math.min(...xs), bh = Math.max(...ys) - Math.min(...ys);
    scale = Math.min(1, (w - 2 * MARGIN) / bw, (h - 2 * MARGIN) / bh);
    place = (p) => { const q = rot(p); return [cx + scale * (q[0] - bx), cy + scale * (q[1] - by)]; };
  }
  const points = Object.fromEntries(Object.entries(art.points).map(([k, p]) => [k, place(p)]));
  return {
    viewBox: art.viewBox, turn, scale,
    land: art.land.map((l) => ({ kind: l.kind, points: l.points.map(place) })),
    points,
    legs: art.legs.map((l) => ({ from: l.from, to: l.to, ...(l.c1 ? { c1: place(l.c1), c2: place(l.c2) } : {}) })),
    labels: art.labels.map((t) => { const p = place([t[1], t[2]]); return { text: t[0], x: Math.min(w - 40, Math.max(40, p[0])), y: Math.min(h - 8, Math.max(18, p[1])), size: t[3] }; }),
    north: { x: w - 32, y: 40 },
  };
}

// The route as SVG path strings, one for each leg.
export function routePaths(o) {
  const f = (p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`;
  return o.legs.map((l) => (l.c1 ? `M${f(o.points[l.from])} C${f(l.c1)} ${f(l.c2)} ${f(o.points[l.to])}` : `M${f(o.points[l.from])} L${f(o.points[l.to])}`));
}

// The arrows for a wind blowing towards toDeg at a speed in knots: how many, their length and speed, and where each one
// starts in its lane. Copies the wind direction card's pool, over this picture's size.
export function arrowPlan(art, toDeg, knots) {
  const [w, h] = art.viewBox;
  const [dx, dy] = vec(toDeg), px = -dy, py = dx;
  const alongExtent = Math.abs(dx) * w + Math.abs(dy) * h;
  const perpExtent = Math.abs(px) * w + Math.abs(py) * h;
  const lanes = Math.ceil(perpExtent / LANE_GAP) + 1;
  const len = arrowLengthPx(knots);
  const arrows = [];
  for (let i = 0; i < lanes; i++) {
    for (let k = 0; k < PER_LANE; k++) arrows.push({ offset: (i - (lanes - 1) / 2) * LANE_GAP, phase: (((i * 0.37) % 1) + k / PER_LANE) % 1 });
  }
  return { toDeg, len, cycle: alongExtent + 2 * len, speed: arrowSpeedPx(knots), arrows, cx: w / 2, cy: h / 2 };
}

// Where one arrow is, how it is turned and how faint it is, sec seconds in. It fades in, crosses the picture and fades out.
export function arrowPose(plan, arrow, sec) {
  const [dx, dy] = vec(plan.toDeg), px = -dy, py = dx;
  const f = ((sec * plan.speed) / plan.cycle + arrow.phase) % 1;
  const s = (f - 0.5) * plan.cycle;
  return { x: plan.cx + dx * s + px * arrow.offset, y: plan.cy + dy * s + py * arrow.offset, rot: plan.toDeg - 90, opacity: Math.sin(Math.PI * f) * 0.95 };
}

const NS = "http://www.w3.org/2000/svg";

// The picture as an SVG element, or null when there is none for the route or the page cannot draw SVG.
//   fromDeg  where the wind blows from. knots  its speed. seaDeg  the bearing the picture is turned to.
//   animate  false holds the arrows still.
// A reading with no direction, or under one knot, draws no arrows, as the wind direction card does.
export function routeMapSvg(slug, opts) {
  const art = Object.prototype.hasOwnProperty.call(ROUTE_MAPS, slug) ? ROUTE_MAPS[slug] : null;
  if (!art || typeof document === "undefined" || typeof document.createElementNS !== "function") return null;
  const { fromDeg, knots, seaDeg, animate = true } = opts || {};
  try {
    const o = orient(art, seaDeg);
    const make = (tag, attrs, text, parent) => {
      const e = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
      if (text != null) e.textContent = text;
      if (parent) parent.appendChild(e);
      return e;
    };
    const [w, h] = art.viewBox;
    const poly = (points) => points.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    const svg = make("svg", { viewBox: `0 0 ${w} ${h}`, width: "100%", role: "img", "aria-label": art.alt });
    const defs = make("defs", {}, null, svg);
    const clip = make("clipPath", { id: "wsk-rm-clip" }, null, defs);
    make("rect", { width: w, height: h, rx: 12 }, null, clip);
    const frame = make("g", { "clip-path": "url(#wsk-rm-clip)" }, null, svg);
    make("rect", { width: w, height: h, fill: SEA }, null, frame);
    for (const l of o.land) {
      if (l.kind === "coast") make("polygon", { points: poly(l.points), fill: COAST }, null, frame);
    }
    for (const l of o.land) {
      if (l.kind === "island") make("polygon", { points: poly(l.points), fill: ISLAND, stroke: ISLAND_EDGE, "stroke-width": 0.8 }, null, frame);
    }
    const flow = make("g", {}, null, frame);
    for (const d of routePaths(o)) make("path", { d, fill: "none", stroke: ROUTE, "stroke-width": 4.5, "stroke-linecap": "round" }, null, frame);
    for (const [label, p] of Object.entries(o.points)) {
      if (label.startsWith("_")) continue;                 // a waypoint the route passes through: it bends the line and is not drawn
      make("circle", { cx: p[0].toFixed(1), cy: p[1].toFixed(1), r: 14, fill: ROUTE, stroke: "#ffffff", "stroke-width": 3 }, null, frame);
      make("text", { x: p[0].toFixed(1), y: (p[1] + 5).toFixed(1), "text-anchor": "middle", "font-size": 14, "font-weight": 600, fill: "#ffffff" }, label, frame);
    }
    for (const t of o.labels) make("text", { x: t.x.toFixed(1), y: t.y.toFixed(1), "text-anchor": "middle", "font-size": t.size, fill: LABEL }, t.text, frame);
    make("text", { x: o.north.x, y: o.north.y, "text-anchor": "middle", "font-size": 14, "font-weight": 600, fill: INK }, "N", frame);
    make("path", { d: `M${o.north.x} ${o.north.y + 6} V${o.north.y + 36}`, stroke: INK, "stroke-width": 1.6 }, null, frame);

    if (typeof fromDeg === "number" && Number.isFinite(fromDeg) && typeof knots === "number" && Number.isFinite(knots) && knots >= 1) {
      const plan = arrowPlan(art, norm(fromDeg + 180), knots);
      const nodes = plan.arrows.map(() => make("path", {
        d: `M${-plan.len},0H0M-4,-3L0,0L-4,3`, fill: "none", stroke: ARROW, "stroke-width": 1.3, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke",
      }, null, flow));
      const draw = (sec) => plan.arrows.forEach((a, i) => {
        const p = arrowPose(plan, a, sec);
        nodes[i].setAttribute("transform", `translate(${p.x.toFixed(1)} ${p.y.toFixed(1)}) rotate(${p.rot})`);
        nodes[i].setAttribute("opacity", p.opacity.toFixed(2));
      });
      const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
      draw(STILL_AT);                                      // never empty, even before the first frame
      if (animate && !reduced && typeof requestAnimationFrame === "function") {
        let t0 = null;
        const tick = (ts) => {
          if (svg.isConnected === false) return;           // the page drew something else in its place: stop for good
          if (t0 == null) t0 = ts;
          if (typeof svg.getClientRects !== "function" || svg.getClientRects().length > 0) draw((ts - t0) / 1000);   // a hidden pane costs nothing
          requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      }
    }
    return svg;
  } catch (e) {
    return null;
  }
}
