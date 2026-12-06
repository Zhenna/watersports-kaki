import test from "node:test";
import assert from "node:assert/strict";

import { bandLabels, forecastBands, planDayView, ratingView } from "../lib.js";
import { renderPlanCard } from "../plan-card.js";

// ---- a tiny page, enough for plan-card.js (it only needs createElement and the basics) ----
class FakeEl {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.className = ""; this.textContent = ""; }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...c) { this.children = c; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener() {}
}
globalThis.document = { createElement: (t) => new FakeEl(t), head: null };

function walk(n, fn) { fn(n); for (const c of n.children) walk(c, fn); }
function all(n, pred) { const out = []; walk(n, (x) => { if (pred(x)) out.push(x); }); return out; }
const hasClass = (n, c) => n.className.split(" ").includes(c);
const byClass = (n, c) => all(n, (x) => hasClass(x, c));
const textOf = (n) => { let t = ""; walk(n, (x) => { t += `${x.textContent} `; }); return t; };

// ---- fixtures: the forecast response with ratings, as the backend sends it ----
const LABELS = { good: "Good on average wind", marginal: "Marginal", not_suitable: "Not suitable" };
const META = { version: "ratings-1", provisional: true, last_reviewed: null, set_by: "Site owner. No coach review yet.",
               labels: LABELS, notes: ["Gusts not included"] };
const NOTE = "Gusts not included \u00b7 Provisional: numbers set by the site owner, not reviewed by an instructor. Last reviewed: not yet.";
const ok = (band, reason = null) => ({ rated: true, band, label: LABELS[band], reason, not_rated_reason: null });
const no = (why) => ({ rated: false, band: null, label: null, reason: null, not_rated_reason: why });

function day(date, am, pm, rating, extra = {}) {
  return {
    date, source: "nea_4day", stale: false,
    wind: { knots_low: 2.7, knots_high: 8.1, kmh_low: 5, kmh_high: 15, direction: "NNE", from_deg: 22.5 },
    weather: am.text,
    slots: { AM: { text: am.text, thundery: !!am.thundery, source: "nea_24h" }, PM: { text: pm.text, thundery: !!pm.thundery, source: "nea_24h" } },
    guidance: {}, ...extra, ...(rating ? { rating } : {}),
  };
}
const FINE = { text: "Partly Cloudy" };
const THUNDER = { text: "Thundery Showers", thundery: true };

function forecast(withRating = true, meta = META) {
  const days = [
    day("2026-12-07", FINE, FINE, { slots: { AM: ok("good"), PM: ok("good") } }),
    day("2026-12-08", THUNDER, THUNDER, { slots: { AM: ok("not_suitable", "Thunder"), PM: ok("not_suitable", "Thunder") } }),
    day("2026-12-09", FINE, THUNDER, { slots: { AM: ok("good"), PM: ok("not_suitable", "Thunder") } }),
    day("2026-12-10", FINE, FINE, { slots: { AM: ok("marginal", "Too light"), PM: ok("marginal", "Too light") } }),
    day("2026-12-11", FINE, FINE, { slots: { AM: no("Forecast out of date"), PM: no("Forecast out of date") } }, { stale: true }),
  ];
  if (!withRating) for (const d of days) delete d.rating;
  return { available: true, horizon_days: 4, days, ...(withRating ? { rating: meta } : {}) };
}

const DAYS = ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"].map((iso, i) => ({
  iso, short: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][i], num: 7 + i, label: `${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][i]}, ${7 + i} Dec`,
}));

function draw(payload, selected) {
  const bands = forecastBands(payload);
  const withForecast = new Set(payload.days.map((d) => d.date));
  const sel = DAYS[selected];
  const host = new FakeEl("div");
  renderPlanCard(host, {
    sub: "Windsurfing", selected, status: "ok", errorText: "x", dayLabel: sel.label, invited: null, session: null,
    view: planDayView(payload, sel),
    days: DAYS.map((d) => ({ ...d, has: withForecast.has(d.iso), bands: bands.get(d.iso) || null })),
    bandLabels: bandLabels(payload),
    interest: { href: "https://example.com", text: "Register", hint: "" },
  }, { onDay() {}, onSession() {}, onSlot() {}, onShare() {}, onCopy() {}, onDetailsOpened() {}, onInterest() {} });
  return host;
}
const chip = (host, i) => byClass(host, "wsk-pc-chip")[i];

// ================= lib.js =================
test("with no rating in the response there is no rating view and nothing extra in the plan view", () => {
  const p = forecast(false);
  assert.equal(ratingView(p, "2026-12-07"), null);
  assert.equal(bandLabels(p), null);
  assert.equal(forecastBands(p).size, 0);
  const v = planDayView(p, DAYS[0]);
  assert.equal("rating" in v, false);
  assert.equal(v.periods.some((x) => "rating" in x), false);
});

test("a rating needs both the block and the day's own rating", () => {
  const p = forecast();
  delete p.days[0].rating;
  assert.equal(ratingView(p, "2026-12-07"), null);
  const q = forecast();
  delete q.rating;
  assert.equal(ratingView(q, "2026-12-07"), null);
  assert.equal(ratingView(null, "2026-12-07"), null);
  assert.equal(ratingView({}, "2026-12-07"), null);
  assert.equal(ratingView(forecast(), "2030-01-01"), null);
});

test("a good day keeps its label, has no split, and says gusts are not included and that it is provisional", () => {
  const v = ratingView(forecast(), "2026-12-07");
  assert.deepEqual([v.day.rated, v.day.band, v.day.label, v.day.split, v.day.scope], [true, "good", "Good on average wind", false, null]);
  assert.equal(v.provisional, true);
  assert.equal(v.note, NOTE);
});

test("a day with a good morning and a thundery afternoon is good, split, and says morning only", () => {
  const v = ratingView(forecast(), "2026-12-09");
  assert.deepEqual([v.day.band, v.day.split, v.day.scope, v.day.reason], ["good", true, "Morning only", null]);
  assert.equal(v.slots.AM.band, "good");
  assert.equal(v.slots.PM.band, "not_suitable");
});

test("a thundery day is not suitable in both slots, with its reason", () => {
  const v = ratingView(forecast(), "2026-12-08");
  assert.deepEqual([v.day.band, v.day.reason, v.day.split, v.day.scope], ["not_suitable", "Thunder", false, null]);
});

test("two marginal slots with different reasons give a marginal day with no single reason", () => {
  const p = forecast();
  p.days[3].rating.slots = { AM: ok("marginal", "Too light"), PM: ok("marginal", "Near the upper limit") };
  const v = ratingView(p, "2026-12-10");
  assert.deepEqual([v.day.band, v.day.reason, v.day.split], ["marginal", null, false]);
});

test("an afternoon-only good day says afternoon only", () => {
  const p = forecast();
  p.days[2].rating.slots = { AM: ok("not_suitable", "Thunder"), PM: ok("good") };
  assert.equal(ratingView(p, "2026-12-09").day.scope, "Afternoon only");
});

test("anything odd is not rated, never a favourable band", () => {
  const odd = [
    { rated: true, band: "excellent", label: "Excellent" },
    { rated: true, band: "GOOD" },
    { rated: true },
    { band: "good" },
    { rated: false, band: "good" },
    "good", 5, null, undefined,
  ];
  for (const s of odd) {
    const p = forecast();
    p.days[0].rating = { slots: { AM: s, PM: s } };
    const v = ratingView(p, "2026-12-07");
    assert.equal(v.day.rated, false, JSON.stringify(s));
    assert.equal(v.day.band, null);
    assert.ok(v.day.notRated);
  }
  const p = forecast();
  p.days[0].rating = { slots: "x" };
  assert.equal(ratingView(p, "2026-12-07"), null);
});

test("the day is worked out from its slots, so it can never disagree with them", () => {
  const p = forecast();
  p.days[1].rating.day = { band: "good", rated: true };    // a wrong day band from the server is ignored
  assert.equal(ratingView(p, "2026-12-08").day.band, "not_suitable");
});

test("a not-rated slot gives its reason, and a day with no rated slot says why", () => {
  const v = ratingView(forecast(), "2026-12-11");
  assert.equal(v.slots.AM.notRated, "Forecast out of date");
  assert.deepEqual([v.day.rated, v.day.band, v.day.notRated], [false, null, "Forecast out of date"]);
});

test("labels come from the response, and fall back when they are missing or bad", () => {
  const custom = { ...META, labels: { good: "Fine on average wind", marginal: "Borderline", not_suitable: "Not for today" } };
  assert.equal(ratingView(forecast(true, custom), "2026-12-07").day.label, "Fine on average wind");   // one list of labels, so the legend and the pills agree
  assert.deepEqual(bandLabels(forecast(true, custom)), custom.labels);
  assert.deepEqual(bandLabels(forecast(true, { ...META, labels: null })), LABELS);
  assert.deepEqual(bandLabels(forecast(true, { ...META, labels: { good: 5, marginal: "", not_suitable: null } })), LABELS);
});

test("a reviewed rating drops the provisional sentence and shows the date", () => {
  const v = ratingView(forecast(true, { ...META, provisional: false, last_reviewed: "2027-01-15" }), "2026-12-07");
  assert.equal(v.provisional, false);
  assert.equal(v.note, "Gusts not included \u00b7 Last reviewed: 2027-01-15.");
});

test("the date row gets each rated day's two bands, and unrated days are left out", () => {
  const m = forecastBands(forecast());
  assert.deepEqual([...m.keys()], ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"]);
  assert.deepEqual(m.get("2026-12-09"), { am: "good", pm: "not_suitable", text: "morning Good on average wind, afternoon Not suitable" });
  assert.deepEqual(m.get("2026-12-07"), { am: "good", pm: "good", text: "Good on average wind" });
  assert.equal(forecastBands({ available: false, days: forecast().days, rating: META }).size, 0);
  assert.equal(forecastBands(null).size, 0);
});

test("the plan view carries the rating and each period's own", () => {
  const v = planDayView(forecast(), DAYS[2]);
  assert.equal(v.rating.day.band, "good");
  assert.equal(v.periods[0].rating.band, "good");
  assert.equal(v.periods[1].rating.band, "not_suitable");
});

// ================= plan-card.js =================
test("without ratings the card is as it was: a plain dot, the old legend, the old pill", () => {
  const p = forecast(false);
  const host = draw(p, 0);
  assert.equal(byClass(host, "rated").length, 0);
  assert.equal(byClass(host, "wsk-pc-band").length, 0);
  assert.equal(byClass(host, "wsk-pc-bp").length, 0);
  assert.equal(byClass(host, "wsk-pc-sw").length, 0);
  assert.match(textOf(host), /A dot marks days with a forecast\./);
  assert.equal(chip(host, 0).attrs["aria-label"], "Mon, 7 Dec, forecast available");
  assert.equal(chip(host, 6).attrs["aria-label"], "Sun, 13 Dec");
});

test("the day strip colours each dot by band, half and half when the two times differ", () => {
  const host = draw(forecast(), 2);
  const dotOf = (i) => byClass(chip(host, i), "rated")[0];
  assert.deepEqual(dotOf(0).children.map((u) => u.className), ["b-good"]);
  assert.deepEqual(dotOf(1).children.map((u) => u.className), ["b-not_suitable"]);
  assert.deepEqual(dotOf(2).children.map((u) => u.className), ["b-good", "b-not_suitable"]);
  assert.deepEqual(dotOf(3).children.map((u) => u.className), ["b-marginal"]);
  assert.equal(dotOf(4), undefined);                                   // a forecast that is not rated keeps the plain dot
  assert.equal(byClass(chip(host, 4), "rated").length, 0);
  assert.equal(chip(host, 4).children.some((c) => c.tag === "i"), true);
  assert.equal(chip(host, 5).children.some((c) => c.tag === "i"), false);   // no forecast, no dot
});

test("each chip's accessible name says how the day rates", () => {
  const host = draw(forecast(), 2);
  assert.equal(chip(host, 0).attrs["aria-label"], "Mon, 7 Dec, Good on average wind");
  assert.equal(chip(host, 1).attrs["aria-label"], "Tue, 8 Dec, Not suitable");
  assert.equal(chip(host, 2).attrs["aria-label"], "Wed, 9 Dec, morning Good on average wind, afternoon Not suitable");
  assert.equal(chip(host, 4).attrs["aria-label"], "Fri, 11 Dec, forecast available");
});

test("the legend names the three bands, the half-and-half dot and the not-rated dot", () => {
  const legend = byClass(draw(forecast(), 2), "legend")[0];
  const t = textOf(legend);
  for (const word of ["Good on average wind", "Marginal", "Not suitable", "Half and half", "A blue dot: a forecast that is not rated"]) assert.ok(t.includes(word), word);
  assert.equal(byClass(legend, "wsk-pc-sw").length, 3);
});

test("the legend leaves out the not-rated dot when every forecast day is rated", () => {
  const p = forecast();
  p.days = p.days.slice(0, 4);
  assert.doesNotMatch(textOf(byClass(draw(p, 0), "legend")[0]), /blue dot/);
});

test("each card shows its own band and reason under the weather", () => {
  const host = draw(forecast(), 2);
  const cards = byClass(host, "wsk-pc-per");
  assert.equal(cards.length, 2);
  const am = byClass(cards[0], "wsk-pc-bp")[0], pm = byClass(cards[1], "wsk-pc-bp")[0];
  assert.deepEqual([am.textContent, am.className], ["Good on average wind", "wsk-pc-bp b-good"]);
  assert.deepEqual([pm.textContent, pm.className], ["Not suitable", "wsk-pc-bp b-not_suitable"]);
  assert.match(textOf(cards[1]), /Thunder/);
  assert.doesNotMatch(textOf(cards[0]), /Thunder/);
});

test("the summary line shows the band instead of the reference-range pill, with morning only when it applies", () => {
  const host = draw(forecast(), 2);
  const line = byClass(host, "wsk-pc-assess")[0];
  assert.equal(byClass(line, "wsk-pc-bp")[0].textContent, "Good on average wind");
  assert.equal(byClass(line, "pill").length, 0);
  assert.match(textOf(line), /Morning only/);
});

test("a fully good day has no scope text, and a thundery day says not suitable", () => {
  assert.doesNotMatch(textOf(byClass(draw(forecast(), 0), "wsk-pc-assess")[0]), /only/);
  assert.equal(byClass(byClass(draw(forecast(), 1), "wsk-pc-assess")[0], "wsk-pc-bp")[0].textContent, "Not suitable");
});

test("the gusts, provisional and last reviewed note sits under every rated day", () => {
  for (const i of [0, 1, 2, 3]) {
    const notes = byClass(draw(forecast(), i), "wsk-pc-fn").map((n) => n.textContent);
    assert.ok(notes.includes(NOTE), `day ${i}`);
  }
});

test("a day that is not rated says so and keeps the older pill when there is one", () => {
  const p = forecast();
  const host = draw(p, 4);
  const t = textOf(host);
  assert.match(t, /Not rated: Forecast out of date/);
  assert.equal(byClass(host, "wsk-pc-bp").length, 0);
  const v = planDayView(p, DAYS[4]);
  assert.equal(byClass(host, "pill").length, v.assessment && v.assessment.pill ? 1 : 0);
  assert.ok(byClass(host, "wsk-pc-fn").some((n) => n.textContent === NOTE));
});

test("no wording on the card gives advice or a verdict on the reader", () => {
  for (const i of [0, 1, 2, 3, 4]) {
    const t = textOf(draw(forecast(), i)).toLowerCase();
    for (const word of ["for your level", "you should", "safe to", "recommend", "go now"]) assert.ok(!t.includes(word), `${word} on day ${i}`);
  }
});
