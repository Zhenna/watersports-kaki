import test from "node:test";
import assert from "node:assert/strict";

import * as oc from "../outlook-card.js";
import { WINDOW, NONE_GOOD, LIVE, EVENING, MODEL_DOWN } from "./outlook-blocks.mjs";

// A page that cannot take HTML: any attempt to set innerHTML, or to insert HTML, throws.
class FakeEl {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.className = ""; this.textContent = ""; this.style = {}; }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...c) { this.children = c; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener() {}
  set innerHTML(v) { throw new Error(`innerHTML used: ${String(v).slice(0, 40)}`); }
  insertAdjacentHTML() { throw new Error("insertAdjacentHTML used"); }
}
globalThis.document = { createElement: (t) => new FakeEl(t) };
const walk = (n, fn) => { fn(n); for (const c of n.children) walk(c, fn); };
const textOf = (n) => { const t = []; walk(n, (x) => { if (x.textContent) t.push(x.textContent); }); return t.join(" | "); };
const has = (n, c) => n.className.split(" ").includes(c);
const byClass = (n, c) => { const out = []; walk(n, (x) => { if (has(x, c)) out.push(x); }); return out; };
const clone = (x) => JSON.parse(JSON.stringify(x));

function hours(first, values) {
  return Array.from({ length: 9 }, (_, i) => ({ hour: 9 + i, kn: 9 + i >= first ? values[9 + i - first] : null, from_deg: 90 }));
}
// A block in the shape the server sends, for a chosen first hour and wind, with a window or a reason.
function block({ first = 9, now = first + 0.5, kn, window = null, reason = null, pref = "low", thunder, next, compare, over = false } = {}) {
  const vals = kn || Array.from({ length: 18 - first }, () => 5);
  return {
    available: true, generated_at: "2026-12-09T09:30:00+08:00",
    source: { name: "MET Norway", credit: "Weather data from MET Norway", model_updated_at: "2026-12-09T08:20:00+08:00", fetched_at: "2026-12-09T09:25:00+08:00" },
    day: { date: "2026-12-09", start_hour: 9, end_hour: 17, first_hour: first, now_hour: now, hours: hours(first, vals) },
    window, window_reason: reason, preference: pref,
    thunder: thunder || { known: false, slots: [], overlaps_window: over },
    next_2_hours: next || null, model_vs_measured: compare || null,
    provisional_choices: { window_hours: 2.0, last_start_hour: 15.0 },
  };
}
const goodWindow = (s = 10, e = 12, avg = 4.7, max = 7.2) => ({ start_hour: s, end_hour: e, start: "x", end: "y", avg_kn: avg, max_kn: max, rating: { band: "good", label: "Good on average wind", reason: null } });

// ---------- words and numbers ----------
test("hour labels write minutes only when there are some", () => {
  assert.deepEqual([9, 12, 13, 17, 10.5, 15.5].map(oc.hourLabel), ["9am", "12pm", "1pm", "5pm", "10:30am", "3:30pm"]);
});

test("a range writes am or pm once when both ends share it", () => {
  assert.equal(oc.rangeLabel(15, 17), "3\u20135pm");
  assert.equal(oc.rangeLabel(11, 13), "11am\u20131pm");
  assert.equal(oc.rangeLabel(9.5, 11.5), "9:30\u201311:30am");
  assert.equal(oc.rangeLabel(10.5, 12.5), "10:30am\u201312:30pm");
  assert.equal(oc.rangeLabel(12, 18), "12\u20136pm");
});

test("clock and sentence case", () => {
  assert.equal(oc.clock(15), "15:00");
  assert.equal(oc.clock(9.5), "09:30");
  assert.equal(oc.sentenceCase("Thundery Showers"), "Thundery showers");
  assert.equal(oc.sentenceCase("  "), null);
  assert.equal(oc.sentenceCase(5), null);
});

test("the colour deepens with the wind and never fails", () => {
  const c = (kn) => oc.lineColour(kn).match(/\d+/g).map(Number);
  assert.deepEqual(c(0), [176, 205, 240]);
  assert.deepEqual(c(12), [13, 44, 91]);
  assert.deepEqual(c(40), [13, 44, 91]);
  assert.deepEqual(c(-5), [176, 205, 240]);
  assert.ok(c(2)[0] < c(0)[0] && c(8)[0] < c(4)[0], "red falls as wind rises");
});

// ---------- what is shown, and what is not ----------
test("nothing is shown when the switch is off or the outlook is unavailable", () => {
  for (const o of [undefined, null, {}, [], "x", { available: false, reason: "stale" }, { available: "true" }, 5]) assert.equal(oc.outlookModel(o), null, JSON.stringify(o));
});

test("a recommended window", () => {
  const m = oc.outlookModel(WINDOW);
  assert.equal(m.wind.kind, "window");
  assert.equal(oc.rangeLabel(m.wind.window.start, m.wind.window.end), "9:30\u201311:30am");
  assert.equal(m.wind.window.label, "Good on average wind");
  assert.equal(m.wind.what, "Calmest remaining 2h window");
  assert.equal(m.wind.window.avg, 2.9);
  assert.ok(m.wind.geo, "there is a line");
});

test("None today: what an older server sends when no window is rated Good", () => {
  const m = oc.outlookModel(NONE_GOOD);
  assert.equal(m.wind.kind, "none");
  assert.equal(m.wind.title, "None today");
  assert.match(m.wind.text, /rated Good on average wind/);
  assert.ok(m.wind.geo, "the day's line is still drawn");
});

test("the real block from your server at 17:28: no window left, thunder known, Pasir Ris cloudy", () => {
  const m = oc.outlookModel(LIVE);
  assert.equal(m.wind.kind, "left");
  assert.equal(m.wind.title, "No window left today");
  assert.equal(m.wind.text, "A 2-hour window has to start by 3pm to finish by 5pm. Check Plan ahead for tomorrow.");
  assert.deepEqual(m.wind.geo.marks.filter((k) => !k.gone).map((k) => k.hour), [17], "one hour left: 9am to 4pm grey, 5pm with its value");
  assert.equal(m.wind.geo.window, null, "a bare bar");
  assert.deepEqual(m.thunder.lines, [{ range: "12\u20136pm", text: "Thundery showers" }]);
  assert.equal(m.thunder.next.area, "Pasir Ris");
  assert.equal(m.thunder.next.thundery, false);
  assert.equal(m.thunder.caution, true, "the afternoon is thundery and the next two hours are not named, so the outlook still applies");
  assert.deepEqual(m.alerts, []);
});

const rated = (band, label) => ({ ...goodWindow(), rating: { band, label, reason: null } });

test("the strongest window is shown with the band and label the server gave it, whatever the band is", () => {
  for (const [band, label] of [["good", "Good on average wind"], ["marginal", "Marginal on average wind"], ["not_suitable", "Not suitable on average wind"]]) {
    const m = oc.outlookModel(block({ first: 9, window: rated(band, label) }));
    assert.equal(m.wind.kind, "window", band);
    assert.equal(m.wind.window.band, band);
    assert.equal(m.wind.window.label, label, "the server's words, not ours");
  }
});

test("a window with a band the page does not know, or no label, is not shown", () => {
  for (const band of ["unknown", undefined, null, "GOOD", "", "constructor", "toString", "__proto__", 7]) {
    assert.equal(oc.outlookModel(block({ first: 9, window: rated(band, "Marginal") })), null, String(band));
  }
  for (const band of ["good", "marginal", "not_suitable"]) {
    assert.equal(oc.outlookModel(block({ first: 9, window: rated(band, "  ") })), null, `${band} with no label`);
    assert.equal(oc.outlookModel(block({ first: 9, window: rated(band, null) })), null);
  }
  assert.equal(oc.outlookModel(block({ first: 9, window: { ...goodWindow(), rating: null } })), null);
});

test("a window that cannot be right is not shown", () => {
  for (const w of [goodWindow(8, 10), goodWindow(16, 18), goodWindow(12, 12), goodWindow(12, 11), { ...goodWindow(), avg_kn: "x" }, { ...goodWindow(), max_kn: null }, { ...goodWindow(), start_hour: NaN }, "window", 7]) {
    assert.equal(oc.outlookModel(block({ first: 9, window: w })), null, JSON.stringify(w));
  }
});

test("a window it cannot trust is not turned into None today", () => {
  for (const reason of ["none_good", "none_left"]) {
    const o = block({ first: 9, reason, window: rated("mystery", "Mystery") });
    assert.equal(oc.outlookModel(o), null, reason);
  }
});

test("a reason the page does not know shows nothing about wind", () => {
  for (const reason of ["not_rated", "not_published", "something_new", null, undefined]) {
    assert.equal(oc.outlookModel(block({ first: 9, reason })), null, String(reason));
  }
});

test("hours that do not add up are not trusted", () => {
  const good = block({ first: 11, window: null, reason: "none_good" });
  assert.ok(oc.outlookModel(good));
  const mutate = (fn) => { const o = clone(good); fn(o); return o; };
  const bad = [
    mutate((o) => { o.day.hours.pop(); }),                                         // eight hours
    mutate((o) => { o.day.hours[0].kn = 5; }),                                     // a value before the first hour
    mutate((o) => { o.day.hours[5].kn = null; }),                                  // a hole after it
    mutate((o) => { o.day.hours[4].kn = -1; }),
    mutate((o) => { o.day.hours[4].kn = "4"; }),
    mutate((o) => { o.day.hours[0].hour = 8; }),
    mutate((o) => { o.day.hours[1].hour = 9; }),                                   // a hour twice
    mutate((o) => { o.day.first_hour = 10; }),
    mutate((o) => { o.day.first_hour = 18; }),
    mutate((o) => { o.day.first_hour = 11.5; }),
    mutate((o) => { delete o.day.hours; }),
    mutate((o) => { o.day = null; }),
  ];
  bad.forEach((o, i) => assert.equal(oc.outlookModel(o), null, `case ${i}`));
});

test("the preference sets the words, and an odd one means the calmest", () => {
  const w = (pref) => oc.outlookModel(block({ first: 9, window: goodWindow(), pref })).wind.what;
  assert.equal(w("low"), "Calmest remaining 2h window");
  assert.equal(w("mid"), "Closest to the middle of your range");
  assert.equal(w("high"), "Strongest remaining 2h window");
  assert.equal(w("whatever"), "Calmest remaining 2h window");
  assert.equal(w(undefined), "Calmest remaining 2h window");
});

test("the window length in the text follows the server's setting", () => {
  const o = block({ first: 16, reason: "none_left", now: 16.5 });
  o.provisional_choices = { window_hours: 2.5, last_start_hour: 14.5 };
  assert.match(oc.outlookModel(o).wind.text, /A 2.5-hour window has to start by 2:30pm to finish by 5pm/);
});

// ---------- the evening, and a model that is down ----------
test("after 5pm the wind card says so, over a grey 9am to 5pm line with no numbers and no window", () => {
  const m = oc.outlookModel(EVENING);
  assert.equal(m.wind.kind, "left");
  assert.equal(m.wind.geo.evening, true);
  assert.deepEqual(m.alerts, []);
  const host = new FakeEl("div");
  assert.equal(oc.fillWindOutlook(host, m), true);
  assert.match(textOf(host), /No window left today \| The 9am to 5pm forecast has finished for today\. Check Plan ahead for tomorrow\./);
  assert.equal(byClass(host, "ol-gone")[0].style.width, "90%", "grey all the way across");
  assert.equal(byClass(host, "ol-dot-gone").length, 9);
  for (const gone of ["ol-ln", "ol-wseg", "ol-wenv", "ol-pill", "ol-sky"]) assert.equal(byClass(host, gone).length, 0, gone);
  assert.deepEqual(byClass(host, "ol-vals")[0].children.map((c) => c.textContent), Array(9).fill(""), "no numbers");
  assert.match(byClass(host, "ol-lw")[0].attrs["aria-label"], /has finished for today/);
});

test("between 3pm and 6pm it still says no window left today", () => {
  const host = new FakeEl("div");
  oc.fillWindOutlook(host, oc.outlookModel(LIVE));                 // 17:28, one hour left
  assert.match(textOf(host), /No window left today/);
  const afternoon = oc.outlookModel(block({ first: 15, now: 15.5, reason: "none_left", kn: [5, 5, 5] }));
  const h2 = new FakeEl("div");
  oc.fillWindOutlook(h2, afternoon);
  assert.match(textOf(h2), /No window left today/);
  assert.equal(byClass(h2, "ol-gone").length, 1, "and the line shows the hours that have gone");
  assert.equal(byClass(h2, "ol-wenv").length, 0, "a bare bar: no envelope");
});

test("in the evening the morning and afternoon thunder are over, but the next 2 hours still show", () => {
  const m = oc.outlookModel(EVENING);
  assert.equal(m.thunder.lines, null, "both parts of the day have gone, so nothing is known about what is ahead");
  assert.equal(m.thunder.noThunder, false, "and that is never described as no thunder");
  assert.equal(m.thunder.next.area, "Pasir Ris");
  const host = new FakeEl("div");
  assert.equal(oc.fillThunderOutlook(host, m), true);
  assert.match(textOf(host), /Next 2 hours/);
  assert.doesNotMatch(textOf(host), /No thunder in today's forecast/);
});

test("with no next 2 hours either, the evening shows no thunder section at all", () => {
  const o = clone(EVENING);
  o.next_2_hours = null;
  const m = oc.outlookModel(o);
  assert.equal(m.thunder, null);
  assert.ok(m.wind, "the wind card still says no window left");
});

test("the evening small print explains the dashes and does not invent times", () => {
  const t = oc.outlookModel(EVENING).about.join(" ");
  assert.doesNotMatch(t, /Knots are above the line/, "there are no numbers to explain");
  assert.match(t, /The grey line has no values: the hours from 9am to 5pm have gone\./);
  assert.match(t, /Weather data from MET Norway\.$/, "no fetch happened, so none is claimed");
  assert.match(t, /Gusts are not included/);
});

test("the line caption is only given when there is a line with numbers", () => {
  const about = (o) => oc.outlookModel(o).about.join(" ");
  assert.match(about(WINDOW), /Knots are above the line and hours below it/);
  assert.match(about(LIVE), /Knots are above the line/, "17:28: one hour left still has its number");
  assert.doesNotMatch(about(EVENING), /Knots are above the line/, "after 5pm: grey only");
  assert.match(about(EVENING), /The grey line has no values/);
  assert.doesNotMatch(about(LIVE), /The grey line has no values/);
});

test("a day with no hours can only mean none left", () => {
  for (const reason of ["none_good", "not_rated", "not_published", "no_forecast", null, undefined]) {
    const o = clone(EVENING);
    o.window_reason = reason;
    o.thunder = { known: false, slots: [] };
    o.next_2_hours = null;
    assert.equal(oc.outlookModel(o), null, String(reason));
  }
  const withWindow = clone(EVENING);
  withWindow.window = goodWindow(10, 12);
  withWindow.thunder = { known: false, slots: [] };
  withWindow.next_2_hours = null;
  assert.equal(oc.outlookModel(withWindow), null, "a window with no hours behind it is not trusted");
});

test("a day with no first hour but a value left in it is not trusted", () => {
  const o = clone(EVENING);
  o.day.hours[5].kn = 4.2;
  o.thunder = { known: false, slots: [] };
  o.next_2_hours = null;
  assert.equal(oc.outlookModel(o), null);
});

test("a model that is down takes the wind outlook away and leaves the thunder", () => {
  const m = oc.outlookModel(MODEL_DOWN);
  assert.equal(m.wind, null);
  assert.deepEqual(m.about, []);
  assert.deepEqual(m.alerts, []);
  assert.deepEqual(m.thunder.lines, [{ range: "12\u20136pm", text: "Thundery showers" }]);
  assert.equal(m.thunder.next.area, "Pasir Ris");
  const wind = new FakeEl("div");
  const thunder = new FakeEl("div");
  assert.equal(oc.fillWindOutlook(wind, m), false);
  assert.equal(wind.children.length, 0);
  assert.equal(oc.fillThunderOutlook(thunder, m), true);
  assert.match(textOf(thunder), /Thunder outlook/);
  assert.deepEqual(oc.aboutElements(m), []);
});

test("the time for thunder comes from the block, not from the day", () => {
  const o = clone(MODEL_DOWN);
  o.now_hour = 13;                                    // the morning slot is over, the afternoon is not
  o.thunder.slots[0] = { ...o.thunder.slots[0], thundery: true, text: "Thundery Showers" };   // the morning would be thundery too, if it were still ahead
  assert.deepEqual(oc.outlookModel(o).thunder.lines.map((l) => l.range), ["12\u20136pm"]);
  o.now_hour = 8;
  assert.deepEqual(oc.outlookModel(o).thunder.lines.map((l) => l.range), ["6am\u20136pm"]);
});

test("a block with nothing in it is still nothing", () => {
  const o = clone(MODEL_DOWN);
  o.thunder = { known: false, slots: [] };
  o.next_2_hours = null;
  assert.equal(oc.outlookModel(o), null);
  o.day = 5;
  assert.equal(oc.outlookModel(o), null);
});

// ---------- the line ----------
test("the line always runs 9am to 5pm; hours that have gone are grey, with no value", () => {
  const m = oc.outlookModel(block({ first: 13, now: 13.17, window: goodWindow(14, 16), kn: [7.2, 6.6, 4.9, 4.9, 4.7] }));
  const g = m.wind.geo;
  assert.deepEqual(g.marks.map((k) => k.hour), [9, 10, 11, 12, 13, 14, 15, 16, 17]);
  assert.deepEqual(g.marks.map((k) => k.gone), [true, true, true, true, false, false, false, false, false]);
  assert.deepEqual(g.marks.map((k) => k.kn), [null, null, null, null, 7.2, 6.6, 4.9, 4.9, 4.7]);
  assert.deepEqual(g.marks.map((k) => k.pct), [5, 16.25, 27.5, 38.75, 50, 61.25, 72.5, 83.75, 95], "evenly spaced, 9am and 5pm inside the edges");
  assert.deepEqual(g.gone, { leftPct: 5, widthPct: 45 });
  assert.deepEqual([g.live.leftPct, g.live.widthPct], [50, 45]);
  assert.equal(g.nowPct, undefined, "no now mark");
});

test("at 9am nothing is grey, and every hour has its value and label", () => {
  const kn = [3.7, 3.1, 2.3, 4.7, 7.2, 6.6, 4.9, 4.9, 4.7];
  const g = oc.outlookModel(block({ first: 9, window: goodWindow(), kn })).wind.geo;
  assert.equal(g.gone, null);
  assert.deepEqual(g.marks.map((k) => [k.hour, k.kn, k.label, k.kind]), kn.map((v, i) => [9 + i, v, oc.hourLabel(9 + i), "mid"]));
  assert.match(g.live.gradient, /^linear-gradient\(90deg,/, "the line is coloured by wind strength");
});

test("the window has a blue envelope from half an hour before to half an hour after, kept inside the box", () => {
  const env = (s, e) => oc.outlookModel(block({ first: 9, window: goodWindow(s, e) })).wind.geo.envelope;
  assert.deepEqual(env(13, 15), { leftPct: 44.375, widthPct: 33.75 });
  assert.equal(env(9, 11).leftPct, 0);
  const late = env(15, 17);
  assert.ok(Math.abs(late.leftPct + late.widthPct - 100) < 1e-9);
  const ends = oc.outlookModel(block({ first: 9, window: goodWindow(13, 15) })).wind.geo.marks.filter((k) => k.end).map((k) => k.hour);
  assert.deepEqual(ends, [13, 15], "the window's ends are ringed");
});

test("late in the day: still nine marks, and even one hour left keeps its value", () => {
  const late = (first) => oc.outlookModel(block({ first, reason: "none_left", now: first + 0.2, kn: Array.from({ length: 18 - first }, () => 4) })).wind;
  assert.deepEqual(late(15).geo.marks.filter((k) => !k.gone).map((k) => k.hour), [15, 16, 17]);
  assert.deepEqual(late(17).geo.marks.filter((k) => !k.gone).map((k) => k.hour), [17]);
  assert.equal(late(17).geo.live.widthPct, 0);
  assert.equal(late(15).geo.envelope, null, "no window left: a bare bar");
});

test("the window segment shows the colours of the line under it", () => {
  for (const first of [9, 12]) {
    for (const [s, e] of [[13, 15], [13.5, 15.5], [15, 17]]) {
      const geo = oc.outlookModel(block({ first, window: goodWindow(s, e) })).wind.geo;
      const g = geo.window;
      const P = 1000;
      const lineL = (geo.live.leftPct / 100) * P, lineW = (geo.live.widthPct / 100) * P;
      const wEl = (g.widthPct / 100) * P;
      const imgW = (parseFloat(g.bgSize) / 100) * wEl;
      const posFrac = parseFloat(g.bgPos) / 100;
      const imageXAtElementLeft = -((wEl - imgW) * posFrac);
      assert.ok(Math.abs(imgW - lineW) < 1e-6, `image is the coloured line's width for ${s}-${e}`);
      assert.ok(Math.abs(lineL + imageXAtElementLeft - (g.leftPct / 100) * P) < 1e-6, `window ${s}-${e} from ${first}`);
    }
  }
});

test("the line is described for a screen reader, in the preference's own words", () => {
  const m = oc.outlookModel(WINDOW).wind;
  assert.equal(m.description, "Forecast wind, 3.7 knots at 9am, 3.1 knots at 10am, 2.3 knots at 11am, 4.7 knots at 12pm, 7.2 knots at 1pm, 6.6 knots at 2pm, 4.9 knots at 3pm, 4.9 knots at 4pm, 4.7 knots at 5pm. Calmest remaining 2h window: 9:30\u201311:30am.");
  const strong = clone(WINDOW);
  strong.preference = "high";
  assert.match(oc.outlookModel(strong).wind.description, /Strongest remaining 2h window: 9:30\u201311:30am\.$/);
  assert.doesNotMatch(m.description, /Recommended/, "the line does not say recommended: the card says which window it is");
});

// ---------- thunder ----------
test("thunder that is not known is never shown as none", () => {
  for (const t of [{ known: false, slots: [] }, undefined, null, { known: true, slots: [] }, { known: true }, { known: "yes", slots: [] }]) {
    const o = block({ first: 9, reason: "none_good" });
    o.thunder = t;
    assert.equal(oc.outlookModel(o).thunder, null, JSON.stringify(t));
  }
});

test("known fair weather says so", () => {
  const t = oc.outlookModel(NONE_GOOD).thunder;
  assert.equal(t.noThunder, true);
  assert.deepEqual(t.lines, []);
});

test("morning and afternoon, only those still ahead", () => {
  const slots = [{ slot: "AM", start_hour: 6, end_hour: 12, text: "Thundery Showers", thundery: true }, { slot: "PM", start_hour: 12, end_hour: 18, text: "Thundery Showers", thundery: true }];
  const at = (now) => oc.outlookModel(block({ first: 9, now, reason: "none_good", thunder: { known: true, slots, overlaps_window: false } })).thunder;
  assert.deepEqual(at(9.5).lines.map((l) => l.range), ["6am\u20136pm"], "the same words in both are one stretch");
  assert.deepEqual(at(12.5).lines.map((l) => l.range), ["12\u20136pm"], "the morning is over");
  const different = [{ ...slots[0], text: "Thundery Showers" }, { ...slots[1], text: "Heavy Thundery Showers" }];
  const split = oc.outlookModel(block({ first: 9, now: 9.5, reason: "none_good", thunder: { known: true, slots: different, overlaps_window: false } })).thunder;
  assert.deepEqual(split.lines.map((l) => [l.range, l.text]), [["6am\u201312pm", "Thundery showers"], ["12\u20136pm", "Heavy thundery showers"]], "different words stay apart");
  const gap = [{ ...slots[0], end_hour: 11 }, slots[1]];
  assert.equal(oc.outlookModel(block({ first: 9, now: 9.5, reason: "none_good", thunder: { known: true, slots: gap, overlaps_window: false } })).thunder.lines.length, 2, "slots that do not touch are not joined");
  const onlyPm = [{ ...slots[0], thundery: false }, slots[1]];
  assert.deepEqual(oc.outlookModel(block({ first: 9, now: 9.5, reason: "none_good", thunder: { known: true, slots: onlyPm, overlaps_window: false } })).thunder.lines.map((l) => l.range), ["12\u20136pm"]);
  assert.equal(at(18.5), null, "both are over, so nothing is known about what is ahead");
});

test("a slot that is not clearly thundery or not is ignored", () => {
  const o = block({ first: 9, reason: "none_good", thunder: { known: true, slots: [{ slot: "PM", start_hour: 12, end_hour: 18, text: "Thundery Showers" }], overlaps_window: false } });
  assert.equal(oc.outlookModel(o).thunder, null);
});

test("the next two hours", () => {
  const next = { area: "Pasir Ris", text: "Thundery Showers", thundery: true, valid_from: "2026-12-09T09:00:00+08:00", valid_to: "2026-12-09T11:00:00+08:00", updated_at: "2026-12-09T09:05:00+08:00" };
  const m = oc.outlookModel(block({ first: 9, reason: "none_good", next, thunder: { known: false, slots: [] } }));
  assert.equal(m.thunder.lines, null, "the afternoon is not known, but the next two hours are");
  assert.equal(m.thunder.next.thundery, true);
  assert.equal(m.thunder.next.from, "09:00");
  assert.equal(m.thunder.next.to, "11:00");
});

test("an unknown afternoon is never described as no thunder, even beside a known next two hours", () => {
  const next = { area: "Pasir Ris", text: "Cloudy", thundery: false };
  const m = oc.outlookModel(block({ first: 9, reason: "none_good", next, thunder: { known: false, slots: [] } }));
  assert.equal(m.thunder.noThunder, false);
  const host = new FakeEl("div");
  oc.fillThunderOutlook(host, m);
  assert.doesNotMatch(textOf(host), /No thunder in today's forecast/);
  assert.match(textOf(host), /(^| \| )Cloudy( \u00b7 [^|]+)?( \||$)/, "the word, with its time span when known");
  assert.equal(m.thunder.caution, false, "there is nothing known to caution against");
});

test("thundery is worked out from the words when the server does not say", () => {
  const n = (text, extra = {}) => oc.outlookModel(block({ first: 9, reason: "none_good", thunder: { known: false, slots: [] }, next: { area: "x", text, ...extra } })).thunder.next.thundery;
  assert.equal(n("Thundery Showers"), true);
  assert.equal(n("Cloudy"), false);
  assert.equal(n("Cloudy", { thundery: true }), true);
  assert.equal(oc.outlookModel(block({ first: 9, reason: "none_good", thunder: { known: false, slots: [] }, next: { area: "x", text: "" } })).thunder, null);
});

// ---------- the alerts ----------
test("thunder over the window raises no alert: the Lightning card says it; the model gap still does, only with a window", () => {
  const m = oc.outlookModel(WINDOW);
  assert.deepEqual(m.alerts.map((a) => a.kind), ["differs"]);
  assert.equal(m.alerts[0].text, "They are 3.4 kn apart right now. Treat the wind window with caution.");
  const none = block({ first: 9, reason: "none_good", over: true, compare: { differs: true, gap_kn: 5 } });
  assert.deepEqual(oc.outlookModel(none).alerts, []);
});

test("a gap that is not a number gives no alert", () => {
  const o = block({ first: 9, window: goodWindow(), compare: { differs: true, gap_kn: "lots" } });
  assert.deepEqual(oc.outlookModel(o).alerts, []);
  const o2 = block({ first: 9, window: goodWindow(), compare: { differs: false, gap_kn: 1 } });
  assert.deepEqual(oc.outlookModel(o2).alerts, []);
});

// ---------- the small print ----------
test("the small print says wind only, no gusts, provisional, the source and the times", () => {
  const t = oc.outlookModel(block({ first: 9, window: goodWindow() })).about.join(" ");
  assert.match(t, /model forecast, for wind only/);
  assert.match(t, /Gusts are not included/);
  assert.match(t, /Provisional/);
  assert.match(t, /Grey hours have gone and have no values/);
  assert.match(t, /The blue band is the window shown above, blue whatever its rating/);
  assert.match(t, /Weather data from MET Norway\. Model updated \d\d:\d\d, fetched \d\d:\d\d SGT\./);
  assert.doesNotMatch(t, /along the route/);
});

test("an expedition says the wind is for the area round the launch", () => {
  assert.match(oc.outlookModel(WINDOW, { expedition: true }).about.join(" "), /Wind for the area around the launch, not along the route\./);
});

test("with no wind section there is no small print", () => {
  const o = block({ first: 9, reason: "not_rated", thunder: { known: true, slots: [{ slot: "PM", start_hour: 12, end_hour: 18, text: "Fair", thundery: false }] } });
  const m = oc.outlookModel(o);
  assert.equal(m.wind, null);
  assert.deepEqual(m.about, []);
  assert.deepEqual(oc.aboutElements(m), []);
});

// ---------- the page ----------
test("the window section", () => {
  const host = new FakeEl("div");
  assert.equal(oc.fillWindOutlook(host, oc.outlookModel(WINDOW)), true);
  const t = textOf(host);
  assert.match(t, /Today's wind outlook/);
  assert.match(t, /9:30\u201311:30am/);
  assert.match(t, /Calmest remaining 2h window/);
  assert.match(t, /Good on average wind/);
  assert.match(t, /Avg\. 2\.9 kn/);
  assert.doesNotMatch(t, /Provisional/, "the caveat is in Sources and limits, not on the card");
  assert.equal(byClass(host, "ol-dot").length, 9, "a dot at every hour");
  assert.equal(byClass(host, "ol-wseg").length, 1);
  assert.equal(byClass(host, "ol-wenv").length, 1, "the window's blue envelope");
  assert.equal(byClass(host, "ol-gone").length, 0, "nothing has gone at 9am");
  const head = byClass(host, "ol-head")[0];
  assert.deepEqual(head.children.map((c) => c.className.split(" ")[0]), ["ol-big", "ol-pill"], "the rating sits beside the time");
  assert.equal(byClass(host, "ol-lw")[0].attrs.role, "img");
  assert.match(byClass(host, "ol-lw")[0].attrs["aria-label"], /Calmest remaining 2h window: 9:30/);
});

test("the pill follows the band: green for Good, amber for Marginal, red for Not suitable", () => {
  const pill = (band, label) => {
    const host = new FakeEl("div");
    oc.fillWindOutlook(host, oc.outlookModel(block({ first: 9, window: rated(band, label) })));
    const p = byClass(host, "ol-pill");
    assert.equal(p.length, 1, band);
    return p[0];
  };
  const good = pill("good", "Good on average wind");
  assert.equal(good.textContent, "Good on average wind");
  assert.ok(!has(good, "ol-pill-marginal") && !has(good, "ol-pill-avoid"));
  const marginal = pill("marginal", "Marginal on average wind");
  assert.equal(marginal.textContent, "Marginal on average wind");
  assert.ok(has(marginal, "ol-pill-marginal") && !has(marginal, "ol-pill-avoid"));
  const avoid = pill("not_suitable", "Not suitable on average wind");
  assert.equal(avoid.textContent, "Not suitable on average wind");
  assert.ok(has(avoid, "ol-pill-avoid") && !has(avoid, "ol-pill-marginal"));
  const css = fs.readFileSync(new URL("../styles.css", import.meta.url), "utf8");
  assert.match(css, /\.ol-pill-marginal\{background:#FFF4DB;color:#7A4A00\}/);
  assert.match(css, /\.ol-pill-avoid\{background:#FDECEA;color:#8C1D18\}/);
});

test("a window outside the Good range still raises the model alert", () => {
  for (const band of ["marginal", "not_suitable"]) {
    const o = block({ first: 9, window: rated(band, "Not Good"), over: true, compare: { differs: true, gap_kn: 4 } });
    assert.deepEqual(oc.outlookModel(o).alerts.map((a) => a.kind), ["differs"], band);
  }
});

test("the small print says the strongest window is shown whatever its rating, only when a window is shown", () => {
  const about = (o) => oc.outlookModel(o).about.join(" ");
  assert.match(about(WINDOW), /The strongest window is shown whatever its rating\. Marginal or Not suitable means that stretch is outside the Good range/);
  assert.doesNotMatch(about(LIVE), /The strongest window is shown whatever its rating/, "no window left");
  assert.doesNotMatch(about(EVENING), /whatever its rating/, "after 6pm");
  assert.doesNotMatch(about(NONE_GOOD), /whatever its rating/, "an older server's none today");
});

test("the grey part appears once hours have gone, and the window stays blue whatever its rating", () => {
  const host = new FakeEl("div");
  const o = block({ first: 13, now: 13.2, window: { ...goodWindow(14, 16), rating: { band: "not_suitable", label: "Not suitable", reason: null } }, kn: [7.2, 6.6, 4.9, 4.9, 4.7] });
  oc.fillWindOutlook(host, oc.outlookModel(o));
  assert.equal(byClass(host, "ol-gone")[0].style.width, "45%");
  assert.equal(byClass(host, "ol-wseg")[0].style.left, "61.25%");
  assert.equal(byClass(host, "ol-wseg")[0].style.width, "22.5%");
  assert.equal(byClass(host, "ol-dot-gone").length, 4);
  assert.equal(byClass(host, "ol-k-gone").length, 8, "4 empty knots and 4 grey hours");
  for (const n of [...byClass(host, "ol-wenv"), ...byClass(host, "ol-wseg")]) assert.doesNotMatch(n.className, /avoid|marginal|good/, "no rating colour on the window");
  assert.equal(byClass(host, "ol-pill-avoid").length, 1, "the red is on the badge only");
});

test("none today and no window left", () => {
  const a = new FakeEl("div");
  oc.fillWindOutlook(a, oc.outlookModel(NONE_GOOD));
  assert.match(textOf(a), /None today/);
  assert.equal(byClass(a, "ol-lw").length, 1);
  assert.equal(byClass(a, "ol-pill").length, 0);
  const b = new FakeEl("div");
  oc.fillWindOutlook(b, oc.outlookModel(LIVE));
  assert.match(textOf(b), /No window left today/);
  assert.equal(byClass(b, "ol-lw").length, 1, "the bare bar, with its one hour left");
  assert.equal(byClass(b, "ol-wenv").length, 0);
});

test("nothing is added when there is nothing to show", () => {
  const host = new FakeEl("div");
  assert.equal(oc.fillWindOutlook(host, null), false);
  assert.equal(oc.fillWindOutlook(host, oc.outlookModel(block({ first: 9, reason: "not_published", thunder: { known: true, slots: [{ slot: "PM", start_hour: 12, end_hour: 18, text: "Fair", thundery: false }] } }))), false);
  assert.equal(oc.fillThunderOutlook(host, null), false);
  assert.equal(oc.fillThunderOutlook(host, { thunder: null }), false);
  assert.equal(host.children.length, 0);
});

test("the thunder section: the afternoon and the next two hours", () => {
  const host = new FakeEl("div");
  assert.equal(oc.fillThunderOutlook(host, oc.outlookModel(LIVE)), true);
  const t = textOf(host);
  assert.match(t, /Thunder outlook/);
  assert.match(t, /12\u20136pm/);
  assert.match(t, /\u2601 Thundery showers/);
  assert.match(t, /Next 2 hours/);
  assert.match(t, /Pasir Ris area/);
  assert.match(t, /(^| \| )Cloudy( \u00b7 [^|]+)?( \||$)/);
  assert.doesNotMatch(t, /No thunder is named/, "tucked into Details");
  assert.doesNotMatch(t, /NEA 2-hour forecast/, "tucked into Details");
  assert.match(t, /NEA \u00b7 Area forecast/);
  assert.equal(has(byClass(host, "ol-next")[0], "ol-next-warn"), false);
});

test("the small print only says the times it knows", () => {
  const only = (src) => oc.outlookModel({ ...block({ first: 9, window: goodWindow() }), source: src }).about.join(" ");
  assert.match(only({ credit: "Weather data from MET Norway", fetched_at: "2026-12-09T09:25:00+08:00" }), /Weather data from MET Norway\. Fetched 09:25 SGT\./);
  assert.match(only({ credit: "Weather data from MET Norway" }), /Weather data from MET Norway\.$/);
  assert.doesNotMatch(only({}), /unknown|undefined|null/);
  assert.match(only({}), /Weather data from MET Norway\./, "the credit is there even if the server forgot it");
});

test("the next 2 hours' small print goes to the Details fold as labelled rows", () => {
  const rows = (o) => {
    const out = oc.thunderDetailElements(oc.outlookModel(o));
    if (!out.length) return out;
    assert.equal(textOf(out[0]), "Next 2 hours");
    const dl = out[1];
    const pairs = [];
    for (let i = 0; i < dl.children.length; i += 2) pairs.push([dl.children[i].textContent, dl.children[i + 1].textContent]);
    return pairs;
  };
  assert.deepEqual(rows(LIVE), [["Forecast", "NEA, Pasir Ris area, 17:00 to 19:00"], ["Updated", "17:21"],
    ["Thunder", "Not named for these 2 hours. The outlook above still applies."]]);
  const thundery = clone(LIVE);
  thundery.next_2_hours = { ...thundery.next_2_hours, text: "Thundery Showers", thundery: true };
  assert.deepEqual(rows(thundery).map((r) => r[0]), ["Forecast", "Updated"], "the reminder is only for a quiet next 2 hours beside a thundery day");
  const bare = clone(LIVE);
  bare.next_2_hours = { area: "Pasir Ris", text: "Cloudy", thundery: false };
  assert.deepEqual(rows(bare), [["Forecast", "NEA, Pasir Ris area"], ["Thunder", "Not named for these 2 hours. The outlook above still applies."]], "no times, so no times are made up");
  assert.deepEqual(oc.thunderDetailElements(oc.outlookModel(NONE_GOOD)), [], "no next 2 hours, no rows");
  assert.deepEqual(oc.thunderDetailElements(null), []);
});

test("the knots are over the line and the hours under it, one label each, at the same places", () => {
  const host = new FakeEl("div");
  oc.fillWindOutlook(host, oc.outlookModel(WINDOW));
  const line = byClass(host, "ol-line")[0];
  const track = byClass(host, "ol-track")[0];
  assert.deepEqual(track.children.map((c) => c.className), ["ol-wenv", "ol-vals", "ol-lw", "ol-axis"], "the envelope, knots, the line, then the hours");
  const vals = byClass(host, "ol-vals")[0], axis = byClass(host, "ol-axis")[0];
  assert.deepEqual(vals.children.map((c) => c.textContent), ["3.7", "3.1", "2.3", "4.7", "7.2", "6.6", "4.9", "4.9", "4.7"]);
  assert.deepEqual(axis.children.map((c) => c.textContent), ["9am", "10am", "11am", "12pm", "1pm", "2pm", "3pm", "4pm", "5pm"]);
  assert.deepEqual(vals.children.map((c) => c.style.left), axis.children.map((c) => c.style.left), "each knot sits over its hour");
  assert.deepEqual(vals.children.map((c) => c.className), axis.children.map((c) => c.className));
  assert.equal(vals.attrs["aria-hidden"], "true");
  assert.equal(axis.attrs["aria-hidden"], "true");
  assert.ok(vals.children.every((c) => c.children.length === 0), "a label is one piece of text");
  const css = fs.readFileSync(new URL("../styles.css", import.meta.url), "utf8");
  assert.match(css, /\.ol-vals>span,\.ol-axis>span\{position:absolute/, "only the label boxes are positioned");
  assert.match(css, /\.ol-vals,\.ol-axis\{position:relative/, "both rows are the box their labels are placed in");
  assert.doesNotMatch(css, /\.ol-(vals|axis) span\{/, "a rule on every span inside is not needed");
});

test("a thundery next two hours is the amber box", () => {
  const host = new FakeEl("div");
  const o = clone(WINDOW);
  o.next_2_hours = { ...o.next_2_hours, text: "Thundery Showers", thundery: true };
  oc.fillThunderOutlook(host, oc.outlookModel(o));
  assert.equal(has(byClass(host, "ol-next")[0], "ol-next-warn"), true);
  assert.match(textOf(host), /Thundery showers \u00b7 /);
});

test("known fair weather", () => {
  const host = new FakeEl("div");
  oc.fillThunderOutlook(host, oc.outlookModel(NONE_GOOD));
  assert.match(textOf(host), /Thunder not named in today's forecasts/);
  assert.doesNotMatch(textOf(host), /No thunder/, "never an all-clear");
  assert.equal(byClass(host, "ol-next").length, 0);
});

test("alerts are rebuilt every time, never stacked", () => {
  const host = new FakeEl("div");
  oc.renderOutlookAlerts(host, oc.outlookModel(WINDOW));
  oc.renderOutlookAlerts(host, oc.outlookModel(WINDOW));
  assert.equal(host.children.length, 1);
  assert.doesNotMatch(textOf(host), /Thunder forecast overlaps/);
  assert.match(textOf(host), /The model and the measured wind differ/);
  oc.renderOutlookAlerts(host, null);
  assert.equal(host.children.length, 0);
  assert.doesNotThrow(() => oc.renderOutlookAlerts(null, oc.outlookModel(WINDOW)), "an older index.html has no such element");
});

test("text from the server goes in as text, never as HTML", () => {
  const evil = "<img src=x onerror=alert(1)>";
  const o = clone(WINDOW);
  o.window.rating.label = evil;
  o.thunder.slots[0].text = evil;
  o.next_2_hours.text = evil;
  o.next_2_hours.area = evil;
  o.source.credit = evil;
  const m = oc.outlookModel(o);
  const wind = new FakeEl("div");
  const thunder = new FakeEl("div");
  const alerts = new FakeEl("div");
  oc.fillWindOutlook(wind, m);                      // any use of innerHTML throws, and fails this test
  oc.fillThunderOutlook(thunder, m);
  oc.renderOutlookAlerts(alerts, m);
  for (const p of oc.aboutElements(m)) wind.appendChild(p);
  assert.match(textOf(wind), /<img src=x onerror=alert\(1\)>/, "shown as plain words");
  assert.match(textOf(thunder), /<img/);
});

test("the numbers set as styles are numbers with a percent sign, nothing else", () => {
  const host = new FakeEl("div");
  oc.fillWindOutlook(host, oc.outlookModel(WINDOW));
  walk(host, (n) => {
    for (const k of ["left", "width"]) if (n.style[k] !== undefined) assert.match(n.style[k], /^\d+(\.\d+)?%$/, `${n.className} ${k}`);
  });
});

// ---------- the pieces that sit outside the JavaScript ----------
import fs from "node:fs";
const read = (rel) => fs.readFileSync(new URL(rel, import.meta.url), "utf8");

test("index.html has the alerts element and preloads the new file", () => {
  const html = read("../index.html");
  assert.match(html, /<div id="outlook-alerts" class="ol-alerts"><\/div>/);
  assert.match(html, /<link rel="modulepreload" href="outlook-card\.js">/);
  assert.ok(html.indexOf('id="wind-panel"') < html.indexOf('id="outlook-alerts"') && html.indexOf('id="outlook-alerts"') < html.indexOf('id="lightning-panel"'), "the alerts sit right under the Wind card, before Lightning");
});

test("every class the outlook code creates is styled, and nothing it styles clashes with the old names", () => {
  const css = read("../styles.css");
  const code = read("../outlook-card.js") + read("../app.js");
  const used = new Set();
  for (const m of code.matchAll(/["`](ol-[a-z0-9-]+(?: ol-[a-z0-9-]+)*)["`]/g)) for (const c of m[1].split(" ")) used.add(c);
  for (const k of ["first", "mid", "last"]) used.add(`ol-k-${k}`);
  used.add("ol-aligned");                                    // set by app.js on a grouped card, inside a longer class string
  // named for tests and later use, no style needed. ol-aligned lined the two cards up side by side; the page is one
  // column now, so it only marks a grouped card.
  const hooks = new Set(["ol-hr", "ol-k-first", "ol-alert-thunder", "ol-alert-differs", "ol-th-note", "ol-aligned"]);
  for (const c of used) if (!hooks.has(c)) assert.ok(new RegExp(`\\.${c}(?![A-Za-z0-9_-])`).test(css), `${c} has no style`);
  const ol = [...css.matchAll(/\.(ol-[a-z0-9-]+)/g)].map((m) => m[1]);
  assert.ok(ol.length > 20);
  assert.ok(!/\.ol-mid\b[^{]*\bol-mid\b/.test(css), "the middle block and the axis label never share a class");
});

test("the page is one column on every screen: the cards stack, and nothing lines them up side by side", () => {
  const css = read("../styles.css");
  assert.doesNotMatch(css, /grid-template-rows:subgrid/);
  assert.doesNotMatch(css, /\.grid\{grid-template-columns:1fr 1fr\}/);
  assert.match(css, /main\{max-width:540px;/);
});

test("labels are centred on their hour, except the first and last, which stay inside the line", () => {
  const css = read("../styles.css");
  assert.match(css, /\.ol-vals>\.ol-k-mid,\.ol-axis>\.ol-k-mid\{transform:translateX\(-50%\)\}/);
  assert.match(css, /\.ol-vals>\.ol-k-last,\.ol-axis>\.ol-k-last\{transform:translateX\(-100%\)\}/, "the last label stays inside the card's right edge");
  assert.doesNotMatch(css, /\.ol-(vals|axis)>\.ol-k-first\{[^}]*transform/, "the first label starts at the line's left end");
  assert.doesNotMatch(css, /@container/, "one row of knots and one of hours at every width: nothing stacks any more");
});

test("the publish script copies the new file", () => {
  assert.match(read("../../scripts/sync_app.sh"), /\bplan-card\.js outlook-card\.js expedition\.js\b/);
});


// ---------- the model heading the Wind card: the warning is about the value on the card ----------
const shownCompare = (extra = {}) => ({ model_kn: 7.0, measured_kn: 3.0, gap_kn: 4.0, differs: true, model_hour: 15, ...extra });

test("when the model heads the card there is no warning about the stations, with a window or without", () => {
  const o = clone(LIVE);                                 // no window left
  o.model_vs_measured = shownCompare();
  const m = oc.outlookModel(o);
  assert.equal(m.wind.kind, "left");
  assert.deepEqual(m.alerts, [], "the stations are sheltered and read lower: a gap is expected, and Sources and limits says so");
  const w = clone(WINDOW);
  w.thunder.overlaps_window = false;
  w.model_vs_measured = shownCompare({ gap_kn: 9, model_kn: 12.0 });
  assert.deepEqual(oc.outlookModel(w).alerts, []);
});

test("with the model heading the card, thunder over the window adds no alert either", () => {
  const o = clone(WINDOW);
  o.model_vs_measured = shownCompare();
  assert.deepEqual(oc.outlookModel(o).alerts, []);
});

test("no text about the model differing from the stations is left in the card code", () => {
  assert.equal(oc.TEXT.differShownTitle, undefined);
  assert.ok(!/The model gives/.test(fs.readFileSync(new URL("../outlook-card.js", import.meta.url), "utf8")));
});

test("without model_hour the warning is the old one, and only with a window", () => {
  const withWindow = oc.outlookModel(WINDOW);
  assert.equal(withWindow.alerts[0].title, "The model and the measured wind differ");
  assert.match(withWindow.alerts[0].text, /apart right now\. Treat the wind window with caution\./);
  const o = clone(LIVE);
  o.model_vs_measured = shownCompare({ model_hour: undefined });
  assert.deepEqual(oc.outlookModel(o).alerts, []);
});

test("an hour or a value that does not add up gives the old warning with a window, and none without", () => {
  for (const bad of [{ model_hour: 24 }, { model_hour: 1.5 }, { model_hour: "15" }, { model_hour: null }, { model_kn: "7" }, { measured_kn: null }]) {
    const w = clone(WINDOW);
    w.model_vs_measured = shownCompare(bad);
    assert.equal(oc.outlookModel(w).alerts[0].title, "The model and the measured wind differ", JSON.stringify(bad));
    const l = clone(LIVE);
    l.model_vs_measured = shownCompare(bad);
    assert.deepEqual(oc.outlookModel(l).alerts, [], JSON.stringify(bad));
  }
});

test("no warning when the model and the stations agree", () => {
  const o = clone(LIVE);
  o.model_vs_measured = shownCompare({ model_kn: 3.5, gap_kn: 0.5, differs: false });
  assert.deepEqual(oc.outlookModel(o).alerts, []);
});


// ---------- a day ahead, on Plan ahead ----------
const aheadBlock = () => { const o = clone(WINDOW); o.preference = "high"; o.now_hour = null; o.day.now_hour = null; o.window = goodWindow(15, 17, 7.2, 7.4); o.thunder = { known: false, slots: [], overlaps_window: false }; o.model_vs_measured = null; o.next_2_hours = null; return o; };

test("a day ahead is named, has no remaining and no now mark", () => {
  const m = oc.outlookModel(aheadBlock(), { future: true, label: "Sat" });
  assert.equal(m.wind.tag, "Wind outlook for Sat");
  assert.equal(m.wind.what, "Strongest 2h window");
  assert.equal(m.wind.geo.gone, null, "a day ahead has nothing gone");
  assert.match(m.wind.description, /Strongest 2h window: 3\u20135pm\.$/);
  const host = new FakeEl("div");
  assert.equal(oc.fillWindOutlook(host, m), true);
  assert.match(textOf(host), /Wind outlook for Sat/);
  assert.doesNotMatch(textOf(host), /Today's|remaining/);
  assert.equal(byClass(host, "ol-gone").length, 0);
  assert.equal(byClass(host, "ol-vals").length, 1);
});

test("a day ahead with no label still does not say today", () => {
  assert.equal(oc.outlookModel(aheadBlock(), { future: true }).wind.tag, "Wind outlook");
  assert.equal(oc.outlookModel(aheadBlock(), { future: true, label: "   " }).wind.tag, "Wind outlook");
});

test("without the option the outlook is today's: today and remaining, and no now mark either", () => {
  const m = oc.outlookModel(WINDOW);
  assert.equal(m.wind.tag, undefined);
  assert.equal(m.wind.what, "Calmest remaining 2h window");
  const host = new FakeEl("div");
  oc.fillWindOutlook(host, m);
  assert.match(textOf(host), /Today's wind outlook/);
  assert.equal(byClass(host, "ol-now").length, 0);
});

test("a day ahead with no window to show draws nothing", () => {
  const o = aheadBlock();
  o.window = null; o.window_reason = "no_window";
  assert.equal(oc.outlookModel(o, { future: true, label: "Sat" }), null);
  const n = aheadBlock();
  n.window = null; n.window_reason = "not_published";
  assert.equal(oc.outlookModel(n, { future: true, label: "Sat" }), null);
});

// ---------- showers and thunder by hour (MET Norway) ----------
function wet(skies, extra = {}) {
  const o = block({ first: 12, now: 12.2, window: { ...goodWindow(14, 16), rating: { band: "marginal", label: "Marginal", reason: null } }, ...extra });
  for (const h of o.day.hours) h.sky = skies[h.hour] || null;
  return o;
}

test("the line marks only wet hours, from the current hour on, between their hour and the next", () => {
  const o = wet({ 10: "thunder", 12: "showers", 14: "thunder", 15: "thunder", 16: "showers", 17: "thunder" });
  const geo = oc.outlookModel(o).wind.geo;
  assert.deepEqual(geo.sky.map((m) => [m.hour, m.kind, m.inWindow]),
    [[12, "showers", false], [14, "thunder", true], [15, "thunder", true], [16, "showers", false]], "10am has gone and 5pm is past the line");
  assert.deepEqual(geo.sky.map((m) => m.pct), [44.375, 66.875, 78.125, 89.375], "each in the middle of its hour");
  const host = new FakeEl("div");
  oc.fillWindOutlook(host, oc.outlookModel(o));
  assert.equal(byClass(host, "ol-sky-ic").length, 4);
  assert.equal(byClass(host, "ol-sky-thunder").length, 2);
  assert.match(textOf(host), /Showers and thunder by hour/);
  assert.doesNotMatch(textOf(host), /Thundery showers possible/, "no thunder words in the Wind card");
  const lw = byClass(host, "ol-lw")[0];
  assert.match(lw.attrs["aria-label"], /Thundery showers at 2pm, 3pm\. Showers at 12pm, 4pm\./);
});

test("a dry day has no row at all, and unknown sky words are ignored", () => {
  const host = new FakeEl("div");
  oc.fillWindOutlook(host, oc.outlookModel(wet({ 14: "cloudy", 15: "<b>" })));
  assert.equal(byClass(host, "ol-sky").length, 0);
  assert.doesNotMatch(textOf(host), /by hour/);
});

test("the window stays blue whether or not thunder falls in it", () => {
  const host = new FakeEl("div");
  oc.fillWindOutlook(host, oc.outlookModel(wet({ 14: "thunder", 15: "thunder" })));
  assert.equal(byClass(host, "ol-wenv").length, 1);
  assert.equal(byClass(host, "ol-sky-win").length, 0, "no amber band");
});

const neaPm = (text, thundery = false) => ({ known: true, region: "east", slots: [{ slot: "PM", start_hour: 12, end_hour: 18, text, thundery }] });

test("the model alone names thunder: the Lightning card says so, with NEA's own words beside it", () => {
  const o = wet({ 14: "thunder", 15: "thunder" }, { thunder: { ...neaPm("Showers"), overlaps_window: false, model: { known: true, hours: [14, 15] } } });
  const m = oc.outlookModel(o);
  assert.deepEqual(m.thunder.model, ["2\u20134pm"]);
  assert.equal(m.thunder.noThunder, false);
  assert.equal(m.alerts.length, 0);
  const host = new FakeEl("div");
  oc.fillThunderOutlook(host, m);
  const t = textOf(host);
  assert.match(t, /Thundery showers possible around 2\u20134pm/);
  assert.match(t, /MET Norway model, by hour\./);
  assert.match(t, /NEA, East, this afternoon \(12\u20136pm\): +\| Showers\. \| +Thunder not named\./);
  assert.match(t, /NEA \u00b7 MET Norway/);
  assert.doesNotMatch(t, /Afternoon storms/, "the note is for when nothing names thunder");
});

test("nothing names thunder: 'not named', both sources, and the afternoon note", () => {
  const o = wet({ 12: "showers" }, { thunder: { ...neaPm("Showers"), overlaps_window: false, model: { known: true, hours: [] } } });
  const host = new FakeEl("div");
  oc.fillThunderOutlook(host, oc.outlookModel(o));
  const t = textOf(host);
  assert.match(t, /Thunder not named in today's forecasts/);
  assert.match(t, /MET Norway model: no thunder by hour\./);
  assert.match(t, /Afternoon storms in Singapore often form with little warning/);
  assert.doesNotMatch(t, /No thunder in/);
});

test("NEA naming thunder still leads, and the model is a line under it", () => {
  const o = wet({ 15: "thunder" }, { thunder: { ...neaPm("Thundery Showers", true), overlaps_window: true, model: { known: true, hours: [15] } } });
  const m = oc.outlookModel(o);
  assert.deepEqual(m.alerts, [], "no banner: the Lightning card leads with NEA's thunder");
  const host = new FakeEl("div");
  oc.fillThunderOutlook(host, m);
  const t = textOf(host);
  assert.match(t, /12\u20136pm \| \u2601 Thundery showers/);
  assert.match(t, /MET Norway model: thundery showers possible around 3\u20134pm\./);
  assert.doesNotMatch(t, /Afternoon storms/);
});

test("a model that could not be used says nothing about thunder by hour", () => {
  const o = wet({}, { thunder: { ...neaPm("Cloudy"), overlaps_window: false, model: { known: false, hours: [] } } });
  const host = new FakeEl("div");
  oc.fillThunderOutlook(host, oc.outlookModel(o));
  assert.doesNotMatch(textOf(host), /MET Norway/);
  assert.match(textOf(host), /Thunder not named/);
});

test("hour ranges, the next 2 hours' span, and midnight", () => {
  assert.deepEqual(oc.hourRanges([15, 14, 9, 14]), [{ start: 9, end: 10 }, { start: 14, end: 16 }]);
  assert.equal(oc.sgtHour("2026-12-19T12:30:00+08:00"), 12.5);
  assert.equal(oc.sgtHour("2026-12-19T04:00:00Z"), 12);
  assert.equal(oc.sgtHour("nope"), null);
  assert.equal(oc.hourLabel(0), "12am");
  const host = new FakeEl("div");
  const o = wet({}, { next: { area: "Bedok", text: "Showers", valid_from: "2026-12-19T12:00:00+08:00", valid_to: "2026-12-19T14:00:00+08:00" } });
  oc.fillThunderOutlook(host, oc.outlookModel(o));
  assert.match(textOf(host), /Showers \u00b7 12\u20132pm/);
});
