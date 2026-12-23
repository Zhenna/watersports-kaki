// Water zones: where each activity and level may go at a spot with an official zone map, drawn north up with the wind.
// Shown on a recreational trip only; an expedition shows its route map instead. A spot with no zones shows nothing.
//
// THE ZONES ARE JUST NUMBERS. Every shape is a list of [latitude, longitude] corners, simplified by hand from the
// operator's own demarcated area map (credited under the picture). They are approximate and not for navigation.
//   land       the coast and the islands
//   zones      demarcated (the SUP zone behind the floating barrier), sailing, restricted
//   lines      barrier (the floating sea barrier), crossings (kayak crossings), rocks (out of bounds)
//   gaps       the openings in the floating barrier
//   landmarks  names along the beach for the close-up, each with a label row (0 is nearest the beach)
//   frames     "area" (the whole harbour) and "beach" (the close-up), as north, south, west and east edges
//   rules      for each activity, the mode for each level key ("*" for every level):
//                inside  stay inside the demarcated area: the close-up, everything beyond the barrier greyed
//                beyond  may go beyond the barrier through a gap: the whole area, with crossings and restricted areas
//                sail    sail inside the sailing zone, leaving through a gap: the whole area, the sailing zone picked out

import { STILL_AT, arrowPlan, arrowPose } from "./route-maps.js";
import { norm } from "./wind-diagram.js";

export const WATER_ZONES = {
  "pasir-ris-beach-carpark-e": {
    credit: "Zones simplified from PAssion Wave's demarcated area map. Not for navigation.",
    land: {
      coast: [[1.50, 103.80], [1.405, 103.905], [1.396, 103.918], [1.392, 103.925], [1.3885, 103.931], [1.3875, 103.935],
              [1.3866, 103.940], [1.3858, 103.945], [1.3849, 103.950], [1.3842, 103.955], [1.3837, 103.960], [1.3833, 103.9645],
              [1.381, 103.968], [1.378, 103.972], [1.381, 103.980], [1.388, 103.985], [1.392, 103.990], [1.392, 104.10],
              [1.30, 104.10], [1.30, 103.80]],
      islands: [
        [[1.413, 103.940], [1.420, 103.950], [1.422, 103.965], [1.418, 103.980], [1.415, 103.995], [1.408, 104.002],
         [1.403, 103.990], [1.400, 103.975], [1.398, 103.960], [1.401, 103.948], [1.406, 103.942]],
        [[1.4065, 103.928], [1.407, 103.936], [1.4035, 103.939], [1.4015, 103.933], [1.402, 103.929]],
        [[1.4195, 103.912], [1.416, 103.917], [1.409, 103.928], [1.407, 103.931], [1.410, 103.930], [1.418, 103.914]],
      ],
    },
    barrier: [[1.3889, 103.9325], [1.3887, 103.935], [1.3879, 103.940], [1.3871, 103.945], [1.3862, 103.950],
              [1.3855, 103.955], [1.3850, 103.960], [1.3846, 103.9638]],
    // the demarcated area runs from the barrier back to the beach
    beachEdge: [[1.3833, 103.9645], [1.3837, 103.960], [1.3842, 103.955], [1.3849, 103.950], [1.3858, 103.945],
                [1.3866, 103.940], [1.3875, 103.935], [1.3884, 103.9322]],
    sailing: [[1.3905, 103.929], [1.3985, 103.936], [1.3975, 103.948], [1.3962, 103.960], [1.3975, 103.975], [1.3995, 103.986],
              [1.392, 103.986], [1.3875, 103.978], [1.3860, 103.966], [1.3862, 103.955], [1.3875, 103.945], [1.3890, 103.935]],
    restricted: [
      [[1.3850, 103.966], [1.3880, 103.976], [1.3875, 103.983], [1.3815, 103.980], [1.3795, 103.971]],
      [[1.4045, 103.987], [1.408, 103.996], [1.406, 104.003], [1.4015, 103.997], [1.4020, 103.988]],
      [[1.3990, 103.922], [1.3945, 103.928], [1.3915, 103.926], [1.395, 103.919]],
    ],
    gaps: [[1.3879, 103.9405], [1.3846, 103.9640]],
    crossings: [[[1.3852, 103.9640], [1.3965, 103.9625]], [[1.4085, 103.9290], [1.4120, 103.9395]], [[1.3925, 103.9945], [1.4025, 103.9985]]],
    rocks: [[[1.3853, 103.9475], [1.3849, 103.9495]], [[1.3844, 103.9530], [1.3841, 103.9550]]],
    landmarks: [
      ["Pasir Ris Park (West)", 1.3877, 103.9358, 0], ["PAssion Wave (launch)", 1.3857, 103.9446, 1],
      ["Sungai Api Api", 1.3848, 103.9508, 2], ["Sungai Tampines", 1.3840, 103.9585, 1], ["Pasir Ris Park East (Loyang)", 1.3832, 103.9640, 3],
    ],
    areaLabels: [
      ["Pulau Ubin", 1.413, 103.962, 14], ["Pulau Ketam", 1.409, 103.921, 10], ["Coney Island", 1.4225, 103.918, 10],
      ["Pasir Ris", 1.378, 103.945, 13], ["Loyang", 1.376, 103.976, 10], ["Changi", 1.386, 103.998, 12], ["Serangoon Harbour", 1.3925, 103.953, 10],
    ],
    frames: {
      area: { north: 1.432, south: 1.3662, west: 103.905, east: 104.005 },
      beach: { north: 1.3948, south: 1.3766, west: 103.929, east: 103.967 },
    },
    rules: {
      kayak: { no_cert: "inside", star_1: "inside", star_2: "beyond", star_3_plus: "beyond" },
      sup: { "*": "inside" },
      sailing: { "*": "sail" },
    },
  },
  // A reservoir: style "areas". The water is one shape; each zone is an area of it, and the rest is restricted.
  // Traced from PAssion Wave's three Bedok Reservoir paddling maps, which are drawn south-up: they were turned and
  // scaled to fit three points placed on the satellite view (the launch, the east end, the far end of the race course).
  // The fit is within about 30 m at those points; the race course comes out near 890 m against its 1000 m.
  "bedok-reservoir-car-park-a": {
    style: "areas",
    credit: "Zones simplified from PAssion Wave's Bedok Reservoir paddling map. Not for navigation.",
    water: [[1.340187, 103.933078], [1.339282, 103.932987], [1.338767, 103.932546], [1.338490, 103.931780], [1.338682, 103.930575],
            [1.338884, 103.929068], [1.338698, 103.927851], [1.338436, 103.926631], [1.338174, 103.925411], [1.338069, 103.924045],
            [1.338266, 103.922690], [1.338755, 103.921646], [1.339536, 103.920916], [1.340754, 103.920730], [1.341961, 103.920846],
            [1.343160, 103.921189], [1.344047, 103.921824], [1.344622, 103.922752], [1.344888, 103.923820], [1.344999, 103.925035],
            [1.344958, 103.926245], [1.344766, 103.927449], [1.344423, 103.928649], [1.343949, 103.929238], [1.342866, 103.929959],
            [1.341636, 103.930523], [1.341383, 103.931272], [1.341257, 103.931873], [1.341040, 103.932471], [1.340767, 103.932946]],
    zones: {
      noCert: [[1.340084, 103.933014], [1.339555, 103.932966], [1.339075, 103.932405], [1.338944, 103.931795], [1.339568, 103.929439],
               [1.340561, 103.930063], [1.340136, 103.931457], [1.340976, 103.932136], [1.340768, 103.932916]],
      certified: [[1.340115, 103.932985], [1.339359, 103.932959], [1.338999, 103.932402], [1.339125, 103.930893], [1.339403, 103.929388],
                  [1.339814, 103.928418], [1.339545, 103.927425], [1.339202, 103.926354], [1.339299, 103.925722], [1.339800, 103.925693],
                  [1.340223, 103.925253], [1.340796, 103.923986], [1.341117, 103.923421], [1.341944, 103.923600], [1.342464, 103.923890],
                  [1.341985, 103.925539], [1.341521, 103.927189], [1.341119, 103.928765], [1.340660, 103.930263], [1.340159, 103.931654],
                  [1.340899, 103.932164], [1.340839, 103.932616]],
      // the 1000 m race course, for dragon boat once it is an activity here: no rule uses it yet
      raceCourse: [[1.340166, 103.931458], [1.342662, 103.923867], [1.343139, 103.924064], [1.340539, 103.931622]],
    },
    // [name, lat, lng, label side]: the launch is the owner's pin; the other two are read off the operator's map
    marks: [["Launch", 1.340761, 103.932776, "right"], ["Boat Shed", 1.341324, 103.932147, "above"], ["Canoe Polo Court", 1.341275, 103.931328, "left"]],
    labels: [["Restricted", 1.3440, 103.9235, 13, "#3d4b60"], ["Bedok Reservoir Rd", 1.3378, 103.9255, 10, "#7a6a4a"]],
    frame: { north: 1.345699, south: 1.337369, west: 103.92003, east: 103.934278 },
    rules: { kayak: { no_cert: "noCert", star_1: "certified", star_2: "certified", star_3_plus: "certified" } },
    modes: {
      noCert: {
        zone: "noCert",
        title: "Stay inside the no-cert zone",
        lead: "Stay out of:",
        text: "the rest of the reservoir (restricted). Without a certificate, paddle only a rented sit-on-top kayak.",
        legend: [["zone", "No-cert zone"], ["closed", "Restricted"], ["marks", "Launch and landmarks"]],
      },
      certified: {
        zone: "certified",
        title: "Stay inside the certified area",
        lead: "Stay out of:",
        text: "the rest of the reservoir (restricted). Supervised groups use this area too.",
        legend: [["zone", "Certified area"], ["closed", "Restricted"], ["marks", "Launch and landmarks"]],
      },
    },
  },
};

// A spot's own modes (a reservoir names its zones), or the sea modes below.
export const MODES = {
  inside: {
    title: "Stay inside the demarcated area",
    lead: "Stay out of:",
    text: "everything beyond the floating barrier (the gaps \u2715 are not for you), and off the rocks along the beach (red).",
    legend: [["paddle", "Paddle here"], ["out", "Stay out"], ["rocks", "Rocks, out of bounds"], ["barrierX", "Barrier, \u2715 gap"]],
  },
  beyond: {
    title: "You may go beyond the barrier",
    lead: "Way out:",
    text: "only through a gap \u25cb, never over the barrier. Then paddle along the edge of the sailing zone or cross it at a kayak crossing (green). Keep out of restricted areas (hatched) and off the rocks (red).",
    legend: [["demarcated", "Demarcated area"], ["barrierO", "Barrier, \u25cb gap"], ["sailing", "Sailing zone"], ["crossing", "Kayak crossing"], ["restricted", "Restricted"], ["rocks", "Rocks, out of bounds"]],
  },
  sail: {
    title: "Sail inside the sailing zone",
    lead: "Way out:",
    text: "through a gap \u25cb in the floating barrier, then sail inside the sailing zone. Keep out of restricted areas (hatched).",
    legend: [["sailHere", "Sailing zone: sail here"], ["demarcated", "Demarcated area"], ["barrierO", "Barrier, \u25cb gap"], ["restricted", "Restricted"]],
  },
};

const modesOf = (z) => (z && z.modes) || MODES;

// The mode for a spot, activity and level, or null when the spot has no zones or the activity or level has no rule.
export function zoneMode(spotSlug, activitySlug, level) {
  const z = Object.prototype.hasOwnProperty.call(WATER_ZONES, spotSlug) ? WATER_ZONES[spotSlug] : null;
  const r = z && Object.prototype.hasOwnProperty.call(z.rules, activitySlug) ? z.rules[activitySlug] : null;
  if (!r) return null;
  const m = Object.prototype.hasOwnProperty.call(r, level) ? r[level] : r["*"];
  return Object.prototype.hasOwnProperty.call(modesOf(z), m) ? m : null;
}

const W = 547;
// A frame's size on the page, and a function from [latitude, longitude] to [x, y]. Plain degrees: near the equator
// a degree of longitude and of latitude are the same length on the ground.
export function projector(frame) {
  const k = W / (frame.east - frame.west);
  return { w: W, h: Math.round((frame.north - frame.south) * k), at: ([lat, lon]) => [(lon - frame.west) * k, (frame.north - lat) * k] };
}

// The grey "stay out" shape: everything on the sea side of the barrier, carried far past the frame.
export function outsideShape(barrier) {
  const first = barrier[0], last = barrier[barrier.length - 1];
  return [[first[0] + 1, first[1] - 1], [first[0] + 1, last[1] + 1], [last[0], last[1] + 1], ...barrier.slice().reverse(), [first[0], first[1] - 1]];
}

const NS = "http://www.w3.org/2000/svg";
let uid = 0;          // each picture gets its own ids, so two on one page never borrow each other's clip or hatching
const C = {
  sea: "#e3f2fd", coast: "#f6ead2", island: "#d9efd6", islandEdge: "#7cae86", label: "#5b6b86", ink: "#0d2c5b",
  out: "#7a8aa2", paddle: "#ffb07a", paddleEdge: "#e07a2e", demarcated: "#fbd9bf", demarcatedEdge: "#e9a877",
  sailing: "#c9d3f2", sailHere: "#8fa3ea", sailEdge: "#4a5fc1", barrier: "#1e5bd6", crossing: "#2e9d57", rocks: "#d32f2f",
  gapX: "#c62828", hatch: "#c77db3", hatchBg: "#f3d9ec", arrow: "#2a6fdb",
  closed: "#b9c4d4", closedEdge: "#8aa0bd", zone: "#7cc4ef", zoneEdge: "#1565c0",
};
export const COLOURS = C;

// The picture as an SVG element, or null when there is nothing to draw or the page cannot draw SVG.
//   fromDeg  where the wind blows from. knots  its speed. animate  false holds the arrows still.
export function waterZonesSvg(spotSlug, activitySlug, level, opts) {
  const mode = zoneMode(spotSlug, activitySlug, level);
  if (!mode || typeof document === "undefined" || typeof document.createElementNS !== "function") return null;
  const z = WATER_ZONES[spotSlug];
  const { fromDeg, knots, animate = true } = opts || {};
  try {
    const areas = z.style === "areas";             // zones over a reservoir or lake: see drawAreas
    const close = !areas && mode === "inside";
    const id = `wsk-wz-${++uid}`;
    const pj = projector(areas ? z.frame : close ? z.frames.beach : z.frames.area);
    const f = (p) => pj.at(p).map((v) => v.toFixed(1)).join(",");
    const poly = (a) => a.map(f).join(" ");
    const path = (a) => "M" + a.map((p) => f(p).replace(",", " ")).join(" L");
    const make = (tag, attrs, text, parent) => {
      const e = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
      if (text != null) e.textContent = text;
      if (parent) parent.appendChild(e);
      return e;
    };
    const svg = make("svg", { viewBox: `0 0 ${pj.w} ${pj.h}`, width: "100%", role: "img",
      "aria-label": `Water zones map, north up, not for navigation. ${modesOf(z)[mode].title}.` });
    const defs = make("defs", {}, null, svg);
    const clip = make("clipPath", { id: `${id}-clip` }, null, defs);
    make("rect", { width: pj.w, height: pj.h, rx: 12 }, null, clip);
    const pat = make("pattern", { id: `${id}-hatch`, width: 7, height: 7, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, null, defs);
    make("rect", { width: 7, height: 7, fill: C.hatchBg }, null, pat);
    make("line", { x1: 0, y1: 0, x2: 0, y2: 7, stroke: C.hatch, "stroke-width": 2.5 }, null, pat);
    const g = make("g", { "clip-path": `url(#${id}-clip)` }, null, svg);
    let flow;
    if (areas) flow = drawAreas(z, z.modes[mode], pj, make, g, poly);
    else {
      make("rect", { width: pj.w, height: pj.h, fill: C.sea }, null, g);
      if (close) make("polygon", { points: poly(outsideShape(z.barrier)), fill: C.out, opacity: 0.38, "data-z": "out" }, null, g);
      make("polygon", { points: poly(z.land.coast), fill: C.coast }, null, g);
      for (const isl of z.land.islands) make("polygon", { points: poly(isl), fill: C.island, stroke: C.islandEdge, "stroke-width": 0.8 }, null, g);
      if (!close) {
        make("polygon", { points: poly(z.sailing), fill: mode === "sail" ? C.sailHere : C.sailing, opacity: mode === "sail" ? 0.8 : 0.75,
          stroke: mode === "sail" ? C.sailEdge : "none", "stroke-width": 1.5, "data-z": "sailing" }, null, g);
        for (const r of z.restricted) make("polygon", { points: poly(r), fill: `url(#${id}-hatch)`, stroke: C.hatch, "data-z": "restricted" }, null, g);
      }
      make("polygon", { points: poly([...z.barrier, ...z.beachEdge]), fill: close ? C.paddle : C.demarcated,
        stroke: close ? C.paddleEdge : C.demarcatedEdge, "stroke-width": 1.3, "data-z": "demarcated" }, null, g);
      make("path", { d: path(z.barrier), fill: "none", stroke: C.barrier, "stroke-width": close ? 3.5 : 3, "stroke-dasharray": close ? "1 7" : "1 5", "stroke-linecap": "round" }, null, g);
      for (const r of z.rocks) make("path", { d: path(r), stroke: C.rocks, "stroke-width": close ? 6 : 4.5, "stroke-linecap": "round", "data-z": "rocks" }, null, g);
      if (mode === "beyond") for (const c of z.crossings) make("path", { d: path(c), stroke: C.crossing, "stroke-width": 2.5, "stroke-dasharray": "6 5", fill: "none", "data-z": "crossing" }, null, g);
      for (const gp of z.gaps) {
        const [x, y] = pj.at(gp);
        if (close) make("path", { d: `M${(x - 6).toFixed(1)} ${(y - 6).toFixed(1)} L${(x + 6).toFixed(1)} ${(y + 6).toFixed(1)} M${(x + 6).toFixed(1)} ${(y - 6).toFixed(1)} L${(x - 6).toFixed(1)} ${(y + 6).toFixed(1)}`, stroke: C.gapX, "stroke-width": 3, "data-z": "gap" }, null, g);
        else {
          make("circle", { cx: x.toFixed(1), cy: y.toFixed(1), r: 6, fill: "#ffffff", stroke: C.barrier, "stroke-width": 2.2, "data-z": "gap" }, null, g);
          if (mode === "beyond") make("text", { x: (x - 4).toFixed(1), y: (y - 10).toFixed(1), "text-anchor": "middle", "font-size": 11, "font-weight": 800, fill: C.barrier }, "Gap", g);
        }
      }
      flow = make("g", { opacity: 0.6 }, null, g);
      if (close) {
        for (const [name, lat, lon, row] of z.landmarks) {
          const [x, y] = pj.at([lat, lon]);
          const ly = y + 26 + row * 17;
          make("circle", { cx: x.toFixed(1), cy: (y + 4).toFixed(1), r: 3.5, fill: C.ink }, null, g);
          make("line", { x1: x.toFixed(1), y1: (y + 6).toFixed(1), x2: x.toFixed(1), y2: (ly - 10).toFixed(1), stroke: C.ink, "stroke-width": 0.8 }, null, g);
          const anchor = x > pj.w - 110 ? "end" : x < 90 ? "start" : "middle";
          make("text", { x: (anchor === "end" ? x + 8 : x).toFixed(1), y: ly.toFixed(1), "text-anchor": anchor, "font-size": 11, "font-weight": 700, fill: C.ink }, name, g);
        }
        const [sx, sy] = pj.at([z.frames.beach.north - 0.0012, (z.frames.beach.west + z.frames.beach.east) / 2]);
        make("text", { x: sx.toFixed(1), y: (sy + 6).toFixed(1), "text-anchor": "middle", "font-size": 16, "font-weight": 800, fill: "#3d4b60" }, "Stay out", g);
      } else {
        for (const [name, lat, lon, size] of z.areaLabels) {
          const [x, y] = pj.at([lat, lon]);
          make("text", { x: x.toFixed(1), y: y.toFixed(1), "text-anchor": "middle", "font-size": size, "font-weight": 600, fill: C.label }, name, g);
        }
        if (mode === "sail") {
          const [x, y] = pj.at([1.3905, 103.970]);
          make("text", { x: x.toFixed(1), y: y.toFixed(1), "text-anchor": "middle", "font-size": 12, "font-weight": 800, fill: "#2b3a8f" }, "Sail here", g);
        }
      }
    }
    make("text", { x: pj.w - 30, y: 26, "text-anchor": "middle", "font-size": 13, "font-weight": 600, fill: C.ink }, "N", g);
    make("path", { d: `M${pj.w - 30} 31 V56`, stroke: C.ink, "stroke-width": 1.6 }, null, g);

    if (typeof fromDeg === "number" && Number.isFinite(fromDeg) && typeof knots === "number" && Number.isFinite(knots) && knots >= 1) {
      const plan = arrowPlan({ viewBox: [pj.w, pj.h] }, norm(fromDeg + 180), knots);
      const nodes = plan.arrows.map(() => make("path", {
        d: `M${-plan.len},0H0M${-plan.head},${-0.75 * plan.head}L0,0L${-plan.head},${0.75 * plan.head}`, fill: "none", stroke: C.arrow, "stroke-width": 1.3, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke",
      }, null, flow));
      const draw = (sec) => plan.arrows.forEach((a, i) => {
        const p = arrowPose(plan, a, sec);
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

// A reservoir: the water greyed as restricted, the mode's zone picked out and labelled, landmarks and labels on top.
// Returns the group the wind arrows go in.
function drawAreas(z, m, pj, make, g, poly) {
  make("rect", { width: pj.w, height: pj.h, fill: C.coast }, null, g);
  make("polygon", { points: poly(z.water), fill: C.closed, stroke: C.closedEdge, "stroke-width": 1, "data-z": "closed" }, null, g);
  const zone = z.zones[m.zone];
  make("polygon", { points: poly(zone), fill: C.zone, stroke: C.zoneEdge, "stroke-width": 1.6, "stroke-dasharray": "4 3", "data-z": "zone" }, null, g);
  const flow = make("g", { opacity: 0.55 }, null, g);
  const [cx, cy] = zone.map(pj.at).reduce(([a, b], [x, y]) => [a + x / zone.length, b + y / zone.length], [0, 0]);
  make("text", { x: cx.toFixed(1), y: (cy + 4).toFixed(1), "text-anchor": "middle", "font-size": 12, "font-weight": 800, fill: "#0b3a6b" }, "Paddle here", g);
  for (const [name, lat, lon, size, colour] of z.labels) {
    const [x, y] = pj.at([lat, lon]);
    make("text", { x: x.toFixed(1), y: y.toFixed(1), "text-anchor": "middle", "font-size": size, "font-weight": size > 11 ? 800 : 400, fill: colour }, name, g);
  }
  for (const [name, lat, lon, side] of z.marks) {
    const [x, y] = pj.at([lat, lon]);
    make("circle", { cx: x.toFixed(1), cy: y.toFixed(1), r: 4, fill: C.ink, "data-z": "mark" }, null, g);
    const at = { right: [x + 7, y + 4, "start"], left: [x - 7, y - 8, "end"], above: [x, y - 9, "middle"] }[side] || [x + 7, y + 4, "start"];
    make("text", { x: at[0].toFixed(1), y: at[1].toFixed(1), "text-anchor": at[2], "font-size": 10, "font-weight": 700, fill: C.ink }, name, g);
  }
  return flow;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

const liveWind = (wind) => wind && wind.stale !== true && Number.isFinite(wind.from_deg) ? wind : null;

// The card's pieces, or null when there is nothing to show: top is the tag and the picture, bottom is the heading,
// what to stay out of or how to get out, a legend and the credit. The wind card can carry them (see app.js).
export function waterZonesParts({ spot, activity, level, wind } = {}) {
  const mode = zoneMode(spot, activity, level);
  if (!mode) return null;
  const w = liveWind(wind);
  const svg = waterZonesSvg(spot, activity, level, { fromDeg: w && w.from_deg, knots: w && w.knots, animate: true });
  if (!svg) return null;
  const m = modesOf(WATER_ZONES[spot])[mode];
  const wrap = el("div", "wz-map");
  wrap.appendChild(svg);
  const p = el("p", "wz-text");
  p.appendChild(el("strong", null, m.lead));
  p.appendChild(el("span", null, ` ${m.text}`));
  const legend = el("div", "wz-legend");
  for (const [key, label] of m.legend) {
    const item = el("span");
    item.appendChild(el("i", `wz-sw wz-sw-${key}`));
    item.appendChild(el("span", null, label));
    legend.appendChild(item);
  }
  return {
    top: [el("span", "wz-tag", w ? "Water zones, with the wind now" : "Water zones"), wrap],
    bottom: [el("h3", "wz-title", m.title), p, legend, el("p", "wz-credit", WATER_ZONES[spot].credit)],
  };
}

// The card on its own into host. Hides host and returns false when there is nothing to show.
export function renderWaterZones(host, opts) {
  if (!host) return false;
  const parts = waterZonesParts(opts || {});
  if (!parts) { host.replaceChildren(); host.hidden = true; return false; }
  host.replaceChildren(...parts.top, ...parts.bottom);
  host.hidden = false;
  return true;
}
