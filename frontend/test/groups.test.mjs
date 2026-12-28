import test from "node:test";
import assert from "node:assert/strict";
import {
  addHours, countLabel, createBody, dayTitle, groupLine, groupLink, groupsModel, joinBody, joinProblem, markChips,
  openJoinSheet, openOpenToSheet, openStartSheet, problemText, rangeText, renderGroupsCard, sgtNowIso, startProblem,
  startTimes, timeText, timeline,
} from "../groups.js";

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
const ROUTES = [{ slug: "pulau-ubin-via-pulau-ketam", name: "Pulau Ubin via Pulau Ketam", distance_km: 11.1, window_hours: 5, min_paddlers: 3, min_level: "star_2" }];
const card = (over = {}) => ({ code: "KAYAK-0109-0800-K7P", start: "2027-01-09T08:00:00", end: "2027-01-09T10:00:00", kind: "recreational",
  route: null, women_only: false, joined: 3, maximum: 5, minimum: 2, started_by: "Ann T.", status: "gathering", ...over });

// ---------- words and times ----------
test("times read as Singapore time, whatever the browser's zone", () => {
  assert.equal(timeText("2027-01-09T08:00:00"), "8:00am");
  assert.equal(timeText("2027-01-09T12:30:00"), "12:30pm");
  assert.equal(rangeText("2027-01-09T08:00:00", "2027-01-09T10:00:00"), "8:00\u201310:00am");
  assert.equal(rangeText("2027-01-09T11:00:00", "2027-01-09T13:00:00"), "11:00am\u20131:00pm");
  assert.equal(dayTitle("2027-01-09"), "Sat 9 Jan");
  assert.equal(addHours("2027-01-09T08:00:00", -24), "2027-01-08T08:00:00");
  assert.equal(sgtNowIso(new Date("2026-12-24T15:00:00Z")), "2026-12-24T23:00:00");
  assert.equal(countLabel(0), "");
  assert.equal(countLabel(1), "1 group");
  assert.equal(countLabel(2), "2 groups");
});

test("start times: every half hour 7am to 5pm, and today only an hour or more ahead", () => {
  const all = startTimes("2027-01-09", "2027-01-07T10:00:00");
  assert.equal(all[0].label, "7:00am");
  assert.equal(all.at(-1).label, "5:00pm");
  assert.equal(all.length, 21);
  assert.deepEqual(startTimes("2027-01-07", "2027-01-07T15:20:00").map((t) => t.label), ["4:30pm", "5:00pm"]);
  assert.deepEqual(startTimes("2027-01-07", "2027-01-07T16:30:00"), []);
});

test("what happens next follows the 24-hour prompt and the 3-hour cut-off", () => {
  const far = timeline({ start: "2027-01-09T08:00:00", kind: "recreational", minimum: 2, nowIso: "2027-01-07T10:00:00" });
  assert.deepEqual(far.map((r) => r.when), ["Until Fri 8:00am", "Fri 8:00am", "Sat 5:00am"]);
  assert.match(far[2].what, /^2 going: the group is on/);
  const soon = timeline({ start: "2027-01-09T08:00:00", kind: "expedition", minimum: 3, nowIso: "2027-01-08T20:00:00" });
  assert.deepEqual(soon.map((r) => r.when), ["Straight away", "Sat 5:00am"]);
  assert.match(soon[1].what, /^3 going and a Lead or guide/);
});

test("lines in a list: recreational, expedition by route, and your own groups with the spot and stage", () => {
  assert.deepEqual(groupLine(card()), { code: "KAYAK-0109-0800-K7P", day: "2027-01-09", head: "8:00am \u00b7 Recreational", sub: "3 of 5 joined \u00b7 started by Ann T.", womenOnly: false });
  assert.equal(groupLine(card({ kind: "expedition", route: ROUTES[0].slug }), { routes: ROUTES }).head, "8:00am \u00b7 Pulau Ubin via Pulau Ketam");
  const mine = groupLine(card({ spot: "bedok-reservoir-car-park-a", joined: 2 }), { spots: [{ slug: "bedok-reservoir-car-park-a", name: "Bedok Reservoir" }], withDay: true, withSpot: true });
  assert.equal(mine.head, "Sat 9 Jan \u00b7 8:00am \u00b7 Bedok Reservoir");
  assert.equal(mine.sub, "Gathering \u00b7 2 of 5 joined");
});

test("the card's model: only for group sports, sign-in first, then the list or none", () => {
  const base = { dayIso: "2027-01-09", sportName: "Kayak", sportSlug: "kayak", spotShort: "Pasir Ris", routes: ROUTES, spots: [] };
  assert.equal(groupsModel({ ...base, sportSlug: "windsurf", signedIn: true, status: "ok", resp: {} }), null);
  assert.equal(groupsModel({ ...base, signedIn: false }).kind, "signin");
  assert.equal(groupsModel({ ...base, signedIn: true, status: "loading" }).kind, "loading");
  assert.equal(groupsModel({ ...base, signedIn: true, status: "error" }).kind, "error");
  assert.equal(groupsModel({ ...base, signedIn: true, status: "ok", resp: { groups: [], mine: [] } }).kind, "none");
  const m = groupsModel({ ...base, signedIn: true, status: "ok", resp: { groups: [card()], mine: [] } });
  assert.equal(m.kind, "list");
  assert.equal(m.openToText, "I'm open to any kayak \u00b7 Pasir Ris");
});

test("what Start and Join send", () => {
  const f = { sport: "kayak", spot: "pasir-ris-beach-carpark-e", start: "2027-01-09T08:00:00", kind: "recreational", maximum: 5, visibility: "public", sitOnTop: true };
  assert.deepEqual(createBody(f), { sport: "kayak", spot: "pasir-ris-beach-carpark-e", start: "2027-01-09T08:00:00", kind: "recreational", maximum: 5,
    visibility: "public", women_only: false, check_with_operator: false, sit_on_top_ok: true });
  assert.deepEqual(createBody({ ...f, sitOnTop: false, level: "star_1" }).level, "star_1");
  const ex = createBody({ ...f, kind: "expedition", route: ROUTES[0].slug, levelTick: true, routeLevel: "star_2" });
  assert.equal(ex.level, "star_2");
  assert.equal(ex.route, ROUTES[0].slug);
  assert.equal(startProblem({ ...f, kind: "expedition", route: ROUTES[0].slug, levelTick: false }), "Tick the level line to start an expedition.");
  assert.equal(startProblem({ ...f, sitOnTop: false }), "Pick your kayak level, or say a sit-on-top is fine.");
  assert.equal(startProblem(f), "");
  assert.deepEqual(joinBody({ sitOnTop: true }, "recreational"), { sit_on_top_ok: true });
  assert.deepEqual(joinBody({ sitOnTop: false, level: "star_2" }, "recreational"), { sit_on_top_ok: false, level: "star_2" });
  assert.deepEqual(joinBody({ levelTick: true, routeLevel: "star_2" }, "expedition"), { level: "star_2" });
  assert.equal(joinProblem({ sitOnTop: null }, "recreational"), "Say whether a sit-on-top is fine.");
  assert.equal(joinProblem({ levelTick: false }, "expedition"), "Tick the level line to join.");
});

test("refusals are shown as the server words them", () => {
  assert.equal(problemText({ status: 409, json: { detail: "The group is full." } }), "The group is full.");
  assert.equal(problemText({ status: 0 }), "Can't reach WaterSports Kaki right now. Try again shortly.");
  assert.equal(problemText({ status: 500, json: { detail: "traceback" } }), "Something went wrong. Try again.");
});

test("a group's link keeps only the code, and the token for invite only", () => {
  assert.equal(groupLink("https://www.watersportskaki.sg/app/?activity=kayak&spot=x#plan", "KAYAK-0109-0800-K7P"),
    "https://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P");
  assert.equal(groupLink("https://www.watersportskaki.sg/app/", "KAYAK-0109-0800-K7P", "tok"),
    "https://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P&t=tok");
});

// ---------- drawing ----------
const handlers = () => { const calls = []; return { calls, h: {
  onSignIn: () => calls.push(["signin"]), onJoin: (c) => calls.push(["join", c]), onStart: () => calls.push(["start"]),
  onOpenTo: () => calls.push(["openTo"]), onOpen: (c) => calls.push(["open", c]) } }; };
const model = (over) => groupsModel({ dayIso: "2027-01-09", sportName: "Kayak", sportSlug: "kayak", spotShort: "Pasir Ris", routes: ROUTES,
  spots: [{ slug: "bedok-reservoir-car-park-a", name: "Bedok Reservoir" }], signedIn: true, status: "ok", ...over });

test("groups on a day: each with Join, then Start a group and Open to", () => {
  const { doc, host } = page();
  const { calls, h } = handlers();
  renderGroupsCard(host, model({ resp: { groups: [card(), card({ code: "KAYAK-0109-1600-Q2M", start: "2027-01-09T16:00:00", joined: 1, started_by: "Raj K." })],
    mine: [card({ code: "KAYAK-0110-0900-M4R", start: "2027-01-10T09:00:00", spot: "bedok-reservoir-car-park-a", joined: 2 })] } }), h, { doc });
  const t = host.textContent;
  assert.match(t, /^Groups on Sat 9 Jan/);
  assert.match(t, /8:00am · Recreational3 of 5 joined · started by Ann T\./);
  assert.match(t, /4:00pm · Recreational1 of 5 joined · started by Raj K\./);
  assert.match(t, /Busy that day\? I'm open to any kayak · Pasir Ris/);
  assert.match(t, /Your groupsSun 10 Jan · 9:00am · Bedok ReservoirGathering · 2 of 5 joined/);
  buttons(host).filter((b) => b.textContent === "Join")[1].click();
  button(host, "Start a group on Sat 9 Jan").click();
  button(host, "I'm open to any kayak · Pasir Ris").click();
  button(host, "Open").click();
  assert.deepEqual(calls, [["join", "KAYAK-0109-1600-Q2M"], ["start"], ["openTo"], ["open", "KAYAK-0110-0900-M4R"]]);
  assert.ok(doc.getElementById("wsk-gr-css"), "its own stylesheet");
});

test("no groups yet, today's wording, signing in, and hidden for other sports", () => {
  const { doc, host } = page();
  const { calls, h } = handlers();
  renderGroupsCard(host, model({ resp: { groups: [], mine: [] } }), h, { doc });
  assert.match(host.textContent, /^No groups on Sat 9 Jan yet/);
  assert.match(host.textContent, /Or I'm open to any kayak · Pasir Ris, and we'll email you when a group appears\./);
  assert.ok(button(host, "Start a group on Sat 9 Jan").className.includes("primary"));
  renderGroupsCard(host, model({ resp: { groups: [card()], mine: [] }, today: true }), h, { doc });
  assert.match(host.textContent, /^Groups today/);
  assert.ok(button(host, "Start a group today"));
  renderGroupsCard(host, model({ signedIn: false }), h, { doc });
  button(host, "Sign in").click();
  assert.deepEqual(calls, [["signin"]]);
  renderGroupsCard(host, null, h, { doc });
  assert.equal(host.hidden, true);
});

test("day chips get a group count, and lose it when the count goes", () => {
  const { doc } = page();
  const chips = [node("button"), node("button")];
  chips[0].setAttribute("aria-label", "Sat 9 Jan");
  markChips(chips, ["2027-01-09", "2027-01-10"], { "2027-01-09": 2 }, doc);
  assert.equal(chips[0].textContent, "2 groups");
  assert.equal(chips[0].getAttribute("aria-label"), "Sat 9 Jan, 2 groups");
  assert.equal(chips[1].textContent, "");
  markChips(chips, ["2027-01-09", "2027-01-10"], { "2027-01-09": 1 }, doc);
  assert.equal(chips[0].textContent, "1 group");
  assert.equal(chips[0].getAttribute("aria-label"), "Sat 9 Jan, 1 group");
  markChips(chips, ["2027-01-09", "2027-01-10"], {}, doc);
  assert.equal(chips[0].textContent, "");
  assert.equal(chips[0].getAttribute("aria-label"), "Sat 9 Jan");
});

// ---------- sheets ----------
const DAYS = [{ iso: "2027-01-07", short: "Thu", num: 7 }, { iso: "2027-01-08", short: "Fri", num: 8 }, { iso: "2027-01-09", short: "Sat", num: 9 }];
const startCtx = (over = {}) => ({
  sport: { slug: "kayak", name: "Kayak" }, spot: { slug: "pasir-ris-beach-carpark-e", name: "Pasir Ris Beach (Carpark E)", short: "Pasir Ris" },
  days: DAYS, dayIso: "2027-01-09", nowIso: "2027-01-07T10:00:00", routes: ROUTES, levels: LEVELS, equipment: "kayaks",
  kind: "recreational", gender: null, alreadyFor: async () => [groupLine(card())], ...over });

test("Start or join: groups already on that day come first, then the form at 8:00am", async () => {
  const { doc } = page();
  const joined = [];
  openStartSheet(startCtx(), { api: async () => ({ ok: false }), onJoin: (c) => joined.push(c), onOpen() {}, link: () => "" }, { doc });
  await tick();
  const d = doc.getElementById("wsk-group-start");
  assert.equal(d.open, true);
  const t = d.textContent;
  assert.match(t, /Start or join a group/);
  assert.match(t, /Already on Sat 9 Jan at Pasir Ris/);
  assert.match(t, /Or start your own/);
  assert.match(t, /Planned for 2 hours \(8:00–10:00am\)\. You can decide on the spot to paddle longer or shorter\./);
  assert.match(t, /At least 2 \(WSK's minimum\)/);
  assert.match(t, /To start a women-only group, choose Female in My details\./);
  assert.match(t, /Happy to paddle a sit-on-top kayak\?/);
  assert.match(t, /Until Fri 8:00am/);
  assert.doesNotMatch(t, /PAssion Wave/);
  const wo = find(d, (n) => n.tag === "input" && n.type === "checkbox")[0];
  assert.equal(wo.disabled, true, "women only needs Female in My details");
  button(d, "Join").click();
  assert.deepEqual(joined, ["KAYAK-0109-0800-K7P"]);
  assert.equal(d.open, false);
});

test("Start: sends the choices, shows a refusal as worded, and the code once started", async () => {
  const { doc } = page();
  const sent = [];
  let answer = { ok: false, status: 409, json: { detail: "You already have a group that overlaps this one." } };
  openStartSheet(startCtx({ alreadyFor: async () => [] }), { api: async (m, p, b) => { sent.push([m, p, b]); return answer; }, onJoin() {}, onOpen() {},
    link: (c, t) => `https://x/app/?group=${c}${t ? `&t=${t}` : ""}` }, { doc });
  const d = doc.getElementById("wsk-group-start");
  button(d, "+").click();
  button(d, "Invite only").click();
  button(d, "Start the group").click();
  await tick();
  assert.deepEqual(sent[0], ["POST", "/api/groups", { sport: "kayak", spot: "pasir-ris-beach-carpark-e", start: "2027-01-09T08:00:00", kind: "recreational",
    maximum: 6, visibility: "invite_only", women_only: false, check_with_operator: false, sit_on_top_ok: true }]);
  assert.match(doc.getElementById("wsk-group-start").textContent, /You already have a group that overlaps this one\./);
  answer = { ok: true, status: 200, json: { code: "KAYAK-0109-0800-K7P", start: "2027-01-09T08:00:00", end: "2027-01-09T10:00:00", kind: "recreational",
    minimum: 2, visibility: "invite_only", invite_token: "tok" } };
  button(doc.getElementById("wsk-group-start"), "Start the group").click();
  await tick();
  const t = doc.getElementById("wsk-group-start").textContent;
  assert.match(t, /Your group is started/);
  assert.match(t, /KAYAK-0109-0800-K7P/);
  assert.match(t, /Invite only: send people the link/);
});

test("Start an expedition: the route's facts and minimum, the level tick, and the Lead note", async () => {
  const { doc } = page();
  const sent = [];
  openStartSheet(startCtx({ kind: "expedition", alreadyFor: async () => [] }), { api: async (m, p, b) => { sent.push(b); return { ok: false, status: 409, json: { detail: "x" } }; },
    onJoin() {}, onOpen() {}, link: () => "" }, { doc });
  let d = doc.getElementById("wsk-group-start");
  const t = d.textContent;
  assert.match(t, /2 Star or above · 11\.1 km · about 5 hours · at least 3 paddlers/);
  assert.match(t, /At least 3 \(the route's minimum\)/);
  assert.match(t, /Before it can go ahead, a member at 2 Star or above offers to lead, or you book a guide with the operator\./);
  button(d, "Start the expedition").click();
  await tick();
  assert.equal(sent.length, 0);
  assert.match(doc.getElementById("wsk-group-start").textContent, /Tick the level line to start an expedition\./);
  d = doc.getElementById("wsk-group-start");
  const levelTick = find(d, (n) => n.tag === "input" && n.type === "checkbox")[1];
  levelTick.checked = true;
  levelTick.fire("change");
  button(d, "Start the expedition").click();
  await tick();
  assert.equal(sent[0].route, "pulau-ubin-via-pulau-ketam");
  assert.equal(sent[0].level, "star_2");
});

test("Join: sit-on-top first, the level only if not; women only asks for My details", async () => {
  const { doc } = page();
  const sent = [], joined = [];
  const pg = { ...card(), available: true };
  openJoinSheet(pg, { levels: LEVELS, gender: null, nowIso: "2027-01-07T10:00:00", sportName: "Kayak", spotName: "Pasir Ris Beach (Carpark E)", routes: ROUTES },
    { api: async (m, p, b) => { sent.push([p, b]); return { ok: true, json: pg }; }, onJoined: (p) => joined.push(p.code) }, { doc });
  let d = doc.getElementById("wsk-group-join");
  assert.match(d.textContent, /Fri 8:00am we'll email you "Are you going\?" with tomorrow's conditions\. Answer by Sat 5:00am/);
  assert.match(d.textContent, /Who sees what\./);
  button(d, "Join").click();
  await tick();
  assert.match(doc.getElementById("wsk-group-join").textContent, /Say whether a sit-on-top is fine\./);
  d = doc.getElementById("wsk-group-join");
  button(d, "No, I'll say my level").click();
  d = doc.getElementById("wsk-group-join");
  assert.match(d.textContent, /Your kayak level/);
  button(d, "2 Star").click();
  button(doc.getElementById("wsk-group-join"), "Join").click();
  await tick();
  assert.deepEqual(sent, [["/api/groups/KAYAK-0109-0800-K7P/join", { sit_on_top_ok: false, level: "star_2" }]]);
  assert.deepEqual(joined, ["KAYAK-0109-0800-K7P"]);

  const details = [];
  openJoinSheet({ ...pg, women_only: true }, { levels: LEVELS, gender: null, nowIso: "2027-01-07T10:00:00", routes: ROUTES },
    { api: async () => ({ ok: false }), onDetails: () => details.push(1) }, { doc });
  d = doc.getElementById("wsk-group-join");
  assert.match(d.textContent, /This group is for women/);
  assert.match(d.textContent, /Please only choose Female if it's true for you\./);
  assert.equal(button(d, "Join"), undefined);
  button(d, "Open My details").click();
  assert.deepEqual(details, [1]);
});

test("Open to: weekends, morning and afternoon by default; saved through the API", async () => {
  const { doc } = page();
  const sent = [];
  openOpenToSheet({ sportName: "Kayak", sportSlug: "kayak", spotName: "Pasir Ris", spotSlug: "pasir-ris-beach-carpark-e" },
    { api: async (m, p, b) => { sent.push([m, p, b]); return { ok: true, json: { open_to: [] } }; } }, { doc });
  const d = doc.getElementById("wsk-open-to");
  button(d, "Afternoon").click();
  button(doc.getElementById("wsk-open-to"), "Save").click();
  await tick();
  assert.deepEqual(sent, [["POST", "/api/me/open-to", { sport: "kayak", spot: "pasir-ris-beach-carpark-e", days: "weekends", parts: ["am"] }]]);
  assert.match(doc.getElementById("wsk-open-to").textContent, /Saved\./);
});

test("asking to join an invite-only group through a member's link", async () => {
  const { doc } = page();
  const sent = [];
  const pg = { ...card(), available: true, asks: true, invited_by: "Ben K.", visibility: "invite_only" };
  openJoinSheet(pg, { levels: LEVELS, gender: null, nowIso: "2027-01-07T10:00:00", sportName: "Kayak", spotName: "Pasir Ris", routes: ROUTES },
    { api: async (m, p, b) => { sent.push([p, b]); return { ok: true, json: { ...pg, request: { waiting: true } } }; }, onJoined() {} }, { doc, token: "ben-tok" });
  let d = doc.getElementById("wsk-group-join");
  assert.match(d.textContent, /Ben K\. invited you/);
  assert.match(d.textContent, /This group is invite only, so Ann T\. \(the organiser\) approves each new member\. We'll email you when you're in\./);
  assert.equal(button(d, "Join"), undefined);
  button(d, "Yes").click();
  button(doc.getElementById("wsk-group-join"), "Ask to join").click();
  await tick();
  assert.deepEqual(sent, [["/api/groups/KAYAK-0109-0800-K7P/join", { sit_on_top_ok: true, t: "ben-tok" }]]);
});

test("a request waiting shows under Your groups", () => {
  assert.equal(groupLine(card({ spot: "x", waiting: true }), { spots: [], withDay: true, withSpot: true }).sub, "Waiting for the organiser \u00b7 3 of 5 joined");
});

test("the invitation people paste into WhatsApp: when, where, the link and how to join", async () => {
  const { shareText } = await import("../groups.js");
  const g = { code: "KAYAK-0102-1000-NBV", start: "2027-01-02T10:00:00", end: "2027-01-02T12:00:00", kind: "recreational", women_only: false };
  const t = shareText(g, { link: "https://www.watersportskaki.sg/app/?group=KAYAK-0102-1000-NBV", spot: "Pasir Ris Beach (Carpark E)", organiser: true });
  assert.equal(t.split("\n")[0], "\ud83d\udef6 Kayak kakis wanted! Sat 2 Jan, 10am\u201312pm at Pasir Ris Beach");
  assert.match(t, /Join my group on WaterSports Kaki, so nobody goes alone\. Recreational sit-on-top kayaks\. All levels welcome\./);
  assert.match(t, /\ud83d\udc49 Join: https:\/\/www\.watersportskaki\.sg\/app\/\?group=KAYAK-0102-1000-NBV\n\(group code KAYAK-0102-1000-NBV\)/);
  assert.match(t, /3\. Before the day, the organiser picks the operator and shares the meet-up time and place\n4\. From Fri 10:00am, confirm "I'm going" by Sat 7:00am\. No answer counts as not going\./);
  assert.match(t, /Why sign in rather than DM: you can chat with the group, .* stay connected with your kakis, so they can invite you to the next trip after this one ends\./);
  assert.match(t, /Each person pays the operator directly\./);
  assert.match(shareText(g, { link: "x", spot: "Pasir Ris Beach", needs: "1 Star" }), /Recreational sit-on-top kayaks\. 1 Star or above \(for the rental here\)\./);
  const ex = shareText({ ...g, kind: "expedition", women_only: true, start: "2027-01-02T08:00:00", end: "2027-01-02T13:00:00" },
    { link: "x", spot: "Pasir Ris", route: { name: "Pulau Ubin via Pulau Ketam", level: "2 Star" }, asks: true });
  assert.match(ex, /8am\u20131pm/);
  assert.match(ex, /Join our group .* Expedition: Pulau Ubin via Pulau Ketam, 2 Star or above\. Women only\./);
  assert.match(ex, /tap Ask to join \(the organiser approves\)/);
});

test("one Share invitation button: the phone's share menu, else copy and offer WhatsApp Web", async () => {
  const { shareButtons } = await import("../groups.js");
  const { doc } = page();
  const el = (tag, cls, text) => { const n = doc.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const shared = [];
  const nav = globalThis.navigator;
  Object.defineProperty(globalThis, "navigator", { value: { share: async (d) => shared.push(d.text) }, configurable: true });
  const one = shareButtons(el, "hello \ud83d\udef6");
  assert.match(one.textContent, /^Share invitationOpens your phone's share menu: WhatsApp, Telegram, Messages and more\./);
  button(one, "Share invitation").click();
  await tick();
  assert.deepEqual(shared, ["hello \ud83d\udef6"]);
  assert.equal(find(one, (n) => n.tag === "a")[0].hidden, true);
  const copied = [];
  Object.defineProperty(globalThis, "navigator", { value: { clipboard: { writeText: async (t) => copied.push(t) } }, configurable: true });
  const two = shareButtons(el, "hi");
  assert.match(two.textContent, /Copies the invitation, with the link, to paste anywhere\./);
  button(two, "Share invitation").click();
  await tick();
  assert.deepEqual(copied, ["hi"]);
  assert.ok(button(two, "Copied \u2713"));
  const wa = find(two, (n) => n.tag === "a")[0];
  assert.equal(wa.hidden, false);
  assert.equal(wa.href, "https://wa.me/?text=" + encodeURIComponent("hi"));
  Object.defineProperty(globalThis, "navigator", { value: nav, configurable: true });
});

test("the headline follows the sport, in WhatsApp and on the story", async () => {
  const { shareText, storyContent } = await import("../groups.js");
  const g = { code: "SAILING-0102-1000-ABC", start: "2027-01-02T10:00:00", end: "2027-01-02T12:00:00", kind: "recreational", sport: "sailing" };
  const t = shareText(g, { link: "x", spot: "Pasir Ris" });
  assert.equal(t.split("\n")[0], "\u26f5 Sailing kakis wanted! Sat 2 Jan, 10am\u201312pm at Pasir Ris");
  assert.match(t, /so nobody goes alone\. All levels welcome\./);
  const k = storyContent({ ...g, sport: "kayak", code: "KAYAK-0102-1000-NBV" }, { spot: "Pasir Ris Beach (Carpark E)" });
  assert.deepEqual(k, { headline: "Kayak kakis wanted!", chip: "\ud83d\udef6 Kayak \u00b7 All levels welcome", day: "Sat 2 Jan", time: "10am \u2013 12pm",
    spot: "Pasir Ris Beach", note: ["Recreational sit-on-top kayaks.", "Each person pays the operator directly."], later: "More details when the group is confirmed.", code: "KAYAK-0102-1000-NBV",
    footer: "Tap the link for details and to join" });
  const ex = storyContent({ ...g, sport: "kayak", kind: "expedition", women_only: true }, { spot: "Pasir Ris", route: { name: "Pulau Ubin via Pulau Ketam", level: "2 Star" } });
  assert.equal(ex.chip, "\ud83d\udef6 Kayak \u00b7 2 Star or above");
  assert.deepEqual(ex.note, ["Pulau Ubin via Pulau Ketam.", "Women only.", "Each person pays the operator directly."]);
  assert.equal(storyContent({ ...g, sport: "windsurf" }, { spot: "x" }).headline, "Windsurf kakis wanted!");
});


test("which app's browser this is, and the Chrome link for Android", async () => {
  const { inAppBrowser, chromeIntent, createBody, recallPhone, rememberPhone } = await import("../groups.js");
  assert.deepEqual(inAppBrowser("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) Mobile/15E148 Instagram 330.0"), { app: "Instagram", os: "ios" });
  assert.deepEqual(inAppBrowser("Mozilla/5.0 (Linux; Android 14) [FB_IAB/FB4A;FBAV/450.0;]"), { app: "Facebook", os: "android" });
  assert.equal(inAppBrowser("Mozilla/5.0 (iPhone) Version/17.5 Mobile/15E148 Safari/604.1"), null);
  assert.equal(chromeIntent("https://www.watersportskaki.sg/app/?group=X"), "intent://www.watersportskaki.sg/app/?group=X#Intent;scheme=https;package=com.android.chrome;end");
  const f = { sport: "kayak", spot: "s", start: "2027-01-09T08:00:00", kind: "recreational", maximum: 5, visibility: "public", sitOnTop: true };
  assert.equal(createBody(f).phone, undefined);
  assert.equal(createBody({ ...f, phone: " 9123 4567 " }).phone, "9123 4567");
  const store = { v: {}, getItem(k) { return this.v[k] ?? null; }, setItem(k, v) { this.v[k] = v; } };
  rememberPhone("+65 9123 4567", store);
  assert.equal(recallPhone(store), "+65 9123 4567");
});
