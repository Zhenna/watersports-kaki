// Expedition route maps drawn on the real coast: north up, from latitude and longitude, never turned.
// The coast, islands, floating barrier, its gaps and the demarcated area are the spot's own (water-zones.js), so a route
// map and the Water zones card always agree. Each route is a line of [latitude, longitude] points through the owner's
// pins, kept on open water about 60 m off the land, out and back through the quickest gap. The points A, B, C, D are the
// pins, moved to the nearest open water where a pin sits on a jetty. Approximate: not for navigation.
// A route with no entry here keeps its hand-drawn picture (route-maps.js).

import { WATER_ZONES } from "./water-zones.js";
import { arrowAt, arrowField, norm } from "./wind-diagram.js";

const STILL_AT = 0.35;      // the moment the arrows hold still at for reduced motion, as on the other cards

export const GEO_ROUTES = {
  "pulau-ubin-via-pulau-ketam": {
    spot: "pasir-ris-beach-carpark-e",
    frame: { north: 1.406483, south: 1.378117, west: 103.93286, east: 103.97596 },
    points: [["A", 1.38636, 103.94532], ["B", 1.3995, 103.9545], ["C", 1.40184, 103.97196]],
    line: [[1.38636, 103.94532], [1.38744, 103.94442], [1.39392, 103.93686], [1.39914, 103.95432], [1.39932, 103.9545],
      [1.3995, 103.9545], [1.3986, 103.95792], [1.3995, 103.96692], [1.4013, 103.97124], [1.40184, 103.97196],
      [1.38276, 103.9635], [1.38636, 103.94532]],
    labels: [["Pulau Ketam", 1.3972, 103.9555]],
  },
  "pasir-ris-round-pulau-ubin": {
    spot: "pasir-ris-beach-carpark-e",
    frame: { north: 1.43248, south: 1.37876, west: 103.918818, east: 104.000442 },
    points: [["A", 1.38636, 103.94532], ["B", 1.42434, 103.9257], ["C", 1.41228, 103.99374], ["D", 1.40184, 103.97196]],
    line: [[1.38636, 103.94532], [1.38744, 103.94442], [1.39392, 103.93686], [1.422, 103.92552], [1.42452, 103.9257],
      [1.42704, 103.92984], [1.42848, 103.93326], [1.42758, 103.94262], [1.41984, 103.98654], [1.41894, 103.9896],
      [1.41876, 103.99014], [1.41732, 103.99194], [1.41228, 103.99374], [1.40652, 103.99284], [1.40418, 103.99104],
      [1.40184, 103.97196], [1.38276, 103.9635], [1.38636, 103.94532]],
    labels: [["Pulau Ubin", 1.4155, 103.958], ["Pulau Ketam", 1.3972, 103.9555], ["Changi", 1.3845, 103.996]],
  },
  "pasir-ris-to-changi-beach": {
    spot: "pasir-ris-beach-carpark-e",
    frame: { north: 1.409425, south: 1.367435, west: 103.94132, east: 104.00512 },
    points: [["A", 1.38636, 103.94532], ["B", 1.3887, 104.00112]],
    line: [[1.38636, 103.94532], [1.38276, 103.9635], [1.39266, 103.97538], [1.39302, 103.97646], [1.3941, 103.98456],
      [1.3941, 103.98942], [1.38978, 103.9995], [1.3887, 104.00112], [1.38978, 103.9995], [1.3941, 103.98744],
      [1.39374, 103.98114], [1.39302, 103.97628], [1.39266, 103.97538], [1.38276, 103.9635], [1.38636, 103.94532]],
    labels: [["Pulau Ketam", 1.3972, 103.9555], ["Pasir Ris", 1.378, 103.947], ["Changi", 1.3845, 103.996], ["Loyang", 1.3765, 103.976]],
  },
  "pasir-ris-to-punggol-jetty": {
    spot: "pasir-ris-beach-carpark-e",
    frame: { north: 1.42636, south: 1.38236, west: 103.9005, east: 103.967356 },
    points: [["A", 1.38636, 103.94532], ["B", 1.40166, 103.93164], ["C", 1.42236, 103.9104]],
    line: [[1.38636, 103.94532], [1.38744, 103.94442], [1.39392, 103.93686], [1.39914, 103.93398], [1.40166, 103.93164],
      [1.40184, 103.93182], [1.40238, 103.932], [1.40364, 103.932], [1.40436, 103.93164], [1.41984, 103.91598],
      [1.422, 103.91292], [1.42236, 103.91166], [1.42236, 103.9104], [1.42236, 103.91202], [1.42182, 103.91328],
      [1.41084, 103.92498], [1.40598, 103.93002], [1.40436, 103.93164], [1.40346, 103.932], [1.4022, 103.932],
      [1.40184, 103.93182], [1.40166, 103.93164], [1.39554, 103.93614], [1.39392, 103.93686], [1.38672, 103.94514],
      [1.38636, 103.94532]],
    labels: [["Pulau Ubin", 1.4155, 103.958], ["Pulau Ketam", 1.3972, 103.9555], ["Coney Island", 1.4125, 103.914]],
  },
};

export const isGeoRoute = (slug) => Object.prototype.hasOwnProperty.call(GEO_ROUTES, slug);

const NS = "http://www.w3.org/2000/svg";
const W = 547;
const C = {
  sea: "#e3f2fd", coast: "#f6ead2", coastEdge: "#d9c7a3", island: "#d9efd6", islandEdge: "#7cae86", label: "#5b6b86",
  demarcated: "#fbd9bf", demarcatedEdge: "#e9a877", demarcatedLabel: "#b0581b", barrier: "#1e5bd6",
  route: "#1565c0", ink: "#0d2c5b", arrow: "#2a6fdb",
};
let uid = 0;

// The route's frame on the page, and a function from [latitude, longitude] to [x, y].
export function geoProjector(frame) {
  const k = W / (frame.east - frame.west);
  return { w: W, h: Math.round((frame.north - frame.south) * k), at: ([lat, lon]) => [(lon - frame.west) * k, (frame.north - lat) * k] };
}

// The picture as an SVG element, or null when the route has none here or the page cannot draw SVG.
//   fromDeg  where the wind blows from. knots  its speed. animate  false holds the arrows still.
const LABEL_HALF_W = 48, LABEL_H = 12, POINT_R = 10;

// Points every few pixels along a drawn line, so a label can keep off it.
function alongLine(line) {
  const out = [];
  for (let i = 1; i < line.length; i++) {
    const [ax, ay] = line[i - 1], [bx, by] = line[i], n = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / 4));
    for (let k = 0; k <= n; k++) out.push([ax + ((bx - ax) * k) / n, ay + ((by - ay) * k) / n]);
  }
  return out;
}

// Where the "Demarcated area" label goes: x, y (the text baseline) on the beach, inside the frame and clear of the route
// points (A, B ...) and the route line, and of the barrier too where there is room. Tries the middle of the beach first,
// then places either side of it, below the beach and then above.
export function demarcatedLabelAt(beachEdge, pointsXY, pj, lineXY = [], barriersXY = []) {
  const n = beachEdge.length, mid = Math.floor(n / 2);
  const order = [mid];
  for (let k = 1; k < n; k++) { if (mid + k < n) order.push(mid + k); if (mid - k >= 0) order.push(mid - k); }
  const route = alongLine(lineXY), barrier = barriersXY.flatMap(alongLine);
  const off = (pts, x, y) => pts.every(([px, py]) => px < x - LABEL_HALF_W - 3 || px > x + LABEL_HALF_W + 3 || py < y - LABEL_H - 3 || py > y + 4);
  const clear = (x, y) => x - LABEL_HALF_W >= 4 && x + LABEL_HALF_W <= pj.w - 4 && y - LABEL_H >= 4 && y <= pj.h - 6 &&
    pointsXY.every(([px, py]) => px < x - LABEL_HALF_W - POINT_R - 2 || px > x + LABEL_HALF_W + POINT_R + 2 || py < y - LABEL_H - POINT_R - 2 || py > y + POINT_R + 2) &&
    off(route, x, y);
  const spots = order.flatMap((i) => { const [x, y] = pj.at(beachEdge[i]); return [[x, y + 14], [x, y - 24]]; });
  const best = spots.find(([x, y]) => clear(x, y) && off(barrier, x, y)) || spots.find(([x, y]) => clear(x, y));
  const [x, y] = best || spots.find(([, y]) => y <= pj.h - 6) || pj.at(beachEdge[mid]);
  return { x: x.toFixed(1), y: y.toFixed(1) };
}

export function geoRouteSvg(slug, opts) {
  if (!isGeoRoute(slug) || typeof document === "undefined" || typeof document.createElementNS !== "function") return null;
  const r = GEO_ROUTES[slug];
  const z = WATER_ZONES[r.spot];
  if (!z) return null;
  const { fromDeg, knots, animate = true } = opts || {};
  try {
    const pj = geoProjector(r.frame);
    const xy = (p) => pj.at(p).map((v) => v.toFixed(1));
    const poly = (a) => a.map((p) => xy(p).join(",")).join(" ");
    const path = (a) => "M" + a.map((p) => xy(p).join(" ")).join(" L");
    const make = (tag, attrs, text, parent) => {
      const e = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
      if (text != null) e.textContent = text;
      if (parent) parent.appendChild(e);
      return e;
    };
    const id = `wsk-gr-${++uid}`;
    const svg = make("svg", { viewBox: `0 0 ${pj.w} ${pj.h}`, width: "100%", role: "img",
      "aria-label": "Route map, north up, not for navigation. Points " + r.points.map((p) => p[0]).join(", ") + "." });
    const clip = make("clipPath", { id: `${id}-clip` }, null, make("defs", {}, null, svg));
    make("rect", { width: pj.w, height: pj.h, rx: 12 }, null, clip);
    const g = make("g", { "clip-path": `url(#${id}-clip)` }, null, svg);
    make("rect", { width: pj.w, height: pj.h, fill: C.sea }, null, g);
    // the demarcated area first: the land goes over it, so it shows only on the water
    make("polygon", { points: poly([...z.barrier, ...z.beachEdge]), fill: C.demarcated, stroke: C.demarcatedEdge, "stroke-width": 1, "data-z": "demarcated" }, null, g);
    for (const c of z.land.coast) make("polygon", { points: poly(c), fill: C.coast, stroke: C.coastEdge, "stroke-width": 0.6 }, null, g);
    for (const isl of z.land.islands) make("polygon", { points: poly(isl), fill: C.island, stroke: C.islandEdge, "stroke-width": 0.8 }, null, g);
    for (const b of [z.barrierWest, z.barrier]) if (b) make("path", { d: path(b), fill: "none", stroke: C.barrier, "stroke-width": 2.6, "stroke-dasharray": "1 5", "stroke-linecap": "round", "data-z": "barrier" }, null, g);
    for (const gp of z.gaps) {
      const [x, y] = xy(gp);
      make("circle", { cx: x, cy: y, r: 5, fill: "#ffffff", stroke: C.barrier, "stroke-width": 2, "data-z": "gap" }, null, g);
    }
    // the label sits on the beach, below the middle of the demarcated area, or above it where the frame ends; if that puts it
    // over a route point, it moves along the beach to the first place clear of the points
    make("text", { ...demarcatedLabelAt(z.beachEdge, r.points.map((p) => pj.at([p[1], p[2]])), pj, r.line.map((p) => pj.at(p)), [z.barrierWest, z.barrier].filter(Boolean).map((b) => b.map((p) => pj.at(p)))), "text-anchor": "middle", "font-size": 11, "font-weight": 700, fill: C.demarcatedLabel }, "Demarcated area", g);
    for (const [name, lat, lon] of r.labels) {
      const [x, y] = xy([lat, lon]);
      make("text", { x, y, "text-anchor": "middle", "font-size": 12, "font-weight": 600, fill: C.label }, name, g);
    }
    const flow = make("g", { opacity: 0.5 }, null, g);
    make("path", { d: path(r.line), fill: "none", stroke: C.route, "stroke-width": 3.5, "stroke-linejoin": "round", "stroke-linecap": "round", "data-z": "route" }, null, g);
    for (const [name, lat, lon] of r.points) {
      const [x, y] = xy([lat, lon]);
      make("circle", { cx: x, cy: y, r: 10, fill: C.ink, "data-z": "point" }, null, g);
      make("text", { x, y: (Number(y) + 4).toFixed(1), "text-anchor": "middle", "font-size": 12, "font-weight": 700, fill: "#ffffff" }, name, g);
    }
    make("text", { x: pj.w - 24, y: 24, "text-anchor": "middle", "font-size": 13, "font-weight": 600, fill: C.ink }, "N", g);
    make("path", { d: `M${pj.w - 24} 29 V52`, stroke: C.ink, "stroke-width": 1.6 }, null, g);

    if (typeof fromDeg === "number" && Number.isFinite(fromDeg) && typeof knots === "number" && Number.isFinite(knots) && knots >= 1) {
      const field = arrowField(pj.w, pj.h, norm(fromDeg + 180), knots);
      const nodes = field.arrows.map(() => make("path", {
        d: `M${-field.len},0H0M${-field.head},${-0.75 * field.head}L0,0L${-field.head},${0.75 * field.head}`, fill: "none", stroke: C.arrow,
        "stroke-width": 1.3, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke",
      }, null, flow));
      const draw = (sec) => field.arrows.forEach((a, i) => {
        const p = arrowAt(field, a, sec);
        nodes[i].setAttribute("transform", `translate(${p.x.toFixed(1)} ${p.y.toFixed(1)}) rotate(${p.rot})`);
        nodes[i].setAttribute("opacity", p.opacity.toFixed(2));
      });
      const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
      draw(STILL_AT);
      if (animate && !reduced && typeof requestAnimationFrame === "function") {
        let t0 = null;
        const tick = (ts) => {
          if (svg.isConnected === false) return;
          if (t0 == null) t0 = ts;
          if (typeof svg.getClientRects !== "function" || svg.getClientRects().length > 0) draw((ts - t0) / 1000);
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
