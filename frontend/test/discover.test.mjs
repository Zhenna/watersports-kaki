import test from "node:test";
import assert from "node:assert/strict";
import { applyFilters, badgeText, byDay, cardWords, goodWindows, ideaCountText, openToLine, trySports, peekWords, renderDiscover, renderPeek, sportsIn, windText } from "../discover.js";

function node(tag) {
  const n = { tag, children: [], attrs: {}, listeners: {}, style: {}, className: "", _t: "", hidden: false };
  Object.defineProperty(n, "textContent", { get: () => n._t + n.children.map((c) => c.textContent).join(""), set: (v) => { n._t = v ?? ""; n.children = []; } });
  n.setAttribute = (k, v) => { n.attrs[k] = String(v); };
  n.appendChild = (c) => { n.children.push(c); return c; };
  n.replaceChildren = (...cs) => { n.children = [...cs]; };
  n.addEventListener = (t, f) => { (n.listeners[t] ||= []).push(f); };
  n.click = () => (n.listeners.click || []).forEach((f) => f({}));
  return n;
}
const find = (n, pred, out = []) => { if (pred(n)) out.push(n); n.children.forEach((c) => find(c, pred, out)); return out; };
const doc = () => { const head = node("head"); return { head, createElement: node, getElementById: (id) => find(head, (x) => x.id === id)[0] || null }; };
const button = (n, label) => find(n, (x) => x.tag === "button" && x.textContent === label)[0];

const G = (over) => ({ code: "KAYAK-0102-1000-NBV", start: "2027-01-02T10:00:00", end: "2027-01-02T12:00:00", sport: "kayak", spot: "pasir-ris-beach-carpark-e",
  spot_name: "Pasir Ris Beach (Carpark E)", kind: "recreational", route: null, route_name: null, level_required: null, level_name: null, women_only: false,
  joined: 3, maximum: 5, minimum: 2, started_by: "Zhenna L.", status: "gathering", open_to_new: true, ...over });
const GROUPS = [
  G(),
  G({ code: "KAYAK-0103-0800-ABC", start: "2027-01-03T08:00:00", end: "2027-01-03T13:00:00", kind: "expedition", route_name: "Pulau Ubin", level_required: "star_2", level_name: "2 Star", joined: 4, maximum: 8, started_by: "Hafiz R." }),
  G({ code: "KAYAK-0105-1800-DEF", start: "2027-01-05T18:00:00", end: "2027-01-05T20:00:00", spot: "marina", spot_name: "Marina Reservoir", women_only: true, joined: 2 }),
];

test("the words on each card", () => {
  assert.deepEqual(cardWords(GROUPS[0]), { emoji: "\ud83d\udef6", title: "10:00am\u201312:00pm \u00b7 Pasir Ris Beach", sub: "Kayak \u00b7 recreational \u00b7 started by Zhenna L.",
    tags: [["lv", "ALL LEVELS"]], joined: "3 of 5 joined", fill: 0.6 });
  const ex = cardWords(GROUPS[1]);
  assert.equal(ex.title, "8:00am\u20131:00pm \u00b7 Pasir Ris Beach \u2192 Pulau Ubin");
  assert.deepEqual(ex.tags, [["ex", "2 STAR OR ABOVE"]]);
  assert.deepEqual(cardWords(GROUPS[2]).tags, [["wo", "WOMEN ONLY"], ["lv", "ALL LEVELS"]]);
});

test("filters, days, sports, the badge and Conditions' link", () => {
  assert.deepEqual(applyFilters(GROUPS, { beginner: true }).map((g) => g.code), [GROUPS[0].code, GROUPS[2].code]);
  assert.deepEqual(applyFilters(GROUPS, { when: "weekday" }).map((g) => g.code), [GROUPS[2].code]);
  assert.deepEqual(applyFilters(GROUPS, { when: "weekend", sport: "kayak" }).length, 2);
  assert.deepEqual(byDay(GROUPS).map((d) => d.title), ["Sat 2 Jan", "Sun 3 Jan", "Tue 5 Jan"]);
  assert.deepEqual(sportsIn(GROUPS), ["kayak"]);
  assert.equal(badgeText(GROUPS), "3 groups");
  assert.equal(badgeText([GROUPS[0]]), "1 group");
  assert.equal(badgeText([]), "");
  assert.deepEqual(peekWords(GROUPS, "kayak", "pasir-ris-beach-carpark-e", "Pasir Ris Beach (Carpark E)"),
    { emoji: "\ud83d\udef6", title: "2 groups at Pasir Ris Beach this week", sub: "Next: Sat 2 Jan, 10:00am \u00b7 3 of 5 joined" });
  assert.equal(peekWords(GROUPS, "kayak", "jurong", "Jurong"), null);
});

test("Discover draws groups by day; tapping opens; filters and Start a group call back", () => {
  const d = doc(), host = node("section");
  const opened = [], filters = [];
  let starts = 0;
  renderDiscover(host, { status: "ok", groups: GROUPS, filters: {} }, { onOpen: (c) => opened.push(c), onStart: () => { starts += 1; }, onFilters: (f) => filters.push(f) }, { doc: d });
  const t = host.textContent;
  assert.match(t, /Groups anyone can join in the next 7 days/);
  assert.match(t, /Groups you can joinStart a groupSat 2 Jan.*10:00am\u201312:00pm \u00b7 Pasir Ris Beach/);
  assert.match(t, /Tue 5 Jan.*WOMEN ONLY/);
  assert.equal(button(host, "All sports"), undefined, "one sport: no sport chips");
  find(host, (x) => x.className === "wsk-dc-card")[1].click();
  assert.deepEqual(opened, [GROUPS[1].code]);
  button(host, "Weekend").click();
  assert.deepEqual(filters, [{ when: "weekend" }]);
  button(host, "Start a group").click();
  assert.equal(starts, 1);
});

test("empty and no-match states", () => {
  const d = doc(), host = node("section");
  const seen = [];
  renderDiscover(host, { status: "ok", groups: [], filters: {} }, { onOpen() {}, onStart() {}, onFilters() {} }, { doc: d });
  assert.match(host.textContent, /No groups this week yet\. Start one, and people open to it hear about it at 6pm\./);
  renderDiscover(host, { status: "ok", groups: GROUPS, filters: { when: "weekday", beginner: true, sport: "sailing" } }, { onOpen() {}, onStart() {}, onFilters: (f) => seen.push(f) }, { doc: d });
  assert.match(host.textContent, /No groups match these filters\./);
  button(host, "Show all groups").click();
  assert.deepEqual(seen, [{}]);
});

test("Conditions' link shows only when the spot has groups", () => {
  const d = doc(), host = node("section");
  let seen = 0;
  renderPeek(host, peekWords(GROUPS, "kayak", "pasir-ris-beach-carpark-e", "Pasir Ris Beach (Carpark E)"), () => { seen += 1; }, { doc: d });
  assert.equal(host.hidden, false);
  assert.match(host.textContent, /2 groups at Pasir Ris Beach this weekNext: Sat 2 Jan, 10:00am \u00b7 3 of 5 joinedSee \u203a/);
  host.children[0].click();
  assert.equal(seen, 1);
  renderPeek(host, null, () => {}, { doc: d });
  assert.equal(host.hidden, true);
});


// ---- Good days to go
const day = (date, am, pm, extra = {}) => ({ date, weather: "Partly Cloudy (Day)", wind: { kmh_low: 9.3, kmh_high: 18.5 },
  slots: { AM: { text: "Fair (Day)" }, PM: { text: "Thundery Showers" } }, rating: { slots: { AM: { band: am }, PM: { band: pm } } }, ...extra });
const FC = [
  { spot: { slug: "pr", name: "Pasir Ris Beach (Carpark E)" }, payload: { days: [day("2027-01-01", "good", "good"), day("2027-01-02", "good", "marginal")] } },
  { spot: { slug: "jl", name: "Jurong Lake Gardens" }, payload: { days: [day("2027-01-01", "not_suitable", "marginal"), day("2027-01-03", "good", "good",
    { slots: { AM: { text: "Fair", wind: { knots_low: 3.2, knots_high: 4.6 } }, PM: { text: "Fair" } } })] } },
  { spot: { slug: "bd", name: "Bedok Reservoir" }, payload: { days: [day("2027-01-02", "marginal", "marginal")] } },
  { spot: { slug: "mr", name: "Marina Reservoir" }, payload: { days: [day("2027-01-04", null, "good")] } },
];

test("good windows: Good only, soonest first, one per spot, at most 3, nothing already over", () => {
  const w = goodWindows(FC, "2027-01-01T12:30:00");                     // today's morning is over
  assert.deepEqual(w.map((x) => [x.spot, x.date, x.slot]), [["pr", "2027-01-01", "PM"], ["jl", "2027-01-03", "AM"], ["mr", "2027-01-04", "PM"]]);
  assert.equal(w[0].when, "Fri 1 Jan, afternoon");
  assert.equal(w[0].wind, "5\u201310 knots");
  assert.equal(w[1].wind, "3\u20135 knots");                              // the model's wind for the slot
  assert.equal(w[1].weather, "Fair");
  assert.equal(goodWindows(FC, "2027-01-01T08:00:00")[0].slot, "AM");
  assert.equal(windText({}, "AM"), null);
});

test("people open to it, from 3 and by weekend or weekday", () => {
  const counts = { spots: { pr: { weekend: { am: 5, pm: 0 }, weekday: { am: 0, pm: 3 } } } };
  assert.equal(openToLine(counts, { spot: "pr", date: "2027-01-02", slot: "AM" }, "Kayaking"), "5 people are open to kayaking here on weekends");
  assert.equal(openToLine(counts, { spot: "pr", date: "2027-01-01", slot: "PM" }, "Kayaking"), "3 people are open to kayaking here on weekdays");
  assert.equal(openToLine(counts, { spot: "pr", date: "2027-01-02", slot: "PM" }, "Kayaking"), null);
  assert.equal(openToLine(null, { spot: "pr", date: "2027-01-02", slot: "AM" }), null);
});

test("Good days to go on Discover: the cards, Start a group here, See conditions, Change", () => {
  const d = doc(), host = node("section");
  const calls = [];
  const items = goodWindows(FC, "2027-01-01T12:30:00");
  const h = { onOpen() {}, onStart() {}, onFilters() {}, onChangeActivity: () => calls.push("change"), onGoodStart: (w) => calls.push(["start", w.spot]),
    onGoodConditions: (w) => calls.push(["cond", w.spot]), onGoodOpenTo: (w) => calls.push(["open", w.spot]) };
  const good = { status: "ok", items, counts: { spots: { pr: { weekend: { am: 0, pm: 0 }, weekday: { am: 0, pm: 4 } } } }, forText: "Kayaking \u00b7 1 Star", levelLabel: "1 Star", sportNoun: "Kayaking", canStart: true };
  renderDiscover(host, { status: "ok", groups: [], filters: {}, good }, h, { doc: d });
  const t = host.textContent;
  assert.match(t, /Good days to goFor Kayaking \u00b7 1 Star, from Your activityChange/);
  assert.match(t, /Fri 1 Jan, afternoonGOOD FOR 1 STARPasir Ris Beach \u00b7 5\u201310 knots \u00b7 Thundery Showers4 people are open to kayaking here on weekdays/);
  assert.match(t, /Sun 3 Jan, morningGOOD FOR 1 STARJurong Lake Gardens \u00b7 3\u20135 knots \u00b7 FairBe the first to start one here/);
  find(host, (x) => x.tag === "button" && x.textContent === "Start a group here")[1].click();
  find(host, (x) => x.tag === "button" && x.textContent === "See conditions")[0].click();
  button(host, "Change").click();
  assert.deepEqual(calls, [["start", "jl"], ["cond", "pr"], "change"]);
  renderDiscover(host, { status: "ok", groups: [], filters: {}, good: { ...good, canStart: false } }, h, { doc: d });
  assert.ok(button(host, "I'm open to this"));
  renderDiscover(host, { status: "ok", groups: [], filters: {}, good: { ...good, items: [] } }, h, { doc: d });
  assert.match(host.textContent, /No good windows for Kayaking \u00b7 1 Star in the next few days/);
});


// ---- Try a sport, and What should we try next?
const IDEAS = [
  { slug: "efoil-taster", title: "eFoil taster", emoji: "E", sport: "efoil", place: null, when: null, group_size: 4, women_only: false, abroad: null, level_tag: "First-timers welcome", count: 0, mine: false, groups_open: false },
  { slug: "surf-desaru", title: "Surf trip to Desaru", emoji: "S", sport: "surf", place: null, when: "A weekend", group_size: 4, women_only: true, abroad: "Malaysia", level_tag: null, count: 6, mine: true, groups_open: false },
  { slug: "paddle-clean-up", title: "Paddle and beach clean-up", emoji: "K", sport: "kayak", place: "Pasir Ris", when: null, group_size: null, women_only: false, abroad: null, level_tag: "All levels", count: 3, mine: false, groups_open: true },
];

test("Try a sport: only the catalog's sports, with this week's groups; the ideas' counts", () => {
  const t = trySports([{ slug: "kayak", name: "Kayaking" }, { slug: "rowing", name: "Rowing" }, { slug: "sailing", name: "Sailing" }], GROUPS);
  assert.deepEqual(t.map((x) => [x.slug, x.groups]), [["kayak", 3], ["sailing", 0]]);
  assert.equal(t[0].beginners, "Yes, all levels");
  assert.equal(ideaCountText(IDEAS[0]), "Be one of the first");
  assert.equal(ideaCountText({ ...IDEAS[0], mine: true }), "You're one of the first");
  assert.equal(ideaCountText(IDEAS[1]), "6 would go \u00b7 enough for a group");
  assert.equal(ideaCountText({ count: 3, group_size: 4 }), "3 would go \u00b7 1 more for a group");
  assert.equal(ideaCountText(IDEAS[2]), "3 would go");
  assert.equal(ideaCountText({ count: 6, group_size: 4, starters: 2 }), "6 would go \u00b7 enough for a group \u00b7 2 would start it");
  assert.equal(ideaCountText({ count: 0, starters: 1 }), "Be one of the first \u00b7 1 would start it");
});

test("the ideas on Discover: I'd go, You'd go, I'll organise this, Suggest an idea", () => {
  const d = doc(), host = node("section");
  const calls = [];
  const h = { onOpen() {}, onStart() {}, onFilters() {}, onTry: (x) => calls.push(["try", x.slug]), onIdeaToggle: (i) => calls.push(["toggle", i.slug]),
    onIdeaOrganise: (i) => calls.push(["organise", i.slug]), onIdeaStart: (i) => calls.push(["start", i.slug]), onSuggest: () => calls.push("suggest") };
  renderDiscover(host, { status: "ok", groups: [], filters: {}, tries: trySports([{ slug: "kayak", name: "Kayaking" }], []), ideas: { status: "ok", items: IDEAS } }, h, { doc: d });
  const t = host.textContent;
  assert.match(t, /Try a sportNew to watersports\? Start here\..*KayakingThe easiest start.*BeginnersYes, all levelsBest inLight windGroups this weekNone yetCheck the conditions/);
  assert.match(t, /You rent from an operator at the spot and pay them directly\./);
  assert.match(t, /What should we try next\?/);
  assert.match(t, /eFoil tasterFIRST-TIMERS WELCOMEWhereTo be decidedWhenTo be decidedGroup4 peopleBe one of the firstI'd goI'd be willing to start it/);
  assert.match(t, /Surf trip to DesaruWOMEN ONLYMALAYSIAWhenA weekendGroup4 people6 would go \u00b7 enough for a group\u2713 You'd go/);
  assert.match(t, /Paddle and beach clean-upALL LEVELSWherePasir RisWhenTo be decidedGroupTo be decided3 would go/);
  button(host, "Check the conditions").click();
  button(host, "\u2713 You'd go").click();
  assert.equal(find(host, (x) => x.tag === "button" && x.textContent === "I'll organise this").length, 1, "only where groups are open (kayak)");
  button(host, "I'll organise this").click();
  find(host, (x) => x.tag === "button" && x.textContent === "I'd be willing to start it")[0].click();
  button(host, "+ Suggest an idea").click();
  assert.deepEqual(calls, [["try", "kayak"], ["toggle", "surf-desaru"], ["organise", "paddle-clean-up"], ["start", "efoil-taster"], "suggest"]);
});
