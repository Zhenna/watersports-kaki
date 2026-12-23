// Today's wind outlook and thunder outlook, for the Right now cards. Decisions first (pure, so they can be tested), then
// small builders that put them on the page.
//
// The page never works out a rating. It shows the window the server sent, with the server's own label and band: Good,
// Marginal or Not suitable, each in its own colour, so a stretch outside the Good range can never read as Good. Anything odd
// in the block (a missing piece, a band the page does not know, hours that do not add up) means nothing is shown for that
// part, never a guess. Unknown thunder is never shown as fair weather.
//
// Everything from the server goes in through textContent, never innerHTML. Nothing here makes a network request.

import { formatTimeSGT } from "./lib.js";

export const FIRST_HOUR = 9;
export const LAST_HOUR = 17;
const SPAN = LAST_HOUR - FIRST_HOUR;
const INSET = 5;                        // the 9am and 5pm marks sit this far (%) inside the line's box, so their labels fit

// Light wind is pale blue and strong wind is deep blue. The palest blue is kept dark enough to see on a white card.
const SCALE = [[0, [176, 205, 240]], [4, [110, 168, 236]], [8, [42, 111, 219]], [12, [13, 44, 91]]];

export const TEXT = {
  windTag: "Today's wind outlook",
  what: { low: "Calmest remaining 2h window", mid: "Closest to the middle of your range", high: "Strongest remaining 2h window" },
  whatFuture: { low: "Calmest 2h window", mid: "Closest to the middle of your range", high: "Strongest 2h window" },   // a later day has no "remaining"
  noneTitle: "None today",
  noneText: "No remaining window is rated Good on average wind for your level. Check Plan ahead for another day.",
  leftTitle: "No window left today",
  finishedText: "The 9am to 5pm forecast has finished for today. Check Plan ahead for tomorrow.",
  thunderTag: "Thunder outlook",
  notNamed: "Thunder not named in today's forecasts",
  modelSource: "MET Norway model, by hour.",
  modelNone: "MET Norway model: no thunder by hour.",
  afternoonNote: "Afternoon storms in Singapore often form with little warning, even when forecasts don't name them.",
  skyLegend: "Showers and thunder by hour \u00b7 MET Norway model",
  area: "NEA \u00b7 Area forecast",
  areaModel: "NEA \u00b7 MET Norway",
  nextTitle: "Next 2 hours",
  stillApplies: "Not named for these 2 hours. The outlook above still applies.",
  differTitle: "The model and the measured wind differ",
};

// The three bands a rating can have, and the pill each one gets. A band the page does not know is not shown.
const PILL = { good: "ol-pill", marginal: "ol-pill ol-pill-marginal", not_suitable: "ol-pill ol-pill-avoid" };

const num = (x) => typeof x === "number" && Number.isFinite(x);
const SKY = new Set(["thunder", "showers"]);
const text = (x) => (typeof x === "string" && x.trim() ? x.trim() : null);

// ---------- words and numbers ----------
export function hourLabel(h) {
  const hh = Math.floor(h);
  const mm = Math.round((h - hh) * 60);
  const h12 = hh % 12 === 0 ? 12 : hh % 12;
  return `${h12}${mm ? `:${String(mm).padStart(2, "0")}` : ""}${hh % 24 >= 12 ? "pm" : "am"}`;
}

// "3\u20135pm", "11am\u20131pm", "9:30\u201311:30am". The am or pm is written once when both ends share it.
export function rangeLabel(a, b) {
  const x = hourLabel(a);
  const y = hourLabel(b);
  return `${x.slice(-2) === y.slice(-2) ? x.slice(0, -2) : x}\u2013${y}`;
}

export function clock(h) {
  const m = Math.round(h * 60);
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

export function sentenceCase(t) {
  const s = text(t);
  return s ? s[0].toUpperCase() + s.slice(1).toLowerCase() : null;
}

export function lineColour(kn) {
  const v = Math.max(0, Math.min(12, kn));
  for (let i = 0; i < SCALE.length - 1; i++) {
    const [a, ca] = SCALE[i];
    const [b, cb] = SCALE[i + 1];
    if (v <= b) {
      const t = (v - a) / (b - a);
      return `rgb(${ca.map((c, j) => Math.round(c + (cb[j] - c) * t)).join(",")})`;
    }
  }
  return `rgb(${SCALE[SCALE.length - 1][1].join(",")})`;
}

export function gradientCss(stops) {
  return `linear-gradient(90deg,${stops.map((s) => `${lineColour(s.kn)} ${Math.round(s.pct * 100) / 100}%`).join(",")})`;
}

// Where an hour sits across the line's box, in %. 9am to 5pm always fill it, evenly spaced, whatever the time of day.
const pct = (h) => INSET + ((h - FIRST_HOUR) / SPAN) * (100 - 2 * INSET);
const HALF_STEP = (100 - 2 * INSET) / SPAN / 2;

// ---------- checking what the server sent ----------
// The nine hours, 09:00 to 17:00. Hours that have gone have no value; every hour from the first one on has one. Anything
// else is not trusted.
function cleanDay(day) {
  if (!day || typeof day !== "object" || !Array.isArray(day.hours)) return null;
  const kn = new Map();
  const sky = new Map();                                   // "thunder" or "showers" for an hour (that hour to the next); nothing else is kept
  for (const h of day.hours) {
    if (!h || !Number.isInteger(h.hour) || h.hour < FIRST_HOUR || h.hour > LAST_HOUR) return null;
    if (h.kn !== null && !(num(h.kn) && h.kn >= 0)) return null;
    kn.set(h.hour, h.kn);
    if (SKY.has(h.sky) && h.hour < LAST_HOUR) sky.set(h.hour, h.sky);
  }
  if (kn.size !== SPAN + 1) return null;
  const first = day.first_hour;
  if (first === null) {                                    // the evening: nothing is left of 9 to 5, so no hour has a value
    for (let h = FIRST_HOUR; h <= LAST_HOUR; h++) if (kn.get(h) !== null) return null;
    return { first: null, kn, sky: new Map(), nowHour: num(day.now_hour) ? day.now_hour : LAST_HOUR + 1, endHour: LAST_HOUR };
  }
  if (!Number.isInteger(first) || first < FIRST_HOUR || first > LAST_HOUR) return null;
  for (let h = FIRST_HOUR; h <= LAST_HOUR; h++) {
    if (h < first ? kn.get(h) !== null : kn.get(h) === null) return null;
  }
  for (const h of [...sky.keys()]) if (h < first) sky.delete(h);
  return { first, kn, sky, nowHour: num(day.now_hour) ? day.now_hour : first, endHour: LAST_HOUR };
}

function cleanWindow(w) {
  if (!w || typeof w !== "object") return null;
  const r = w.rating;
  if (!num(w.start_hour) || !num(w.end_hour) || w.end_hour <= w.start_hour || w.start_hour < FIRST_HOUR || w.end_hour > LAST_HOUR) return null;
  if (!num(w.avg_kn) || !num(w.max_kn)) return null;
  // The window is shown with the band and label the server gave it, whatever they are. No known band, or no label, means no window.
  if (!r || !Object.prototype.hasOwnProperty.call(PILL, r.band) || !text(r.label)) return null;
  return { start: w.start_hour, end: w.end_hour, avg: w.avg_kn, max: w.max_kn, band: r.band, label: text(r.label), reason: text(r.reason) };
}

// ---------- the line ----------
// Always 9am to 5pm, one mark per hour. Hours that have gone stay on the line in grey with no value (the forecast starts at
// the current hour). The rest carry their knots, on a line coloured pale for light wind and deep blue for strong. The window
// gets a soft blue envelope and a thicker line, blue whatever its rating: green, amber and red are only on the rating badge.
// With no window (none left today) the bar is bare. After 5pm the whole line is grey.
export function lineGeometry(day, window, future = false) {
  const first = day.first;                                    // null: nothing of 9 to 5 is left
  const marks = [];
  for (let h = FIRST_HOUR; h <= LAST_HOUR; h++) {
    const gone = first === null || h < first;
    const kn = gone ? null : day.kn.get(h);
    marks.push({ hour: h, gone, kn, pct: pct(h), colour: gone ? null : lineColour(kn), label: hourLabel(h), kind: "mid",
      end: !!window && !gone && (h === window.start || h === window.end) });
  }
  const geo = {
    evening: first === null, future, marks,
    gone: first === FIRST_HOUR ? null : { leftPct: pct(FIRST_HOUR), widthPct: (first === null ? pct(LAST_HOUR) : pct(first)) - pct(FIRST_HOUR) },
    live: null, window: null, envelope: null, sky: [],
  };
  if (first === null) return geo;
  const width = pct(LAST_HOUR) - pct(first);
  const stops = [];
  for (let h = first; h <= LAST_HOUR; h++) stops.push({ pct: width > 0 ? ((pct(h) - pct(first)) / width) * 100 : 0, kn: day.kn.get(h) });
  geo.live = { leftPct: pct(first), widthPct: width, gradient: gradientCss(stops) };
  if (window) {
    const w = pct(window.end) - pct(window.start);
    const into = pct(window.start) - pct(first);
    geo.window = { leftPct: pct(window.start), widthPct: w, bgSize: `${w > 0 ? (width / w) * 100 : 100}% 100%`, bgPos: `${width - w > 0 ? (into / (width - w)) * 100 : 0}% 0` };
    const left = Math.max(0, pct(window.start) - HALF_STEP);
    geo.envelope = { leftPct: left, widthPct: Math.min(100, pct(window.end) + HALF_STEP) - left };
  }
  // Only wet hours are marked, each between its hour and the next. None at all means the row is not drawn.
  geo.sky = [...(day.sky || new Map()).entries()].sort((a, b) => a[0] - b[0])
    .map(([hour, kind]) => ({ hour, kind, pct: pct(hour + 0.5), inWindow: !!window && hour >= window.start && hour + 1 <= window.end }));
  return geo;
}

function lineDescription(day, geo, window, what) {
  if (geo.evening) return "The wind forecast for 9am to 5pm has finished for today.";
  const parts = geo.marks.filter((m) => !m.gone).map((m) => `${m.kn.toFixed(1)} knots at ${m.label}`);
  const base = `Forecast wind, ${parts.join(", ")}.`;
  const wet = ["thunder", "showers"].map((k) => {
    const at = geo.sky.filter((m) => m.kind === k).map((m) => hourLabel(m.hour));
    return at.length ? `${k === "thunder" ? "Thundery showers" : "Showers"} at ${at.join(", ")}.` : null;
  }).filter(Boolean).join(" ");
  const tail = wet ? ` ${wet}` : "";
  return window ? `${base} ${what}: ${rangeLabel(window.start, window.end)}.${tail}` : `${base}${tail}`;
}

// ---------- the model ----------
function windModel(o, day, future = false) {
  const window = cleanWindow(o.window);
  if (day.first === null && (window || o.window_reason !== "none_left")) return null;   // with no hours, only "none left" can be true
  const pref = ["low", "mid", "high"].includes(o.preference) ? o.preference : "low";
  const choices = o.provisional_choices && typeof o.provisional_choices === "object" ? o.provisional_choices : {};
  const len = num(choices.window_hours) ? choices.window_hours : 2;
  if (o.window && !window) return null;                    // a window we cannot trust: show nothing about wind
  const what = (future ? TEXT.whatFuture : TEXT.what)[pref];
  if (window) {
    const geo = lineGeometry(day, window, future);
    return { kind: "window", window, what, geo, description: geo ? lineDescription(day, geo, window, what) : null };
  }
  // "none_good" is what an older server sent when no window was rated Good. The server now always sends its strongest window, so
  // with no window the reasons are not rated, not published, or no_window, and for those nothing is shown about wind.
  if (o.window_reason !== "none_good" && o.window_reason !== "none_left") return null;
  const geo = lineGeometry(day, null, future);
  const kind = o.window_reason === "none_good" ? "none" : "left";
  const last = LAST_HOUR - len;
  return {
    kind, window: null, geo, description: geo ? lineDescription(day, geo, null, null) : null,
    title: kind === "none" ? TEXT.noneTitle : TEXT.leftTitle,
    text: kind === "none" ? TEXT.noneText
      : day.first === null ? TEXT.finishedText
      : `A ${len}-hour window has to start by ${hourLabel(last)} to finish by ${hourLabel(LAST_HOUR)}. Check Plan ahead for tomorrow.`,
  };
}

// The hour of an ISO time in Singapore (UTC+8, no daylight saving), with minutes as a fraction. null when it is not a time.
export function sgtHour(iso) {
  if (typeof iso !== "string" || !iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return ((d.getUTCHours() + 8) % 24) + d.getUTCMinutes() / 60;
}

function cleanNext2(n) {
  if (!n || typeof n !== "object" || !text(n.text)) return null;
  const a = sgtHour(n.valid_from);
  const b = sgtHour(n.valid_to);
  return {
    area: text(n.area), text: text(n.text), thundery: typeof n.thundery === "boolean" ? n.thundery : /thunder/i.test(n.text),
    updated: formatTimeSGT(n.updated_at), from: formatTimeSGT(n.valid_from), to: formatTimeSGT(n.valid_to),
    range: a !== null && b !== null && b !== a ? rangeLabel(a, b === 0 ? 24 : b) : null,
  };
}

// Neighbouring hours become one stretch: [14, 15] reads 2\u20134pm.
export function hourRanges(hours) {
  const hs = [...new Set((hours || []).filter((h) => Number.isInteger(h) && h >= 0 && h <= 23))].sort((a, b) => a - b);
  const out = [];
  for (const h of hs) {
    const prev = out[out.length - 1];
    if (prev && prev.end === h) prev.end = h + 1;
    else out.push({ start: h, end: h + 1 });
  }
  return out;
}

const REGION = { north: "North", south: "South", east: "East", west: "West", central: "Central" };

// "NEA, East, this afternoon (12\u20136pm): Showers." One per half-day still to come.
function neaLine(slot, region) {
  const part = slot.start_hour < 12 ? "this morning" : slot.start_hour < 18 ? "this afternoon" : "tonight";
  const where = REGION[region] ? `, ${REGION[region]}` : "";
  return { lead: `NEA${where}, ${part} (${rangeLabel(slot.start_hour, slot.end_hour)}): `, words: sentenceCase(slot.text) || "No text" };
}

function thunderModel(o, nowHour) {
  const t = o.thunder && typeof o.thunder === "object" ? o.thunder : null;
  const next = cleanNext2(o.next_2_hours);
  let lines = null;                                         // null means "not known", never "none"
  if (t && t.known === true && Array.isArray(t.slots)) {
    const slots = t.slots.filter((s) => s && num(s.start_hour) && num(s.end_hour) && s.end_hour > nowHour && typeof s.thundery === "boolean");
    if (slots.length) {
      // Neighbouring slots with the same words are one stretch: the morning and the afternoon both thundery read "6am\u20136pm".
      const merged = [];
      for (const s of slots.filter((x) => x.thundery).sort((a, b) => a.start_hour - b.start_hour)) {
        const words = sentenceCase(s.text) || "Thundery showers";
        const prev = merged[merged.length - 1];
        if (prev && prev.end === s.start_hour && prev.text === words) prev.end = s.end_hour;
        else merged.push({ start: s.start_hour, end: s.end_hour, text: words });
      }
      lines = merged.map((l) => ({ range: rangeLabel(l.start, l.end), text: l.text }));
    }
  }
  // MET Norway's hours with thunder, from now on, as stretches. known false means the model could not be used: say nothing.
  const mt = t && t.model && typeof t.model === "object" ? t.model : null;
  const modelKnown = !!(mt && mt.known === true && Array.isArray(mt.hours));
  const model = modelKnown ? hourRanges(mt.hours.filter((h) => h + 1 > nowHour)).map((r) => rangeLabel(r.start, r.end)) : [];
  // What NEA says for the half-days still to come, word for word, when it names no thunder.
  const nea = t && t.known === true && Array.isArray(t.slots)
    ? t.slots.filter((s) => s && num(s.start_hour) && num(s.end_hour) && s.end_hour > nowHour && s.thundery === false).map((s) => neaLine(s, t.region))
    : [];
  if (lines === null && !next && !modelKnown) return null;
  const caution = !!(next && !next.thundery && lines && lines.length);
  const neaNone = lines !== null && lines.length === 0;
  const named = !!(lines && lines.length) || model.length > 0;
  return {
    lines, next, caution, model, modelKnown, nea,
    // Neither forecast names thunder, and at least one of them was read. Never "no thunder": only "not named".
    noThunder: !named && (neaNone || modelKnown),
    note: !named && (neaNone || modelKnown) && nowHour < 18,
  };
}

// What the Right now cards need, or null when there is nothing to show (the switch is off, or the outlook is unavailable).
export function outlookModel(o, opts = {}) {
  if (!o || typeof o !== "object" || o.available !== true) return null;
  const day = cleanDay(o.day);                              // null when the model is down: there is no wind outlook, but thunder can still show
  const nowHour = num(o.now_hour) ? o.now_hour : day ? day.nowHour : 0;
  const future = opts.future === true;            // a day ahead, on Plan ahead: no "now" mark, and no "remaining" in the words
  const wind = day ? windModel(o, day, future) : null;
  if (wind && future) wind.tag = text(opts.label) ? `Wind outlook for ${text(opts.label)}` : "Wind outlook";
  const thunder = thunderModel(o, nowHour);
  if (!wind && !thunder) return null;
  const alerts = [];
  const c = o.model_vs_measured;
  const differs = !!(c && c.differs === true && num(c.gap_kn));
  // When the model heads the card, the server says which hour it is (model_hour). The stations are at sheltered sites and read lower than
  // the water, so a gap between them and the model is expected and there is no warning for it: "Sources and limits" explains it instead.
  // Without model_hour (the stations head the card) the old warning, about the window, is as it always was.
  const modelHeads = Number.isInteger(c && c.model_hour) && c.model_hour >= 0 && c.model_hour <= 23 && num(c.model_kn) && num(c.measured_kn);
  // No thunder alert: the Lightning card's thunder outlook says what NEA and the model forecast, so a third box said it twice.
  if (differs && !modelHeads && wind && wind.kind === "window") {
    alerts.push({ kind: "differs", title: TEXT.differTitle, text: `They are ${c.gap_kn.toFixed(1)} kn apart right now. Treat the wind window with caution.` });
  }
  const src = o.source && typeof o.source === "object" ? o.source : {};
  return {
    wind, thunder, alerts, expedition: opts.expedition === true,
    about: wind ? aboutLines(src, opts.expedition === true, wind.geo ? (wind.geo.evening ? "evening" : "line") : null, wind.kind === "window") : [],
    // The same facts, structured, for the tidied "Sources and limits" (lib.js sourcesModel).
    info: wind ? {
      credit: text(src.credit) || "Weather data from MET Norway",
      updated: formatTimeSGT(src.model_updated_at), fetched: formatTimeSGT(src.fetched_at),
      window: wind.kind === "window", line: wind.geo ? (wind.geo.evening ? "evening" : "line") : null,
      expedition: opts.expedition === true,
    } : null,
  };
}

// "Model updated 08:20, fetched 09:25 SGT." Only what is known is said, and nothing is made up for what is not.
function times(updated, fetched) {
  const parts = [];
  if (updated) parts.push(`Model updated ${updated}`);
  if (fetched) parts.push(`${updated ? "fetched" : "Fetched"} ${fetched}`);
  return parts.length ? ` ${parts.join(", ")} SGT.` : "";
}

// The small print for "Sources and limits".
function aboutLines(src, expedition, line, window) {
  const updated = formatTimeSGT(src.model_updated_at);
  const fetched = formatTimeSGT(src.fetched_at);
  const lines = [
    "Today's wind outlook is a model forecast, for wind only. Gusts are not included. Provisional: the window length, how a window is chosen and the warning for a model that differs from the measured wind are settings not yet reviewed by an instructor.",
    ...(window ? ["The strongest window is shown whatever its rating. Marginal or Not suitable means that stretch is outside the Good range, by the same provisional ranges as the rest of the page."] : []),
    ...(line === "line" ? [`Knots are above the line and hours below it, from the model. Deeper blue is stronger wind.${window ? " The blue band is the window shown above, blue whatever its rating." : ""} Grey hours have gone and have no values: the forecast starts at the current hour.`] : []),
    ...(line === "evening" ? ["The grey line has no values: the hours from 9am to 5pm have gone."] : []),
    `${text(src.credit) || "Weather data from MET Norway"}.${times(updated, fetched)}`,
  ];
  if (expedition) lines.push("Wind for the area around the launch, not along the route.");
  return lines;
}

// ---------- building the page ----------
function el(tag, cls, t) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (t != null) e.textContent = t;
  return e;
}

function pctStyle(n) {
  return `${Math.round(n * 100) / 100}%`;
}

// One row of labels, each at its hour along the line. The page reads the line from its aria-label, so the rows are hidden from it.
function labelRow(cls, marks, say) {
  const row = el("div", cls);
  row.setAttribute("aria-hidden", "true");
  for (const m of marks) {
    const s = el("span", m.gone ? `ol-k-${m.kind} ol-k-gone` : `ol-k-${m.kind}`, say(m));
    s.style.left = pctStyle(m.pct);
    row.appendChild(s);
  }
  return row;
}

function bar(cls, part) {
  const b = el("div", cls);
  b.style.left = pctStyle(part.leftPct);
  b.style.width = pctStyle(part.widthPct);
  return b;
}

function buildLine(geo, description) {
  const wrap = el("div", "ol-line");
  const track = el("div", "ol-track");             // the knots, the line and the hours; the window's envelope spans all three
  if (geo.envelope) track.appendChild(bar("ol-wenv", geo.envelope));
  track.appendChild(labelRow("ol-vals", geo.marks, (m) => (m.gone ? "" : m.kn.toFixed(1))));   // the knots, over the line
  const lw = el("div", "ol-lw");
  lw.setAttribute("role", "img");
  lw.setAttribute("aria-label", description);
  if (geo.gone) lw.appendChild(bar("ol-gone", geo.gone));
  if (geo.live) {
    const ln = bar("ol-ln", geo.live);
    ln.style.background = geo.live.gradient;
    lw.appendChild(ln);
  }
  if (geo.window) {
    const seg = bar("ol-wseg", geo.window);
    seg.style.background = geo.live.gradient;
    seg.style.backgroundSize = geo.window.bgSize;
    seg.style.backgroundPosition = geo.window.bgPos;
    lw.appendChild(seg);
  }
  for (const m of geo.marks) {
    const dot = el("i", m.gone ? "ol-dot ol-dot-gone" : m.end ? "ol-dot ol-dot-end" : "ol-dot");
    dot.style.left = pctStyle(m.pct);
    if (!m.gone) dot.style.background = m.colour;
    if (m.end) dot.style.borderColor = m.colour;
    lw.appendChild(dot);
  }
  track.appendChild(lw);
  track.appendChild(labelRow("ol-axis", geo.marks, (m) => m.label));   // the hours, under the line
  wrap.appendChild(track);
  if (geo.sky && geo.sky.length) {                 // showers and thunder by hour, only when there are some
    const row = el("div", "ol-sky");
    row.setAttribute("aria-hidden", "true");
    for (const m of geo.sky) {
      const ic = el("i", `ol-sky-ic ol-sky-${m.kind}`);
      ic.style.left = pctStyle(m.pct);
      row.appendChild(ic);
    }
    wrap.appendChild(row);
    wrap.appendChild(el("p", "ol-sky-note", TEXT.skyLegend));
  }
  return wrap;
}

// Fills the middle block of the Wind card. Returns false (and adds nothing) when there is nothing to show.
export function fillWindOutlook(host, model) {
  const m = model && model.wind;
  if (!m) return false;
  host.appendChild(el("p", "ol-tag", m.tag || TEXT.windTag));
  if (m.kind === "window") {
    const w = m.window;
    const head = el("div", "ol-head");                       // the time, with its rating beside it
    head.appendChild(el("p", "ol-big", rangeLabel(w.start, w.end)));
    head.appendChild(el("span", PILL[w.band], w.label));
    host.appendChild(head);
    host.appendChild(el("p", "ol-what", m.what));
    host.appendChild(el("p", "ol-avg", `Avg. ${w.avg.toFixed(1)} kn${w.reason ? ` \u00b7 ${w.reason}` : ""}`));
  } else {
    host.appendChild(el("p", "ol-big ol-small", m.title));
    host.appendChild(el("p", "ol-what", m.text));
  }
  if (m.geo) host.appendChild(buildLine(m.geo, m.description));
  return true;
}

// Fills the middle block of the Lightning card.
export function fillThunderOutlook(host, model) {
  const t = model && model.thunder;
  if (!t) return false;
  host.appendChild(el("p", "ol-tag ol-warn", TEXT.thunderTag));
  const neaLines = (extra) => {
    for (const n of t.nea) {
      const p = el("p", "ol-th-src");
      p.appendChild(el("span", null, n.lead));
      p.appendChild(el("b", null, `${n.words}.`));
      if (extra) p.appendChild(el("span", null, ` ${extra}`));
      host.appendChild(p);
    }
  };
  if (t.lines && t.lines.length) {                 // NEA names thunder: its own words lead, as before
    for (const l of t.lines) {
      host.appendChild(el("p", "ol-big", l.range));
      host.appendChild(el("p", "ol-th", `\u2601 ${l.text}`));
    }
    if (t.model.length) host.appendChild(el("p", "ol-th-src", `MET Norway model: thundery showers possible around ${t.model.join(", ")}.`));
  } else if (t.model.length) {                     // only the model names thunder
    host.appendChild(el("p", "ol-th", `Thundery showers possible around ${t.model.join(", ")}`));
    host.appendChild(el("p", "ol-th-src", TEXT.modelSource));
    neaLines("Thunder not named.");
  } else if (t.noThunder) {                        // neither names it: say so, and what each does say
    host.appendChild(el("p", "ol-th ol-th-quiet", TEXT.notNamed));
    neaLines(null);
    if (t.modelKnown) host.appendChild(el("p", "ol-th-src", TEXT.modelNone));
  }
  if (t.note) host.appendChild(el("p", "ol-th-note", TEXT.afternoonNote));
  if (t.next) {
    const box = el("div", t.next.thundery ? "ol-next ol-next-warn" : "ol-next");
    const head = el("div", "ol-next-head");
    head.appendChild(el("b", null, TEXT.nextTitle));
    if (t.next.area) head.appendChild(el("span", "ol-next-area", `${t.next.area} area`));
    box.appendChild(head);
    box.appendChild(el("p", null, `${sentenceCase(t.next.text)}${t.next.range ? ` \u00b7 ${t.next.range}` : ""}`));
    host.appendChild(box);
  }
  host.appendChild(el("p", "ol-src", t.modelKnown ? TEXT.areaModel : TEXT.area));
  return true;
}

// The next 2 hours' small print for the Lightning card's Details fold, as one labelled group: which NEA forecast this is,
// when it was updated, and (when NEA names thunder for the half-day but not these 2 hours) that the outlook still applies.
export function thunderDetailElements(model) {
  const t = model && model.thunder;
  if (!t || !t.next) return [];
  const rows = [];
  const when = t.next.from && t.next.to ? `${t.next.from} to ${t.next.to}` : null;
  rows.push(["Forecast", ["NEA", t.next.area ? `${t.next.area} area` : null, when].filter(Boolean).join(", ")]);
  if (t.next.updated) rows.push(["Updated", t.next.updated]);
  if (t.caution) rows.push(["Thunder", TEXT.stillApplies]);
  return factsGroup("Next 2 hours", rows);
}

// A small heading and label and value rows.
export function factsGroup(title, rows) {
  const out = [el("p", "facts-title", title)];
  const dl = el("dl", "facts");
  for (const [k, v] of rows) {
    dl.appendChild(el("dt", null, k));
    dl.appendChild(el("dd", null, v));
  }
  out.push(dl);
  return out;
}

// The small print, as paragraphs for the "Sources and limits" tab.
export function aboutElements(model) {
  return model && model.about ? model.about.map((l) => el("p", "small", l)) : [];
}

// The alerts under the Wind card (they are about the wind). Clears the host first, so a refresh never stacks them.
export function renderOutlookAlerts(host, model) {
  if (!host) return;
  host.replaceChildren();
  if (!model) return;
  for (const a of model.alerts) {
    const box = el("div", `ol-alert ol-alert-${a.kind}`);
    box.setAttribute("role", "note");
    box.appendChild(el("p", "ol-alert-title", a.title));
    box.appendChild(el("p", "small", a.text));
    host.appendChild(box);
  }
}
