import test from "node:test";
import assert from "node:assert/strict";
import { applyFilters, badgeText, byDay, cardWords, peekWords, renderDiscover, renderPeek, sportsIn } from "../discover.js";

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
