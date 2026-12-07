// Pictures of routes, drawn in code, one for each route slug. They are conceptual illustrations: not to scale, not a chart,
// and not for navigation, and the page says so beside them. A route without a picture simply has no map.
//
// THE ART IS JUST NUMBERS, so it is easy to tune. Each route's picture is drawn "flat", with the sea straight up the page
// and the coast along the bottom, in a 547 x 360 frame:
//   land    the islands and the coast, as lists of [x, y] corners
//   points  A, B and C, the launch and the two sectors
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
