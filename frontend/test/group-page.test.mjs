import test from "node:test";
import assert from "node:assert/strict";
import { countLine, expectSteps, leaveAppWords, nextLine, openBlockedList, openGroupPage, openGroupPreview, openKakisList, openMyDetails, openOpenToList, openToLine, totalsLines, whatLine, yearProblem } from "../group-page.js";

// ---- a small fake page
function node(tag) {
  const n = { tag, children: [], attrs: {}, listeners: {}, style: {}, dataset: {}, className: "", _t: "", open: false, hidden: false, parent: null };
  Object.defineProperty(n, "textContent", { get: () => n._t + n.children.map((c) => c.textContent).join(""), set: (v) => { n._t = v ?? ""; n.children = []; } });
  Object.defineProperty(n, "innerHTML", { set() { throw new Error("innerHTML must not be used"); }, get() { throw new Error("innerHTML must not be used"); } });
  n.classList = { add: (c) => { if (!n.className.split(" ").includes(c)) n.className = `${n.className} ${c}`.trim(); } };
  n.setAttribute = (k, v) => { n.attrs[k] = String(v); };
  n.getAttribute = (k) => n.attrs[k] ?? null;
  n.appendChild = (c) => { n.children.push(c); c.parent = n; return c; };
  n.replaceChildren = (...cs) => { n.children = [...cs]; };
  n.remove = () => { if (n.parent) n.parent.children = n.parent.children.filter((c) => c !== n); };
  n.addEventListener = (t, f) => { (n.listeners[t] ||= []).push(f); };
  n.click = () => (n.listeners.click || []).forEach((f) => f({ target: n }));
  n.fire = (t) => (n.listeners[t] || []).forEach((f) => f({ target: n }));
  n.showModal = () => { n.open = true; };
  n.close = () => { n.open = false; };
  n.querySelector = (sel) => (sel === "small.wsk-gc" ? find(n, (x) => x !== n && x.tag === "small" && x.className === "wsk-gc")[0] || null : null);
  return n;
}
const find = (n, pred, out = []) => { if (pred(n)) out.push(n); n.children.forEach((c) => find(c, pred, out)); return out; };
const buttons = (n) => find(n, (x) => x.tag === "button");
const button = (n, label) => buttons(n).find((b) => b.textContent === label);
function page() {
  const head = node("head"), body = node("body");
  const doc = {
    createElement: node, createTextNode: (t) => { const x = node("#text"); x.textContent = t; return x; },
    head, body, getElementById: (id) => find(head, (n) => n.id === id)[0] || find(body, (n) => n.id === id)[0] || null,
  };
  return { doc, host: node("section") };
}
const tick = () => new Promise((r) => setTimeout(r, 0));


const LEVELS = [{ key: "no_cert", label: "No cert" }, { key: "star_1", label: "1 Star" }, { key: "star_2", label: "2 Star" }, { key: "star_3_plus", label: "3 Star+" }];
const ROUTES = [{ slug: "pulau-ubin-via-pulau-ketam", name: "Pulau Ubin via Pulau Ketam" }];
const base = (over = {}) => ({
  code: "KAYAK-0109-0800-K7P", status: "gathering", start: "2027-01-09T08:00:00", end: "2027-01-09T10:00:00", sport: "kayak",
  spot: "pasir-ris-beach-carpark-e", kind: "recreational", route: null, level_required: null, level_name: null, women_only: false,
  visibility: "public", joined: 3, going: 0, minimum: 2, maximum: 5, started_by: "Ann T.", confirm_opens: "2027-01-08T08:00:00",
  cutoff: "2027-01-09T05:00:00", registration_open: true, locked: false, equipment: "kayaks",
  operator_check: "Before the day, checks the operator is open, has enough kayaks for everyone, and lets each member pay for themselves. Please don't pay for others.",
  available: true, ...over });
const memberPage = (over = {}) => base({
  member: true, you: "joined", organiser_line: "", schedule_version: 1, checked_in: false,
  members: [{ name: "Ann T.", you: false, state: "joined", organiser: true, lead: false, sweep: false, checks_with_operator: false },
            { name: "Ben K.", you: false, state: "joined", organiser: false, lead: false, sweep: false, checks_with_operator: false },
            { name: "You", you: true, state: "joined", organiser: false, lead: false, sweep: false, checks_with_operator: false }],
  roles: { operator: null }, totals: { gender: { female: 2, male: 1, not_specified: 0 }, ages: { "30s": 2, "not specified": 1 }, levels: { "not specified": 3 }, up_for_food: 0 },
  actions: { going: false, out: false, leave: true, cancel: false, check_in: false, food: false, take_operator: true }, ...over });
const ctx = (over = {}) => ({ code: "KAYAK-0109-0800-K7P", token: null, sportName: "Kayak", spotName: () => "Pasir Ris Beach (Carpark E)",
  routes: ROUTES, levels: LEVELS, nowIso: () => "2027-01-06T10:00:00", ...over });

test("the lines under the time, for each stage", () => {
  assert.equal(whatLine(base(), { sportName: "Kayak", spotName: "Pasir Ris Beach (Carpark E)" }), "Kayak \u00b7 Pasir Ris Beach (Carpark E) \u00b7 Recreational");
  assert.equal(whatLine(base({ kind: "expedition", route: ROUTES[0].slug, level_name: "2 Star" }), { sportName: "Kayak", spotName: "Pasir Ris", routes: ROUTES }),
    "Kayak \u00b7 Pasir Ris \u00b7 Pulau Ubin via Pulau Ketam \u00b7 2 Star or above");
  assert.equal(countLine(base()), "3 of 5 joined \u00b7 goes ahead with 2 going \u00b7 started by Ann T.");
  assert.equal(countLine(base({ status: "confirming", going: 1, joined: 4, locked: true })), "1 going of 4 \u00b7 needs 2 \u00b7 closed to new people");
  assert.equal(countLine(base({ status: "formed", kind: "expedition", going: 4, minimum: 3 })), "4 going \u00b7 needs 3 and a Lead");
  assert.equal(nextLine(base(), "2027-01-06T10:00:00"), "Fri 8:00am: everyone is asked \"Are you going?\". Answer by Sat 5:00am.");
  assert.match(nextLine(base({ status: "didnt_form" }), "x"), /didn't go ahead/);
  assert.deepEqual(totalsLines({ levels: { "3 Star and above": 2, "2 Star": 2 }, gender: { female: 2, male: 1, not_specified: 1 }, ages: { "20s": 1, "30s": 2 } }),
    [["Level", "2 \u00d7 3 Star and above \u00b7 2 \u00d7 2 Star"], ["Gender", "2 female \u00b7 1 male \u00b7 1 not specified"], ["Age", "20s: 1 \u00b7 30s: 2"]]);
});

test("Not available shows nothing else", async () => {
  const { doc } = page();
  openGroupPage(ctx(), { api: async () => ({ ok: true, json: { code: "KAYAK-0109-0800-K7P", available: false } }), link: () => "" }, { doc });
  await tick();
  const d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /^Not available/);
  assert.deepEqual(buttons(d).map((b) => b.textContent), ["\u2715"]);
});

test("someone looking in sees the details and Join, never the members", async () => {
  const { doc } = page();
  const joins = [];
  openGroupPage(ctx({ token: "tok" }), { api: async (m, p) => { assert.equal(p, "/api/groups/KAYAK-0109-0800-K7P?t=tok"); return { ok: true, json: base({ actions: { join: true } }) }; },
    link: () => "", onJoin: (pg, t) => joins.push([pg.code, t]) }, { doc });
  await tick();
  const d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Sat 9 Jan \u00b7 8:00\u201310:00am/);
  assert.doesNotMatch(d.textContent, /Members|Roles/);
  button(d, "Join").click();
  assert.deepEqual(joins, [["KAYAK-0109-0800-K7P", "tok"]]);
});

test("a member while gathering: the next step, roles, members, totals, leave", async () => {
  const { doc } = page();
  const sent = [];
  let pg = memberPage();
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") sent.push([p, b]); return { ok: true, json: pg }; }, link: (c) => `https://x/app/?group=${c}`, onChanged() {} }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  const t = d.textContent;
  assert.match(t, /^Your group/);
  assert.match(t, /GatheringKAYAK-0109-0800-K7PCopy/);
  assert.match(t, /Fri 8:00am: everyone is asked "Are you going\?"\. Answer by Sat 5:00am\./);
  assert.match(t, /Check with the operatorBefore the day, checks the operator is open/);
  assert.match(t, /Ann T\.OrganiserJoined/);
  assert.match(t, /Gender2 female \u00b7 1 maleAge30s: 2 \u00b7 not specified: 1/);
  assert.equal(button(d, "I'm going"), undefined, "no answer before the 24-hour mark");
  assert.equal(button(d, "Remove"), undefined, "members can't remove");
  pg = memberPage({ members: memberPage().members.map((m) => (m.you ? { ...m, checks_with_operator: true } : m)), roles: { operator: "You" },
    actions: { ...memberPage().actions, take_operator: false } });
  button(d, "I'll do it").click();
  await tick();
  d = doc.getElementById("wsk-group-page");
  assert.deepEqual(sent, [["/api/groups/KAYAK-0109-0800-K7P/check_with_operator", {}]]);
  assert.match(d.textContent, /You \u00b7 Step down/);
  button(d, "Step down").click();
  await tick();
  assert.deepEqual(sent[1], ["/api/groups/KAYAK-0109-0800-K7P/step_down", { role: "operator" }]);
  button(doc.getElementById("wsk-group-page"), "Leave this group").click();
  await tick();
  assert.equal(sent[2][0], "/api/groups/KAYAK-0109-0800-K7P/leave");
});

test("Are you going?: going sends the version seen; food is a tick; a refusal shows as worded", async () => {
  const { doc } = page();
  const sent = [];
  let answer = { ok: false, status: 409, json: { detail: "The minimum haven't joined yet." } };
  openGroupPage(ctx({ nowIso: () => "2027-01-08T09:00:00" }), { api: async (m, p, b) => { if (m === "POST") { sent.push([p, b]); return answer; }
    return { ok: true, json: memberPage({ status: "confirming", schedule_version: 3, actions: { ...memberPage().actions, going: true, out: true } }) }; }, link: () => "" }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Are you going\?/);
  assert.match(d.textContent, /Answer by Sat 5:00am\. No answer counts as not going\. I'm out has no penalty\./);
  button(d, "I'm going").click();
  await tick();
  assert.deepEqual(sent[0], ["/api/groups/KAYAK-0109-0800-K7P/going", { seen_version: 3 }]);
  d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /The minimum haven't joined yet\./);
  const food = find(d, (n) => n.tag === "input" && n.type === "checkbox")[0];
  food.checked = true;
  food.fire("change");
  await tick();
  assert.deepEqual(sent[1], ["/api/groups/KAYAK-0109-0800-K7P/food", { on: true }]);
});

test("expedition roles, the Lead warning, and the organiser's tools with Remove by key", async () => {
  const { doc } = page();
  const sent = [];
  const pg = memberPage({ status: "needs_lead", kind: "expedition", route: ROUTES[0].slug, level_name: "2 Star", locked: false, going: 3, minimum: 3,
    roles: { operator: "Ben K.", lead: null, sweep: null, guide_booked: false },
    members: [{ name: "You", you: true, state: "going", organiser: true, member: "u1", level: "3 Star and above" },
              { name: "Ben K.", you: false, state: "joined", organiser: false, checks_with_operator: true, member: "u2", level: "2 Star" }],
    actions: { going: false, out: true, leave: true, cancel: true, check_in: false, food: false, take_operator: false, lead: true, sweep: true, guide_booked: true,
      reschedule: true, close: true, reopen: false, remove: [{ member: "u2", name: "Ben K." }] }, you: "going" });
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") sent.push([p, b]); return { ok: true, json: pg }; }, link: () => "" }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  const t = d.textContent;
  assert.match(t, /Needs a Lead/);
  assert.match(t, /This expedition needs a Lead\. It goes ahead only if someone going offers to lead, or a guide is booked, before 8:00am\./);
  assert.match(t, /LeadNeeded unless a guide is booked\. A member going at 2 Star or above\./);
  assert.match(t, /You're going/);
  assert.match(t, /YouOrganiser3 Star and above/);
  assert.ok(button(d, "I'll lead") && button(d, "I'll sweep") && button(d, "Mark as booked"));
  assert.ok(button(d, "Close to new people") && button(d, "Change the time"));
  button(d, "Remove").click();
  await tick();
  assert.deepEqual(sent[0], ["/api/groups/KAYAK-0109-0800-K7P/remove", { member: "u2" }]);
  d = doc.getElementById("wsk-group-page");
  button(d, "Cancel the group").click();
  d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Cancel it for everyone\? This can't be undone\./);
  assert.equal(sent.length, 1, "asks before cancelling");
  buttons(d).filter((b) => b.textContent === "Cancel the group").at(-1).click();
  await tick();
  assert.equal(sent[1][0], "/api/groups/KAYAK-0109-0800-K7P/cancel");
  d = doc.getElementById("wsk-group-page");
  button(d, "Change the time").click();
  d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /The group gets a new code/);
  button(d, "Move the group").click();
  await tick();
  assert.deepEqual(sent[2], ["/api/groups/KAYAK-0109-0800-K7P/reschedule", { start: "2027-01-09T08:00:00" }]);
});

test("My details: year checked here, Female or Male or blank, saved", async () => {
  assert.equal(yearProblem("", 2026), "");
  assert.equal(yearProblem("92", 2026), "Type the year as four digits, like 1992.");
  assert.equal(yearProblem("2015", 2026), "That year of birth isn't possible for an adult account.");
  assert.equal(yearProblem("1992", 2026), "");
  const { doc } = page();
  const sent = [];
  openMyDetails({ api: async (m, p, b) => { if (m === "PUT") { sent.push(b); return { ok: true, json: b }; } return { ok: true, json: { birth_year: 1990, gender: "man" } }; } }, { doc, thisYear: 2026 });
  await tick();
  let d = doc.getElementById("wsk-my-details");
  assert.match(d.textContent, /Choose Female to see and join women-only groups\./);
  assert.match(d.textContent, /Who sees this\. Never next to your name\./);
  assert.equal(button(d, "Male").attrs["aria-pressed"], "true");
  button(d, "Male").click();                               // tap again: blank
  d = doc.getElementById("wsk-my-details");
  button(d, "Female").click();
  button(doc.getElementById("wsk-my-details"), "Save").click();
  await tick();
  assert.deepEqual(sent, [{ birth_year: 1990, gender: "woman" }]);
  assert.match(doc.getElementById("wsk-my-details").textContent, /Saved\./);
});

test("Open to in Account: each with its days, a switch to pause, and Remove", async () => {
  assert.equal(openToLine({ days: "weekends", parts: ["am", "pm"], active: true }), "Weekends \u00b7 morning and afternoon");
  assert.equal(openToLine({ days: "any", parts: ["am"], active: false }), "Any day \u00b7 morning \u00b7 paused");
  const { doc } = page();
  const sent = [];
  let list = [{ id: "a1", sport: "kayak", spot: "pasir-ris-beach-carpark-e", days: "weekends", parts: ["am", "pm"], active: true }];
  openOpenToList({ api: async (m, p, b) => { if (m !== "GET") { sent.push([m, p, b]); list = m === "DELETE" ? [] : [{ ...list[0], active: b.active }]; } return { ok: true, json: { open_to: list } }; },
    sportName: () => "Kayak", spotName: () => "Pasir Ris" }, { doc });
  await tick();
  let d = doc.getElementById("wsk-open-to-list");
  assert.match(d.textContent, /Kayak \u00b7 Pasir RisWeekends \u00b7 morning and afternoon/);
  const sw = find(d, (n) => n.tag === "input" && n.type === "checkbox")[0];
  sw.checked = false;
  sw.fire("change");
  await tick();
  d = doc.getElementById("wsk-open-to-list");
  assert.match(d.textContent, /paused/);
  button(d, "Remove").click();
  await tick();
  assert.deepEqual(sent, [["PATCH", "/api/me/open-to/a1", { active: false }], ["DELETE", "/api/me/open-to/a1", undefined]]);
  assert.match(doc.getElementById("wsk-open-to-list").textContent, /Nothing yet/);
});

test("invite only: a member's own link card, the organiser's approval list", async () => {
  const { doc } = page();
  const sent = [];
  const pg = memberPage({ visibility: "invite_only", invite_token: "ben-tok", invite_needs_approval: true });
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") sent.push([p, b]); return { ok: true, json: pg }; },
    link: (c, t) => `https://x/app/?group=${c}&t=${t}` }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Invite someoneThis group is invite only\. People who open your link ask to join, and Ann T\. \(the organiser\) approves each one\./);
  assert.match(d.textContent, /https:\/\/x\/app\/\?group=KAYAK-0109-0800-K7P&t=ben-tok/);
  assert.match(d.textContent, /Your link stops working once the first person says I'm going\./);
  assert.equal(button(d, "Share the code and link"), undefined, "a private group shares only own links");
  const wa = find(d, (n) => n.tag === "a")[0];
  assert.match(wa.href, /^https:\/\/wa\.me\/\?text=/);
  assert.match(decodeURIComponent(wa.href), /t=ben-tok/);

  const { doc: doc2 } = page();
  const org = memberPage({ visibility: "invite_only", invite_token: "org-tok", invite_needs_approval: false,
    requests: [{ member: "u9", name: "Dan L.", invited_by: "Ben K.", said: "1 Star" }],
    actions: { ...memberPage().actions, reschedule: true, remove: [] } });
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") sent.push([p, b]); return { ok: true, json: org }; }, link: () => "x" }, { doc: doc2 });
  await tick();
  d = doc2.getElementById("wsk-group-page");
  assert.match(d.textContent, /Waiting to join · 1Dan L\.invited by Ben K\.1 Star/);
  assert.match(d.textContent, /People who open your link join straight away\./);
  button(d, "Approve").click();
  await tick();
  button(doc2.getElementById("wsk-group-page"), "Decline").click();
  await tick();
  assert.deepEqual(sent, [["/api/groups/KAYAK-0109-0800-K7P/approve", { member: "u9" }], ["/api/groups/KAYAK-0109-0800-K7P/decline", { member: "u9" }]]);
});

test("through a member's link: Ask to join, then Waiting for the organiser with Withdraw", async () => {
  const { doc } = page();
  const asks = [];
  let state = base({ visibility: "invite_only", asks: true, invited_by: "Ben K.", actions: { join: true } });
  const calls = [];
  openGroupPage(ctx({ token: "ben-tok" }), { api: async (m, p, b) => { calls.push([m, p]); return { ok: true, json: state }; }, link: () => "",
    onJoin: (pg, t) => asks.push([pg.asks, t]) }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Ben K\. invited you/);
  assert.match(d.textContent, /This group is invite only: the organiser approves each new member\./);
  button(d, "Ask to join").click();
  assert.deepEqual(asks, [[true, "ben-tok"]]);

  const { doc: doc2 } = page();
  state = base({ visibility: "invite_only", request: { waiting: true, invited_by: "Ben K." }, actions: { withdraw: true } });
  openGroupPage(ctx({ token: "ben-tok" }), { api: async (m, p) => { calls.push([m, p]); return { ok: true, json: state }; }, link: () => "" }, { doc: doc2 });
  await tick();
  d = doc2.getElementById("wsk-group-page");
  assert.match(d.textContent, /^Your request/);
  assert.match(d.textContent, /Waiting for the organiserAnn T\. has your request \(invited by Ben K\.\)\. We'll email you when you're in\./);
  assert.doesNotMatch(d.textContent, /Members|Roles/);
  button(d, "Withdraw my request").click();
  await tick(); await tick();
  assert.deepEqual(calls.slice(-2), [["POST", "/api/groups/KAYAK-0109-0800-K7P/withdraw"], ["GET", "/api/groups/KAYAK-0109-0800-K7P?t=ben-tok"]]);
});

const reportable = () => memberPage({ can_report: true,
  members: memberPage().members.map((m) => (m.you ? m : { ...m, ref: `ref-${m.name[0]}` })) });

test("⋯ next to each other member: Report, with Also block on, then thanks and the blocked note", async () => {
  const { doc } = page();
  const sent = [];
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") { sent.push([p, b]); return { ok: true, json: { reported: true, blocked: true } }; }
    return { ok: true, json: reportable() }; }, link: () => "", onChanged() {} }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  const dots = buttons(d).filter((x) => x.textContent === "\u22ef");
  assert.equal(dots.length, 2, "not next to your own name");
  dots[1].click();
  d = doc.getElementById("wsk-group-page");
  button(d, "Report Ben K.").click();
  let r = doc.getElementById("wsk-report");
  assert.match(r.textContent, /Only WaterSports Kaki sees this\. Ben K\. isn't told\./);
  assert.match(r.textContent, /If anyone is in danger now, call 999/);
  button(r, "Send report").click();
  await tick();
  r = doc.getElementById("wsk-report");
  assert.match(r.textContent, /Choose what happened\./);
  const radios = find(r, (n) => n.tag === "input" && n.type === "radio");
  radios[1].checked = true;
  radios[1].fire("change");
  const box = find(r, (n) => n.tag === "input" && n.type === "checkbox")[0];
  assert.equal(box.checked, true, "Also block is on by default");
  button(r, "Send report").click();
  await tick();
  assert.deepEqual(sent, [["/api/groups/KAYAK-0109-0800-K7P/report", { reason: "harassment", note: null, block: true, member: "ref-B" }]]);
  assert.match(doc.getElementById("wsk-report").textContent, /^Thanks for telling us/);
  assert.match(doc.getElementById("wsk-group-page").textContent, /Ben K\. is blocked\. You're both still in this group\./);
});

test("Block from the menu, and Report this group without a person", async () => {
  const { doc } = page();
  const sent = [];
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") { sent.push([p, b]); return { ok: true, json: { blocked: true, reported: true } }; }
    return { ok: true, json: reportable() }; }, link: () => "", onChanged() {} }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  buttons(d).filter((x) => x.textContent === "\u22ef")[0].click();
  button(doc.getElementById("wsk-group-page"), "Block Ann T.").click();
  const bl = doc.getElementById("wsk-block");
  assert.match(bl.textContent, /Nobody is told\. Groups you're both already in stay as they are\./);
  button(bl, "Block").click();
  await tick();
  assert.deepEqual(sent[0], ["/api/groups/KAYAK-0109-0800-K7P/block", { member: "ref-A" }]);
  d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Ann T\. is blocked\./);
  button(d, "Report this group").click();
  const r = doc.getElementById("wsk-report");
  assert.match(r.textContent, /^Report this group/);
  assert.equal(find(r, (n) => n.tag === "input" && n.type === "checkbox").length, 0, "no Also block for a group");
  const radio = find(r, (n) => n.tag === "input" && n.type === "radio")[4];
  radio.checked = true;
  radio.fire("change");
  button(r, "Send report").click();
  await tick();
  assert.deepEqual(sent[1], ["/api/groups/KAYAK-0109-0800-K7P/report", { reason: "other", note: null, block: false }]);
});

test("no ⋯ once Report and Block have closed for the group", async () => {
  const { doc } = page();
  openGroupPage(ctx(), { api: async () => ({ ok: true, json: { ...reportable(), can_report: false } }), link: () => "" }, { doc });
  await tick();
  const d = doc.getElementById("wsk-group-page");
  assert.equal(buttons(d).filter((x) => x.textContent === "\u22ef").length, 0);
  assert.equal(button(d, "Report this group"), undefined);
});

test("Account › Blocked people: the list and Unblock", async () => {
  const { doc } = page();
  const calls = [];
  let list = [{ ref: "b1", name: "Ben K.", since: "2026-12-25T08:00:00+00:00" }];
  openBlockedList({ api: async (m, p) => { calls.push([m, p]); if (m === "DELETE") list = []; return { ok: true, json: { blocks: list } }; } }, { doc });
  await tick();
  let d = doc.getElementById("wsk-blocked");
  assert.match(d.textContent, /Ben K\.since Fri 25 Dec/);
  button(d, "Unblock").click();
  await tick();
  assert.deepEqual(calls.at(-1), ["DELETE", "/api/me/blocks/b1"]);
  assert.match(doc.getElementById("wsk-blocked").textContent, /Nobody\./);
});

test("members can invite past kakis: each shows where you last paddled, then Invited", async () => {
  const { doc } = page();
  const sent = [];
  let list = [{ ref: "k1", name: "Mei L.", spot: "Pasir Ris Beach (Carpark E)", last: "2026-12-12", invited: false },
              { ref: "k2", name: "Raj K.", spot: "Bedok Reservoir (Car Park A)", last: "2026-11-28", invited: true }];
  openGroupPage(ctx(), { api: async (m, p, b) => {
    if (p.endsWith("/kakis")) return { ok: true, json: { kakis: list, can_invite: true } };
    if (p.endsWith("/invite")) { sent.push(b); list = list.map((k) => (k.ref === b.kaki ? { ...k, invited: true } : k)); return { ok: true, json: { kakis: list, can_invite: true } }; }
    return { ok: true, json: memberPage() }; }, link: () => "", onChanged() {} }, { doc });
  await tick(); await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Invite someone you've paddled withMei L\.Pasir Ris Beach · Sat 12 DecInviteRaj K\.Bedok Reservoir · Sat 28 NovInvited/);
  assert.match(d.textContent, /They get an email, and joining is up to them\./);
  button(d, "Invite").click();
  await tick();
  assert.deepEqual(sent, [{ kaki: "k1" }]);
  d = doc.getElementById("wsk-group-page");
  assert.equal(button(d, "Invite"), undefined);
});

test("an invitation's Join goes straight to the questions, not the group's details", async () => {
  const { doc } = page();
  const joins = [];
  openGroupPage(ctx({ joinNow: true }), { api: async () => ({ ok: true, json: base({ invited_by: "Ann T.", actions: { join: true } }) }), link: () => "",
    onJoin: (pg, t) => joins.push(pg.code) }, { doc });
  await tick();
  assert.deepEqual(joins, ["KAYAK-0109-0800-K7P"]);
  assert.equal(doc.getElementById("wsk-group-page").open, false);
});

test("Account › My kakis: how often and when, and Remove", async () => {
  const { doc } = page();
  const calls = [];
  let list = [{ ref: "k1", name: "Mei L.", times: 3, last: "2026-12-12" }, { ref: "k2", name: "Raj K.", times: 1, last: "2026-11-28" }];
  openKakisList({ api: async (m, p) => { calls.push([m, p]); if (m === "DELETE") list = list.slice(1); return { ok: true, json: { kakis: list } }; } }, { doc });
  await tick();
  let d = doc.getElementById("wsk-kakis");
  assert.match(d.textContent, /Mei L\.3 times · last Sat 12 DecRemoveRaj K\.once · last Sat 28 Nov/);
  buttons(d).filter((x) => x.textContent === "Remove")[0].click();
  await tick();
  assert.deepEqual(calls.at(-1), ["DELETE", "/api/me/kakis/k1"]);
  assert.doesNotMatch(doc.getElementById("wsk-kakis").textContent, /Mei/);
});


// ---- the day plan, the number for the day, and the signed-out preview (27 Dec 2026)
test("the day plan: coming, then posted; the number only once confirmed, with Call and WhatsApp", async () => {
  const { doc } = page();
  let pg = memberPage({ day_plan: null, plan_by: "Ann T.", plan_by_organiser: true, can_post_plan: false, contact_later: "Ann T.",
    actions: { ...memberPage().actions, take_operator: false } });
  openGroupPage(ctx(), { api: async () => ({ ok: true, json: pg }), link: () => "", onChanged() {} }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Day planComing before the day: which operator, and where and when to meet\. Ann T\. \(organiser\) is checking with the operator\./);
  assert.match(d.textContent, /Ann T\.'s number shows here once the group is confirmed\./);
  assert.match(d.textContent, /pay for others\.Ann T\. \(organiser\)Members/);
  assert.equal(button(d, "Post the day plan"), undefined, "only the organiser or the checker posts it");

  const { doc: doc2 } = page();
  pg = memberPage({ status: "formed", you: "going", day_plan: { operator: "Bluefin Rentals", meet_at: "Carpark E", meet_time: "09:45", note: "Say WSK", posted_by: "Mei T." },
    plan_by: "Mei T.", plan_by_organiser: false, contact: { name: "Ann T.", role: "organiser", phone: "+65 9123 4567" } });
  openGroupPage(ctx(), { api: async () => ({ ok: true, json: pg }), link: () => "", onChanged() {} }, { doc: doc2 });
  await tick();
  d = doc2.getElementById("wsk-group-page");
  assert.match(d.textContent, /OperatorBluefin RentalsMeet atCarpark EMeet time9:45amNoteSay WSKPosted by Mei T\./);
  assert.match(d.textContent, /Can't find the group\?Ann T\. \(organiser\) \u00b7 \+65 9123 4567/);
  const links = find(d, (x) => x.tag === "a");
  assert.deepEqual(links.map((a) => [a.textContent, a.href]), [["Call", "tel:+6591234567"], ["WhatsApp", "https://wa.me/6591234567"]]);
});

test("confirmed and going with no number: pointed to the chat", async () => {
  const { doc } = page();
  const pg = memberPage({ contact_chat: true });
  openGroupPage(ctx(), { api: async () => ({ ok: true, json: pg }), link: () => "", onChanged() {} }, { doc });
  await tick();
  const d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /Can't find the group\?Message them in the group chat\./);
  assert.equal(find(d, (x) => x.tag === "a" && x.textContent === "Call").length, 0);
});

test("going: I can't make it is there, and sends out", async () => {
  const { doc } = page();
  const sent = [];
  const pg = memberPage({ you: "going", actions: { going: false, out: true, leave: true, food: true } });
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") sent.push([p, b]); return { ok: true, json: pg }; }, link: () => "", onChanged() {} }, { doc });
  await tick();
  const d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /You're goingIf that changes, tap I can't make it so the group knows\./);
  assert.equal(buttons(d).filter((x) => x.textContent === "Leave this group").length, 0);   // going: not Leave
  button(d, "I can't make it").click();
  await tick();
  assert.equal(sent[0][0], "/api/groups/KAYAK-0109-0800-K7P/out");
});

test("posting the day plan sends the form, with the number", async () => {
  const { doc } = page();
  const sent = [];
  let pg = memberPage({ day_plan: null, plan_by: "You", plan_by_organiser: true, can_post_plan: true, phone_role: "organiser", my_phone: null, meet_default: "07:45" });
  openGroupPage(ctx(), { api: async (m, p, b) => { if (m === "POST") { sent.push([p, b]); return { ok: true, json: { ...pg, day_plan: { operator: b.operator_name, meet_at: b.meet_at, meet_time: b.meet_time, note: null, posted_by: "You" } } }; }
    return { ok: true, json: pg }; }, link: () => "", onChanged() {} }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /You're checking with the operator\./);
  assert.doesNotMatch(d.textContent, /Add your number/);                     // optional: no nudge
  button(d, "Post the day plan").click();
  d = doc.getElementById("wsk-group-page");
  const inputs = find(d, (x) => x.tag === "input");
  assert.deepEqual(inputs.map((i) => i.attrs["aria-label"]), ["Operator", "Meet at", "Meet time", "Note (optional)", "Your number (optional)"]);
  assert.deepEqual([inputs[1].value, inputs[2].value], ["Pasir Ris Beach (Carpark E)", "07:45"]);
  assert.match(d.textContent, /Optional\. Members can message you in the group chat\. Add a number only if you're happy to take a call on the day\./);
  inputs[0].value = "Bluefin Rentals"; inputs[0].fire("input");
  inputs[4].value = "9123 4567"; inputs[4].fire("input");
  button(d, "Post plan").click();
  await tick();
  assert.deepEqual(sent, [["/api/groups/KAYAK-0109-0800-K7P/plan", { operator_name: "Bluefin Rentals", meet_at: "Pasir Ris Beach (Carpark E)", meet_time: "07:45", note: "", phone: "9123 4567" }]]);
  assert.match(doc.getElementById("wsk-group-page").textContent, /OperatorBluefin Rentals/);
});

test("What to expect uses the group's own times; how to leave an app's browser", () => {
  assert.deepEqual(expectSteps(base()).map((x) => x[0]), ["Now", "Before the day", "Fri 8:00am \u2013 Sat 5:00am", "On the day"]);
  assert.equal(leaveAppWords(null), null);
  assert.equal(leaveAppWords({ app: "Instagram", os: "ios" }).steps.length, 2);
  assert.equal(leaveAppWords({ app: "Instagram", os: "android" }).chrome, true);
});

const IG_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 330.0.0.0";
const IG_ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0 Mobile Safari/537.36 Instagram 330.0.0.0 Android";
const SAFARI = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1";
const preview = (over = {}) => ({ code: "KAYAK-0109-0800-K7P", available: true, preview: true, status: "gathering", start: "2027-01-09T08:00:00", end: "2027-01-09T10:00:00",
  sport: "kayak", spot: "pasir-ris-beach-carpark-e", kind: "recreational", route: null, level_name: null, women_only: false, visibility: "public",
  joined: 3, going: 0, minimum: 2, maximum: 5, started_by: "Zhenna L.", confirm_opens: "2027-01-08T08:00:00", cutoff: "2027-01-09T05:00:00", open_to_new: true, ...over });
const pctx = (ua) => ({ code: "KAYAK-0109-0800-K7P", sportName: "Kayak", spotName: () => "Pasir Ris Beach", routes: [], ua,
  href: "https://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P", aboutUrl: "https://www.watersportskaki.sg/about.html" });

test("the preview before signing in: the basics, What to expect, and Sign in", async () => {
  const { doc } = page();
  let signIns = 0;
  openGroupPreview(pctx(SAFARI), { api: async (m, p) => { assert.equal(p, "/api/groups/KAYAK-0109-0800-K7P/preview"); return { ok: true, json: preview() }; }, onSignIn: () => { signIns += 1; } }, { doc });
  await tick();
  const d = doc.getElementById("wsk-group-page");
  const t = d.textContent;
  assert.match(t, /You're invited to a groupSat 9 Jan \u00b7 8:00\u201310:00am/);
  assert.match(t, /3 of 5 joined \u00b7 goes ahead with 2 going \u00b7 started by Zhenna L\./);
  assert.match(t, /What to expect1Now \u00b7 Join and answer one question\./);
  assert.match(t, /3Fri 8:00am \u2013 Sat 5:00am \u00b7 See the plan and tap I'm going\./);
  assert.match(t, /More details are shared when the group is confirmed\./);
  assert.doesNotMatch(t, /organiser's number/);
  button(d, "Sign in with Google to join").click();
  assert.equal(signIns, 1);
  assert.equal(find(d, (x) => x.tag === "a" && x.textContent === "What is WaterSports Kaki?").length, 1);
});

test("the preview says when the spot's rental needs a level", async () => {
  const { doc } = page();
  openGroupPreview({ ...pctx(SAFARI), rentalFor: (slug) => (slug === "pasir-ris-beach-carpark-e" ? "At Pasir Ris Beach, PAssion WaVe's rental needs a 1 Star or above." : "") },
    { api: async () => ({ ok: true, json: preview() }), onSignIn() {} }, { doc });
  await tick();
  assert.match(doc.getElementById("wsk-group-page").textContent, /when the group is confirmed\.At Pasir Ris Beach, PAssion WaVe's rental needs a 1 Star or above\./);
});

test("inside Instagram: no Google button, but how to get out (iPhone: two taps; Android: Open in Chrome)", async () => {
  const { doc } = page();
  openGroupPreview(pctx(IG_IPHONE), { api: async () => ({ ok: true, json: preview() }), onSignIn() { throw new Error("no"); } }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.equal(button(d, "Sign in with Google to join"), undefined);
  assert.match(d.textContent, /Open in your browser to joinInstagram's browser can't sign in with Google\. It takes two taps:1Tap \u22ef at the top right\.2Tap Open in external browser/);
  assert.ok(button(d, "Copy the link instead"));

  const { doc: doc2 } = page();
  openGroupPreview(pctx(IG_ANDROID), { api: async () => ({ ok: true, json: preview() }), onSignIn() {} }, { doc: doc2 });
  await tick();
  d = doc2.getElementById("wsk-group-page");
  const chrome = find(d, (x) => x.tag === "a" && x.textContent === "Open in Chrome")[0];
  assert.equal(chrome.href, "intent://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P#Intent;scheme=https;package=com.android.chrome;end");
});

test("the preview of an invite-only group, or one that's closed, shows no details", async () => {
  const { doc } = page();
  openGroupPreview(pctx(SAFARI), { api: async () => ({ ok: true, json: { code: "KAYAK-0109-0800-K7P", available: false, invite_only: true } }), onSignIn() {} }, { doc });
  await tick();
  let d = doc.getElementById("wsk-group-page");
  assert.match(d.textContent, /^You're invited/);
  assert.match(d.textContent, /This group is invite only\. Sign in to see it/);
  assert.doesNotMatch(d.textContent, /What to expect/);
  const { doc: doc2 } = page();
  openGroupPreview(pctx(SAFARI), { api: async () => ({ ok: true, json: preview({ open_to_new: false }) }), onSignIn() {} }, { doc: doc2 });
  await tick();
  d = doc2.getElementById("wsk-group-page");
  assert.match(d.textContent, /isn't open to new people any more/);
  assert.equal(button(d, "Sign in with Google to join"), undefined);
});
