import test from "node:test";
import assert from "node:assert/strict";
import { loadDismissed, noticeRows, renderNotices, saveDismissed } from "../notices.js";

function node(tag) {
  const n = { tag, children: [], attrs: {}, listeners: {}, style: {}, className: "", _t: "", hidden: false, disabled: false };
  Object.defineProperty(n, "textContent", { get: () => n._t + n.children.map((c) => c.textContent).join(""), set: (v) => { n._t = v ?? ""; n.children = []; } });
  n.setAttribute = (k, v) => { n.attrs[k] = String(v); };
  n.appendChild = (c) => { n.children.push(c); return c; };
  n.replaceChildren = (...cs) => { n.children = [...cs]; };
  n.addEventListener = (t, f) => { (n.listeners[t] ||= []).push(f); };
  n.click = () => Promise.all((n.listeners.click || []).map((f) => f({})));
  return n;
}
const find = (n, pred, out = []) => { if (pred(n)) out.push(n); n.children.forEach((c) => find(c, pred, out)); return out; };
const doc = () => { const head = node("head"); return { head, createElement: node, getElementById: (id) => find(head, (x) => x.id === id)[0] || null }; };
const button = (n, label) => find(n, (x) => x.tag === "button" && x.textContent === label)[0];
const NAMES = { "pasir-ris-beach-carpark-e": "Pasir Ris", "east-coast": "East Coast" };
const opts = { spotName: (s) => NAMES[s] || s, nowIso: "2027-01-01T12:00:00" };

const GOING = { kind: "going", urgency: "action", code: "KAYAK-0102-1000-NBV", sport: "kayak", spot: "pasir-ris-beach-carpark-e",
  start: "2027-01-02T10:00:00", due: "2027-01-02T07:00:00", schedule_version: 1 };
const PLAN = { kind: "plan", urgency: "action", code: "SUP-0110-0900-ABC", sport: "sup", spot: "east-coast",
  start: "2027-01-10T09:00:00", due: "2027-01-09T09:00:00", opens: "2027-01-09T09:00:00" };
const REQ = { kind: "request", urgency: "action", code: "KAYAK-0102-1000-NBV", sport: "kayak", spot: "pasir-ris-beach-carpark-e",
  start: "2027-01-02T10:00:00", member: "u-ravi", name: "Ravi K.", invited_by: "Mei T." };
const HERE = { kind: "here", urgency: "action", code: "KAYAK-0101-1400-XYZ", sport: "kayak", spot: "pasir-ris-beach-carpark-e",
  start: "2027-01-01T14:00:00", meet_at: "Carpark E", meet_time: "13:45" };
const MOVED = { kind: "moved", urgency: "alert", code: "WINDSURF-0103-1600-Q9H", sport: "windsurf", spot: "east-coast",
  start: "2027-01-03T16:00:00", key: "moved:WINDSURF-0103-1600-Q9H" };
const CANC = { kind: "cancelled", urgency: "alert", code: "SUP-0116-0900-B3T", sport: "sup", spot: "east-coast",
  start: "2027-01-16T09:00:00", key: "cancelled:SUP-0116-0900-B3T" };
const DIDNT = { ...CANC, kind: "didnt_form", key: "didnt_form:SUP-0116-0900-B3T" };

test("the words for each kind", () => {
  const rows = noticeRows([GOING, PLAN, REQ, HERE, MOVED, CANC, DIDNT], opts);
  assert.deepEqual(rows.map((r) => r.title), ["Are you going?", "Post the day plan", "Ravi K. asked to join", "At Pasir Ris? Tap I'm here",
    "Moved to Sun 3 Jan, 4:00pm", "Cancelled: Sat 16 Jan SUP", "Not going ahead: Sat 16 Jan SUP"]);
  assert.deepEqual(rows[0].lines, ["Kayak \u00b7 Pasir Ris \u00b7 Sat 2 Jan, 10:00am"]);
  assert.equal(rows[0].due, "Answer by Sat 7:00am.");
  assert.deepEqual(rows[1].lines[1], "Answers open Sat 9:00am. Post the operator and meet-up before then.");
  assert.deepEqual(rows[2].lines, ["Invited by Mei T. \u00b7 Kayak \u00b7 Pasir Ris \u00b7 Sat 2 Jan, 10:00am"]);
  assert.deepEqual(rows[3].lines, ["Kayak \u00b7 Pasir Ris \u00b7 today, 2:00pm", "Meet 1:45pm at Carpark E.",
    "Check in together to appear in each other's My kakis."]);
  assert.deepEqual(rows[4].lines, ["Windsurf \u00b7 East Coast. You're still in. Check you can make the new time."]);
  assert.deepEqual(rows.map((r) => r.dismiss), [false, false, false, false, true, true, true]);
  assert.deepEqual(rows[0].buttons.map((b) => b.do), [["act", GOING.code, "going", { seen_version: 1 }], ["act", GOING.code, "out", {}], ["open", GOING.code]]);
  assert.deepEqual(rows[2].buttons.map((b) => b.do[2]), ["approve", "decline"]);
  assert.deepEqual(rows[2].buttons[0].do[3], { member: "u-ravi" });
});

test("dismissed changes stay hidden; things to do can't be dismissed", () => {
  const rows = noticeRows([GOING, MOVED], { ...opts, dismissed: ["moved:WINDSURF-0103-1600-Q9H", "going:x"] });
  assert.deepEqual(rows.map((r) => r.title), ["Are you going?"]);
  const mem = { v: null, getItem: () => mem.v, setItem: (k, v) => { mem.v = v; } };
  saveDismissed(["a", "b"], mem);
  assert.deepEqual(loadDismissed(mem), ["a", "b"]);
  assert.deepEqual(loadDismissed({ getItem: () => "not json" }), []);
});

test("collapsed shows the first with N more; expanded shows all; nothing hides the banner", async () => {
  const d = doc(), host = node("section");
  const rows = noticeRows([GOING, PLAN, MOVED], opts);
  let toggled = 0;
  renderNotices(host, rows, { toggle: () => { toggled++; } }, { expanded: false }, { doc: d });
  assert.equal(host.hidden, false);
  assert.match(host.textContent, /^Notifications32 more \u25beAre you going\?/);
  assert.doesNotMatch(host.textContent, /Post the day plan/);
  await button(host, "2 more \u25be").click();
  assert.equal(toggled, 1);
  renderNotices(host, rows, {}, { expanded: true }, { doc: d });
  assert.match(host.textContent, /Show less \u25b4.*Post the day plan.*Moved to/);
  renderNotices(host, [], {}, {}, { doc: d });
  assert.equal(host.hidden, true);
});

test("answering from the banner calls the action, then refreshes; a refusal shows its reason", async () => {
  const d = doc(), host = node("section");
  const rows = noticeRows([GOING], opts);
  const calls = [];
  let done = 0;
  const state = { expanded: false };
  const h = { act: async (...a) => { calls.push(a); return { ok: false, json: { detail: "The group has moved: check the new time." } }; },
    done: () => { done++; }, open: (c) => calls.push(["open", c]) };
  renderNotices(host, rows, h, state, { doc: d });
  assert.match(host.textContent, /Answer by Sat 7:00am\. No answer counts as not going\..*Up for food after\? Tick it on the group page\./);
  await button(host, "I'm going").click();
  assert.deepEqual(calls[0], [GOING.code, "going", { seen_version: 1 }]);
  assert.equal(done, 1);
  renderNotices(host, rows, h, state, { doc: d });
  assert.match(host.textContent, /The group has moved: check the new time\./);
  await button(host, "Open \u203a").click();
  assert.deepEqual(calls[1], ["open", GOING.code]);
});

test("a change has a dismiss button", async () => {
  const d = doc(), host = node("section");
  const gone = [];
  renderNotices(host, noticeRows([CANC], opts), { dismiss: (k) => gone.push(k) }, {}, { doc: d });
  await find(host, (x) => x.tag === "button" && x.attrs["aria-label"] === "Dismiss")[0].click();
  assert.deepEqual(gone, ["cancelled:SUP-0116-0900-B3T"]);
});
