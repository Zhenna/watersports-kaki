// The expedition option for kayaking: small pure helpers (which part of the day a trip touches, the closing-time
// lines, the tide text for the trip, the route facts) and the Plan ahead card for it.
//
// The settings (routes, start times, closing hours) and the ratings come from the server, already cleaned. Nothing
// here decides whether a trip is safe: it picks which of the server's ratings applies to the start time and says why.
//
// Everything is set with textContent, never innerHTML. It carries its own stylesheet, scoped to #expedition-plan.
// It makes no network requests. All state (the chosen day, the start time) is kept by the page and handed in.

import { forecastDates, ratingView, weatherTitle } from "./lib.js";
import { factsGroup } from "./outlook-card.js";
import { isGeoRoute, routeMapSvg } from "./route-maps.js";
import { OG_DESCRIPTION, OG_IMAGE_URL, OG_TITLE } from "./session-share.js";

// ---------- pure helpers ----------

// 9.5 -> "09:30". Rounds to the nearest minute, so a fraction of an hour that is not exact still reads right.
export function clockText(hours) {
  const m = Math.round(Number(hours) * 60);
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

// The routes a skill level is offered: those whose minimum level is this one or lower. Same rule as the server.
export function routesForLevel(settings, levelKeys, level) {
  if (!settings || !Array.isArray(settings.routes) || !Array.isArray(levelKeys)) return [];
  const idx = levelKeys.indexOf(level);
  if (idx < 0) return [];
  return settings.routes.filter((r) => levelKeys.indexOf(r.min_level) >= 0 && levelKeys.indexOf(r.min_level) <= idx);
}

// A start time from a link or a slider, put on the slider's grid and inside its range. Anything unusable is the default.
export function snapStart(value, start) {
  if (!start || typeof start !== "object") return null;
  if (!(typeof value === "number" || (typeof value === "string" && value.trim() !== ""))) return start.default;
  const n = Number(value);
  if (!Number.isFinite(n)) return start.default;
  const clamped = Math.min(start.latest, Math.max(start.earliest, n));
  const steps = Math.round((clamped - start.earliest) / start.step);
  return Math.round((start.earliest + steps * start.step) * 1e6) / 1e6;
}

// Where the fixed-length window sits on the day's timeline, as percentages. The timeline runs from the earliest start to
// the latest start plus the window, so the block never changes width: it only moves.
export function windowGeometry(start, windowHours, startH) {
  const span = start.latest + windowHours - start.earliest;
  return { span, leftPct: ((startH - start.earliest) / span) * 100, widthPct: (windowHours / span) * 100 };
}

// A start time from where the block was dragged: x is the pointer's distance from the timeline's left edge, grab is how
// far into the block it was picked up. The result is on the slider's grid and inside its range.
export function startFromPointer(x, grab, trackWidth, start, windowHours) {
  if (!(trackWidth > 0)) return null;
  const span = start.latest + windowHours - start.earliest;
  return snapStart(start.earliest + ((x - grab) / trackWidth) * span, start);
}

// What a key does to the start time, or null for a key that does nothing.
export function keyStart(key, startH, start) {
  const moves = { ArrowLeft: startH - start.step, ArrowDown: startH - start.step, ArrowRight: startH + start.step, ArrowUp: startH + start.step,
    PageDown: startH - 1, PageUp: startH + 1, Home: start.earliest, End: start.latest };
  return Object.prototype.hasOwnProperty.call(moves, key) ? snapStart(moves[key], start) : null;
}

// Which of the server's three ratings a trip gets: am (only the morning), am_pm (both halves) or pm (only the afternoon).
// The morning counts if the trip starts before it ends. The afternoon counts if the trip ends after the morning does.
export function windowKey(startH, windowHours, morningEnds) {
  const am = startH < morningEnds;
  const pm = startH + windowHours > morningEnds;
  if (am && pm) return "am_pm";
  if (am) return "am";
  if (pm) return "pm";
  return "am_pm";
}

const hoursWord = (h) => `${h} hour${h === 1 ? "" : "s"}`;
const hourWindow = (h) => `${h}-hour window`;       // "5-hour window"

// A warning when a full-length trip would end after the closing times we know of. Never rates anything.
export function closingNote(returnH, closing, windowHours) {
  if (!Array.isArray(closing) || closing.length === 0 || !Number.isFinite(returnH)) return null;
  const times = closing.map(clockText);
  const latest = closing[closing.length - 1], earliest = closing[0];
  const lead = `If your trip takes the full ${hoursWord(windowHours)}, you'd return after`;
  if (returnH > latest) return `${lead} ${times[times.length - 1]}, later than the closing times we know of. Check yours.`;
  if (returnH > earliest) {
    const list = times.length === 1 ? times[0] : `${times.slice(0, -1).join(", ")} or ${times[times.length - 1]}`;
    return `${lead} ${times[0]}. Some operators close at ${list}. Check yours.`;
  }
  return null;
}

// The route facts and the line about its status, for under the Route select.
export function routeFacts(route) {
  if (!route) return { facts: "", status: null };
  const facts = `${route.distance_km} km \u00b7 Allow about ${hoursWord(route.window_hours)}, depending on your group's pace \u00b7 Minimum ${route.min_paddlers} paddlers`;
  const pending = route.status !== "verified", illustrative = route.geometry !== "verified" && !isGeoRoute(route.slug);
  let status = null;
  if (pending && illustrative) status = "Illustrative route \u00b7 Pending operator verification";
  else if (pending) status = "Route pending operator verification";
  else if (illustrative) status = "Illustrative route";
  return { facts, status };
}

const dayRecord = (payload, iso) => (payload && Array.isArray(payload.days) ? payload.days.find((d) => d && d.date === iso) : null) || null;

// The server's rating for a day and a window, or null.
export function windowSlot(payload, iso, key) {
  const d = dayRecord(payload, iso);
  const w = d && d.expedition && typeof d.expedition === "object" ? d.expedition[key] : null;
  return w && typeof w === "object" ? w : null;
}

// The band for a day's dot: the band of the window, or null when it was not rated.
export function dayDotBand(payload, iso, key) {
  const s = windowSlot(payload, iso, key);
  return s && s.rated && ["good", "marginal", "not_suitable"].includes(s.band) ? s.band : null;
}

// The tide at launch and at return for a start time, from the server's points, or nulls.
export function tidePoints(payload, iso, startH, windowHours) {
  const d = dayRecord(payload, iso);
  const pts = d && d.expedition_tide && typeof d.expedition_tide === "object" ? d.expedition_tide : {};
  const pick = (h) => {
    const p = pts[clockText(h)];
    return p && typeof p === "object" && (p.state === "rising" || p.state === "falling") && Number.isFinite(p.height_m) ? p : null;
  };
  return { launchAt: clockText(startH), returnAt: clockText(startH + windowHours), launch: pick(startH), ret: pick(startH + windowHours) };
}

export function tideSentence(label, at, p) {
  if (!p) return `At ${label}, ${at}: not available.`;
  return `At ${label}, ${at}: ${p.state}, about ${p.height_m.toFixed(1)} m${p.near === "low" || p.near === "high" ? ` (near ${p.near})` : ""}.`;
}

const kn1 = (x) => Number(x).toFixed(1);

// A plain sentence on what decided the band, in numbers. It names no threshold, because those are settings on the server.
export function whyText(slot, payload, iso, key, morningEnds) {
  if (!slot) return "";
  if (!slot.rated) return `Not rated: ${slot.not_rated_reason || "forecast missing"}.`;
  const d = dayRecord(payload, iso) || {};
  const w = d.wind && typeof d.wind === "object" ? d.wind : {};
  const low = Number(w.knots_low), high = Number(w.knots_high);
  const haveWind = Number.isFinite(low) && Number.isFinite(high);
  const avg = haveWind ? (low + high) / 2 : null;
  const slots = d.slots && typeof d.slots === "object" ? d.slots : {};
  const am = !!(slots.AM && slots.AM.thundery), pm = !!(slots.PM && slots.PM.thundery);
  const countsAm = key === "am" || key === "am_pm", countsPm = key === "pm" || key === "am_pm";
  const thunder = [countsAm && am ? "the morning" : null, countsPm && pm ? "the afternoon" : null].filter(Boolean);
  let text;
  if (slot.band === "not_suitable" && thunder.length) {
    text = `Thundery showers are forecast for ${thunder.join(" and ")}, which your window includes.`;
  } else if (slot.band === "not_suitable") {
    text = haveWind ? `The forecast high is ${kn1(high)} kn.` : "";
  } else if (slot.capped_from === "good") {
    text = (haveWind ? `Wind alone would be Good (average ${kn1(avg)} kn, forecast high ${kn1(high)} kn). ` : "") +
      "Capped at Marginal for an open-water crossing until waves and currents are assessed.";
  } else if (slot.band === "marginal") {
    text = haveWind ? `The average wind is ${kn1(avg)} kn.` : "";
  } else {
    text = haveWind ? `Average ${kn1(avg)} kn, forecast high ${kn1(high)} kn. Wind only.` : "";
  }
  const skipped = [];
  if (!countsAm && am) skipped.push(`The morning thunder doesn't count, because you start at or after ${clockText(morningEnds)}.`);
  if (!countsPm && pm) skipped.push("The afternoon thunder doesn't count, because your window ends before the afternoon.");
  return [text, ...skipped].filter(Boolean).join(" ");
}

// ---------- before you go ----------
// Shown on every expedition, at every location. Expeditions are only offered to 2 Star and above, so this reaches every
// level that can plan one. It names no operator: each location has its own outlet, and the location is not the operator.
// Anything a particular location's outlet asks on top of this goes in that spot's expedition operator_note.
export const EXPEDITION_RENTAL_NOTE = "Renting for an expedition: the rental outlet may not rent to a group it isn't confident in. " +
  "Contact them before the day with your group: who is going, who is leading, your most experienced paddlers, and " +
  "ideally everyone's certification and where it was obtained.";

// ---------- the wind on the route ----------
const NAMES16 = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
export const compass16 = (deg) => NAMES16[Math.round((((deg % 360) + 360) % 360) / 22.5) % 16];
const num = (x) => (typeof x === "number" && Number.isFinite(x) ? x : null);

// How a wind from fromDeg, with a speed range in knots, meets a leg heading headingDeg: how much of it is head or tail,
// and how much is cross, and from which side. The same speed on every leg: only the direction differs.
export function windAgainst(fromDeg, speed, headingDeg) {
  const d = ((((fromDeg - headingDeg + 540) % 360) - 180) * Math.PI) / 180;
  const h = Math.cos(d), c = Math.sin(d);
  const range = (f) => [Math.abs(f) * speed[0], Math.abs(f) * speed[1]];
  return { head: h >= 0, along: range(h), side: c >= 0 ? "right" : "left", across: range(c), mainIsAlong: Math.abs(h) >= Math.abs(c) };
}

// A speed or a range in knots. One station gives one number, and a range that rounds to one number is said once: "2.2 kn".
const knRange = (r) => (kn1(r[0]) === kn1(r[1]) ? `${kn1(r[0])} kn` : `${kn1(r[0])}\u2013${kn1(r[1])} kn`);

// Whole knots for the legs: the headings are approximate and the wind is read away from the route, so tenths would claim
// more than is known. Under half a knot is "under 1 kn".
const knWhole = (r) => {
  const a = Math.round(r[0]), b = Math.round(r[1]);
  if (b < 1) return "under 1 kn";
  return a === b ? `about ${b} kn` : `about ${Math.max(a, 1)}\u2013${b} kn`;
};

// Below this (the top of the speed range, in knots) no leg stands out, and the card says only that.
export const LEGS_LIGHT_KN = 5;
// A leg is "into the wind" when the wind comes from within 60 degrees of the bow, and "across" when it comes from within
// 45 degrees of the beam.
const HEAD_COS = 0.5, CROSS_SIN = Math.SQRT1_2;

// The rows of the legs card's details: the main part of the wind on each leg, in whole knots. None when there is no wind
// direction, no speed or no legs.
export function legRowsFor(route, fromDeg, speed) {
  if (!route || !Array.isArray(route.legs) || route.legs.length === 0 || num(fromDeg) === null) return [];
  if (!Array.isArray(speed) || num(speed[0]) === null || num(speed[1]) === null) return [];
  const approx = route.geometry !== "verified";
  return route.legs.map((leg) => {
    const a = windAgainst(fromDeg, speed, leg.heading_deg);
    const main = a.mainIsAlong ? `${a.head ? "Headwind" : "Tailwind"} ${knWhole(a.along)}` : `Crosswind from the ${a.side} ${knWhole(a.across)}`;
    return { label: leg.label, name: leg.name, heading: `heading ${approx ? "about " : ""}${compass16(leg.heading_deg)}`, main };
  });
}

// One plain sentence about the wind on the route: which leg will be hardest, and why. null when there is nothing to read
// (no legs, no direction or no speed). In light wind it says so and names no leg.
//   kind  "light", "head" (a leg into the wind), "cross" (a strong wind across a leg) or "easy" (no leg into or across it)
export function legSummary(route, fromDeg, speed) {
  if (legRowsFor(route, fromDeg, speed).length === 0) return null;
  const hi = speed[1];
  if (hi < LEGS_LIGHT_KN) return { kind: "light", leg: null, text: `Light wind (under ${LEGS_LIGHT_KN} kn), so no leg stands out.` };
  const legs = route.legs.map((leg, i) => {
    const d = ((((fromDeg - leg.heading_deg + 540) % 360) - 180) * Math.PI) / 180;
    return { leg, i, cos: Math.cos(d), sin: Math.sin(d), last: i === route.legs.length - 1 && route.legs.length > 1 };
  });
  const name = (x) => `${x.leg.label} (${x.leg.name})`;                 // as written: place names keep their capitals
  const head = legs.filter((x) => x.cos >= HEAD_COS).sort((a, b) => b.cos - a.cos)[0];
  if (head) {
    const kn = knWhole([speed[0] * head.cos, hi * head.cos]);
    const tail = head.last ? " It is the way back, when the group is most tired: allow extra time." : "";
    return { kind: "head", leg: head.leg.label, text: `Hardest leg: ${name(head)}, into a headwind of ${kn}.${tail}` };
  }
  const cross = legs.filter((x) => Math.abs(x.sin) >= CROSS_SIN).sort((a, b) => Math.abs(b.sin) - Math.abs(a.sin))[0];
  if (cross) {
    const kn = knWhole([speed[0] * Math.abs(cross.sin), hi * Math.abs(cross.sin)]);
    const side = cross.sin >= 0 ? "right" : "left";
    return { kind: "cross", leg: cross.leg.label, text: `Hardest leg: ${name(cross)}, with the wind across it from the ${side} (${kn}). Expect waves from the side in open water.` };
  }
  return { kind: "easy", leg: null, text: "No leg is into the wind or across it." };
}

// The live wind reading the page already gets, as the route cards need it. Anything unusable is null, and a reading that
// is not explicitly fresh counts as stale, as everywhere else on the page.
export function nowWindModel(w) {
  if (!w || typeof w !== "object") return null;
  const from = num(w.from_deg);
  const station = w.direction_station && typeof w.direction_station.station_name === "string" ? w.direction_station.station_name.trim() : "";
  return {
    fromDeg: from === null ? null : ((from % 360) + 360) % 360,
    knots: num(w.knots),                                                  // the speed the arrows move at, as on the Wind direction card
    low: num(w.knots_min) ?? num(w.knots), high: num(w.knots_max) ?? num(w.knots),
    directionStation: station || null,
    stationCount: Array.isArray(w.readings) && w.readings.length > 0 ? w.readings.length : 1,
    stale: w.stale !== false,
  };
}

// The two lines under the route picture, worded like the Wind direction card's: where the wind blows from and how hard, then
// where it blows to and where that comes from. A forecast says so, and says it is not measured.
export function windCaptionFor(w) {
  const to = (w.fromDeg + 180) % 360;
  const main = `${w.forecast ? "Wind forecast from" : "Wind from"} ${compass16(w.fromDeg)} (${Math.round(w.fromDeg)}\u00b0) \u00b7 ${knRange([w.low, w.high])}`;
  let sub = `Blowing toward ${compass16(to)} (${Math.round(to)}\u00b0)`;
  if (!w.forecast && w.directionStation) sub += `, direction from ${w.directionStation}`;
  sub += ".";
  if (w.forecast) sub += " One island-wide forecast for the day. Not measured.";
  else {
    if (w.stationCount > 1) sub += ` Speed from ${w.stationCount} nearby stations.`;
    sub += " The wind isn't measured along the route, so every leg uses the same reading.";
  }
  if (num(w.knots) === null) sub += " Speed unavailable, so no arrows.";
  else if (w.knots < 1) sub += " Calm, so no arrows.";
  return { main, sub };
}

// The small print about the wind and the map, as labelled rows for the Details fold: where the wind blows to, where the
// direction and speed come from, what is measured on the route, and what the map is. why is the forecast's own caveat.
export function routeFactRows(route, w) {
  const to = (w.fromDeg + 180) % 360;
  let blowing = `Toward ${compass16(to)} (${Math.round(to)}\u00b0)`;
  if (num(w.knots) === null) blowing += ". Speed unavailable, so no arrows";
  else if (w.knots < 1) blowing += ". Calm, so no arrows";
  const wind = [["Blowing", blowing]];
  if (w.forecast) wind.push(["Source", "One island-wide forecast for the day, not measured. Its direction is coarse (16 compass points)"]);
  else {
    if (w.directionStation) wind.push(["Direction", w.directionStation]);
    wind.push(["Speed", w.stationCount > 1 ? `${w.stationCount} nearby stations` : "The nearest station"]);
  }
  const approx = route.geometry !== "verified" ? ". Leg headings are approximate until the route is verified" : "";
  wind.push(["On the route", `Not measured: every leg uses the same reading${approx}`]);
  const map = isGeoRoute(route.slug)
    ? [["Use", "Approximate, not for navigation"], ["Sources", "Coast \u00a9 OpenStreetMap contributors \u00b7 zones simplified from PAssion Wave's demarcated area map"]]
    : [["Use", "Conceptual illustration, not for navigation and not to scale"]];
  return { wind, map };
}

// The one tag the hidden launch card carried: how the wind meets the shore at the launch. From the card's own direction state.
export function launchTagFor(dir) {
  return dir && typeof dir.label === "string" ? `At the launch (A): ${dir.label}${dir.draft ? " (draft)" : ""}` : null;
}

// The place the tide station is not, in a few words, from the spot's name: "Pasir Ris Beach (Carpark E)" -> "Pasir Ris".
export function placeFor(spotName) {
  if (typeof spotName !== "string") return "your launch";
  const t = spotName.replace(/\s*\([^)]*\)\s*$/, "").replace(/\s+Beach$/i, "").trim();
  return t || "your launch";
}

// ---------- the invitation ----------
// The halves of the day a trip touches that are forecast to be thundery, as words.
export function thunderCounted(payload, iso, key) {
  const d = dayRecord(payload, iso);
  const slots = d && d.slots && typeof d.slots === "object" ? d.slots : {};
  return [(key === "am" || key === "am_pm") && slots.AM && slots.AM.thundery ? "the morning" : null,
    (key === "pm" || key === "am_pm") && slots.PM && slots.PM.thundery ? "the afternoon" : null].filter(Boolean);
}

// The link that opens the same expedition on the same day. It carries the level the route needs, so a friend who opens it
// lands where the expedition is offered and not on a level that has none.
export function inviteLinkFor(base, { activity, spot, level, route, startH, dayIso }) {
  const q = new URLSearchParams({ activity, spot, level, trip: "expedition", route, start: String(startH), day: dayIso });
  return `${base}?${q}`;
}

export function inviteText({ routeName, spotName, dayShort, startH, minPaddlers, levelLabel, thundery, link }) {
  return `Kayak expedition: ${routeName}, from ${spotName}. ${dayShort}, starting ${clockText(startH)}. We need at least ${minPaddlers} paddlers, ${levelLabel} or above. ` +
    `${thundery ? "Thundery showers are forecast, so check before you commit. " : ""}Who's keen? ${link}`;
}

// ---------- the card ----------

const SCOPES = ["#expedition-plan", "#expedition-now", "#expedition-now-end"];
const BASE_RULES = `
.wsk-ex-sub{color:#5b6b86;font-size:.875rem;margin:0}
.wsk-ex-chips{display:flex;gap:8px;margin:12px 0 4px}
.wsk-ex-chip{flex:1;min-width:0;text-align:center;border:1.5px solid #dbe3f0;border-radius:14px;padding:8px 2px;font:inherit;font-size:.8rem;color:#42557a;position:relative;background:#fff;cursor:pointer;width:auto}
.wsk-ex-chip span{display:block}
.wsk-ex-chip b{display:block;font-size:1.2rem;color:#0d2c5b;line-height:1.15}
.wsk-ex-chip.on{border-color:#0d2c5b;background:#d8ecfb}
.wsk-ex-chip i{position:absolute;top:6px;right:7px;width:10px;height:10px;border-radius:50%;background:#c5d3e8}
.wsk-ex-chip i.b-good{background:#2f9e44}
.wsk-ex-chip i.b-marginal{background:#e8a317}
.wsk-ex-chip i.b-not_suitable{background:#d64545}
.wsk-ex-sec{margin-top:14px;padding-top:12px;border-top:1px solid #e6ecf5}
.wsk-ex-tag{display:inline-block;font-size:.6875rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#1565c0;background:#e3f2fd;border-radius:999px;padding:2px 10px}
.wsk-ex-two{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:8px 0 4px}
.wsk-ex-two span{display:block;font-size:.8125rem;color:#5b6b86}
.wsk-ex-two b{display:block;font-family:'Nunito',sans-serif;font-weight:900;font-size:1.5rem;color:#0d2c5b;line-height:1.2}
.wsk-ex-track{position:relative;height:46px;margin:10px 0 0;border-radius:12px;background:#e8eef8;touch-action:pan-y;cursor:pointer}
.wsk-ex-track i{position:absolute;top:0;bottom:0;width:1px;background:#cdd8ea}
.wsk-ex-block{position:absolute;top:5px;bottom:5px;border-radius:9px;background:#1565c0;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:.875rem;white-space:nowrap;overflow:hidden;cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;box-shadow:0 1px 3px rgba(13,44,91,.35)}
.wsk-ex-block:active{cursor:grabbing}
.wsk-ex-axis{position:relative;height:20px;margin:4px 0 2px}
.wsk-ex-axis span{position:absolute;top:0;transform:translateX(-50%);font-size:.75rem;color:#5b6b86;white-space:nowrap}
.wsk-ex-axis span.first{transform:none}
.wsk-ex-axis span.last{transform:translateX(-100%)}
.wsk-ex-small{font-size:.8125rem;color:#5b6b86;margin:6px 0 0}
.wsk-ex-main{margin:10px 0 0;font-weight:600;font-size:.95rem;color:#0d2c5b}
.wsk-ex-pill{display:inline-block;margin-left:8px;padding:2px 10px;border-radius:999px;background:#e3f2fd;color:#1565c0;font-weight:600;font-size:.78rem;vertical-align:middle}
> .wsk-ex-sec:first-child{margin-top:0;padding-top:0;border-top:none}
.wsk-ex-warn,.wsk-ex-rental{font-size:.8125rem;color:#7a4a00;background:#fff6e0;border:1px solid #f1dba5;border-radius:10px;padding:8px 10px;margin:8px 0 0}
.wsk-ex-line{margin:6px 0 0;font-size:.9rem;color:#0d2c5b}
.wsk-ex-bandrow{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:8px 0 2px}
.wsk-ex-bp{display:inline-block;font-size:.8125rem;font-weight:700;padding:3px 10px;border-radius:999px}
.wsk-ex-bp.b-good{background:#dff3e4;color:#17622b}
.wsk-ex-bp.b-marginal{background:#fdeccb;color:#7a4a00}
.wsk-ex-bp.b-not_suitable{background:#fbdcdc;color:#8c1d1d}
.wsk-ex-bp.b-none{background:#eef2f8;color:#42557a}
.wsk-ex-reason{font-size:.8125rem;color:#5b6b86}
.wsk-ex-row{display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-top:1px solid #edf1f7;font-size:.88rem;color:#0d2c5b}
.wsk-ex-row span:last-child{color:#5b6b86;text-align:right}
.wsk-ex-big{font-weight:700;font-size:1.05rem;color:#0d2c5b;margin:8px 0 0}
.wsk-ex-fn{font-size:.78rem;color:#5b6b86;margin:12px 0 0}
.wsk-ex-none{margin:10px 0 0;color:#5b6b86}
.wsk-ex-chip:focus-visible,.wsk-ex-block:focus-visible{outline:3px solid #2a6fdb;outline-offset:2px}
.wsk-ex-map svg{display:block;width:100%;height:auto;border-radius:12px;margin-top:8px}
.wsk-ex-leg{display:flex;align-items:center;gap:10px;padding:9px 0;border-top:1px solid #edf1f7}
.wsk-ex-leg:first-of-type{border-top:none}
.wsk-ex-details{margin-top:14px;padding-top:10px;border-top:1px solid #e6ecf5}
.wsk-ex-details>summary{cursor:pointer;font-size:.85rem;font-weight:600;color:#1565c0}
.wsk-ex-details .facts{grid-template-columns:5.6rem 1fr}
.wsk-ex-lt{flex:1;display:flex;flex-direction:column;font-size:.9rem;color:#0d2c5b}
.wsk-ex-lt small{color:#5b6b86;font-size:.78rem}
.wsk-ex-lr{display:flex;flex-direction:column;align-items:flex-end;gap:2px;font-size:.88rem;text-align:right;color:#0d2c5b}
.wsk-ex-lr small{color:#5b6b86;font-size:.78rem}
.wsk-ex-session{display:flex;align-items:center;gap:12px;width:100%;margin-top:14px;text-align:left;font:inherit;cursor:pointer;color:#0d2c5b;background:#eaf3ff;border:1px solid #c5dbf5;border-radius:14px;padding:11px 12px}
.wsk-ex-session .wsk-ex-pic{width:34px;height:34px;border-radius:50%;background:#1565c0;color:#fff;display:flex;align-items:center;justify-content:center;flex:none;font-size:1.2rem;font-weight:700}
.wsk-ex-session .wsk-ex-tx{flex:1;line-height:1.25}
.wsk-ex-session .wsk-ex-tx b{display:block;font-size:1rem}
.wsk-ex-session .wsk-ex-tx small{font-size:.78rem;color:#4b5d7c}
.wsk-ex-panel{margin-top:10px;border:1px solid #dbe3f0;border-radius:14px;padding:12px;background:#fff}
.wsk-ex-panel h3{margin:0 0 8px;font-size:1rem;color:#0d2c5b}
.wsk-ex-fixed{background:#eef2f8;border-radius:12px;padding:10px 12px;font-size:.9rem;color:#0d2c5b;margin-bottom:10px}
.wsk-ex-wa{background:#e7efe3;border-radius:12px;padding:10px}
.wsk-ex-bub{background:#fff;border-radius:10px;padding:8px;box-shadow:0 1px 1px rgba(0,0,0,.08)}
.wsk-ex-card{border-radius:8px;overflow:hidden;background:#f1f5fb}
.wsk-ex-img{display:block;width:100%;height:auto;aspect-ratio:1200/630;object-fit:cover;background:#e8eef8}
.wsk-ex-ct{padding:8px 10px}
.wsk-ex-ct b{display:block;font-size:.88rem;line-height:1.25;color:#0d2c5b}
.wsk-ex-ct span{display:block;font-size:.78rem;color:#4b5d7c;margin-top:2px}
.wsk-ex-msg{font-size:.85rem;margin:8px 4px 2px;color:#243b5e;overflow-wrap:anywhere}
.wsk-ex-acts{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}
.wsk-ex-share{flex:2 1 150px;text-align:center;text-decoration:none;font:inherit;font-weight:700;color:#0d2c5b;background:#25d366;border:none;border-radius:12px;padding:11px;cursor:pointer}
.wsk-ex-copy{flex:1 1 90px;font:inherit;font-weight:600;color:#0d2c5b;background:#fff;border:1.5px solid #0d2c5b;border-radius:12px;padding:11px;cursor:pointer;width:auto}
.wsk-ex-session:focus-visible,.wsk-ex-share:focus-visible,.wsk-ex-copy:focus-visible{outline:3px solid #2a6fdb;outline-offset:2px}
`;
// The same rules for each place the expedition cards appear, so none of them can leak into the rest of the page.
export const EXPEDITION_CSS = BASE_RULES.split("\n").filter((l) => l.trim()).flatMap((rule) => {
  const open = rule.indexOf("{");
  const selectors = rule.slice(0, open).split(","), declarations = rule.slice(open);
  return SCOPES.map((scope) => selectors.map((sel) => `${scope} ${sel.trim()}`).join(",") + declarations);
}).join("\n");

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function injectCss() {
  const head = typeof document !== "undefined" ? document.head : null;
  if (!head || document.getElementById("wsk-ex-css")) return;
  const st = document.createElement("style");
  st.id = "wsk-ex-css";
  st.textContent = EXPEDITION_CSS;
  head.appendChild(st);
}

function section(tag) {
  const s = el("div", "wsk-ex-sec");
  s.appendChild(el("span", "wsk-ex-tag", tag));
  return s;
}

function bandPill(slot) {
  if (slot && slot.rated) return el("span", `wsk-ex-bp b-${slot.band}`, slot.label);
  return el("span", "wsk-ex-bp b-none", "Not rated");
}

const hoursText = (h) => `${h} hour${h === 1 ? "" : "s"}`;

// The route picture with its caption, or null when the route has no picture. w is the wind: where it blows from (fromDeg),
// the speed the arrows move at (knots), the range to show (low, high), whether it is a forecast, and, for a live reading,
// the direction station, how many stations it comes from, and the launch tag.
function mapSection(route, w, title) {
  const svg = routeMapSvg(route.slug, { fromDeg: w.fromDeg, knots: w.knots, seaDeg: route.sea_bearing_deg, animate: true });
  if (!svg) return null;
  const sec = section(title);
  const holder = el("div", "wsk-ex-map");
  holder.appendChild(svg);
  sec.appendChild(holder);
  const cap = windCaptionFor(w);
  const main = el("p", "wsk-ex-main");
  main.appendChild(el("span", null, cap.main));
  if (w.launchTag) main.appendChild(el("span", "wsk-ex-pill", w.launchTag));
  sec.appendChild(main);
  const f = routeFacts(route);
  if (f.status) sec.appendChild(el("p", "wsk-ex-small", f.status));
  return sec;
}

// The wind on the route in one sentence, with each leg in whole knots under Details. null when there is nothing to say.
function legsSection(route, fromDeg, speed, title, why) {
  const summary = legSummary(route, fromDeg, speed);
  if (!summary) return null;
  const sec = section(title);
  sec.appendChild(el("p", "wsk-ex-line", summary.text));
  if (summary.kind !== "light") {
    const details = el("details", "wsk-ex-legs");
    details.appendChild(el("summary", null, "Each leg"));
    for (const r of legRowsFor(route, fromDeg, speed)) {
      const row = el("div", "wsk-ex-leg");
      const left = el("div", "wsk-ex-lt");
      left.appendChild(el("b", null, r.label));
      left.appendChild(el("small", null, `${r.name} \u00b7 ${r.heading}`));
      const right = el("div", "wsk-ex-lr");
      right.appendChild(el("b", null, r.main));
      row.appendChild(left);
      row.appendChild(right);
      details.appendChild(row);
    }
    sec.appendChild(details);
  }
  return sec;
}

// The small print for the route cards, folded away: the wind and the map as labelled rows.
function routeDetails(route, w) {
  const rows = routeFactRows(route, w);
  const details = el("details", "wsk-ex-legs wsk-ex-details");
  details.appendChild(el("summary", null, "Details"));
  for (const n of factsGroup("Wind", rows.wind)) details.appendChild(n);
  for (const n of factsGroup("Map", rows.map)) details.appendChild(n);
  return details;
}

// "Create a session": the box that opens an invitation to share. The time is the start the person set, not a choice.
function sessionBlock(s, m, day, h) {
  const wrap = el("div");
  const b = el("button", "wsk-ex-session");
  b.type = "button";
  b.setAttribute("aria-expanded", String(!!s.open));
  b.appendChild(el("span", "wsk-ex-pic", "+"));
  const tx = el("span", "wsk-ex-tx");
  tx.appendChild(el("b", null, "Create a session"));
  tx.appendChild(el("small", null, "Invite others to this expedition"));
  b.appendChild(tx);
  b.appendChild(el("span", null, s.open ? "\u2304" : "\u203a"));
  b.addEventListener("click", () => { if (typeof h.onSession === "function") h.onSession(); });
  wrap.appendChild(b);
  if (!s.open) return wrap;

  const panel = el("div", "wsk-ex-panel");
  panel.appendChild(el("h3", null, `Create a session \u00b7 ${day.label}`));
  const fixed = el("div", "wsk-ex-fixed");
  fixed.appendChild(el("b", null, `Starting ${clockText(m.startH)}`));
  fixed.appendChild(el("span", null, `, estimated return ${clockText(m.startH + m.route.window_hours)} (a ${hourWindow(m.route.window_hours)}, your group's pace decides).`));
  fixed.appendChild(el("p", "wsk-ex-small", "To change the time, move the block above."));
  panel.appendChild(fixed);
  if (s.thundery) panel.appendChild(el("p", "wsk-ex-warn", "Thundery showers are forecast for this day. The message says so."));

  const wa = el("div", "wsk-ex-wa");
  const bub = el("div", "wsk-ex-bub");
  const card = el("div", "wsk-ex-card");
  const img = el("img", "wsk-ex-img");
  img.setAttribute("src", OG_IMAGE_URL);
  img.setAttribute("alt", "");
  card.appendChild(img);
  const ct = el("div", "wsk-ex-ct");
  ct.appendChild(el("b", null, OG_TITLE));
  ct.appendChild(el("span", null, OG_DESCRIPTION));
  ct.appendChild(el("span", null, "watersportskaki.sg"));
  card.appendChild(ct);
  bub.appendChild(card);
  bub.appendChild(el("p", "wsk-ex-msg", s.message));
  wa.appendChild(bub);
  panel.appendChild(wa);

  const acts = el("div", "wsk-ex-acts");
  const share = el("a", "wsk-ex-share", "Share on WhatsApp");
  share.setAttribute("href", s.shareUrl);
  share.setAttribute("target", "_blank");
  share.setAttribute("rel", "noopener");
  share.addEventListener("click", () => { if (typeof h.onShare === "function") h.onShare(); });
  const copy = el("button", "wsk-ex-copy", "Copy message");
  copy.type = "button";
  copy.addEventListener("click", async () => {
    const ok = typeof h.onCopy === "function" ? await h.onCopy() : false;
    copy.textContent = ok ? "Copied" : "Couldn't copy";
    if (typeof setTimeout === "function") setTimeout(() => { copy.textContent = "Copy message"; }, 2000);
  });
  acts.appendChild(share);
  acts.appendChild(copy);
  panel.appendChild(acts);
  panel.appendChild(el("p", "wsk-ex-small", "WSK doesn't book sessions or keep a list of who joins. The message has no wind or tide numbers, because they change. Each paddler books their own rental, and operator times vary."));
  wrap.appendChild(panel);
  return wrap;
}

// Builds the card once, then update(model) refreshes it. The slider is built once and only has its value set, so
// dragging it is never interrupted by a redraw.
export function createExpeditionView(host, h) {
  injectCss();
  let built = null;

  function build() {
    host.replaceChildren();
    const sub = el("p", "wsk-ex-sub");
    const chips = el("div", "wsk-ex-chips");
    const start = section("Start time");
    const two = el("div", "wsk-ex-two");
    const dep = el("div"); const depB = el("b"); dep.appendChild(el("span", null, "Departure")); dep.appendChild(depB);
    const ret = el("div"); const retB = el("b"); ret.appendChild(el("span", null, "Estimated return")); ret.appendChild(retB);
    two.appendChild(dep); two.appendChild(ret);
    const pace = el("p", "wsk-ex-small");
    const track = el("div", "wsk-ex-track");
    const block = el("div", "wsk-ex-block");
    block.setAttribute("role", "slider");
    block.setAttribute("tabindex", "0");
    block.setAttribute("aria-orientation", "horizontal");
    const axis = el("div", "wsk-ex-axis");
    const hint = el("p", "wsk-ex-small");
    const notes = el("div");
    for (const c of [two, pace, track, axis, hint, notes]) start.appendChild(c);
    const dyn = el("div");
    for (const c of [sub, chips, start, dyn]) host.appendChild(c);
    built = { sub, chips, depB, retB, pace, track, block, axis, hint, notes, dyn, axisKey: null, current: null, drag: null, model: null };
    wire();
  }

  // The block moves as a whole: its length is the trip's, and only its start changes. The pointer and the keyboard both
  // report a new start time to the page, and only when it differs from the one on show.
  function wire() {
    const { track, block } = built;
    const tell = (v) => {
      if (v == null || v === built.current || typeof h.onStart !== "function") return;
      built.current = v;
      h.onStart(v);
    };
    const rectOf = () => (typeof track.getBoundingClientRect === "function" ? track.getBoundingClientRect() : null);
    const apply = (e) => {
      const m = built.model, r = rectOf();
      if (!m || !r || !(r.width > 0) || !built.drag) return;
      tell(startFromPointer(e.clientX - r.left, built.drag.grab, r.width, m.settings.start, m.route.window_hours));
    };
    track.addEventListener("pointerdown", (e) => {
      const m = built.model, r = rectOf();
      if (!m || !r || !(r.width > 0)) return;
      const g = windowGeometry(m.settings.start, m.route.window_hours, built.current);
      const x = e.clientX - r.left, left = (g.leftPct / 100) * r.width, width = (g.widthPct / 100) * r.width;
      built.drag = { grab: x >= left && x <= left + width ? x - left : width / 2 };     // on the block: keep the grip. Elsewhere: centre it there
      if (typeof track.setPointerCapture === "function" && e.pointerId != null) { try { track.setPointerCapture(e.pointerId); } catch (err) { /* a touch that has ended */ } }
      if (typeof block.focus === "function") block.focus();
      if (typeof e.preventDefault === "function") e.preventDefault();
      apply(e);
    });
    track.addEventListener("pointermove", (e) => apply(e));
    for (const t of ["pointerup", "pointercancel"]) track.addEventListener(t, () => { built.drag = null; });
    block.addEventListener("keydown", (e) => {
      const m = built.model;
      if (!m) return;
      const v = keyStart(e.key, built.current, m.settings.start);
      if (v == null) return;
      if (typeof e.preventDefault === "function") e.preventDefault();
      tell(v);
    });
  }

  function drawStart(m) {
    const s = m.settings.start, w = m.route.window_hours;
    built.model = m;
    built.current = m.startH;
    const end = m.startH + w;
    const g = windowGeometry(s, w, m.startH);
    built.block.setAttribute("style", `left:${g.leftPct}%;width:${g.widthPct}%`);
    built.block.textContent = `${clockText(m.startH)} \u2013 ${clockText(end)}`;
    built.block.setAttribute("aria-label", "Departure time");
    built.block.setAttribute("aria-valuemin", String(s.earliest));
    built.block.setAttribute("aria-valuemax", String(s.latest));
    built.block.setAttribute("aria-valuenow", String(m.startH));
    built.block.setAttribute("aria-valuetext", `Departure ${clockText(m.startH)}, estimated return ${clockText(end)}`);
    const key = `${s.earliest}|${s.latest}|${w}`;
    if (built.axisKey !== key) {
      built.axisKey = key;
      built.track.replaceChildren();
      built.axis.replaceChildren();
      const last = s.latest + w, first = Math.ceil(s.earliest - 1e-9);
      for (let hr = first; hr <= last + 1e-9; hr++) {
        const pos = ((hr - s.earliest) / g.span) * 100;
        const tick = el("i");
        tick.setAttribute("style", `left:${pos}%`);
        built.track.appendChild(tick);
        if ((hr - first) % 3 === 0) {
          const lab = el("span", pos < 1 ? "first" : pos > 99 ? "last" : "", clockText(hr));
          lab.setAttribute("style", `left:${pos}%`);
          built.axis.appendChild(lab);
        }
      }
      built.track.appendChild(built.block);
    }
    built.hint.textContent = `Drag the blue block, or use the arrow keys, to change the start. The window stays ${hoursWord(w)} long.`;
    built.depB.textContent = clockText(m.startH);
    built.retB.textContent = clockText(end);
    built.pace.textContent = `Estimated return is for a ${hourWindow(m.route.window_hours)}. Your group's pace decides the real time.`;
    built.notes.replaceChildren();
    built.notes.appendChild(el("p", "wsk-ex-small", "Start and return times vary by operator. Check with yours before you go."));
    const note = closingNote(end, m.settings.closing_hours, m.route.window_hours);
    if (note) built.notes.appendChild(el("p", "wsk-ex-warn", note));
  }

  function drawChips(m, key, withForecast) {
    built.chips.replaceChildren();
    m.days.forEach((d, i) => {
      const b = el("button", `wsk-ex-chip${i === m.dayIdx ? " on" : ""}`);
      b.type = "button";
      b.setAttribute("data-k", `day-${i}`);
      b.setAttribute("aria-pressed", String(i === m.dayIdx));
      b.appendChild(el("span", null, d.short));
      b.appendChild(el("b", null, String(d.num)));
      if (m.status === "ok" && withForecast.has(d.iso)) {
        const band = dayDotBand(m.payload, d.iso, key);
        b.appendChild(el("i", band ? `b-${band}` : ""));
      }
      b.addEventListener("click", () => { if (typeof h.onDay === "function") h.onDay(i); });
      built.chips.appendChild(b);
    });
  }

  function drawDay(m, key, withForecast) {
    const dyn = built.dyn;
    dyn.replaceChildren();
    const day = m.days[m.dayIdx];
    const sessionAnyway = () => { if (m.session && day) dyn.appendChild(sessionBlock(m.session, m, day, h)); };
    if (m.status === "loading" || m.status === "idle") { dyn.appendChild(el("p", "wsk-ex-none", "Loading the forecast\u2026")); sessionAnyway(); return; }
    if (m.status !== "ok") { dyn.appendChild(el("p", "wsk-ex-none", m.errorText || "Forecast unavailable right now.")); sessionAnyway(); return; }
    if (!day || !withForecast.has(day.iso)) { dyn.appendChild(el("p", "wsk-ex-none", "No forecast for this day yet.")); sessionAnyway(); return; }
    const d = dayRecord(m.payload, day.iso) || {};
    const c = { am: key === "am" || key === "am_pm", pm: key === "pm" || key === "am_pm" };

    const sum = section(`Expedition \u00b7 ${day.label} \u00b7 starting ${clockText(m.startH)}`);
    const slot = windowSlot(m.payload, day.iso, key);
    const row = el("div", "wsk-ex-bandrow");
    row.appendChild(bandPill(slot));
    if (slot && slot.rated && slot.reason) row.appendChild(el("span", "wsk-ex-reason", slot.reason));
    sum.appendChild(row);
    const why = whyText(slot, m.payload, day.iso, key, m.settings.morning_ends_hour);
    if (why) sum.appendChild(el("p", "wsk-ex-small", why));
    const half = (name, s, counts) => {
      const r = el("div", "wsk-ex-row");
      r.appendChild(el("span", null, `${name}: ${weatherTitle(s && s.text) || "No detail"}`));
      r.appendChild(el("span", null, counts ? "counts" : "not counted at this start"));
      return r;
    };
    const slots = d.slots && typeof d.slots === "object" ? d.slots : {};
    sum.appendChild(half("AM", slots.AM, c.am));
    sum.appendChild(half("PM", slots.PM, c.pm));
    sum.appendChild(el("p", "wsk-ex-small", "Forecasts can change. Check live lightning before departure."));
    dyn.appendChild(sum);

    const wind = section("Wind forecast");
    const w = d.wind && typeof d.wind === "object" ? d.wind : null;
    const lo = Number(w && w.knots_low), hi = Number(w && w.knots_high);
    if (w && Number.isFinite(lo) && Number.isFinite(hi)) {
      const dir = typeof w.direction === "string" && w.direction.trim() ? `From ${w.direction.trim()} \u00b7 ` : "";
      wind.appendChild(el("p", "wsk-ex-big", `${dir}${lo === hi ? kn1(lo) : `${kn1(lo)}\u2013${kn1(hi)}`} kn`));
      wind.appendChild(el("p", "wsk-ex-small", "One forecast for the whole island, for the day. It is not specific to this route."));
    } else {
      wind.appendChild(el("p", "wsk-ex-none", "Not available"));
    }
    dyn.appendChild(wind);

    const fromDeg = num(w && w.from_deg);
    if (fromDeg !== null && Number.isFinite(lo) && Number.isFinite(hi)) {
      const knots = (lo + hi) / 2;                    // the day's range gives no single speed: the arrows move at its middle
      const map = mapSection(m.route, { fromDeg, knots, low: lo, high: hi, forecast: true }, "Route, with the forecast wind");
      if (map) dyn.appendChild(map);
      const legs = knots < 1 ? null : legsSection(m.route, fromDeg, [lo, hi], "Forecast wind on the route", "From the day\u2019s forecast, whose direction is coarse (16 compass points).");
      if (legs) dyn.appendChild(legs);
      if (map || legs) dyn.appendChild(routeDetails(m.route, { fromDeg, knots, low: lo, high: hi, forecast: true }));
    }

    const tide = section("Tide during your window");
    const t = tidePoints(m.payload, day.iso, m.startH, m.route.window_hours);
    tide.appendChild(el("p", "wsk-ex-line", tideSentence("launch", t.launchAt, t.launch)));
    tide.appendChild(el("p", "wsk-ex-line", tideSentence("return", t.returnAt, t.ret)));
    tide.appendChild(el("p", "wsk-ex-small", `Tide: NEA reference station, not ${placeFor(m.spotName)}. Timing and height can differ there. Predicted tide height, not tidal current.`));
    dyn.appendChild(tide);

    const other = section("Other conditions");
    for (const name of ["Wave height", "Tidal current"]) {
      const r = el("div", "wsk-ex-row");
      r.appendChild(el("span", null, name));
      r.appendChild(el("span", null, "Not assessed"));
      other.appendChild(r);
    }
    dyn.appendChild(other);

    const go = section("Before you go");
    go.appendChild(el("p", "wsk-ex-line", `Needs ${m.minLevelLabel || "a higher level"} or above, and at least ${m.route.min_paddlers} paddlers. Levels are self-reported.`));
    go.appendChild(el("p", "wsk-ex-rental", EXPEDITION_RENTAL_NOTE));
    const opNote = m.settings && typeof m.settings.operator_note === "string" ? m.settings.operator_note.trim() : "";
    if (opNote) go.appendChild(el("p", "wsk-ex-warn", opNote));
    go.appendChild(el("p", "wsk-ex-line", "Hazards and local rules for this route have not been added yet. Check with your operator."));
    dyn.appendChild(go);

    const rv = ratingView(m.payload, day.iso);
    if (rv && rv.note) dyn.appendChild(el("p", "wsk-ex-fn", rv.note));
    if (m.session) dyn.appendChild(sessionBlock(m.session, m, day, h));
  }

  return {
    update(m) {
      if (!built) build();
      built.sub.textContent = m.sub || "";
      const key = windowKey(m.startH, m.route.window_hours, m.settings.morning_ends_hour);
      const withForecast = m.status === "ok" ? forecastDates(m.payload) : new Set();
      drawChips(m, key, withForecast);
      drawStart(m);
      drawDay(m, key, withForecast);
    },
    clear() {
      host.replaceChildren();
      built = null;
    },
  };
}

// The expedition's extra cards on Right now: the route with the measured wind, the wind on the route, and, after the
// existing tide card, a note on the tide and the conditions that are not assessed. Two places, so the existing tide card
// stays where it is between them. update(null) empties and hides both.
export function createExpeditionNowView(before, after) {
  injectCss();
  const show = (host, on) => { if (!host) return; host.hidden = !on; host.setAttribute("style", on ? "" : "display:none"); };
  function clear() {
    for (const host of [before, after]) { if (host) { host.replaceChildren(); show(host, false); } }
  }
  function update(m) {
    if (!before || !after) return;
    if (!m || !m.route) { clear(); return; }
    before.replaceChildren();
    after.replaceChildren();
    const w = m.wind;
    const usable = !!w && !w.stale && num(w.fromDeg) !== null && num(w.low) !== null && num(w.high) !== null;
    if (usable) {
      const speed = [w.low, w.high];
      const map = mapSection(m.route, { ...w, forecast: false, launchTag: m.launchTag || null }, "Route, with the wind now");
      if (map) before.appendChild(map);
      const calm = num(w.knots) !== null && w.knots < 1;
      const legs = calm ? null : legsSection(m.route, w.fromDeg, speed, "Wind on the route", "From the wind measured now.");
      if (legs) before.appendChild(legs);
      if (map || legs) before.appendChild(routeDetails(m.route, { ...w, forecast: false }));
    } else {
      const sec = section("Route");
      sec.appendChild(el("p", "wsk-ex-small", "The route picture and the wind on the route appear when there is a current wind reading with a direction."));
      before.appendChild(sec);
    }
    show(before, before.children.length > 0);

    const tide = section("About the tide");
    tide.appendChild(el("p", "wsk-ex-small", `Tide: NEA reference station, not ${placeFor(m.spotName)}. Timing and height can differ there. Tidal current not included.`));
    after.appendChild(tide);
    const other = section("Other conditions");
    for (const name of ["Wave height", "Tidal current"]) {
      const r = el("div", "wsk-ex-row");
      r.appendChild(el("span", null, name));
      r.appendChild(el("span", null, "Not assessed"));
      other.appendChild(r);
    }
    after.appendChild(other);
    after.appendChild(el("p", "wsk-ex-fn", "Gusts, waves and currents not included \u00b7 Wind only. Not an official limit \u00b7 Provisional: numbers set by the site owner, not reviewed by an instructor."));
    show(after, true);
  }
  return { update, clear };
}
