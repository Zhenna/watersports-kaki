import test from "node:test";
import assert from "node:assert/strict";

import {
  EXPEDITION_CSS, clockText, closingNote, compass16, createExpeditionNowView, createExpeditionView, dayDotBand, inviteLinkFor, inviteText,
  keyStart, launchTagFor, legRowsFor, legSummary, LEGS_LIGHT_KN, nowWindModel, placeFor, routeFacts, routesForLevel, snapStart, startFromPointer, thunderCounted, tidePoints,
  tideSentence, whyText, windAgainst, windCaptionFor, windowGeometry, windowKey, windowSlot,
} from "../expedition.js";

// ---- a tiny page that also remembers listeners, so a click or a drag can be sent ----
class FakeEl {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.className = ""; this.textContent = ""; this.listeners = {}; this.value = ""; }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...c) { this.children = c; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  fire(type, extra = {}) { for (const fn of this.listeners[type] || []) fn({ target: this, preventDefault() { this.prevented = true; }, ...extra }); }
}
globalThis.document = { createElement: (t) => new FakeEl(t), head: null, getElementById: () => null };
const walk = (n, fn) => { fn(n); for (const c of n.children) walk(c, fn); };
const all = (n, pred) => { const out = []; walk(n, (x) => { if (pred(x)) out.push(x); }); return out; };
const hasClass = (n, c) => n.className.split(" ").includes(c);
const byClass = (n, c) => all(n, (x) => hasClass(x, c));
const textOf = (n) => { let t = ""; walk(n, (x) => { t += `${x.textContent} `; }); return t.replace(/\s+/g, " "); };

// ---- fixtures ----
const KEYS = ["no_cert", "star_1", "star_2", "star_3_plus"];
const ROUTE = { slug: "pulau-ubin-via-pulau-ketam", name: "Pulau Ubin via Pulau Ketam", distance_km: 11.1, window_hours: 5, min_paddlers: 3, min_level: "star_2", status: "pending_operator_verification", geometry: "illustrative" };
const SETTINGS = { routes: [ROUTE], start: { earliest: 9, latest: 13, step: 0.5, default: 10 }, closing_hours: [16, 17], morning_ends_hour: 12 };
const LABELS = { good: "Good on average wind", marginal: "Marginal", not_suitable: "Not suitable" };
const slot = (band, reason = null, capped = null) => ({ band, label: LABELS[band], reason, rated: true, not_rated_reason: null, capped_from: capped });
const unrated = (why) => ({ band: null, label: null, reason: null, rated: false, not_rated_reason: why, capped_from: null });
const CAP = "Waves and currents not assessed";
const point = (state, h, near = null) => ({ state, height_m: h, near });

function day(date, am, pm, wind, expedition, extra = {}) {
  return {
    date, source: "nea_4day", stale: false,
    wind: { knots_low: wind[0], knots_high: wind[1], kmh_low: wind[0] * 1.852, kmh_high: wind[1] * 1.852, direction: "NNE", from_deg: 22.5 },
    slots: { AM: { text: am.text, thundery: !!am.thundery, source: "nea_24h" }, PM: { text: pm.text, thundery: !!pm.thundery, source: "nea_24h" } },
    rating: { slots: { AM: slot("good"), PM: slot("good") } }, expedition, ...extra,
  };
}
const FINE = { text: "Partly Cloudy" }, THUNDER = { text: "Thundery Showers", thundery: true };
const fineWindows = { am: slot("marginal", CAP, "good"), am_pm: slot("marginal", CAP, "good"), pm: slot("marginal", CAP, "good") };
const amThunder = { am: slot("not_suitable", "Thunder"), am_pm: slot("not_suitable", "Thunder"), pm: slot("marginal", CAP, "good") };
const strong = { am: slot("not_suitable", "Strong wind"), am_pm: slot("not_suitable", "Strong wind"), pm: slot("not_suitable", "Strong wind") };
const stale = { am: unrated("Forecast out of date"), am_pm: unrated("Forecast out of date"), pm: unrated("Forecast out of date") };

function payload() {
  return {
    available: true, horizon_days: 4,
    rating: { version: "ratings-1", provisional: true, last_reviewed: null, set_by: "Site owner. No coach review yet.", labels: LABELS, notes: ["Gusts not included", "Waves and currents not included"] },
    expedition: { morning_ends_hour: 12 },
    days: [
      day("2026-12-08", FINE, FINE, [2.7, 8.1], fineWindows, { expedition_tide: { "10:00": point("falling", 2.9, "high"), "15:00": point("rising", 1.0), "12:00": point("falling", 1.7), "17:00": point("rising", 0.8, "low") } }),
      day("2026-12-09", THUNDER, FINE, [2.7, 8.1], amThunder),
      day("2026-12-10", FINE, FINE, [4.0, 12.0], strong),
      day("2026-12-11", FINE, FINE, [2.7, 8.1], stale, { stale: true }),
    ],
  };
}
const DAYS = [["2026-12-08", "Tue", 8], ["2026-12-09", "Wed", 9], ["2026-12-10", "Thu", 10], ["2026-12-11", "Fri", 11], ["2026-12-12", "Sat", 12]]
  .map(([iso, short, num]) => ({ iso, short, num, label: `${short}, ${num} Dec` }));

function model(over = {}) {
  return { status: "ok", payload: payload(), errorText: "Forecast unavailable right now.", sub: "Kayaking \u00b7 Pasir Ris Beach (Carpark E) \u00b7 2 Star", route: ROUTE, settings: SETTINGS,
    minLevelLabel: "2 Star", spotName: "Pasir Ris Beach (Carpark E)", days: DAYS, dayIdx: 0, startH: 10, ...over };
}
function draw(over = {}, handlers = {}) {
  const host = new FakeEl("section");
  const view = createExpeditionView(host, { onDay() {}, onStart() {}, ...handlers });
  view.update(model(over));
  return { host, view };
}

// ================= pure helpers =================
test("the clock rounds to the nearest minute, even for fractions that are not exact", () => {
  for (const [h, t] of [[9, "09:00"], [9.5, "09:30"], [13, "13:00"], [18, "18:00"], [0, "00:00"], [9.01, "09:01"], [9.99, "09:59"], [8.2, "08:12"], [16.4, "16:24"], [15.95, "15:57"]]) assert.equal(clockText(h), t, String(h));
});

test("a route is offered from its minimum level up, never below, and never for an unknown level or missing settings", () => {
  for (const [level, n] of [["no_cert", 0], ["star_1", 0], ["star_2", 1], ["star_3_plus", 1]]) assert.equal(routesForLevel(SETTINGS, KEYS, level).length, n, level);
  for (const bad of [[null, KEYS, "star_2"], [{}, KEYS, "star_2"], [SETTINGS, null, "star_2"], [SETTINGS, KEYS, "beginner"], [SETTINGS, KEYS, undefined], [{ routes: "x" }, KEYS, "star_2"]]) assert.deepEqual(routesForLevel(...bad), []);
});

test("a start time from a link is put on the slider's grid and inside its range, and anything unusable is the default", () => {
  const s = SETTINGS.start;
  for (const [v, want] of [[10, 10], ["10.5", 10.5], ["10.2", 10], ["10.3", 10.5], [8, 9], [14, 13], ["13", 13], [9.74, 9.5], [9.76, 10]]) assert.equal(snapStart(v, s), want, String(v));
  for (const bad of [null, undefined, "", "  ", "abc", NaN, Infinity, {}, [], true, false, () => 1]) assert.equal(snapStart(bad, s), 10, String(bad));
  assert.equal(snapStart(10, null), null);
});

test("a trip touches the morning if it starts before it ends, and the afternoon if it ends after the morning does", () => {
  for (const [start, key] of [[9, "am_pm"], [10, "am_pm"], [11.5, "am_pm"], [12, "pm"], [12.5, "pm"], [13, "pm"]]) assert.equal(windowKey(start, 5, 12), key, String(start));
  assert.equal(windowKey(9, 2, 12), "am");        // a short trip that is over before noon
  assert.equal(windowKey(9, 3, 12), "am");        // ends exactly when the morning does
  assert.equal(windowKey(9, 3.5, 12), "am_pm");
});

test("the closing-time lines say \"if\", name the right time, and stay silent when the trip would be back in time", () => {
  assert.equal(closingNote(14, [16, 17], 5), null);
  assert.equal(closingNote(16, [16, 17], 5), null);                 // back exactly at closing is fine
  assert.equal(closingNote(16.5, [16, 17], 5), "If your trip takes the full 5 hours, you'd return after 16:00. Some operators close at 16:00 or 17:00. Check yours.");
  assert.equal(closingNote(17, [16, 17], 5), "If your trip takes the full 5 hours, you'd return after 16:00. Some operators close at 16:00 or 17:00. Check yours.");
  assert.equal(closingNote(17.5, [16, 17], 5), "If your trip takes the full 5 hours, you'd return after 17:00, later than the closing times we know of. Check yours.");
  assert.equal(closingNote(18, [16, 17], 5), "If your trip takes the full 5 hours, you'd return after 17:00, later than the closing times we know of. Check yours.");
  assert.match(closingNote(16.5, [16], 1), /full 1 hour,/);
  assert.equal(closingNote(16.5, [16], 5), "If your trip takes the full 5 hours, you'd return after 16:00, later than the closing times we know of. Check yours.");   // with one known time, later is later than all of them
  assert.match(closingNote(16.5, [15, 16, 17], 5), /close at 15:00, 16:00 or 17:00/);
  for (const bad of [[16.5, [], 5], [16.5, null, 5], [NaN, [16], 5], [undefined, [16], 5]]) assert.equal(closingNote(...bad), null);
});

test("the route facts and the line about its status", () => {
  // a route drawn on the real coast is not illustrative any more
  assert.deepEqual(routeFacts(ROUTE), { facts: "11.1 km \u00b7 Allow about 5 hours, depending on your group's pace \u00b7 Minimum 3 paddlers", status: "Route pending operator verification" });
  assert.equal(routeFacts({ ...ROUTE, status: "verified" }).status, null);
  const drawn = { ...ROUTE, slug: "sembawang-hand-drawn" };
  assert.equal(routeFacts(drawn).status, "Illustrative route \u00b7 Pending operator verification");
  assert.equal(routeFacts({ ...drawn, status: "verified", geometry: "verified" }).status, null);
  assert.equal(routeFacts({ ...drawn, geometry: "verified" }).status, "Route pending operator verification");
  assert.equal(routeFacts({ ...drawn, status: "verified" }).status, "Illustrative route");
  assert.deepEqual(routeFacts(null), { facts: "", status: null });
  assert.match(routeFacts({ ...ROUTE, window_hours: 1 }).facts, /about 1 hour,/);
});

test("the window rating and the day dot come from the server's three windows, and never invent one", () => {
  const p = payload();
  assert.equal(windowSlot(p, "2026-12-08", "am_pm").band, "marginal");
  assert.equal(dayDotBand(p, "2026-12-08", "am_pm"), "marginal");
  assert.equal(dayDotBand(p, "2026-12-09", "am_pm"), "not_suitable");
  assert.equal(dayDotBand(p, "2026-12-09", "pm"), "marginal");        // a noon start skips the morning thunder
  assert.equal(dayDotBand(p, "2026-12-11", "am_pm"), null);           // could not be rated
  for (const bad of [[p, "2030-01-01", "am_pm"], [p, "2026-12-08", "late"], [null, "2026-12-08", "am_pm"], [{}, "2026-12-08", "am_pm"], [{ days: "x" }, "2026-12-08", "am_pm"]]) {
    assert.equal(windowSlot(...bad), null);
    assert.equal(dayDotBand(...bad), null);
  }
  assert.equal(dayDotBand({ days: [{ date: "d", expedition: { am_pm: { rated: true, band: "great" } } }] }, "d", "am_pm"), null);
});

test("the tide at launch and at return comes from the server's points, and a missing point is said to be missing", () => {
  const p = payload();
  const t = tidePoints(p, "2026-12-08", 10, 5);
  assert.equal(t.launchAt, "10:00");
  assert.equal(t.returnAt, "15:00");
  assert.equal(tideSentence("launch", t.launchAt, t.launch), "At launch, 10:00: falling, about 2.9 m (near high).");
  assert.equal(tideSentence("return", t.returnAt, t.ret), "At return, 15:00: rising, about 1.0 m.");
  const none = tidePoints(p, "2026-12-09", 10, 5);
  assert.equal(tideSentence("launch", none.launchAt, none.launch), "At launch, 10:00: not available.");
  const odd = { days: [{ date: "d", expedition_tide: { "10:00": { state: "sideways", height_m: 1 }, "15:00": { state: "rising", height_m: "high" } } }] };
  assert.equal(tidePoints(odd, "d", 10, 5).launch, null);
  assert.equal(tidePoints(odd, "d", 10, 5).ret, null);
});

test("the sentence on what decided the band uses numbers, names no threshold, and says what was not counted", () => {
  const p = payload();
  assert.match(whyText(windowSlot(p, "2026-12-08", "am_pm"), p, "2026-12-08", "am_pm", 12), /Wind alone would be Good \(average 5\.4 kn, forecast high 8\.1 kn\)\. Capped at Marginal for an open-water crossing until waves and currents are assessed\./);
  assert.equal(whyText(windowSlot(p, "2026-12-09", "am_pm"), p, "2026-12-09", "am_pm", 12), "Thundery showers are forecast for the morning, which your window includes.");
  assert.equal(whyText(windowSlot(p, "2026-12-09", "pm"), p, "2026-12-09", "pm", 12), "Wind alone would be Good (average 5.4 kn, forecast high 8.1 kn). Capped at Marginal for an open-water crossing until waves and currents are assessed. The morning thunder doesn't count, because you start at or after 12:00.");
  assert.equal(whyText(windowSlot(p, "2026-12-10", "am_pm"), p, "2026-12-10", "am_pm", 12), "The forecast high is 12.0 kn.");
  assert.equal(whyText(windowSlot(p, "2026-12-11", "am_pm"), p, "2026-12-11", "am_pm", 12), "Not rated: Forecast out of date.");
  assert.equal(whyText(null, p, "2026-12-08", "am_pm", 12), "");
  assert.doesNotMatch(whyText(windowSlot(p, "2026-12-10", "am_pm"), p, "2026-12-10", "am_pm", 12), /\b11\b|\b7\b|line/);
  const pm = { days: [{ date: "d", wind: { knots_low: 2, knots_high: 4 }, slots: { AM: { text: "Fair", thundery: false }, PM: { text: "Thundery Showers", thundery: true } }, expedition: {} }] };
  assert.equal(whyText(slot("not_suitable", "Thunder"), pm, "d", "am", 12), "The forecast high is 4.0 kn. The afternoon thunder doesn't count, because your window ends before the afternoon.");
  assert.equal(whyText(slot("marginal", "Moderate wind"), pm, "d", "am_pm", 12), "The average wind is 3.0 kn.");
});

// ================= the card =================
test("the card has a chip for each day, one dot for each day that has a forecast, coloured by the window's band", () => {
  const { host } = draw();
  const chips = byClass(host, "wsk-ex-chip");
  assert.equal(chips.length, 5);
  const dots = chips.map((c) => c.children.find((x) => x.tag === "i"));
  assert.deepEqual(dots.map((d) => (d ? d.className : null)), ["b-marginal", "b-not_suitable", "b-not_suitable", "", null]);
  assert.equal(chips[0].attrs["aria-pressed"], "true");
  assert.equal(chips[1].attrs["aria-pressed"], "false");
});

test("the dots follow the start time: a noon start skips the morning thunder", () => {
  const dot = (startH) => byClass(draw({ startH }).host, "wsk-ex-chip")[1].children.find((x) => x.tag === "i").className;
  assert.equal(dot(10), "b-not_suitable");
  assert.equal(dot(11.5), "b-not_suitable");
  assert.equal(dot(12), "b-marginal");
  assert.equal(dot(13), "b-marginal");
});

test("the start card shows the departure, the estimated return, the pace line and the operator reminder", () => {
  const t = textOf(draw().host);
  assert.match(t, /Departure 10:00/);
  assert.match(t, /Estimated return 15:00/);
  assert.match(t, /Estimated return is for a 5-hour window\. Your group's pace decides the real time\./);
  assert.match(t, /Start and return times vary by operator\. Check with yours before you go\./);
});

test("the start control is one fixed-length block on a timeline, with the settings' range, and no native slider", () => {
  const { host } = draw();
  assert.equal(all(host, (x) => x.tag === "input").length, 0);
  const blocks = byClass(host, "wsk-ex-block");
  assert.equal(blocks.length, 1);
  const b = blocks[0];
  assert.deepEqual([b.attrs.role, b.attrs.tabindex, b.attrs["aria-valuemin"], b.attrs["aria-valuemax"], b.attrs["aria-valuenow"]], ["slider", "0", "9", "13", "10"]);
  assert.equal(b.attrs["aria-valuetext"], "Departure 10:00, estimated return 15:00");
  assert.equal(b.textContent, "10:00 \u2013 15:00");
});

test("the block keeps its width, which is the trip's length, and only moves as the start changes", () => {
  const style = (startH) => { const b = byClass(draw({ startH }).host, "wsk-ex-block")[0]; const m = /left:([\d.]+)%;width:([\d.]+)%/.exec(b.attrs.style); return [Number(m[1]), Number(m[2])]; };
  const [l9, w9] = style(9), [l10, w10] = style(10), [l13, w13] = style(13);
  assert.ok(Math.abs(w9 - 500 / 9) < 1e-6 && w9 === w10 && w10 === w13, [w9, w10, w13]);          // 5 of the 9 hours, always
  assert.equal(l9, 0);
  assert.ok(Math.abs(l10 - 100 / 9) < 1e-6);
  assert.ok(Math.abs(l13 + w13 - 100) < 1e-6, "at the latest start the block ends exactly at the end of the timeline");
});

test("the closing-time lines appear at the right starts only", () => {
  const warns = (startH) => byClass(draw({ startH }).host, "wsk-ex-warn").map((w) => w.textContent);
  for (const s of [9, 10, 11]) assert.deepEqual(warns(s), [], String(s));
  for (const s of [11.5, 12]) assert.match(warns(s)[0], /return after 16:00\. Some operators close at 16:00 or 17:00/, String(s));
  for (const s of [12.5, 13]) assert.match(warns(s)[0], /return after 17:00, later than the closing times we know of/, String(s));
});

test("the timeline is labelled every three hours from the earliest start to the end of the longest trip", () => {
  const { host } = draw();
  const axis = byClass(host, "wsk-ex-axis")[0];
  assert.deepEqual(axis.children.map((c) => c.textContent), ["09:00", "12:00", "15:00", "18:00"]);
  assert.equal(axis.children[0].className, "first");
  assert.equal(axis.children[3].className, "last");
  assert.equal(byClass(host, "wsk-ex-track")[0].children.filter((c) => c.tag === "i").length, 10);      // a mark for each hour, 09:00 to 18:00
  assert.match(textOf(host), /Drag the blue block, or use the arrow keys, to change the start\. The window stays 5 hours long\./);
});

test("a fine day is Marginal with the cap's reason, and says that wind alone would be Good", () => {
  const t = textOf(draw().host);
  assert.match(t, /Marginal/);
  assert.match(t, /Waves and currents not assessed/);
  assert.match(t, /Wind alone would be Good/);
  assert.doesNotMatch(textOf(byClass(draw().host, "wsk-ex-bandrow")[0]), /Good on average wind/);
});

test("the morning and the afternoon say whether they count", () => {
  const rows = (startH, dayIdx = 1) => byClass(draw({ startH, dayIdx }).host, "wsk-ex-row").filter((r) => /^(AM|PM):/.test(r.children[0].textContent)).map((r) => `${r.children[0].textContent} | ${r.children[1].textContent}`);
  assert.deepEqual(rows(10), ["AM: Thundery showers | counts", "PM: Partly cloudy | counts"]);
  assert.deepEqual(rows(12), ["AM: Thundery showers | not counted at this start", "PM: Partly cloudy | counts"]);
});

test("morning thunder is Not suitable for a morning start and Marginal for a noon start, and the card explains", () => {
  const at = (startH) => textOf(draw({ startH, dayIdx: 1 }).host);
  assert.match(at(10), /Not suitable/);
  assert.match(at(10), /Thundery showers are forecast for the morning/);
  assert.match(at(12), /Marginal/);
  assert.match(at(12), /The morning thunder doesn't count, because you start at or after 12:00\./);
});

test("the wind forecast says it is one forecast for the island, and the tide reads from the server's points with the reference-station line", () => {
  const t = textOf(draw().host);
  assert.match(t, /From NNE \u00b7 2\.7\u20138\.1 kn/);
  assert.match(t, /One forecast for the whole island, for the day\. It is not specific to this route\./);
  assert.match(t, /At launch, 10:00: falling, about 2\.9 m \(near high\)\./);
  assert.match(t, /At return, 15:00: rising, about 1\.0 m\./);
  assert.match(t, /Tide: NEA reference station, not Pasir Ris\. Timing and height can differ there\./);
  assert.match(t, /Predicted tide height, not tidal current\./);
});

test("waves and currents are shown as not assessed, and the card carries the rating's own footnote", () => {
  const t = textOf(draw().host);
  assert.match(t, /Wave height Not assessed/);
  assert.match(t, /Tidal current Not assessed/);
  assert.match(t, /Gusts not included/);
  assert.match(t, /Provisional/);
});

test("before you go says the minimum level and group size, and no placeholder text ever reaches the page", () => {
  const t = textOf(draw().host);
  assert.match(t, /Needs 2 Star or above, and at least 3 paddlers\. Levels are self-reported\./);
  assert.match(t, /Hazards and local rules for this route have not been added yet\. Check with your operator\./);
  assert.doesNotMatch(t, /To be filled in|TODO|undefined|NaN|\[object/);
});

test("a day with no forecast, a day that could not be rated, loading and an error each say so and nothing else", () => {
  assert.match(textOf(byClass(draw({ dayIdx: 4 }).host, "wsk-ex-sec").slice(1).at(-1) || draw({ dayIdx: 4 }).host), /No forecast for this day yet\./);
  assert.match(textOf(draw({ dayIdx: 3 }).host), /Not rated: Forecast out of date\./);
  assert.match(textOf(draw({ status: "loading", payload: null }).host), /Loading the forecast/);
  assert.match(textOf(draw({ status: "error", payload: null }).host), /Forecast unavailable right now\./);
  assert.doesNotMatch(textOf(draw({ status: "error", payload: null }).host), /Marginal|Not suitable|Tide:/);
  assert.equal(byClass(draw({ status: "error", payload: null }).host, "wsk-ex-chip").length, 5);       // the days and the slider stay
  assert.equal(byClass(draw({ status: "error", payload: null }).host, "wsk-ex-block").length, 1);
});

test("clicking a day tells the page", () => {
  const seen = [];
  const { host } = draw({}, { onDay: (i) => seen.push(["day", i]) });
  byClass(host, "wsk-ex-chip")[2].fire("click");
  assert.deepEqual(seen, [["day", 2]]);
});

// 900 px for 9 hours: 100 px an hour. At 10:00 the block spans 100 px to 600 px.
function track(host) { const t = byClass(host, "wsk-ex-track")[0]; t.getBoundingClientRect = () => ({ left: 0, width: 900 }); return t; }

test("dragging the block moves the whole window, keeping the grip, and reports each new start once", () => {
  const seen = [];
  const { host } = draw({}, { onStart: (h) => seen.push(h) });
  const t = track(host);
  t.fire("pointerdown", { clientX: 250, pointerId: 1 });      // picked up 150 px into the block: no change yet
  assert.deepEqual(seen, []);
  t.fire("pointermove", { clientX: 350 });                    // block left edge now at 200 px: 11:00
  t.fire("pointermove", { clientX: 351 });                    // still 11:00: not reported again
  t.fire("pointermove", { clientX: 400 });                    // 250 px: 11:30
  t.fire("pointermove", { clientX: 1000 });                   // far past the end: stops at the latest start
  assert.deepEqual(seen, [11, 11.5, 13]);
  t.fire("pointerup", {});
  t.fire("pointermove", { clientX: 100 });                    // after letting go, nothing follows the pointer
  assert.deepEqual(seen, [11, 11.5, 13]);
});

test("tapping the timeline away from the block centres the block there, inside the range", () => {
  const seen = [];
  const { host } = draw({}, { onStart: (h) => seen.push(h) });
  const t = track(host);
  t.fire("pointerdown", { clientX: 800, pointerId: 1 });      // block is 500 px wide: centred means its left edge at 550 px, so past the latest start
  assert.deepEqual(seen, [13]);
  t.fire("pointerup", {});
  t.fire("pointerdown", { clientX: 50, pointerId: 2 });       // left edge at -200 px: the earliest start
  assert.deepEqual(seen, [13, 9]);
});

test("a timeline that has no width, or a page that cannot measure it, reports nothing and does not fail", () => {
  const seen = [];
  const { host } = draw({}, { onStart: (h) => seen.push(h) });
  const t = byClass(host, "wsk-ex-track")[0];
  t.fire("pointerdown", { clientX: 300 });                    // no getBoundingClientRect at all
  t.getBoundingClientRect = () => ({ left: 0, width: 0 });
  t.fire("pointerdown", { clientX: 300 });
  t.fire("pointermove", { clientX: 400 });
  assert.deepEqual(seen, []);
});

test("the arrow keys, page keys, home and end move the start, and stop at the ends", () => {
  const seen = [];
  const { host } = draw({}, { onStart: (h) => seen.push(h) });
  const b = byClass(host, "wsk-ex-block")[0];
  for (const key of ["ArrowRight", "ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown", "PageUp", "End", "End", "ArrowRight", "Home", "Home", "ArrowLeft", "PageDown", "x", "Tab", "Enter"]) b.fire("keydown", { key });
  assert.deepEqual(seen, [10.5, 11, 10.5, 11, 10.5, 11.5, 13, 9]);
});

test("a key the control uses has its default action stopped, and a key it does not use is left alone", () => {
  const { host } = draw({}, {});
  const b = byClass(host, "wsk-ex-block")[0];
  const used = { key: "ArrowRight" }, unused = { key: "Tab" };
  b.fire("keydown", { ...used, preventDefault() { used.stopped = true; } });
  b.fire("keydown", { ...unused, preventDefault() { unused.stopped = true; } });
  assert.equal(used.stopped, true);
  assert.equal(unused.stopped, undefined);
});

test("updating again keeps the same block, so a drag is never interrupted, and moves it to the new start", () => {
  const host = new FakeEl("section");
  const view = createExpeditionView(host, { onDay() {}, onStart() {} });
  view.update(model({ startH: 10 }));
  const block = byClass(host, "wsk-ex-block")[0], trackEl = byClass(host, "wsk-ex-track")[0];
  view.update(model({ startH: 11, dayIdx: 2 }));
  assert.equal(byClass(host, "wsk-ex-block")[0], block);
  assert.equal(byClass(host, "wsk-ex-track")[0], trackEl);
  assert.equal(block.attrs["aria-valuenow"], "11");
  assert.equal(block.textContent, "11:00 \u2013 16:00");
  assert.equal(byClass(host, "wsk-ex-block").length, 1);
  view.update(model({ startH: 11, dayIdx: 3 }));
  assert.equal(block.attrs["aria-valuenow"], "11");
});

test("clear empties the card, and the next update builds it afresh", () => {
  const host = new FakeEl("section");
  const view = createExpeditionView(host, {});
  view.update(model());
  view.clear();
  assert.equal(host.children.length, 0);
  view.update(model());
  assert.ok(host.children.length > 0);
});

test("everything is set as text, never as markup", () => {
  const evil = payload();
  evil.days[0].wind.direction = "<img src=x onerror=alert(1)>";
  const { host } = draw({ payload: evil, sub: "<b>x</b>" });
  assert.equal(all(host, (x) => "innerHTML" in x).length, 0);
  assert.match(textOf(host), /<img src=x onerror=alert\(1\)>/);       // shown as the text it is
});

test("its stylesheet is scoped to the three places the cards appear, and every selector in every rule is", () => {
  const scopes = ["#expedition-plan ", "#expedition-now ", "#expedition-now-end "];
  const rules = EXPEDITION_CSS.split("\n").filter((l) => l.trim());
  assert.ok(rules.length > 90);
  for (const r of rules) for (const sel of r.slice(0, r.indexOf("{")).split(",")) assert.ok(scopes.some((sc) => sel.startsWith(sc)), sel);
  for (const sc of scopes) assert.equal(rules.filter((r) => r.startsWith(sc)).length, rules.length / 3, sc);
});

// ================= the window block =================
test("where the window sits on the timeline: always the same width, and flush with the end at the latest start", () => {
  const S = SETTINGS.start;
  assert.deepEqual(windowGeometry(S, 5, 9), { span: 9, leftPct: 0, widthPct: (5 / 9) * 100 });
  assert.equal(windowGeometry(S, 5, 13).leftPct + windowGeometry(S, 5, 13).widthPct, 100);
  assert.equal(windowGeometry(S, 3, 9).span, 7);
  assert.ok(windowGeometry(S, 3, 9).widthPct < windowGeometry(S, 5, 9).widthPct);
});

test("a pointer position becomes a start time on the grid and inside the range, keeping the grip", () => {
  const S = SETTINGS.start;                                    // 900 px is 9 hours
  for (const [x, grab, want] of [[250, 150, 10], [350, 150, 11], [400, 150, 11.5], [1000, 150, 13], [10, 150, 9], [100, 0, 10], [130, 0, 10.5], [124, 0, 10], [800, 250, 13]]) {
    assert.equal(startFromPointer(x, grab, 900, S, 5), want, `${x},${grab}`);
  }
  for (const w of [0, -1, NaN, undefined]) assert.equal(startFromPointer(300, 0, w, S, 5), null);
});

test("what each key does to the start", () => {
  const S = SETTINGS.start;
  for (const [key, from, want] of [["ArrowRight", 10, 10.5], ["ArrowUp", 10, 10.5], ["ArrowLeft", 10, 9.5], ["ArrowDown", 10, 9.5], ["PageUp", 10, 11], ["PageDown", 10, 9], ["Home", 12, 9], ["End", 10, 13],
                                   ["ArrowRight", 13, 13], ["ArrowLeft", 9, 9], ["PageUp", 12.5, 13], ["PageDown", 9.5, 9]]) assert.equal(keyStart(key, from, S), want, `${key} from ${from}`);
  for (const key of ["a", "Tab", "Enter", " ", "Escape", "toString", "constructor", undefined, null]) assert.equal(keyStart(key, 10, S), null, String(key));
});

// ================= the wind against each leg =================
const LEGS = [{ label: "A \u2192 B", name: "Outbound crossing", heading_deg: 280 }, { label: "B \u2192 C", name: "Island sector", heading_deg: 65 }, { label: "C \u2192 A", name: "Return crossing", heading_deg: 132 }];
const ROUTE_LEGS = { ...ROUTE, legs: LEGS };

test("the compass names", () => {
  for (const [d, n] of [[0, "N"], [22.5, "NNE"], [90, "E"], [120, "ESE"], [180, "S"], [280, "W"], [348.75, "N"], [360, "N"], [-90, "W"], [719, "N"]]) assert.equal(compass16(d), n, String(d));
});

test("a wind straight along a leg is all head or tail, and one straight across is all cross, from the right side", () => {
  const head = windAgainst(280, [2, 4], 280);          // from the leg's own heading: straight at the bow
  assert.equal(head.head, true);
  assert.ok(Math.abs(head.along[0] - 2) < 1e-9 && Math.abs(head.along[1] - 4) < 1e-9 && head.across[1] < 1e-9);
  const tail = windAgainst(100, [2, 4], 280);
  assert.equal(tail.head, false);
  const right = windAgainst(370, [2, 4], 280);         // from 90 degrees clockwise of the heading: the right
  assert.equal(right.side, "right");
  assert.equal(right.mainIsAlong, false);
  assert.ok(Math.abs(right.across[1] - 4) < 1e-9);
  assert.equal(windAgainst(190, [2, 4], 280).side, "left");
});

test("each leg's row says the main part of the wind, in whole knots, and says 'about' while the route is illustrative", () => {
  const rows = legRowsFor(ROUTE_LEGS, 120, [1.9, 3.6]);
  assert.equal(rows.length, 3);
  assert.deepEqual(rows[0], { label: "A → B", name: "Outbound crossing", heading: "heading about W", main: "Tailwind about 2–3 kn" });
  assert.match(rows[1].main, /^Crosswind from the right about \d–\d kn$/);
  assert.match(rows[2].main, /^Headwind/);
  assert.equal(legRowsFor({ ...ROUTE_LEGS, geometry: "verified" }, 120, [1.9, 3.6])[0].heading, "heading W");
});

test("whole knots: no tenths, one number when the range rounds to one, and 'under 1 kn' for a breath", () => {
  for (const r of legRowsFor(ROUTE_LEGS, 120, [6.3, 9.8])) assert.doesNotMatch(r.main, /\d\.\d/, r.main);
  assert.equal(legRowsFor(ROUTE_LEGS, 280, [2.2, 2.4])[0].main, "Headwind about 2 kn");
  assert.equal(legRowsFor(ROUTE_LEGS, 280, [0.1, 0.4])[0].main, "Headwind under 1 kn");
});

// ================= the one-sentence summary =================
test("in light wind the summary says so and names no leg", () => {
  const s = legSummary(ROUTE_LEGS, 120, [1.9, 3.6]);
  assert.deepEqual(s, { kind: "light", leg: null, text: `Light wind (under ${LEGS_LIGHT_KN} kn), so no leg stands out.` });
  assert.equal(legSummary(ROUTE_LEGS, 120, [3, 4.9]).kind, "light");
  assert.notEqual(legSummary(ROUTE_LEGS, 120, [3, 5]).kind, "light");     // the top of the range decides
});

test("a leg into the wind is the hardest, and the way back says to allow extra time", () => {
  // The legs head 280, 65 and 132. A wind from 132 is straight at the bow of the last leg, C -> A.
  const back = legSummary(ROUTE_LEGS, 132, [8, 10]);
  assert.equal(back.kind, "head");
  assert.equal(back.leg, "C → A");
  assert.equal(back.text, "Hardest leg: C → A (Return crossing), into a headwind of about 8–10 kn. It is the way back, when the group is most tired: allow extra time.");
  // From 280 it is straight at the bow of the first leg, which is not the way back.
  const out = legSummary(ROUTE_LEGS, 280, [6, 6]);
  assert.equal(out.leg, "A → B");
  assert.equal(out.text, "Hardest leg: A → B (Outbound crossing), into a headwind of about 6 kn.");
});

test("of two legs into the wind, the one more nearly head-on is named", () => {
  // From 100: the leg heading 65 has it 35 degrees off the bow, the one heading 132 has it 32 degrees off.
  assert.equal(legSummary(ROUTE_LEGS, 100, [8, 8]).leg, "C → A");
  assert.equal(legSummary(ROUTE_LEGS, 90, [8, 8]).leg, "B → C");
});

test("with no leg into the wind, a strong wind across a leg names it and its side", () => {
  const one = { ...ROUTE_LEGS, legs: [LEGS[0]] };      // a single leg heading 280
  const s = legSummary(one, 190, [8, 10]);
  assert.equal(s.kind, "cross");
  assert.equal(s.text, "Hardest leg: A → B (Outbound crossing), with the wind across it from the left (about 8–10 kn). Expect waves from the side in open water.");
  assert.match(legSummary(one, 10, [8, 10]).text, /from the right/);
});

test("a single leg is never called the way back, and a wind from behind every leg says so", () => {
  const one = { ...ROUTE_LEGS, legs: [LEGS[0]] };
  assert.doesNotMatch(legSummary(one, 280, [8, 8]).text, /way back/);
  assert.deepEqual(legSummary(one, 100, [8, 8]), { kind: "easy", leg: null, text: "No leg is into the wind or across it." });
});

test("the summary is null exactly when there are no rows", () => {
  for (const [route, from, speed] of [[ROUTE, 120, [6, 8]], [null, 120, [6, 8]], [ROUTE_LEGS, null, [6, 8]], [ROUTE_LEGS, 120, null], [ROUTE_LEGS, 120, [NaN, 8]]]) {
    assert.equal(legSummary(route, from, speed), null, JSON.stringify([from, speed]));
  }
});

test("no legs, no direction or no speed means no rows, never invented ones", () => {
  for (const [route, from, speed] of [[ROUTE, 120, [1, 2]], [null, 120, [1, 2]], [{ ...ROUTE, legs: [] }, 120, [1, 2]], [ROUTE_LEGS, null, [1, 2]], [ROUTE_LEGS, NaN, [1, 2]], [ROUTE_LEGS, "120", [1, 2]], [ROUTE_LEGS, 120, null], [ROUTE_LEGS, 120, [1]], [ROUTE_LEGS, 120, [NaN, 2]]]) {
    assert.deepEqual(legRowsFor(route, from, speed), [], JSON.stringify([from, speed]));
  }
});

test("the live wind reading is turned into what the route cards need, and anything unclear is not used", () => {
  const base = { directionStation: null, stationCount: 1 };
  assert.deepEqual(nowWindModel({ knots: 3.1, knots_min: 1.9, knots_max: 3.6, from_deg: 120, stale: false }), { fromDeg: 120, knots: 3.1, low: 1.9, high: 3.6, stale: false, ...base });
  assert.deepEqual(nowWindModel({ knots: 3.1, from_deg: 480, stale: false }), { fromDeg: 120, knots: 3.1, low: 3.1, high: 3.1, stale: false, ...base });
  assert.equal(nowWindModel({ knots: 3, from_deg: 90 }).stale, true);                   // anything but an explicit false is stale
  assert.equal(nowWindModel({ knots: 3, from_deg: 90, stale: "no" }).stale, true);
  assert.equal(nowWindModel({ knots: 3, from_deg: null, stale: false }).fromDeg, null);
  assert.equal(nowWindModel({ knots: "3", from_deg: "90", stale: false }).fromDeg, null);
  assert.equal(nowWindModel({ knots: 3, from_deg: 90, stale: false }).low, 3);
  assert.equal(nowWindModel({ from_deg: 90, stale: false }).knots, null);               // no speed: the arrows are not drawn
  for (const bad of [null, undefined, "x", 5, true]) assert.equal(nowWindModel(bad), null);
});

test("the live reading carries the card's own station and count, and ignores what is not text or a list", () => {
  const w = nowWindModel({ knots: 2.2, knots_min: 2.2, knots_max: 7.6, from_deg: 83, stale: false, direction_station: { station_name: " Jalan Noordin (Pulau Ubin) " }, readings: [{}, {}, {}] });
  assert.equal(w.directionStation, "Jalan Noordin (Pulau Ubin)");
  assert.equal(w.stationCount, 3);
  for (const bad of [{ direction_station: { station_name: 5 } }, { direction_station: {} }, { direction_station: null }, { direction_station: { station_name: "  " } }]) assert.equal(nowWindModel({ knots: 1, from_deg: 1, ...bad }).directionStation, null, JSON.stringify(bad));
  for (const bad of [{ readings: [] }, { readings: "x" }, { readings: null }, {}]) assert.equal(nowWindModel({ knots: 1, from_deg: 1, ...bad }).stationCount, 1, JSON.stringify(bad));
});

test("the caption under the route picture is worded like the Wind direction card's, for a live reading and for a forecast", () => {
  assert.deepEqual(windCaptionFor({ fromDeg: 83, knots: 2.2, low: 2.2, high: 7.6, forecast: false, directionStation: "Jalan Noordin (Pulau Ubin)", stationCount: 3 }), {
    main: "Wind from E (83\u00b0) \u00b7 2.2\u20137.6 kn",
    sub: "Blowing toward W (263\u00b0), direction from Jalan Noordin (Pulau Ubin). Speed from 3 nearby stations. The wind isn't measured along the route, so every leg uses the same reading.",
  });
  assert.deepEqual(windCaptionFor({ fromDeg: 22.5, knots: 5.4, low: 2.7, high: 8.1, forecast: true }), {
    main: "Wind forecast from NNE (23\u00b0) \u00b7 2.7\u20138.1 kn",
    sub: "Blowing toward SSW (203\u00b0). One island-wide forecast for the day. Not measured.",
  });
});

test("a single station is not called nearby stations, and a missing station name is left out, not invented", () => {
  const one = windCaptionFor({ fromDeg: 83, knots: 2.2, low: 2.2, high: 2.2, forecast: false, directionStation: null, stationCount: 1 });
  assert.equal(one.main, "Wind from E (83\u00b0) \u00b7 2.2 kn");
  assert.doesNotMatch(one.sub, /nearby stations|direction from/);
  assert.doesNotMatch(windCaptionFor({ fromDeg: 83, knots: 2, low: 2, high: 3, forecast: true, directionStation: "Jalan Noordin" }).sub, /Jalan Noordin/);   // a forecast has no station
});

test("a calm reading, or one with no speed, says there are no arrows", () => {
  assert.match(windCaptionFor({ fromDeg: 83, knots: 0.6, low: 0.6, high: 0.6, forecast: false, stationCount: 1 }).sub, / Calm, so no arrows\.$/);
  assert.match(windCaptionFor({ fromDeg: 83, knots: null, low: 2, high: 3, forecast: false, stationCount: 1 }).sub, / Speed unavailable, so no arrows\.$/);
  assert.doesNotMatch(windCaptionFor({ fromDeg: 83, knots: 1, low: 1, high: 1, forecast: false, stationCount: 1 }).sub, /no arrows/);
});

test("the launch tag is the hidden card's own label, with draft when it is draft, and nothing when there is none", () => {
  assert.equal(launchTagFor({ label: "Onshore", draft: true, differ: [] }), "At the launch (A): Onshore (draft)");
  assert.equal(launchTagFor({ label: "Offshore", draft: false, differ: [] }), "At the launch (A): Offshore");
  for (const bad of [null, undefined, {}, { label: 5 }, "Onshore"]) assert.equal(launchTagFor(bad), null, String(bad));
});

test("the place the tide station is not, from the spot's name", () => {
  for (const [name, want] of [["Pasir Ris Beach (Carpark E)", "Pasir Ris"], ["Changi Beach (Carpark 2)", "Changi"], ["Changi Coast Walk", "Changi Coast Walk"], ["East Coast Carpark F3", "East Coast Carpark F3"], ["Beach", "Beach"], ["", "your launch"], [null, "your launch"], [5, "your launch"]]) {
    assert.equal(placeFor(name), want, String(name));
  }
});

// ================= the invitation =================
test("the thunder in a trip is named by the halves it touches", () => {
  const p = payload();
  assert.deepEqual(thunderCounted(p, "2026-12-09", "am_pm"), ["the morning"]);
  assert.deepEqual(thunderCounted(p, "2026-12-09", "am"), ["the morning"]);
  assert.deepEqual(thunderCounted(p, "2026-12-09", "pm"), []);
  assert.deepEqual(thunderCounted(p, "2026-12-08", "am_pm"), []);
  assert.deepEqual(thunderCounted(p, "2030-01-01", "am_pm"), []);
  assert.deepEqual(thunderCounted(null, "2026-12-09", "am_pm"), []);
  const both = { days: [{ date: "d", slots: { AM: { thundery: true }, PM: { thundery: true } } }] };
  assert.deepEqual(thunderCounted(both, "d", "am_pm"), ["the morning", "the afternoon"]);
});

test("the invitation link carries everything needed to open the same expedition, with the level the route needs", () => {
  const link = inviteLinkFor("https://www.watersportskaki.sg/app/", { activity: "kayak", spot: "pasir-ris-beach-carpark-e", level: "star_2", route: "pulau-ubin-via-pulau-ketam", startH: 10.5, dayIso: "2026-12-13" });
  const u = new URL(link);
  assert.equal(`${u.origin}${u.pathname}`, "https://www.watersportskaki.sg/app/");
  assert.deepEqual(Object.fromEntries(u.searchParams), { activity: "kayak", spot: "pasir-ris-beach-carpark-e", level: "star_2", trip: "expedition", route: "pulau-ubin-via-pulau-ketam", start: "10.5", day: "2026-12-13" });
  assert.equal(new URL(inviteLinkFor("https://x.test/app/", { activity: "a b", spot: "s&t", level: "l", route: "r", startH: 10, dayIso: "d" })).searchParams.get("activity"), "a b");
});

test("the invitation names the route, the place, the day, the start, the group size and the level, and says so when thunder is forecast", () => {
  const base = { routeName: "Pulau Ubin via Pulau Ketam", spotName: "Pasir Ris Beach (Carpark E)", dayShort: "Sun 13 Dec", startH: 10, minPaddlers: 3, levelLabel: "2 Star", thundery: false, link: "https://x.test/app/?a=1" };
  assert.equal(inviteText(base), "Kayak expedition: Pulau Ubin via Pulau Ketam, from Pasir Ris Beach (Carpark E). Sun 13 Dec, starting 10:00. We need at least 3 paddlers, 2 Star or above. Who's keen? https://x.test/app/?a=1");
  assert.match(inviteText({ ...base, thundery: true }), /We need at least 3 paddlers, 2 Star or above\. Thundery showers are forecast, so check before you commit\. Who's keen\?/);
  assert.match(inviteText({ ...base, startH: 12.5 }), /starting 12:30/);
  assert.doesNotMatch(inviteText(base), /\bkn\b|\bm\b high|wind|tide/i);
});

// ================= the plan card: the map, the legs and the session =================
const FAKE_SVG_EL = FakeEl;
function withSvg(fn) {
  const before = globalThis.document;
  globalThis.document = { ...before, createElementNS: (_ns, t) => new FAKE_SVG_EL(t) };
  try { return fn(); } finally { globalThis.document = before; }
}

test("the plan card shows the legs after the wind forecast, from the forecast direction, and the map where the page can draw it", () => {
  const d = (over) => draw({ route: ROUTE_LEGS, ...over }).host;
  const noSvg = textOf(d());
  assert.match(noSvg, /Forecast wind on the route/);
  assert.doesNotMatch(noSvg, /Route, with the forecast wind/);
  const withMap = withSvg(() => draw({ route: { ...ROUTE_LEGS, slug: "pulau-ubin-via-pulau-ketam" } }).host);
  const t = textOf(withMap);
  assert.match(t, /Route, with the forecast wind/);
  assert.match(t, /Wind forecast from NNE \(23\u00b0\) \u00b7 2\.7\u20138\.1 kn/);
  assert.match(t, /Details Wind Blowing Toward SSW \(203\u00b0\) Source One island-wide forecast for the day, not measured\. Its direction is coarse \(16 compass points\)/);
  assert.match(t, /Map Use Approximate, not for navigation Sources Coast \u00a9 OpenStreetMap contributors/);
  assert.doesNotMatch(t, /not to scale/);
  assert.match(t, /Route pending operator verification/);
  assert.doesNotMatch(t, /At the launch/);                                          // the launch tag belongs to the live reading only
  assert.ok(t.indexOf("Wind forecast") < t.indexOf("Route, with the forecast wind") && t.indexOf("Route, with the forecast wind") < t.indexOf("Forecast wind on the route") && t.indexOf("Forecast wind on the route") < t.indexOf("Tide during your window"));
  assert.match(t, /Hardest leg: B \u2192 C \(Island sector\), into a headwind of about 2\u20136 kn\./);
  assert.match(t, /On the route Not measured: every leg uses the same reading\. Leg headings are approximate until the route is verified/);
  assert.ok(t.indexOf("Each leg") < t.indexOf("Details"), "the small print comes last");
  assert.match(t, /Each leg/);
});

test("a Pasir Ris route is drawn north up on the real coast, whatever its sea bearing", () => {
  const pointsOf = (host) => all(host, (x) => x.tag === "polygon")[1].attrs.points;
  const plain = withSvg(() => draw({ route: { ...ROUTE_LEGS, slug: "pulau-ubin-via-pulau-ketam" } }).host);
  const withBearing = withSvg(() => draw({ route: { ...ROUTE_LEGS, slug: "pulau-ubin-via-pulau-ketam", sea_bearing_deg: 42 } }).host);
  assert.equal(pointsOf(plain), pointsOf(withBearing));
});

test("a route with no legs shows no legs card, and a route with no picture shows no map, and neither shows an empty box", () => {
  const t = textOf(draw({ route: ROUTE }).host);
  assert.doesNotMatch(t, /on the route|Hardest leg|Route, with the forecast wind/);
  const odd = withSvg(() => textOf(draw({ route: { ...ROUTE_LEGS, slug: "some-other-route" } }).host));
  assert.match(odd, /Forecast wind on the route/);
  assert.doesNotMatch(odd, /Route, with the forecast wind/);
});

test("a day whose wind has no direction shows neither the map nor the legs", () => {
  const p = payload();
  delete p.days[0].wind.from_deg;
  const t = withSvg(() => textOf(draw({ payload: p, route: ROUTE_LEGS }).host));
  assert.doesNotMatch(t, /Route, with the forecast wind|on the route|Hardest leg/);
  assert.match(t, /From NNE/);                       // the wind forecast card itself is unchanged
});

test("the tide line names the place from the spot's name", () => {
  assert.match(textOf(draw({ spotName: "Changi Beach (Carpark 2)" }).host), /Tide: NEA reference station, not Changi\./);
  assert.match(textOf(draw({ spotName: undefined }).host), /not your launch\./);
});

const SESSION = { open: false, message: "Kayak expedition: test. Who's keen? https://x.test/app/?a=1", shareUrl: "https://wa.me/?text=abc", thundery: false };
const sessionBox = (host) => byClass(host, "wsk-ex-session")[0];

test("every day gets a Create a session box, including a day that is Not suitable, closed until it is opened", () => {
  for (const dayIdx of [0, 1, 2, 3]) {
    const { host } = draw({ dayIdx, session: SESSION });
    assert.ok(sessionBox(host), `day ${dayIdx}`);
    assert.equal(sessionBox(host).attrs["aria-expanded"], "false");
    assert.equal(byClass(host, "wsk-ex-panel").length, 0);
  }
  assert.match(textOf(draw({ dayIdx: 2, session: SESSION }).host), /Not suitable/);       // the box is there on a Not suitable day
  assert.equal(sessionBox(draw().host), undefined);                                       // and only when the page offers one
});

test("the box is there while the forecast loads, when it fails, and on a day with no forecast", () => {
  for (const over of [{ status: "loading", payload: null }, { status: "error", payload: null }, { dayIdx: 4 }]) assert.ok(sessionBox(draw({ ...over, session: SESSION }).host), JSON.stringify(Object.keys(over)));
});

test("opened, it shows the day and start, the preview, the message, the share link and the copy button, and no time picker", () => {
  const { host } = draw({ dayIdx: 1, session: { ...SESSION, open: true } });
  const t = textOf(host);
  assert.equal(sessionBox(host).attrs["aria-expanded"], "true");
  assert.match(t, /Create a session \u00b7 Wed, 9 Dec/);
  assert.match(t, /Starting 10:00 ?, estimated return 15:00 \(a 5-hour window, your group's pace decides\)\./);
  assert.match(t, /To change the time, move the block above\./);
  assert.match(t, /Kayak expedition: test\. Who's keen\?/);
  assert.match(t, /watersportskaki\.sg/);
  assert.match(t, /WSK doesn't book sessions or keep a list of who joins\. The message has no wind or tide numbers, because they change\. Each paddler books their own rental, and operator times vary\./);
  const share = byClass(host, "wsk-ex-share")[0];
  assert.deepEqual([share.attrs.href, share.attrs.target, share.attrs.rel], ["https://wa.me/?text=abc", "_blank", "noopener"]);
  assert.equal(byClass(host, "wsk-ex-copy")[0].textContent, "Copy message");
  assert.doesNotMatch(t, /Register your interest|Prefer to be matched|Morning|Afternoon|\bBoth\b/);
});

test("the thunder warning shows only when the invitation says thunder is forecast", () => {
  assert.equal(byClass(draw({ session: { ...SESSION, open: true, thundery: true } }).host, "wsk-ex-warn").some((w) => /Thundery showers are forecast for this day\. The message says so\./.test(w.textContent)), true);
  assert.equal(byClass(draw({ session: { ...SESSION, open: true, thundery: false } }).host, "wsk-ex-warn").some((w) => /The message says so/.test(w.textContent)), false);
});

test("the box, the share link and the copy button tell the page, and the copy button says how it went", async () => {
  const seen = [];
  const timers = [];
  const realSetTimeout = globalThis.setTimeout;
  globalThis.setTimeout = (fn) => { timers.push(fn); return 0; };
  try {
    for (const [ok, label] of [[true, "Copied"], [false, "Couldn't copy"]]) {
      const { host } = draw({ session: { ...SESSION, open: true } }, { onSession: () => seen.push("session"), onShare: () => seen.push("share"), onCopy: async () => ok });
      sessionBox(host).fire("click");
      byClass(host, "wsk-ex-share")[0].fire("click");
      const copy = byClass(host, "wsk-ex-copy")[0];
      copy.fire("click");
      await new Promise((r) => realSetTimeout(r, 0));
      assert.equal(copy.textContent, label);
      timers.forEach((t) => t());
      assert.equal(copy.textContent, "Copy message");
    }
  } finally { globalThis.setTimeout = realSetTimeout; }
  assert.deepEqual(seen, ["session", "share", "session", "share"]);
});

test("a page that cannot copy gets 'Couldn't copy', not a failure", async () => {
  const realSetTimeout = globalThis.setTimeout;
  globalThis.setTimeout = () => 0;
  try {
    const { host } = draw({ session: { ...SESSION, open: true } }, {});
    const copy = byClass(host, "wsk-ex-copy")[0];
    copy.fire("click");
    await new Promise((r) => realSetTimeout(r, 0));
    assert.equal(copy.textContent, "Couldn't copy");
  } finally { globalThis.setTimeout = realSetTimeout; }
});

test("the invitation's text and link are set as text and attributes, never as markup", () => {
  const evil = { ...SESSION, open: true, message: "<img src=x onerror=alert(1)> hello", shareUrl: "https://wa.me/?text=%3Cb%3E" };
  const { host } = draw({ session: evil });
  assert.equal(all(host, (x) => "innerHTML" in x).length, 0);
  assert.match(textOf(host), /<img src=x onerror=alert\(1\)> hello/);
});

// ================= Right now =================
function nowHosts() { const before = new FakeEl("section"), after = new FakeEl("section"); before.hidden = true; after.hidden = true; return { before, after, view: createExpeditionNowView(before, after) }; }
const shown = (h) => !h.hidden && h.attrs.style !== "display:none";
const LIVE = { fromDeg: 120, low: 1.9, high: 3.6, stale: false };

test("Right now shows the route with the measured wind and the wind on the route, then the tide note and the conditions not assessed", () => {
  const { before, after, view } = nowHosts();
  const wind = { fromDeg: 120, knots: 2.5, low: 1.9, high: 3.6, stale: false, directionStation: "Jalan Noordin (Pulau Ubin)", stationCount: 3 };
  withSvg(() => view.update({ route: { ...ROUTE_LEGS }, wind, spotName: "Pasir Ris Beach (Carpark E)", launchTag: "At the launch (A): Onshore (draft)" }));
  assert.ok(shown(before) && shown(after));
  const b = textOf(before), a = textOf(after);
  assert.match(b, /Route, with the wind now/);
  assert.match(b, /Wind from ESE \(120\u00b0\) \u00b7 1\.9\u20133\.6 kn/);
  assert.match(b, /At the launch \(A\): Onshore \(draft\)/);
  assert.match(b, /Details Wind Blowing Toward WNW \(300\u00b0\) Direction Jalan Noordin \(Pulau Ubin\) Speed 3 nearby stations On the route Not measured: every leg uses the same reading\. Leg headings are approximate until the route is verified/);
  assert.match(b, /Map Use Approximate, not for navigation Sources Coast \u00a9 OpenStreetMap contributors/);
  assert.match(b, /Route pending operator verification/);
  assert.doesNotMatch(b, /Measured wind at the nearest station/);
  assert.match(b, /Wind on the route/);
  assert.match(b, /Light wind \(under 5 kn\), so no leg stands out\./);
  assert.doesNotMatch(b, /Each leg|Tailwind|Headwind|Crosswind/);              // in light wind there are no figures to read
  assert.match(a, /Tide: NEA reference station, not Pasir Ris\. Timing and height can differ there\. Tidal current not included\./);
  assert.match(a, /Wave height Not assessed/);
  assert.match(a, /Tidal current Not assessed/);
  assert.match(a, /Gusts, waves and currents not included/);
});

test("the launch tag is only shown when the page gives one", () => {
  const { before, view } = nowHosts();
  withSvg(() => view.update({ route: ROUTE_LEGS, wind: LIVE, spotName: "x", launchTag: null }));
  assert.doesNotMatch(textOf(before), /At the launch/);
  assert.equal(byClass(before, "wsk-ex-pill").length, 0);
});

test("a calm live reading draws the picture without arrows or a legs card, and says why", () => {
  const { before, view } = nowHosts();
  withSvg(() => view.update({ route: { ...ROUTE_LEGS, slug: "pulau-ubin-via-pulau-ketam" }, wind: { ...LIVE, knots: 0.6, low: 0.6, high: 0.6 }, spotName: "x" }));
  const b = textOf(before);
  assert.match(b, /Calm, so no arrows/);
  assert.doesNotMatch(b, /Wind against each leg/);
  assert.equal(all(before, (x) => x.attrs && x.attrs["vector-effect"] === "non-scaling-stroke").length, 0);
});

test("the first card in each Right now place has no band above it", () => {
  const rules = EXPEDITION_CSS.split("\n");
  for (const scope of ["#expedition-now", "#expedition-now-end"]) assert.ok(rules.some((r) => r.startsWith(`${scope} > .wsk-ex-sec:first-child{`) && /border-top:none/.test(r)), scope);
});

test("a live reading from one station draws the map caption and the legs with single numbers", () => {
  const { before, view } = nowHosts();
  withSvg(() => view.update({ route: ROUTE_LEGS, wind: { fromDeg: 83, knots: 7.2, low: 7.2, high: 7.2, stale: false, directionStation: "Jalan Noordin (Pulau Ubin)", stationCount: 1 }, spotName: "Pasir Ris Beach (Carpark E)" }));
  const b = textOf(before);
  assert.match(b, /Wind from E \(83\u00b0\) \u00b7 7\.2 kn/);
  assert.doesNotMatch(b, /7\.2\u20137\.2/);
  assert.match(b, /Hardest leg: B \u2192 C \(Island sector\), into a headwind of about 7 kn\./);
  assert.match(b, /Tailwind about 7 kn/);
  assert.doesNotMatch(b, /\u2013/);
});

test("a stale reading, or one with no direction or no speed, gives a plain line and no map or legs", () => {
  for (const wind of [{ ...LIVE, stale: true }, { ...LIVE, fromDeg: null }, { ...LIVE, low: null }, { ...LIVE, high: null }, null]) {
    const { before, view } = nowHosts();
    withSvg(() => view.update({ route: ROUTE_LEGS, wind, spotName: "x" }));
    const b = textOf(before);
    assert.match(b, /appear when there is a current wind reading with a direction/, JSON.stringify(wind));
    assert.doesNotMatch(b, /Wind against each leg|Route, with the wind now/);
  }
});

test("emptying the view hides both places, and showing it again brings them back", () => {
  const { before, after, view } = nowHosts();
  view.update({ route: ROUTE_LEGS, wind: LIVE, spotName: "Pasir Ris Beach" });
  assert.ok(shown(before) && shown(after));
  view.update(null);
  assert.ok(!shown(before) && !shown(after) && before.children.length === 0 && after.children.length === 0);
  view.update({ route: ROUTE_LEGS, wind: LIVE, spotName: "Pasir Ris Beach" });
  assert.ok(shown(before) && shown(after));
  view.clear();
  assert.ok(!shown(before) && !shown(after));
});

test("a page without the new places in index.html is left alone", () => {
  const view = createExpeditionNowView(null, null);
  view.update({ route: ROUTE_LEGS, wind: LIVE });
  view.clear();
});

test("a route with no picture and no legs still gets the tide note and the conditions, and the first place stays hidden when empty", () => {
  const { before, after, view } = nowHosts();
  view.update({ route: ROUTE, wind: LIVE, spotName: "Pasir Ris Beach" });
  assert.ok(!shown(before));
  assert.ok(shown(after));
  assert.match(textOf(after), /Wave height Not assessed/);
});

// ================= the operator's note for expedition groups =================
test("an operator note is shown under Before you go, after who can join, and only when the settings carry one", () => {
  const NOTE = "Renting for an expedition: the outlet may not rent to a group it isn't confident in. Contact them first.";
  const t = textOf(draw({ settings: { ...SETTINGS, operator_note: NOTE } }).host);
  assert.ok(t.includes(NOTE));
  assert.ok(t.indexOf("Before you go") < t.indexOf("Needs 2 Star or above") && t.indexOf("Needs 2 Star or above") < t.indexOf(NOTE));
  const warn = all(draw({ settings: { ...SETTINGS, operator_note: NOTE } }).host, (x) => x.className === "wsk-ex-warn");
  assert.ok(warn.some((x) => textOf(x).includes(NOTE)));
  for (const none of [undefined, "", "   ", 42, null]) {
    const host = draw({ settings: { ...SETTINGS, operator_note: none } }).host;
    assert.ok(!textOf(host).includes(NOTE), String(none));
  }
});

// ================= the rental note for every expedition =================
test("every expedition shows the rental note under Before you go, after who can join, naming no operator", async () => {
  const { EXPEDITION_RENTAL_NOTE } = await import("../expedition.js");
  for (const over of [{}, { spotName: "Sembawang (Jalan Mempurong)", minLevelLabel: "3 Star+" }]) {
    const host = draw(over).host;
    const t = textOf(host);
    assert.ok(t.includes(EXPEDITION_RENTAL_NOTE), JSON.stringify(over));
    assert.ok(t.indexOf("Before you go") < t.indexOf("or above, and at least") && t.indexOf("or above, and at least") < t.indexOf("Renting for an expedition"));
    assert.deepEqual(byClass(host, "wsk-ex-rental").map((x) => x.textContent), [EXPEDITION_RENTAL_NOTE]);
  }
  for (const text of ["who is leading", "most experienced", "certification", "where it was obtained"]) assert.ok(EXPEDITION_RENTAL_NOTE.includes(text), text);
  assert.doesNotMatch(EXPEDITION_RENTAL_NOTE, /PAssion|Sembawang|Pasir Ris/i);
});

test("a location's own operator note comes after the general one", async () => {
  const { EXPEDITION_RENTAL_NOTE } = await import("../expedition.js");
  const extra = "Bookings for groups of six or more close two days ahead.";
  const t = textOf(draw({ settings: { ...SETTINGS, operator_note: extra } }).host);
  assert.ok(t.indexOf(EXPEDITION_RENTAL_NOTE) < t.indexOf(extra));
});
