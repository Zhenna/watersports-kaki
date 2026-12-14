// Smoke tests for the Your activity card: the real app.js, run against a small fake page (the same fakes as the Plan
// ahead smoke test). The summary, the selection kept in this browser, and the level chips.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { upcomingDays } from "../lib.js";

const HTML = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const find = (n, p, out = []) => { if (p(n)) out.push(n); n.children.forEach((c) => find(c, p, out)); return out; };
const byClass = (n, c) => find(n, (x) => String(x.className).split(" ").includes(c));
const byTag = (n, t) => find(n, (x) => x.tag === t);
const text = (n) => n.textContent;

function mk(tag) {
  const n = { tag, children: [], attrs: {}, listeners: {}, className: "", _t: "", hidden: false, value: "", href: "", target: "", rel: "", type: "", open: false, style: {}, classList: { add() {}, remove() {} } };
  Object.defineProperty(n, "textContent", { get: () => n._t + n.children.map((c) => c.textContent).join(""), set: (v) => { n._t = v; n.children = []; } });
  Object.defineProperty(n, "innerHTML", { set() { throw new Error("innerHTML must not be used"); }, get() { throw new Error("innerHTML must not be used"); } });
  n.setAttribute = (k, v) => { n.attrs[k] = v; };
  n.appendChild = (c) => { n.children.push(c); return c; };
  n.append = (...cs) => cs.forEach((c) => n.appendChild(c));
  n.replaceChildren = (...cs) => { n.children = [...cs]; };
  n.addEventListener = (t, f) => { (n.listeners[t] ||= []).push(f); };
  n.click = () => (n.listeners.click || []).forEach((f) => f({ target: n }));
  n.fire = (t) => (n.listeners[t] || []).forEach((f) => f({ target: n }));
  n.focus = () => {};
  n.querySelector = (sel) => { const m = /\[data-k="(.+)"\]/.exec(sel); return m ? (find(n, (x) => x.attrs["data-k"] === m[1])[0] || null) : null; };
  return n;
}

const DAYS = upcomingDays();
const slot = (text, thundery = false, source = "nea_24h") => ({ text, thundery, source });
const fday = (d, over = {}) => ({
  date: d.iso, stale: false, wind: { knots_low: 5.4, knots_high: 10.8, direction: "NNE" },
  slots: { AM: slot("Partly Cloudy (Day)"), PM: slot("Thundery Showers", true) }, guidance: {},
  tide: { am: "Rising", pm: "Falling" },
  ...over,
});
const forecastPayload = (days = DAYS.slice(0, 4).map((d, i) => (i === 1 ? fday(d, { slots: { AM: slot("Showers"), PM: slot("Showers") } }) : fday(d)))) =>
  ({ available: true, horizon_days: 4, note: "NEA outlook", tide_note: "Predicted, not measured.", days });
const conditions = () => ({ spot: { slug: "east-coast-parkway-carpark-e5", name: "East Coast Parkway (Carpark E5)" }, activity: "windsurf", level: "beginner", generated_at: new Date().toISOString(),
  observations: { wind: null, wind_message: "x", gusts: null, lightning: null }, guidance: { status: "not_published", summary: "x", flags: [], review_status: "unreviewed" }, sources: [], official_advisories: [], disclaimer: "Information only." });

let runNo = 0;
const realInterval = globalThis.setInterval;
const realTimeout = globalThis.setTimeout;
// The app puts a 25 second timeout on each request. A test that leaves a request pending (to check the Loading state)
// would make the whole run wait for it, so long timers are told not to keep the process alive.
globalThis.setTimeout = (fn, ms, ...rest) => {
  const t = realTimeout(fn, ms, ...rest);
  if (ms >= 1000 && t && typeof t.unref === "function") t.unref();
  return t;
};
test.after(() => { globalThis.setInterval = realInterval; globalThis.setTimeout = realTimeout; });

// Starts the real app against a fake page. forecast: a payload, "fail", or "never" (still loading).

function storage(initial = {}) {
  const m = new Map(Object.entries(initial));
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => { m.set(k, String(v)); }, map: m };
}
let run = 0;
async function boot({ query = "", store = storage() } = {}) {
  const els = {};
  for (const m of HTML.matchAll(/id="([^"]+)"/g)) els[m[1]] = mk("el");
  const events = [];
  globalThis.document = { getElementById: (id) => els[id] || null, createElement: mk, head: null, body: mk("body"), addEventListener() {}, visibilityState: "visible" };
  globalThis.window = { wskTrack: (n, p) => { events.push([n, p]); return true; }, localStorage: store };
  globalThis.location = { href: "https://www.watersportskaki.sg/app/" + query, search: query };
  globalThis.history = { replaceState() {} };
  globalThis.setInterval = () => 0;
  globalThis.fetch = async (url) => {
    const u = String(url);
    if (u.includes("/catalog/activities")) return { ok: true, json: async () => ({ activities: [{ slug: "windsurf", name: "Windsurfing" }] }) };
    if (u.includes("/catalog/spots")) return { ok: true, json: async () => ({ spots: [
      { slug: "east-coast-parkway-carpark-e5", name: "East Coast Parkway (Carpark E5)" }, { slug: "changi-beach", name: "Changi Beach" }] }) };
    if (u.includes("/forecast")) return { ok: true, json: async () => forecastPayload() };
    if (u.includes("/conditions")) return { ok: true, json: async () => conditions() };
    return { ok: false, status: 404, json: async () => ({}) };
  };
  await import(`../app.js?card=${++run}`);
  const tick = () => new Promise((r) => setTimeout(r, 15));
  await tick(); await tick(); await tick();
  return { els, events, store, tick, saved: () => JSON.parse(store.map.get("wsk.activity.v1") || "null"),
    collapsed: () => els["activity-summary"].hidden === false && els["activity-form"].hidden === true };
}

test("a first visit, with no link and nothing saved, sees the whole card and no summary", async () => {
  const t = await boot();
  assert.equal(t.els["activity-form"].hidden, false);
  assert.equal(t.els["activity-summary"].hidden, true);
  assert.equal(t.collapsed(), false);
});

test("a link opens on the one-line summary of what it names, and the choice is kept in this browser", async () => {
  const t = await boot({ query: "?activity=windsurf&spot=changi-beach&level=intermediate" });
  assert.equal(t.collapsed(), true);
  assert.equal(text(t.els["summary-title"]), "Windsurfing \u00b7 Changi Beach");
  assert.equal(text(t.els["summary-detail"]), "Intermediate");
  assert.equal(t.els["activity-change"].attrs["aria-expanded"], "false");
  assert.deepEqual(t.saved(), { activity: "windsurf", spot: "changi-beach", level: "intermediate", trip: "rec", route: null });
});

test("a returning visitor with no link gets the selection saved last time, on the summary", async () => {
  const store = storage({ "wsk.activity.v1": JSON.stringify({ activity: "windsurf", spot: "changi-beach", level: "advanced", trip: "rec", route: null }) });
  const t = await boot({ store });
  assert.equal(t.collapsed(), true);
  assert.equal(text(t.els["summary-title"]), "Windsurfing \u00b7 Changi Beach");
  assert.equal(text(t.els["summary-detail"]), "Advanced");
});

test("a link wins over the saved selection", async () => {
  const store = storage({ "wsk.activity.v1": JSON.stringify({ activity: "windsurf", spot: "changi-beach", level: "advanced" }) });
  const t = await boot({ query: "?activity=windsurf&spot=east-coast-parkway-carpark-e5&level=beginner", store });
  assert.equal(text(t.els["summary-title"]), "Windsurfing \u00b7 East Coast Parkway (Carpark E5)");
  assert.equal(t.saved().spot, "east-coast-parkway-carpark-e5");
});

test("Change opens the card and Done closes it again", async () => {
  const t = await boot({ query: "?activity=windsurf&spot=changi-beach&level=beginner" });
  t.els["activity-change"].click();
  assert.equal(t.collapsed(), false);
  assert.equal(t.els["activity-change"].attrs["aria-expanded"], "true");
  t.els["activity-done"].click();
  assert.equal(t.collapsed(), true);
});

test("skill level is a row of chips; pressing one changes the level, the summary and what is saved", async () => {
  const t = await boot({ query: "?activity=windsurf&spot=changi-beach&level=beginner" });
  const chips = t.els.level.children;
  assert.deepEqual(chips.map(text), ["Never tried", "Beginner", "Intermediate", "Advanced"]);
  assert.deepEqual(chips.map((c) => c.attrs["aria-pressed"]), ["false", "true", "false", "false"]);
  chips.find((c) => text(c) === "Advanced").click();
  await t.tick();
  assert.deepEqual(t.els.level.children.map((c) => c.attrs["aria-pressed"]), ["false", "false", "false", "true"]);
  assert.equal(text(t.els["summary-detail"]), "Advanced");
  assert.equal(t.saved().level, "advanced");
  assert.ok(t.events.some((e) => e[0] === "skill_changed"));
});

test("a blocked browser storage changes nothing but the memory", async () => {
  const blocked = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); }, map: new Map() };
  const t = await boot({ query: "?activity=windsurf&spot=changi-beach&level=beginner", store: blocked });
  assert.equal(t.collapsed(), true);
  assert.equal(text(t.els["summary-title"]), "Windsurfing \u00b7 Changi Beach");
});
