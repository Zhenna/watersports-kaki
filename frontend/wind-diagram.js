// Wind direction diagram: thin animated arrows and a compass ring, drawn as SVG.
// Pure helpers are exported so they can be tested in Node. The DOM is only touched in createWindDiagram.
//
// Input is observations.wind from the conditions API. Direction is where the wind blows FROM.
// It fails closed: a missing, stale or invalid reading shows no arrows and says so.
// The shoreline is drawn only when the API sends spot.launch_point (draft or reviewed, labelled as such).
// It draws no sectors and no wording about suitability. Those wait for reviewed data.

const NS = "http://www.w3.org/2000/svg";
const W = 480, H = 150, CX = 240, CY = 80, R = 56;
const LANE_GAP = 18, ARROW_SPACING = 100;
// Arrow sizes are set for a picture REF_W units wide. A wider picture shown at the same width on the page scales them up
// by its own width over REF_W, so one reading looks the same on every card: the same length, speed and spacing.
export const REF_W = 480;
const P16 = ["N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW"];

export function norm(d) { return ((d % 360) + 360) % 360; }
export function compass(d) { return P16[Math.round(norm(d) / 22.5) % 16]; }
export function vec(deg) { const r = deg * Math.PI / 180; return [Math.sin(r), -Math.cos(r)]; }
export function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
const isNum = (v) => typeof v === "number" && Number.isFinite(v);

// Largest gap in degrees between any two directions, going the short way round.
export function angularSpread(degs) {
  let max = 0;
  for (let i = 0; i < degs.length; i++) {
    for (let j = i + 1; j < degs.length; j++) {
      const diff = Math.abs(norm(degs[i]) - norm(degs[j]));
      max = Math.max(max, Math.min(diff, 360 - diff));
    }
  }
  return max;
}

export function arrowSpeedPx(knots) { return clamp(14 + knots * 4.5, 14, 110); }
export function arrowLengthPx(knots) { return clamp(10 + knots * 1.8, 12, 34); }

// The flowing arrows for a w by h picture: lanes LANE_GAP apart across the wind, and arrows ARROW_SPACING apart along
// each lane, so how crowded they look does not depend on the wind's direction. Everything is scaled by w / REF_W.
// Each arrow has an offset across the wind and a phase along its lane; arrowAt says where it is at a moment.
export function arrowField(w, h, toDeg, knots) {
  const k = w / REF_W;
  const [dx, dy] = vec(toDeg), px = -dy, py = dx;
  const alongExtent = Math.abs(dx) * w + Math.abs(dy) * h;
  const perpExtent = Math.abs(px) * w + Math.abs(py) * h;
  const gap = LANE_GAP * k;
  const lanes = Math.ceil(perpExtent / gap) + 1;
  const len = arrowLengthPx(knots) * k;
  const cycle = alongExtent + 2 * len;
  const perLane = Math.max(1, Math.round(cycle / (ARROW_SPACING * k)));
  const arrows = [];
  for (let i = 0; i < lanes; i++) {
    // each lane is shifted by a different fraction of the spacing, so neighbouring lanes never line up into stripes
    for (let j = 0; j < perLane; j++) arrows.push({ offset: (i - (lanes - 1) / 2) * gap, phase: (((i * 0.618) % 1) + j) / perLane });
  }
  return { toDeg, len, head: 4 * k, cycle, speed: arrowSpeedPx(knots) * k, gap, perLane, arrows, cx: w / 2, cy: h / 2 };
}

// Where one arrow of a field is, how it is turned and how faint it is, sec seconds in. It fades in, crosses and fades out.
export function arrowAt(field, arrow, sec) {
  const [dx, dy] = vec(field.toDeg), px = -dy, py = dx;
  const f = ((sec * field.speed) / field.cycle + arrow.phase) % 1;
  const s = (f - 0.5) * field.cycle;
  return { x: field.cx + dx * s + px * arrow.offset, y: field.cy + dy * s + py * arrow.offset, rot: field.toDeg - 90, opacity: Math.sin(Math.PI * f) * 0.95 };
}

// Turns observations.wind into what the diagram should show.
function windState(wind) {
  const none = { status: "unavailable", main: "Wind direction unavailable", sub: "No arrows are shown without a current reading." };
  if (!wind || typeof wind !== "object") return none;
  if (wind.stale === true) {
    return { status: "unavailable", main: "Wind reading is out of date", sub: "No arrows are shown without a current reading." };
  }
  if (!isNum(wind.from_deg) || wind.from_deg < 0 || wind.from_deg > 360) return none;

  const fromDeg = norm(wind.from_deg);
  const toDeg = norm(fromDeg + 180);
  const station = wind.direction_station && wind.direction_station.station_name;
  const dirId = wind.direction_station && wind.direction_station.station_id;
  const others = (Array.isArray(wind.readings) ? wind.readings : [])
    .filter((r) => r && isNum(r.direction_deg) && r.station_id !== dirId)
    .map((r) => norm(r.direction_deg));
  const disagree = others.length > 0 && angularSpread([fromDeg, ...others]) > 45;

  const base = { fromDeg, toDeg, others, disagree, knots: null, station };
  const sub = [`Blowing toward ${compass(toDeg)} (${Math.round(toDeg)}\u00b0)`];
  if (station) sub.push(`direction from ${station}`);
  let subText = sub.join(", ") + ".";
  if (disagree) subText += " Nearby stations report different directions (hollow dots).";

  if (!isNum(wind.knots) || wind.knots < 0) {
    return { ...base, status: "no_speed", main: `Wind from ${compass(fromDeg)} (${Math.round(fromDeg)}\u00b0)`, sub: subText + " Speed unavailable, so no arrows." };
  }
  if (wind.knots < 1) {
    return { ...base, status: "calm", knots: wind.knots, main: `Wind from ${compass(fromDeg)} (${Math.round(fromDeg)}\u00b0)`, sub: subText + " Calm, so no arrows." };
  }
  return { ...base, status: "ok", knots: wind.knots, main: `Wind from ${compass(fromDeg)} (${Math.round(fromDeg)}\u00b0)`, sub: subText };
}

// spot.launch_point from the API, checked again here. Anything odd means no shoreline is drawn.
export function shoreState(lp) {
  if (!lp || typeof lp !== "object") return null;
  const shore = lp.shore_bearing_deg, sea = lp.sea_bearing_deg;
  if (!isNum(shore) || !isNum(sea) || shore < 0 || shore > 360 || sea < 0 || sea > 360) return null;
  const gap = norm(sea - shore);
  if (Math.abs(gap - 90) > 15 && Math.abs(gap - 270) > 15) return null; // sea must lie across the shore
  const name = typeof lp.name === "string" && lp.name.trim() ? lp.name.trim() : null;
  return { shoreDeg: norm(shore), seaDeg: norm(sea), name, draft: lp.review_status !== "reviewed" };
}

// The corner farthest on the land side and the corner farthest on the sea side, for the Land and Sea labels.
export function labelCorners(seaDeg) {
  const [sx, sy] = vec(seaDeg);
  const corners = [[14, 22], [W - 14, 22], [14, H - 10], [W - 14, H - 10]];
  let land = null, sea = null, lo = Infinity, hi = -Infinity;
  for (const c of corners) {
    const d = (c[0] - CX) * sx + (c[1] - CY) * sy;
    if (d < lo) { lo = d; land = c; }
    if (d > hi) { hi = d; sea = c; }
  }
  return { land, sea };
}

const CLASS_LABEL = { onshore: "Onshore", cross_shore: "Cross-shore", offshore: "Offshore" };

// guidance.direction from the API: the wind's class against the shore. Anything odd means no label.
export function directionState(d) {
  if (!d || typeof d !== "object" || !CLASS_LABEL[d.class]) return null;
  const others = (Array.isArray(d.other_classes) ? d.other_classes : [])
    .filter((c) => CLASS_LABEL[c] && c !== d.class);
  return {
    label: CLASS_LABEL[d.class],
    differ: others.map((c) => CLASS_LABEL[c].toLowerCase()),
    draft: d.review_status !== "reviewed",
  };
}

// Cautions that belong with the shore picture (the offshore flags), as the wind card would show them:
// [{severity, label, message}]. Anything odd is dropped rather than shown half-formed.
const NOTE_SEVERITIES = new Set(["info", "caution", "advise_against", "hazard"]);
export function cleanNotes(notes) {
  return (Array.isArray(notes) ? notes : [])
    .filter((n) => n && typeof n.message === "string" && n.message.trim() && NOTE_SEVERITIES.has(n.severity))
    .map((n) => ({ severity: n.severity, label: typeof n.label === "string" && n.label ? n.label : "Note", message: n.message }));
}

export function diagramState(wind, launchPoint, direction, notes) {
  const st = windState(wind);
  const shore = shoreState(launchPoint);
  // The class comes from the same reading as the arrows, so it is hidden when that reading is not usable.
  const usable = st.status === "ok" || st.status === "calm" || st.status === "no_speed";
  const dir = usable ? directionState(direction) : null;
  let sub = st.sub;
  if (dir && dir.differ.length) sub += ` Other stations read as ${dir.differ.join(" and ")}.`;
  if (shore) sub += ` Shoreline about ${Math.round(shore.shoreDeg)}\u00b0${shore.draft ? ", draft" : ""}.`;
  return { ...st, shore, dir, sub, notes: cleanNotes(notes) };
}

const CSS = `
.wsk-wd .wd-svg{display:block;width:100%;height:auto;margin-top:8px}
.wsk-wd .wd-bg{fill:#eef5fd}
.wsk-wd .wd-land{fill:#f9ecd8}
.wsk-wd .wd-sea{fill:#d3e6f8}
.wsk-wd .wd-shore{stroke:#0d2c5b;stroke-width:2.2;fill:none;vector-effect:non-scaling-stroke}
.wsk-wd .wd-lbl{font:600 12px Inter,system-ui,sans-serif;fill:#5b6b86;paint-order:stroke;stroke-width:3px;stroke-linejoin:round}
.wsk-wd .wd-lbl.l{stroke:#f9ecd8}
.wsk-wd .wd-lbl.s{stroke:#d3e6f8}
.wsk-wd .wd-ring{fill:none;stroke:#0d2c5b;stroke-opacity:.25;stroke-width:1;vector-effect:non-scaling-stroke}
.wsk-wd .wd-n{font:600 14px Inter,system-ui,sans-serif;fill:#0d2c5b;text-anchor:middle}
.wsk-wd .wd-arrow{fill:none;stroke:#2a6fdb;stroke-width:1.3;stroke-linecap:round;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.wsk-wd .wd-from{fill:#2a6fdb;stroke:#fff;stroke-width:2;vector-effect:non-scaling-stroke}
.wsk-wd .wd-other{fill:#fff;stroke:#0d2c5b;stroke-opacity:.6;stroke-width:1.2;vector-effect:non-scaling-stroke}
.wsk-wd .wd-main{margin:8px 0 0;font-weight:600}
.wsk-wd .wd-main .pill{margin-left:8px;vertical-align:middle}
.wsk-wd .wd-sub{margin:.4rem 0 0}
.wsk-wd .wd-notes{margin-top:.6rem}
.wsk-wd .wd-details{margin-top:.6rem}
`;

function svgEl(name, attrs, parent) {
  const n = document.createElementNS(NS, name);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(n);
  return n;
}
function htmlEl(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function buildDiagram(host) {
  const head = document.head;
  if (head && !document.getElementById("wsk-wd-css")) {
    const st = document.createElement("style");
    st.id = "wsk-wd-css";
    st.textContent = CSS + "#wind-diagram-panel{margin-top:16px}";
    head.appendChild(st);
  }
  const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  host.classList.add("wsk-wd");
  host.hidden = true;

  // Static structure, built once.
  const tagrow = htmlEl("div", "tagrow");
  tagrow.appendChild(htmlEl("span", "chip-tag", "Wind direction"));
  const stationLabel = htmlEl("span", "small");
  tagrow.appendChild(stationLabel);

  const svg = svgEl("svg", { class: "wd-svg", viewBox: `0 0 ${W} ${H}`, role: "img" });
  const defs = svgEl("defs", {}, svg);
  const clip = svgEl("clipPath", { id: "wsk-wd-clip" }, defs);
  svgEl("rect", { width: W, height: H, rx: 12 }, clip);
  const frame = svgEl("g", { "clip-path": "url(#wsk-wd-clip)" }, svg);
  svgEl("rect", { class: "wd-bg", width: W, height: H }, frame);
  const scene = svgEl("g", {}, frame);
  const flow = svgEl("g", {}, frame);
  svgEl("circle", { class: "wd-ring", cx: CX, cy: CY, r: R }, frame);
  const nTick = svgEl("text", { class: "wd-n", x: CX, y: 15 }, frame);
  nTick.textContent = "N";
  const otherDots = svgEl("g", {}, frame);
  const fromDot = svgEl("circle", { class: "wd-from", r: 5.5, cx: CX, cy: CY }, frame);

  const main = htmlEl("p", "wd-main");
  const notesEl = htmlEl("ul", "flags wd-notes");
  notesEl.hidden = true;
  const sub = htmlEl("p", "small wd-sub");
  const details = htmlEl("details", "wd-details");          // built once, so a refresh keeps it open or shut
  details.append(htmlEl("summary", null, "Details"), sub);
  const live = htmlEl("div");
  live.setAttribute("aria-live", "polite");
  live.append(main, notesEl, details);
  // Another card's picture can take this card's place (merge): its top goes above the words and its bottom below,
  // and this card's own tag and picture are hidden. The words, cautions and Details stay as they are.
  const top = htmlEl("div", "wd-top"), bottom = htmlEl("div", "wd-bottom");
  host.append(tagrow, svg, top, live, bottom);
  let merged = false;

  let arrows = [];
  let current = null;
  let raf = null;
  let t0 = null;

  function stop() { if (raf != null) cancelAnimationFrame(raf); raf = null; }

  let field = null;
  function buildPool(toDeg, knots) {
    flow.replaceChildren();
    field = arrowField(W, H, toDeg, knots);
    const { len, head: hd } = field;
    arrows = field.arrows.map((a) => ({ ...a, node: svgEl("path", { class: "wd-arrow", d: `M${-len},0H0M${-hd},${-0.75 * hd}L0,0L${-hd},${0.75 * hd}` }, flow) }));
  }

  function frameAt(sec) {
    for (const a of arrows) {
      const p = arrowAt(field, a, sec);
      a.node.setAttribute("transform", `translate(${p.x.toFixed(1)} ${p.y.toFixed(1)}) rotate(${p.rot})`);
      a.node.setAttribute("opacity", p.opacity.toFixed(2));
    }
  }

  function tick(ts) {
    if (t0 == null) t0 = ts;
    frameAt((ts - t0) / 1000);
    raf = requestAnimationFrame(tick);
  }

  function render() {
    stop();
    host.hidden = false;
    const showArrows = current.status === "ok" && !merged;
    const showDot = current.status === "ok" || current.status === "calm" || current.status === "no_speed";
    flow.replaceChildren();
    otherDots.replaceChildren();
    scene.replaceChildren();
    fromDot.style.display = showDot ? "" : "none";

    const shore = current.shore;
    if (shore) {
      const g = svgEl("g", { transform: `rotate(${shore.seaDeg - 180} ${CX} ${CY})` }, scene);
      svgEl("rect", { class: "wd-land", x: -600, y: -600, width: 1680, height: 600 + CY }, g);
      svgEl("rect", { class: "wd-sea", x: -600, y: CY, width: 1680, height: 700 }, g);
      svgEl("line", { class: "wd-shore", x1: -600, y1: CY, x2: 1080, y2: CY }, g);
      const { land, sea } = labelCorners(shore.seaDeg);
      for (const [pt, cls, text] of [[land, "l", "Land"], [sea, "s", "Sea"]]) {
        const t = svgEl("text", { class: `wd-lbl ${cls}`, x: pt[0], y: pt[1], "text-anchor": pt[0] < CX ? "start" : "end" }, scene);
        t.textContent = text;
      }
      const place = shore.name ? `Shore at ${shore.name}` : "Shoreline";
      stationLabel.textContent = shore.draft ? `${place} (draft)` : place;
    } else {
      stationLabel.textContent = current.station || "";
    }

    if (showDot) {
      const [vx, vy] = vec(current.fromDeg);
      fromDot.setAttribute("cx", CX + vx * R);
      fromDot.setAttribute("cy", CY + vy * R);
      for (const d of current.others) {
        const [ox, oy] = vec(d);
        svgEl("circle", { class: "wd-other", r: 3.5, cx: CX + ox * R, cy: CY + oy * R }, otherDots);
      }
    }
    main.replaceChildren(htmlEl("span", null, current.main));
    let dirText = "";
    if (current.dir) {
      dirText = `${current.dir.label}${current.dir.draft ? " (draft)" : ""}`;
      main.appendChild(htmlEl("span", "pill", dirText));
      if (current.dir.differ.length) main.appendChild(htmlEl("span", "pill", "Stations differ"));
      dirText = `, ${dirText}`;
    }
    notesEl.replaceChildren();
    for (const n of current.notes) {
      const li = htmlEl("li", `flag ${n.severity}`);
      li.append(htmlEl("span", "flag-label", n.label), htmlEl("span", null, n.message));
      notesEl.appendChild(li);
    }
    notesEl.hidden = current.notes.length === 0;
    sub.textContent = current.sub;
    svg.setAttribute("aria-label", `${current.main}${dirText}. ${current.sub}`);

    if (showArrows) {
      buildPool(current.toDeg, current.knots);
      t0 = null;
      if (reduced) frameAt(0.35);
      else raf = requestAnimationFrame(tick);
    }
  }

  function onVisibility() {
    if (!current) return;
    if (document.hidden) stop();
    else render();
  }
  if (typeof document.addEventListener === "function") document.addEventListener("visibilitychange", onVisibility);

  return {
    // wind: observations.wind. launchPoint: spot.launch_point. direction: guidance.direction. notes: the offshore
    // cautions to show under the headline. Any may be missing.
    update(wind, launchPoint, direction, notes) { current = diagramState(wind, launchPoint, direction, notes); render(); },
    clear() { stop(); current = null; flow.replaceChildren(); scene.replaceChildren(); host.hidden = true; },
    merge(topNodes, bottomNodes) {
      merged = !!(topNodes && topNodes.length);
      tagrow.hidden = merged;
      tagrow.style.display = merged ? "none" : "";          // .tagrow sets display, which would beat hidden
      svg.style.display = merged ? "none" : "";
      top.replaceChildren(...(merged ? topNodes : []));
      bottom.replaceChildren(...(merged && bottomNodes ? bottomNodes : []));
      if (current) render();
    },
    destroy() {
      stop();
      if (typeof document.removeEventListener === "function") document.removeEventListener("visibilitychange", onVisibility);
      host.replaceChildren();
    },
  };
}

// Builds the panel inside `host` (a <section class="card">). Returns { update, clear, destroy }.
// The panel is built on first use, and it can never break the rest of the page: if the page has no
// usable DOM, or drawing throws, the diagram switches itself off and the conditions cards carry on.
export function createWindDiagram(host) {
  let inner = null;
  let off = false;

  function disable(err) {
    off = true;
    if (err && typeof console !== "undefined") console.error("Wind diagram turned off:", err);
    try { if (host) host.hidden = true; } catch (e) { /* nothing to hide */ }
  }

  function get() {
    if (inner || off) return inner;
    if (!host || typeof document === "undefined" || typeof document.createElementNS !== "function") {
      off = true;
      return null;
    }
    try { inner = buildDiagram(host); } catch (err) { disable(err); }
    return inner;
  }

  return {
    // true when the card was drawn. The page relies on it: cautions move here only when they will be seen.
    update(wind, launchPoint, direction, notes) {
      const d = get();
      if (!d) return false;
      try { d.update(wind, launchPoint, direction, notes); return true; } catch (err) { disable(err); return false; }
    },
    clear() { if (inner) { try { inner.clear(); } catch (err) { disable(err); } } },
    // Put another card's picture (top) and words (bottom) in this card, or take them out again with nothing.
    // true when they went in.
    merge(topNodes, bottomNodes) {
      if (!inner || off) return false;
      try { inner.merge(topNodes, bottomNodes); return !!(topNodes && topNodes.length); } catch (err) { disable(err); return false; }
    },
    destroy() { if (inner) { try { inner.destroy(); } catch (err) { /* already gone */ } } inner = null; },
  };
}
