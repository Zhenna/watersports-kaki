import test from "node:test";
import assert from "node:assert/strict";

import { forecastBands, planDayView } from "../lib.js";
import { renderPlanCard } from "../plan-card.js";

class FakeEl {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.className = ""; this.textContent = ""; }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...c) { this.children = c; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener() {}
}
globalThis.document = { createElement: (t) => new FakeEl(t), head: null };
const walk = (n, fn) => { fn(n); for (const c of n.children) walk(c, fn); };
const textOf = (n) => { let t = ""; walk(n, (x) => { t += `${x.textContent} `; }); return t; };
const hasClass = (n, c) => n.className.split(" ").includes(c);
const byClass = (n, c) => { const out = []; walk(n, (x) => { if (hasClass(x, c)) out.push(x); }); return out; };

const TIDE_NOTE = "Predicted, not measured. Heights are metres above Chart Datum.";
const DAYS = [{ iso: "2026-12-08", short: "Tue", num: 8, label: "Tue, 8 Dec" }];
function payload() {
  return {
    available: true, horizon_days: 4, tide_note: TIDE_NOTE, tide_source: "NEA, from MPA predictions",
    days: [{
      date: "2026-12-08", source: "nea_4day", stale: false,
      wind: { knots_low: 2.7, knots_high: 8.1, kmh_low: 5, kmh_high: 15, direction: "NNE", from_deg: 22.5 },
      weather: "Partly Cloudy",
      slots: { AM: { text: "Partly Cloudy", thundery: false, source: "nea_24h" }, PM: { text: "Partly Cloudy", thundery: false, source: "nea_24h" } },
      tide: { am: "Falling", pm: "Rising" }, guidance: {},
    }],
  };
}
function draw(opts) {
  const p = payload();
  const host = new FakeEl("div");
  renderPlanCard(host, {
    sub: "Kayaking", selected: 0, status: "ok", errorText: "x", dayLabel: DAYS[0].label, invited: null, session: null,
    view: opts === undefined ? planDayView(p, DAYS[0]) : planDayView(p, DAYS[0], opts),
    days: DAYS.map((d) => ({ ...d, has: true, bands: forecastBands(p).get(d.iso) || null })),
    bandLabels: null, interest: { href: "https://example.com", text: "Register", hint: "" },
  }, { onDay() {}, onSession() {}, onSlot() {}, onShare() {}, onCopy() {}, onDetailsOpened() {}, onInterest() {} });
  return host;
}
const tideRows = (host) => byClass(host, "wsk-pc-row").filter((r) => /\bTide\b/.test(textOf(r)));

test("by default the tide is shown, as it always was", () => {
  const v = planDayView(payload(), DAYS[0]);
  assert.deepEqual(v.periods.map((p) => p.tide), ["Falling", "Rising"]);
  assert.equal(v.tidePredicted, true);
  assert.equal(v.tideNote, TIDE_NOTE);
  assert.equal(v.periods.every((p) => p.hideTide === false), true);
});

test("anything but a real false shows the tide", () => {
  for (const opts of [undefined, null, {}, { showTide: true }, { showTide: undefined }, { showTide: 0 }, { showTide: "no" }, { showTide: null }]) {
    const v = planDayView(payload(), DAYS[0], opts);
    assert.deepEqual(v.periods.map((p) => p.tide), ["Falling", "Rising"], JSON.stringify(opts));
    assert.equal(v.tideNote, TIDE_NOTE);
  }
});

test("with showTide false the view carries no tide at all", () => {
  const v = planDayView(payload(), DAYS[0], { showTide: false });
  assert.deepEqual(v.periods.map((p) => p.tide), [null, null]);
  assert.equal(v.periods.every((p) => p.hideTide === true), true);
  assert.equal(v.tidePredicted, false);
  assert.equal(v.tideNote, null);
});

test("the rest of the view is the same with the tide on or off", () => {
  const on = planDayView(payload(), DAYS[0]), off = planDayView(payload(), DAYS[0], { showTide: false });
  const strip = (v) => ({ ...v, tidePredicted: null, tideNote: null, periods: v.periods.map((p) => ({ ...p, tide: null, hideTide: null })) });
  assert.deepEqual(strip(off), strip(on));
});

test("the card shows a Tide row for each period, and the footnote, by default", () => {
  const host = draw();
  assert.equal(tideRows(host).length, 2);
  assert.match(textOf(host), /Tide is predicted by NEA, not measured\./);
  assert.match(textOf(host), /Predicted, not measured\. Heights are metres above Chart Datum\./);
});

test("with the tide off the card has no Tide row, no \"Not available\" for it, no footnote and no tide note", () => {
  const host = draw({ showTide: false });
  assert.equal(tideRows(host).length, 0);
  const t = textOf(host);
  assert.doesNotMatch(t, /Tide is predicted/);
  assert.doesNotMatch(t, /Chart Datum/);
  assert.doesNotMatch(t, /Falling|Rising/);
  assert.match(t, /Wind/);                 // the wind row is still there
});

test("with the tide off, a missing tide is not reported as \"Not available\" either", () => {
  const p = payload(); delete p.days[0].tide; delete p.tide_note;
  const host = new FakeEl("div");
  renderPlanCard(host, { sub: "Kayaking", selected: 0, status: "ok", errorText: "x", dayLabel: "Tue, 8 Dec", invited: null, session: null,
    view: planDayView(p, DAYS[0], { showTide: false }), days: DAYS.map((d) => ({ ...d, has: true, bands: null })), bandLabels: null, interest: { href: "https://example.com", text: "Register", hint: "" } },
  { onDay() {}, onSession() {}, onSlot() {}, onShare() {}, onCopy() {}, onDetailsOpened() {}, onInterest() {} });
  assert.equal(tideRows(host).length, 0);
});
