// Groups (Phase 2A), part A: the groups card under Plan ahead and Right now, the "Start or join a group" sheet,
// the Join questions and the small Open to sheet. The rules live on the server (services/sessions); this file only
// shows what the API returns and sends what the person chose. A refusal comes back as a sentence, shown as it is.
//
// Times from the API are Singapore time without a zone ("2027-01-09T08:00:00"). They are read and written as
// such, never through the browser's own time zone.
//
// Everything is set with textContent, never innerHTML. It carries its own stylesheet, scoped to .wsk-gr.

export const GROUP_SPORTS = ["kayak"];
export const RECREATIONAL_HOURS = 2;
export const DEFAULT_MAX = 5;
export const MAX_SIZE = 12;
export const FIRST_START = 7 * 60;          // 7:00am
export const LAST_START = 17 * 60;          // 5:00pm
export const STEP = 30;                     // minutes between start times offered

/** Each sport as invitations say it. line: what to expect, for recreational groups (null: none yet). */
export const SPORT_WORDS = {
  kayak: { name: "Kayak", emoji: "\ud83d\udef6", line: "Recreational sit-on-top kayaks." },
  sailing: { name: "Sailing", emoji: "\u26f5", line: null },
  sup: { name: "SUP", emoji: "\ud83c\udfc4", line: null },
  windsurf: { name: "Windsurf", emoji: "\ud83c\udfc4", line: null },
};
export function sportWords(slug) {
  return SPORT_WORDS[slug] || { name: slug ? slug[0].toUpperCase() + slug.slice(1) : "Water", emoji: "\ud83c\udf0a", line: null };
}

export const STATUS_LABELS = { gathering: "Gathering", confirming: "Confirming", formed: "Group formed", needs_lead: "Needs a Lead",
  didnt_form: "Didn't form", cancelled: "Cancelled", completed: "Completed" };

const DAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// ---------- times (naive Singapore time) ----------
function parts(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/.exec(iso || "");
  if (!m) return null;
  return { y: +m[1], mo: +m[2], d: +m[3], h: +(m[4] || 0), mi: +(m[5] || 0) };
}
function asDate(iso) { const p = parts(iso); return p ? new Date(Date.UTC(p.y, p.mo - 1, p.d, p.h, p.mi)) : null; }
function isoOf(dt) {
  const z = (n) => String(n).padStart(2, "0");
  return `${dt.getUTCFullYear()}-${z(dt.getUTCMonth() + 1)}-${z(dt.getUTCDate())}T${z(dt.getUTCHours())}:${z(dt.getUTCMinutes())}:00`;
}
export function addHours(iso, h) { const dt = asDate(iso); return dt ? isoOf(new Date(dt.getTime() + h * 3600e3)) : null; }

/** "8:00am", "12:30pm". */
export function timeText(iso) {
  const p = parts(iso);
  if (!p) return "";
  const h12 = ((p.h + 11) % 12) + 1;
  return `${h12}:${String(p.mi).padStart(2, "0")}${p.h < 12 ? "am" : "pm"}`;
}
/** "8:00–10:00am", or "11:00am–1:00pm" when the halves differ. */
export function rangeText(a, b) {
  const x = timeText(a), y = timeText(b);
  return x.slice(-2) === y.slice(-2) ? `${x.slice(0, -2)}\u2013${y}` : `${x}\u2013${y}`;
}
/** "Sat 9 Jan". */
export function dayTitle(iso) {
  const dt = asDate(iso);
  return dt ? `${DAY[dt.getUTCDay()]} ${dt.getUTCDate()} ${MON[dt.getUTCMonth()]}` : "";
}
/** "Fri 8:00am". */
export function shortWhen(iso) { const dt = asDate(iso); return dt ? `${DAY[dt.getUTCDay()]} ${timeText(iso)}` : ""; }

/** Singapore time now, as a naive ISO string. */
export function sgtNowIso(now = new Date()) { return isoOf(new Date(now.getTime() + 8 * 3600e3)); }

export function countLabel(n) { return n > 0 ? `${n} group${n === 1 ? "" : "s"}` : ""; }

/** Start times offered on a day: every half hour from 7:00am to 5:00pm, and on today only those an hour or more away. */
export function startTimes(dayIso, nowIso) {
  const out = [];
  const day = (dayIso || "").slice(0, 10);
  for (let m = FIRST_START; m <= LAST_START; m += STEP) {
    const iso = `${day}T${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}:00`;
    if (nowIso && asDate(iso) - asDate(nowIso) < 3600e3) continue;
    out.push({ iso, label: timeText(iso) });
  }
  return out;
}

// ---------- words ----------
export function levelName(levels, key) {
  const l = (levels || []).find((x) => x.key === key);
  return l ? l.label : key || "";
}
export function routeOf(routes, slug) { return (routes || []).find((r) => r.slug === slug) || null; }
/** "Bedok Reservoir" from "Bedok Reservoir (Car Park A)": short enough for a list line. */
export function spotName(spots, slug) {
  const s = (spots || []).find((x) => x.slug === slug);
  return s ? s.name.replace(/\s*\(.*\)\s*$/, "") : slug || "";
}

/** One line in a list: "8:00am · Recreational" and "3 of 5 joined · started by Ann T.". */
export function groupLine(card, { routes, spots, withDay = false, withSpot = false } = {}) {
  const what = card.kind === "expedition" ? (routeOf(routes, card.route) || {}).name || "Expedition" : "Recreational";
  const head = [withDay ? dayTitle(card.start) : null, timeText(card.start), withSpot ? spotName(spots, card.spot) : what]
    .filter(Boolean).join(" \u00b7 ");
  const status = card.waiting ? "Waiting for the organiser" : STATUS_LABELS[card.status];
  const sub = [withSpot && status ? status : null, `${card.joined} of ${card.maximum} joined`,
    withSpot ? null : card.started_by ? `started by ${card.started_by}` : null].filter(Boolean).join(" \u00b7 ");
  return { code: card.code, day: (card.start || "").slice(0, 10), head, sub, womenOnly: !!card.women_only };
}

/** The groups card's model. resp is GET /api/groups; null while loading or when there's no answer. */
export function groupsModel({ resp, status, dayIso, sportName, sportSlug, spotShort, routes, spots, signedIn, today = false }) {
  const m = { dayTitle: dayTitle(dayIso), sport: sportName, openToText: `I'm open to any ${(sportName || "").toLowerCase()} \u00b7 ${spotShort}` };
  if (!GROUP_SPORTS.includes(sportSlug)) return null;
  if (!signedIn) return { ...m, kind: "signin" };
  if (status === "loading" || status === "idle") return { ...m, kind: "loading" };
  if (status !== "ok" || !resp) return { ...m, kind: "error" };
  const groups = (resp.groups || []).map((c) => groupLine(c, { routes }));
  const mine = (resp.mine || []).map((c) => groupLine(c, { routes, spots, withDay: true, withSpot: true }));
  return { ...m, kind: groups.length ? "list" : "none", today, groups, mine };
}

/** Group counts by day, for the day chips: {"2027-01-09": 2}. */
export function countsByDay(resp) {
  const out = {};
  for (const c of (resp && resp.counts) || []) out[c.day] = c.groups;
  return out;
}

/** "What happens next", from the start time. */
export function timeline({ start, kind, minimum, nowIso }) {
  const opens = addHours(start, -24), cutoff = addHours(start, -3);
  const soon = nowIso && asDate(opens) <= asDate(nowIso);
  const ahead = kind === "expedition"
    ? `${minimum} going and a Lead or guide: the expedition is on. Fewer: it doesn't go ahead. No answer counts as not going.`
    : `${minimum} going: the group is on. Fewer: it doesn't go ahead. No answer counts as not going.`;
  const rows = [];
  if (!soon) rows.push({ when: `Until ${shortWhen(opens)}`, what: "People join. You can change the day, time and size." });
  rows.push({ when: soon ? "Straight away" : shortWhen(opens),
    what: "Everyone, you too, is asked \"Are you going?\" The first I'm going closes the group to new people." });
  rows.push({ when: shortWhen(cutoff), what: ahead });
  return rows;
}

/** What the Start form sends (POST /api/groups). */
export function createBody(f) {
  const body = {
    sport: f.sport, spot: f.spot, start: f.start, kind: f.kind, maximum: f.maximum,
    visibility: f.visibility, women_only: !!f.womenOnly, check_with_operator: !!f.checkWithOperator,
  };
  if ((f.phone || "").trim()) body.phone = f.phone.trim();
  if (f.idea) body.idea = f.idea;
  if (f.kind === "expedition") { body.route = f.route; body.level = f.levelTick ? f.routeLevel : null; body.sit_on_top_ok = null; }
  else if (f.sitOnTop === false) { body.sit_on_top_ok = false; body.level = f.level || null; }
  else body.sit_on_top_ok = true;
  return body;
}

/** A problem to show before sending, or "". */
export function startProblem(f) {
  if (!f.start) return "Pick a start time.";
  if (f.kind === "expedition" && !f.route) return "Pick a route.";
  if (f.kind === "expedition" && !f.levelTick) return "Tick the level line to start an expedition.";
  if (f.kind !== "expedition" && f.sitOnTop === false && !f.level) return "Pick your kayak level, or say a sit-on-top is fine.";
  return "";
}

/** The organiser's number, kept in this browser so the next group's form has it already. */
export function recallPhone(store = safeStorage()) { try { return (store && store.getItem("wsk-phone")) || ""; } catch { return ""; } }
export function rememberPhone(v, store = safeStorage()) { try { if (store) store.setItem("wsk-phone", v || ""); } catch { /* fine */ } }
function safeStorage() { try { return globalThis.localStorage || null; } catch { return null; } }

/** Which app's own browser this is, if any: their sign-in pages can't use Google. {app, os} or null. */
export function inAppBrowser(ua = (globalThis.navigator && globalThis.navigator.userAgent) || "") {
  const app = /Instagram/i.test(ua) ? "Instagram" : /Barcelona/.test(ua) ? "Threads"
    : /FBAN|FBAV|FB_IAB|FB4A|FBIOS/.test(ua) ? "Facebook" : /BytedanceWebview|musical_ly|TikTok/i.test(ua) ? "TikTok"
      : /LinkedInApp/i.test(ua) ? "LinkedIn" : null;
  if (!app) return null;
  return { app, os: /iPhone|iPad|iPod/i.test(ua) ? "ios" : /Android/i.test(ua) ? "android" : "other" };
}

/** On Android, a link that opens this page in Chrome instead of the app's browser. */
export function chromeIntent(href) {
  try {
    const u = new URL(href);
    return `intent://${u.host}${u.pathname}${u.search}${u.hash}#Intent;scheme=${u.protocol.replace(":", "")};package=com.android.chrome;end`;
  } catch { return null; }
}

/** What Join sends (POST /api/groups/{code}/join). */
export function joinBody(a, kind) {
  if (kind === "expedition") return { level: a.levelTick ? a.routeLevel : null };
  return a.sitOnTop === false ? { sit_on_top_ok: false, level: a.level || null } : { sit_on_top_ok: true };
}
export function joinProblem(a, kind) {
  if (kind === "expedition") return a.levelTick ? "" : "Tick the level line to join.";
  if (a.sitOnTop === null || a.sitOnTop === undefined) return "Say whether a sit-on-top is fine.";
  if (a.sitOnTop === false && !a.level) return "Pick your kayak level.";
  return "";
}

export function problemText(r) {
  if (!r) return "Something went wrong. Try again.";
  if (r.status === 0) return "Can't reach WaterSports Kaki right now. Try again shortly.";
  const d = r.json && r.json.detail;
  if (r.status === 409 && typeof d === "string") return d;
  if (r.status === 422 && typeof d === "string") return d;
  if (r.status === 404) return "That group isn't available.";
  if (r.status === 429) return "That's a lot at once. Wait a minute and try again.";
  if (r.status === 401 || r.status === 403) return "Sign in again to carry on.";
  return "Something went wrong. Try again.";
}

/** The link to a group's page: invite-only groups carry their token. */
export function groupLink(base, code, token) {
  const u = new URL(base);
  u.search = "";
  u.hash = "";
  u.searchParams.set("group", code);
  if (token) u.searchParams.set("t", token);
  return u.toString();
}

// ---------- drawing ----------
export const GROUPS_CSS = `
.wsk-gr h2{margin:0 0 4px;font-size:1.15rem;color:#0d2c5b}
.wsk-gr .wsk-gr-p{margin:0 0 12px;color:#4b5d7c;font-size:.9rem;line-height:1.4}
.wsk-gr .wsk-gr-row{display:flex;align-items:center;gap:10px;padding:11px 0;border-top:1px solid #e6ecf5}
.wsk-gr .wsk-gr-row:first-of-type{border-top:none}
.wsk-gr .wsk-gr-tx{flex:1;min-width:0;line-height:1.3}
.wsk-gr .wsk-gr-tx b{display:block;color:#0d2c5b;font-size:1rem}
.wsk-gr .wsk-gr-tx small{color:#5b6b86;font-size:.82rem}
.wsk-gr .wsk-gr-wo{display:inline-block;margin-left:6px;font-size:.66rem;font-weight:700;letter-spacing:.04em;color:#9c2d6b;background:#fbe4f0;border-radius:6px;padding:1px 6px;vertical-align:middle}
.wsk-gr button{font:inherit;cursor:pointer}
.wsk-gr .wsk-gr-sm{flex:none;border:1.5px solid #c5d3e8;background:#fff;color:#1565c0;font-weight:700;border-radius:12px;padding:7px 16px;width:auto}
.wsk-gr .wsk-gr-big{display:block;width:100%;margin-top:12px;border:1.5px solid #c5d3e8;background:#fff;color:#1565c0;font-weight:700;font-size:1rem;border-radius:14px;padding:11px}
.wsk-gr .wsk-gr-big.primary{background:#1565c0;border-color:#1565c0;color:#fff}
.wsk-gr .wsk-gr-link{border:none;background:none;padding:0;color:#1565c0;text-decoration:underline;font-size:inherit;width:auto}
.wsk-gr .wsk-gr-foot{margin:12px 0 0;color:#5b6b86;font-size:.88rem}
.wsk-gr .wsk-gr-msg{margin:10px 0 0;padding:10px 12px;border-radius:12px;background:#e7f4ea;color:#1d4d2b;font-size:.9rem}
.wsk-gr .wsk-gr-msg.err{background:#fdecec;color:#7a1f1f}
.wsk-gr-mine{margin-top:14px}
.wsk-pc-chip small.wsk-gc,.wsk-ex-chip small.wsk-gc{display:block;font-size:.68rem;font-weight:700;color:#1d7a3a;line-height:1.1;margin-top:1px;white-space:nowrap}

dialog.wsk-gs{width:min(560px,100vw);max-width:100vw;max-height:100dvh;height:100dvh;margin:0 auto;padding:0;border:none;background:#f3f6fb;color:#0d2c5b}
@media (min-width:600px){dialog.wsk-gs{height:auto;max-height:92dvh;margin:4vh auto;border-radius:20px}}
dialog.wsk-gs::backdrop{background:rgba(13,44,91,.45)}
.wsk-gs .wsk-gs-in{padding:16px 16px 28px}
.wsk-gs .wsk-gs-top{display:flex;align-items:flex-start;gap:10px}
.wsk-gs .wsk-gs-top h2{flex:1;margin:0;font-size:1.45rem;color:#0d2c5b}
.wsk-gs .wsk-gs-x{padding:0;border:none;background:#e3eaf5;color:#0d2c5b;border-radius:50%;width:34px;height:34px;font-size:1.1rem;flex:none;cursor:pointer}
.wsk-gs .wsk-gs-sub{margin:4px 0 14px;color:#4b5d7c;font-size:.9rem;line-height:1.4}
.wsk-gs .wsk-gs-box{background:#fff;border:1px solid #dbe3f0;border-radius:16px;padding:14px;margin-bottom:12px}
.wsk-gs .wsk-gs-box.blue{border:1.5px solid #1565c0}
.wsk-gs .wsk-gs-box.info{background:#e3f0fd;border-color:#c5dbf5;font-size:.9rem;line-height:1.45}
.wsk-gs .wsk-gs-box h3{margin:0 0 4px;font-size:1.02rem;color:#0d2c5b}
.wsk-gs .wsk-gs-lab{display:block;margin:14px 0 6px;font-size:.72rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#4b5d7c}
.wsk-gs .wsk-gs-lab:first-child{margin-top:0}
.wsk-gs .wsk-gs-or{margin:16px 2px 8px;font-size:.72rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#4b5d7c}
.wsk-gs .wsk-gs-note{margin:6px 0 0;color:#4b5d7c;font-size:.84rem;line-height:1.4}
.wsk-gs .wsk-gs-warn{background:#fff6e0;border:1px solid #f1dba5;color:#5a4300;border-radius:14px;padding:11px 13px;font-size:.88rem;line-height:1.4;margin-bottom:12px}
.wsk-gs button{width:auto}
.wsk-gs .wsk-gs-days{display:flex;gap:5px}
.wsk-gs .wsk-gs-day{flex:1;min-width:0;text-align:center;border:1.5px solid #dbe3f0;border-radius:12px;padding:6px 4px;background:#fff;color:#42557a;font:inherit;font-size:.72rem;cursor:pointer}
.wsk-gs .wsk-gs-day b{display:block;font-size:1.05rem;color:#0d2c5b}
.wsk-gs .wsk-gs-day.on{border-color:#1565c0;background:#e3f0fd}
.wsk-gs select{width:100%;font:inherit;font-size:1rem;padding:9px 10px;border:1.5px solid #c5d3e8;border-radius:12px;background:#fff;color:#0d2c5b}
.wsk-gs .wsk-gs-input{width:100%;box-sizing:border-box;font:inherit;font-size:1rem;padding:10px 12px;border:1.5px solid #c5d3e8;border-radius:12px;background:#fff;color:#0d2c5b}
.wsk-gs .wsk-gs-seg{display:inline-flex;background:#e8eef8;border-radius:12px;padding:3px;gap:3px}
.wsk-gs .wsk-gs-seg button{width:auto;font:inherit;font-size:.92rem;font-weight:600;color:#42557a;background:transparent;border:none;border-radius:9px;padding:7px 14px;cursor:pointer;width:auto}
.wsk-gs .wsk-gs-seg button.on{background:#fff;color:#0d2c5b;box-shadow:0 1px 3px rgba(13,44,91,.15)}
.wsk-gs .wsk-gs-size{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.wsk-gs .wsk-gs-size span{flex:1;min-width:150px;color:#4b5d7c;font-size:.88rem}
.wsk-gs .wsk-gs-step{width:34px;padding:0;height:34px;border-radius:10px;border:1.5px solid #c5d3e8;background:#fff;color:#1565c0;font-weight:700;font-size:1.1rem;cursor:pointer}
.wsk-gs .wsk-gs-step:disabled{opacity:.4;cursor:default}
.wsk-gs .wsk-gs-n{min-width:26px;text-align:center;font-weight:700;font-size:1.2rem}
.wsk-gs .wsk-share [hidden]{display:none!important}
.wsk-gs .wsk-share{margin-bottom:10px}
.wsk-gs .wsk-share a{display:flex;align-items:center;justify-content:center}
.wsk-gs .wsk-gs-two{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.wsk-gs .wsk-gs-two button,.wsk-gs .wsk-gs-go,.wsk-gs .wsk-gs-copy{width:100%}
.wsk-gs .wsk-gs-pick{border:1.5px solid #c5d3e8;background:#fff;color:#0d2c5b;font:inherit;font-weight:600;border-radius:12px;padding:10px 6px;cursor:pointer}
.wsk-gs .wsk-gs-pick.on{border-color:#1565c0;background:#e3f0fd}
.wsk-gs .wsk-gs-chips{display:flex;gap:6px;flex-wrap:wrap}
.wsk-gs .wsk-gs-chip{border:1.5px solid #c5d3e8;background:#fff;color:#0d2c5b;font:inherit;font-size:.9rem;font-weight:600;border-radius:999px;padding:6px 12px;cursor:pointer}
.wsk-gs .wsk-gs-chip.on{border-color:#1565c0;background:#e3f0fd}
.wsk-gs .wsk-gs-tick{display:flex;gap:10px;align-items:flex-start;margin-top:12px;font-size:.92rem;line-height:1.4;cursor:pointer}
.wsk-gs .wsk-gs-tick input{width:20px;height:20px;margin:1px 0 0;flex:none;accent-color:#1565c0}
.wsk-gs .wsk-gs-tick small{color:#4b5d7c}
.wsk-gs .wsk-gs-toggle{display:flex;gap:12px;align-items:flex-start;padding-top:12px;margin-top:12px;border-top:1px solid #e6ecf5}
.wsk-gs .wsk-gs-toggle div{flex:1}
.wsk-gs .wsk-gs-toggle input{width:22px;height:22px;accent-color:#1565c0;flex:none}
.wsk-gs .wsk-gs-line{display:grid;grid-template-columns:110px 1fr;gap:10px;padding:6px 0;font-size:.9rem;line-height:1.4}
.wsk-gs .wsk-gs-line b{color:#0d2c5b}
.wsk-gs .wsk-gs-go{display:block;width:100%;border:none;border-radius:14px;background:#1565c0;color:#fff;font:inherit;font-weight:700;font-size:1.05rem;padding:13px;cursor:pointer}
.wsk-gs .wsk-gs-go:disabled{background:#c5d3e8;cursor:default}
.wsk-gs .wsk-gs-err{margin:8px 0 0;color:#a32020;font-size:.9rem}
.wsk-gs .wsk-gs-ok{text-align:center;padding:10px 0}
.wsk-gs .wsk-gs-code{display:inline-block;font-family:ui-monospace,Menlo,monospace;font-weight:700;color:#1565c0;background:#e3f0fd;border-radius:8px;padding:3px 8px;margin:4px 0}
.wsk-gs .wsk-gs-copy{display:block;width:100%;margin-top:10px;border:1.5px solid #c5d3e8;border-radius:14px;background:#fff;color:#1565c0;font:inherit;font-weight:700;padding:11px;cursor:pointer}
.wsk-gs .wsk-gs-sm{flex:none;border:1.5px solid #c5d3e8;background:#fff;color:#1565c0;font:inherit;font-weight:700;border-radius:12px;padding:6px 14px;cursor:pointer}
.wsk-gs .wsk-gs-row{display:flex;align-items:center;gap:10px;padding:9px 0;border-top:1px solid #e6ecf5}
.wsk-gs .wsk-gs-row:first-of-type{border-top:none}
.wsk-gs .wsk-gs-row div{flex:1;line-height:1.3}
.wsk-gs .wsk-gs-row b{display:block}
.wsk-gs .wsk-gs-row small{color:#5b6b86}
`;

function injectCss(doc) {
  if (!doc.head || doc.getElementById("wsk-gr-css")) return;
  const s = doc.createElement("style");
  s.id = "wsk-gr-css";
  s.textContent = GROUPS_CSS;
  doc.head.appendChild(s);
}
function mk(doc) {
  return (tag, cls, text) => {
    const n = doc.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  };
}
function button(el, cls, text, fn) {
  const b = el("button", cls, text);
  b.type = "button";
  if (fn) b.addEventListener("click", fn);
  return b;
}

/** The groups card. m from groupsModel; h: onSignIn, onJoin(code), onStart(), onOpenTo(), onOpen(code). */
export function renderGroupsCard(host, m, h, { doc = globalThis.document, message = null } = {}) {
  if (!host) return;
  if (!m) { host.replaceChildren(); host.hidden = true; return; }
  injectCss(doc);
  const el = mk(doc);
  host.hidden = false;
  host.classList && host.classList.add("wsk-gr");
  host.replaceChildren();
  const on = m.today ? "today" : `on ${m.dayTitle}`;

  if (m.kind === "signin") {
    host.appendChild(el("h2", null, "Paddle with others"));
    host.appendChild(el("p", "wsk-gr-p", "Sign in to see groups you can join, or start one. Everyone confirms the day before, when the forecast is firmer."));
    host.appendChild(button(el, "wsk-gr-big", "Sign in", h.onSignIn));
    return;
  }
  if (m.kind === "loading") {
    host.appendChild(el("h2", null, `Groups ${on}`));
    host.appendChild(el("p", "wsk-gr-p", "Looking for groups\u2026"));
    return;
  }
  if (m.kind === "error") {
    host.appendChild(el("h2", null, `Groups ${on}`));
    host.appendChild(el("p", "wsk-gr-p", "Groups can't be shown right now. Try again shortly."));
    return;
  }
  if (m.kind === "list") {
    host.appendChild(el("h2", null, `Groups ${on}`));
    for (const g of m.groups) {
      const row = el("div", "wsk-gr-row");
      const tx = el("div", "wsk-gr-tx");
      const b = el("b", null, g.head);
      if (g.womenOnly) b.appendChild(el("span", "wsk-gr-wo", "WOMEN ONLY"));
      tx.appendChild(b);
      tx.appendChild(el("small", null, g.sub));
      row.appendChild(tx);
      const j = button(el, "wsk-gr-sm", "Join", () => h.onJoin(g.code));
      j.setAttribute("aria-label", `Join the ${g.head} group`);
      row.appendChild(j);
      host.appendChild(row);
    }
    host.appendChild(button(el, "wsk-gr-big", `Start a group ${on}`, h.onStart));
    const foot = el("p", "wsk-gr-foot", m.today ? "Busy today? " : "Busy that day? ");
    foot.appendChild(button(el, "wsk-gr-link", m.openToText, h.onOpenTo));
    host.appendChild(foot);
  } else {
    host.appendChild(el("h2", null, `No groups ${on} yet`));
    host.appendChild(el("p", "wsk-gr-p", "Start one and others can join you. Everyone confirms the day before, when the forecast is firmer."));
    host.appendChild(button(el, "wsk-gr-big primary", `Start a group ${on}`, h.onStart));
    const foot = el("p", "wsk-gr-foot", "Or ");
    foot.appendChild(button(el, "wsk-gr-link", m.openToText, h.onOpenTo));
    foot.appendChild(doc.createTextNode ? doc.createTextNode(", and we'll email you when a group appears.") : el("span", null, ", and we'll email you when a group appears."));
    host.appendChild(foot);
  }
  if (message) host.appendChild(el("p", `wsk-gr-msg${message.error ? " err" : ""}`, message.text));
  if (m.mine && m.mine.length) {
    const mine = el("div", "wsk-gr-mine");
    mine.appendChild(el("h2", null, "Your groups"));
    for (const g of m.mine) {
      const row = el("div", "wsk-gr-row");
      const tx = el("div", "wsk-gr-tx");
      tx.appendChild(el("b", null, g.head));
      tx.appendChild(el("small", null, g.sub));
      row.appendChild(tx);
      row.appendChild(button(el, "wsk-gr-sm", "Open", () => h.onOpen(g.code)));
      mine.appendChild(row);
    }
    host.appendChild(mine);
  }
}

/** Adds "N groups" under each day chip that has groups. chips: the day buttons in order; days: their ISO dates. */
export function markChips(chips, days, counts, doc = globalThis.document) {
  (chips || []).forEach((c, i) => {
    const old = c.querySelector && c.querySelector("small.wsk-gc");
    if (old) old.remove();
    if (c.dataset && c.dataset.label) c.setAttribute("aria-label", c.dataset.label);
    const n = counts[(days[i] || "").slice(0, 10)] || 0;
    if (!n) return;
    const s = doc.createElement("small");
    s.className = "wsk-gc";
    s.textContent = countLabel(n);
    c.appendChild(s);
    if (!c.dataset) return;
    if (c.dataset.label === undefined) c.dataset.label = c.getAttribute("aria-label") || "";
    if (c.dataset.label) c.setAttribute("aria-label", `${c.dataset.label}, ${countLabel(n)}`);
  });
}

// ---------- sheets ----------
function sheet(doc, id, title, sub) {
  injectCss(doc);
  let d = doc.getElementById(id);
  if (!d) {
    d = doc.createElement("dialog");
    d.id = id;
    d.className = "wsk-gs";
    doc.body.appendChild(d);
  }
  const el = mk(doc);
  d.replaceChildren();
  const inner = el("div", "wsk-gs-in");
  const top = el("div", "wsk-gs-top");
  const h = el("h2", null, title);
  h.id = `${id}-title`;
  d.setAttribute("aria-labelledby", h.id);
  top.appendChild(h);
  const x = button(el, "wsk-gs-x", "\u2715", () => d.close());
  x.setAttribute("aria-label", "Close");
  top.appendChild(x);
  inner.appendChild(top);
  if (sub) inner.appendChild(el("p", "wsk-gs-sub", sub));
  d.appendChild(inner);
  return { d, inner, el };
}
function show(d) { if (!d.open) d.showModal(); }

/** The sheet's building blocks, for group-page.js. */
export const ui = { sheet, show, seg, tick, button, mk, injectCss, sitOnTopBlock };

function seg(el, options, value, fn) {
  const s = el("div", "wsk-gs-seg");
  for (const [v, label] of options) {
    const b = button(el, v === value ? "on" : "", label, () => fn(v));
    b.setAttribute("aria-pressed", String(v === value));
    s.appendChild(b);
  }
  return s;
}
function tick(el, checked, strong, rest, fn) {
  const l = el("label", "wsk-gs-tick");
  const i = el("input");
  i.type = "checkbox";
  i.checked = !!checked;
  i.addEventListener("change", () => fn(i.checked));
  l.appendChild(i);
  const t = el("span");
  if (strong) t.appendChild(el("b", null, strong));
  if (rest) t.appendChild(el("small", null, ` ${rest}`));
  l.appendChild(t);
  return l;
}

/** The sit-on-top question, then the level chips if not. a: {sitOnTop, level}. */
function sitOnTopBlock(el, a, levels, redraw, { note } = {}) {
  const box = el("div");
  box.appendChild(el("h3", null, "Happy to paddle a sit-on-top kayak?"));
  const two = el("div", "wsk-gs-two");
  const yes = button(el, `wsk-gs-pick${a.sitOnTop === true ? " on" : ""}`, "Yes", () => { a.sitOnTop = true; a.level = null; redraw(); });
  const no = button(el, `wsk-gs-pick${a.sitOnTop === false ? " on" : ""}`, "No, I'll say my level", () => { a.sitOnTop = false; redraw(); });
  yes.setAttribute("aria-pressed", String(a.sitOnTop === true));
  no.setAttribute("aria-pressed", String(a.sitOnTop === false));
  two.appendChild(yes);
  two.appendChild(no);
  box.appendChild(two);
  if (a.sitOnTop === false) {
    box.appendChild(el("span", "wsk-gs-lab", "Your kayak level"));
    const chips = el("div", "wsk-gs-chips");
    for (const l of levels) {
      const c = button(el, `wsk-gs-chip${a.level === l.key ? " on" : ""}`, l.label, () => { a.level = l.key; redraw(); });
      c.setAttribute("aria-pressed", String(a.level === l.key));
      chips.appendChild(c);
    }
    box.appendChild(chips);
    box.appendChild(el("p", "wsk-gs-note", note || "Your own statement. Only the organiser sees it next to your name, to plan the kayaks."));
  }
  return box;
}

const WHO_SEES = "Members see your display name and group totals: levels, gender and age bands, including yours. "
  + "In a small group, totals can show your details, and you can leave quietly at any time.";

/**
 * The "Start or join a group" sheet.
 * ctx: {sport:{slug,name}, spot:{slug,name}, days:[{iso,short,num}], dayIso, nowIso, routes, levels, equipment,
 *       kind ("recreational"|"expedition"), route, alreadyFor(day) → groupLines you could join that day, gender}
 * h: api(method, path, body) → {ok,status,json}; onJoin(code); onCreated(page); link(code, token)
 */
export function openStartSheet(ctx, h, { doc = globalThis.document } = {}) {
  const f = {
    sport: ctx.sport.slug, spot: ctx.spot.slug, day: ctx.dayIso.slice(0, 10), start: null,
    kind: ctx.kind === "expedition" && (ctx.routes || []).length ? "expedition" : "recreational",
    route: ctx.route || ((ctx.routes || [])[0] || {}).slug || null, maximum: DEFAULT_MAX, visibility: "public",
    womenOnly: !!ctx.womenOnly, sitOnTop: true, level: null, levelTick: false, checkWithOperator: false,
    phone: recallPhone(), idea: ctx.idea || null,
  };
  let error = "", busy = false;
  const already = {};                      // day → lines, or "loading"
  function loadAlready(day) {
    if (already[day] || !ctx.alreadyFor) return;
    already[day] = "loading";
    Promise.resolve(ctx.alreadyFor(day)).then((lines) => { already[day] = lines || []; }, () => { already[day] = []; })
      .then(() => { const d = doc.getElementById("wsk-group-start"); if (d && d.open && !busy && f.day === day && !created) draw(); });
  }
  let created = false;
  const pickStart = () => {
    const times = startTimes(f.day, ctx.nowIso);
    if (!times.some((t) => t.iso === f.start)) {
      const eight = times.find((t) => t.iso.endsWith("T08:00:00"));
      f.start = (eight || times[0] || {}).iso || null;
    }
    return times;
  };

  function draw() {
    const { d, inner, el } = sheet(doc, "wsk-group-start", "Start or join a group",
      `From the ${ctx.spot.name} conditions page. WSK confirms every group with its members the day before.`);
    const times = pickStart();
    const route = routeOf(ctx.routes, f.route);
    const routeLevel = route ? route.min_level : null;
    const minimum = f.kind === "expedition" && route ? Math.max(2, +route.min_paddlers || 2) : 2;
    if (f.maximum < minimum) f.maximum = minimum;
    loadAlready(f.day);
    const here = Array.isArray(already[f.day]) ? already[f.day] : [];

    if (here.length) {
      const box = el("div", "wsk-gs-box blue");
      box.appendChild(el("h3", null, `Already on ${dayTitle(f.day)} at ${ctx.spot.short || ctx.spot.name}`));
      box.appendChild(el("p", "wsk-gs-note", "Joining one fills it sooner. Shown: groups you can join that are still open to new people."));
      for (const g of here) {
        const row = el("div", "wsk-gs-row");
        const tx = el("div");
        tx.appendChild(el("b", null, g.head));
        tx.appendChild(el("small", null, g.sub));
        row.appendChild(tx);
        row.appendChild(button(el, "wsk-gs-sm", "Join", () => { d.close(); h.onJoin(g.code); }));
        box.appendChild(row);
      }
      inner.appendChild(box);
      inner.appendChild(el("p", "wsk-gs-or", "Or start your own"));
    }

    const box = el("div", "wsk-gs-box");
    box.appendChild(el("span", "wsk-gs-lab", "Where and what"));
    box.appendChild(el("b", null, `${ctx.sport.name} \u00b7 ${ctx.spot.name}`));

    box.appendChild(el("span", "wsk-gs-lab", "Day"));
    const days = el("div", "wsk-gs-days");
    for (const day of ctx.days) {
      const on = day.iso.slice(0, 10) === f.day;
      const b = button(el, `wsk-gs-day${on ? " on" : ""}`, null, () => { f.day = day.iso.slice(0, 10); error = ""; draw(); });
      b.appendChild(el("span", null, day.short.toUpperCase()));
      b.appendChild(el("b", null, String(day.num)));
      b.setAttribute("aria-pressed", String(on));
      b.setAttribute("aria-label", dayTitle(day.iso));
      days.appendChild(b);
    }
    box.appendChild(days);

    const tl = el("label", "wsk-gs-lab", "Start time");
    tl.htmlFor = "wsk-gs-time";
    box.appendChild(tl);
    if (times.length) {
      const sel = el("select");
      sel.id = "wsk-gs-time";
      for (const t of times) {
        const o = el("option", null, t.label);
        o.value = t.iso;
        if (t.iso === f.start) o.selected = true;
        sel.appendChild(o);
      }
      sel.addEventListener("change", () => { f.start = sel.value; draw(); });
      box.appendChild(sel);
    } else {
      box.appendChild(el("p", "wsk-gs-note", "It's too late to start a group today. Pick another day."));
    }

    if ((ctx.routes || []).length) {
      box.appendChild(el("span", "wsk-gs-lab", "Type"));
      box.appendChild(seg(el, [["recreational", "Recreational"], ["expedition", "Expedition"]], f.kind, (v) => { f.kind = v; error = ""; draw(); }));
    }
    if (f.kind === "expedition") {
      const rl = el("label", "wsk-gs-lab", "Route");
      rl.htmlFor = "wsk-gs-route";
      box.appendChild(rl);
      const sel = el("select");
      sel.id = "wsk-gs-route";
      for (const r of ctx.routes) {
        const o = el("option", null, r.name);
        o.value = r.slug;
        if (r.slug === f.route) o.selected = true;
        sel.appendChild(o);
      }
      sel.addEventListener("change", () => { f.route = sel.value; f.levelTick = false; draw(); });
      box.appendChild(sel);
      if (route) {
        const facts = el("p", "wsk-gs-note");
        facts.appendChild(el("b", null, `${levelName(ctx.levels, routeLevel)} or above`));
        facts.appendChild(el("span", null, ` \u00b7 ${route.distance_km} km \u00b7 about ${route.window_hours} hours \u00b7 at least ${minimum} paddlers`));
        box.appendChild(facts);
      }
    } else if (f.start) {
      box.appendChild(el("p", "wsk-gs-note",
        `Planned for ${RECREATIONAL_HOURS} hours (${rangeText(f.start, addHours(f.start, RECREATIONAL_HOURS))}). You can decide on the spot to paddle longer or shorter.`));
    }

    box.appendChild(el("span", "wsk-gs-lab", "Group size"));
    const size = el("div", "wsk-gs-size");
    size.appendChild(el("span", null, f.kind === "expedition" ? `At least ${minimum} (the route's minimum)` : `At least ${minimum} (WSK's minimum)`));
    size.appendChild(el("small", null, "Up to"));
    const minus = button(el, "wsk-gs-step", "\u2212", () => { f.maximum -= 1; draw(); });
    minus.disabled = f.maximum <= minimum;
    minus.setAttribute("aria-label", "Fewer");
    const plus = button(el, "wsk-gs-step", "+", () => { f.maximum += 1; draw(); });
    plus.disabled = f.maximum >= MAX_SIZE;
    plus.setAttribute("aria-label", "More");
    const n = el("b", "wsk-gs-n", String(f.maximum));
    n.setAttribute("aria-live", "polite");
    size.appendChild(minus);
    size.appendChild(n);
    size.appendChild(plus);
    box.appendChild(size);
    box.appendChild(el("p", "wsk-gs-note", `The ${ctx.equipment || "kayaks"} the operator has on the day set the real limit. Someone in the group checks with them.`));
    const pay = el("p", "wsk-gs-note");
    pay.appendChild(el("b", null, "Each person pays the operator directly."));
    pay.appendChild(el("span", null, " WSK never handles money, and nobody should pay on another member's behalf."));
    box.appendChild(pay);

    box.appendChild(el("span", "wsk-gs-lab", "Who can join"));
    box.appendChild(seg(el, [["public", "Public"], ["invite_only", "Invite only"]], f.visibility, (v) => { f.visibility = v; draw(); }));
    box.appendChild(el("p", "wsk-gs-note", f.visibility === "public"
      ? "Shown to people on this spot's Plan ahead, and anyone with the code."
      : "Only people with your link can see and join it."));

    const wo = el("label", "wsk-gs-toggle");
    const woTx = el("div");
    woTx.appendChild(el("b", null, "Women only"));
    woTx.appendChild(el("p", "wsk-gs-note", ctx.gender === "woman"
      ? "Only members who say Female in My details can join."
      : "To start a women-only group, choose Female in My details."));
    wo.appendChild(woTx);
    const woIn = el("input");
    woIn.type = "checkbox";
    woIn.checked = f.womenOnly;
    woIn.disabled = ctx.gender !== "woman";
    woIn.addEventListener("change", () => { f.womenOnly = woIn.checked; });
    wo.appendChild(woIn);
    box.appendChild(wo);

    const you = el("div", "wsk-gs-toggle");
    const youIn = el("div");
    if (f.kind === "expedition") {
      youIn.appendChild(tick(el, f.levelTick, `I hold ${levelName(ctx.levels, routeLevel)} or above for ${ctx.sport.name.toLowerCase()}.`,
        "Your own statement: WSK doesn't check certificates.", (v) => { f.levelTick = v; f.routeLevel = routeLevel; }));
    } else {
      youIn.appendChild(sitOnTopBlock(el, f, ctx.levels, draw));
      const rent = ctx.rentalFor ? ctx.rentalFor(f.spot) : "";
      if (rent) youIn.appendChild(el("p", "wsk-gs-warn", rent));
    }
    youIn.appendChild(tick(el, f.checkWithOperator, "I'll check with the operator",
      `that they're open, have enough ${ctx.equipment || "kayaks"}, and let each member pay for themselves (someone else can take this on)`,
      (v) => { f.checkWithOperator = v; }));
    you.appendChild(youIn);
    box.appendChild(you);
    box.appendChild(el("span", "wsk-gs-lab", "Your number (optional)"));
    const ph = el("input", "wsk-gs-input");
    ph.type = "tel";
    ph.autocomplete = "tel";
    ph.placeholder = "9123 4567";
    ph.value = f.phone || "";
    ph.setAttribute("aria-label", "Your phone number");
    ph.addEventListener("input", () => { f.phone = ph.value; });
    box.appendChild(ph);
    box.appendChild(el("p", "wsk-gs-note", "Optional. Members can message you in the group chat. Add a number only if you're happy to take a call on the day. Only people going see it, once the group is confirmed."));
    inner.appendChild(box);

    if (f.kind === "expedition") {
      inner.appendChild(el("div", "wsk-gs-warn",
        `Before it can go ahead, a member at ${levelName(ctx.levels, "star_2")} or above offers to lead, or you book a guide with the operator. The operator can still decline a group, case by case.`));
    }
    if (f.start) {
      const next = el("div", "wsk-gs-box");
      next.appendChild(el("h3", null, "What happens next"));
      for (const r of timeline({ start: f.start, kind: f.kind, minimum, nowIso: ctx.nowIso })) {
        const line = el("div", "wsk-gs-line");
        line.appendChild(el("b", null, r.when));
        line.appendChild(el("span", null, r.what));
        next.appendChild(line);
      }
      inner.appendChild(next);
    }
    const go = button(el, "wsk-gs-go", f.kind === "expedition" ? "Start the expedition" : "Start the group", submit);
    go.disabled = busy || !f.start;
    inner.appendChild(go);
    if (error) {
      const e = el("p", "wsk-gs-err", error);
      e.setAttribute("role", "alert");
      inner.appendChild(e);
    }
    show(d);
  }

  async function submit() {
    const route = routeOf(ctx.routes, f.route);
    f.routeLevel = route ? route.min_level : null;
    error = startProblem(f);
    if (error) return draw();
    busy = true;
    draw();
    const r = await h.api("POST", "/api/groups", createBody(f));
    busy = false;
    if (!r.ok || !r.json) { error = problemText(r); return draw(); }
    if ((f.phone || "").trim()) rememberPhone(f.phone.trim());
    started(r.json);
  }

  function started(page) {
    created = true;
    const { d, inner, el } = sheet(doc, "wsk-group-start", "Your group is started");
    const box = el("div", "wsk-gs-box wsk-gs-ok");
    box.appendChild(el("p", "wsk-gs-note", `${dayTitle(page.start)} \u00b7 ${rangeText(page.start, page.end)} \u00b7 ${ctx.spot.name}`));
    box.appendChild(el("span", "wsk-gs-code", page.code));
    box.appendChild(el("p", "wsk-gs-note", page.visibility === "invite_only"
      ? "Invite only: send people the link. The code lets them find it once they've joined."
      : "Share the invitation in your chat groups or WhatsApp community: it has the link and how to join."));
    const link = h.link(page.code, page.visibility === "invite_only" ? page.invite_token : null);
    const route = routeOf(ctx.routes, page.route);
    const rinfo = route ? { name: route.name, level: levelName(ctx.levels, route.min_level) } : null;
    const g = { ...page, sport: page.sport || ctx.sport.slug };
    box.appendChild(shareButtons(el, shareText(g, { link, spot: ctx.spot.name, organiser: true, route: rinfo, needs: ctx.needsFor ? ctx.needsFor(ctx.spot.slug) : null })));
    box.appendChild(storyButton(el, storyContent(g, { spot: ctx.spot.name, route: rinfo, needs: ctx.needsFor ? ctx.needsFor(ctx.spot.slug) : null }), link, { doc }));
    inner.appendChild(box);
    for (const r of timeline({ start: page.start, kind: page.kind, minimum: page.minimum, nowIso: ctx.nowIso })) {
      const line = el("div", "wsk-gs-line");
      line.appendChild(el("b", null, r.when));
      line.appendChild(el("span", null, r.what));
      inner.appendChild(line);
    }
    const open = button(el, "wsk-gs-go", "Open the group", () => { d.close(); h.onOpen(page.code); });
    open.style.marginTop = "14px";
    inner.appendChild(open);
    show(d);
    h.onCreated && h.onCreated(page);
  }

  draw();
}

/** The words of a WhatsApp message with a group's link. */
export function waLink(text) { return `https://wa.me/?text=${encodeURIComponent(text)}`; }

/** "10am–12pm": hours without ":00". */
function shortRange(a, b) {
  const t = (iso) => timeText(iso).replace(":00", "");
  const x = t(a), y = t(b);
  return x.slice(-2) === y.slice(-2) ? `${x.slice(0, -2)}\u2013${y}` : `${x}\u2013${y}`;
}

/**
 * The invitation people paste into WhatsApp: when and where, the link, and how joining works.
 * g: {start, end, code, kind, women_only}; link: the group's link (with t= for invite only);
 * spot: a spot name; route: {name, level} for an expedition; organiser: the sharer started it;
 * asks: joining through this link needs the organiser's approval.
 */
export function shareText(g, { link, spot, route = null, organiser = false, asks = false, needs = null }) {
  const where = (spot || "").replace(/\s*\(.*\)\s*$/, "");
  const opens = addHours(g.start, -24), cutoff = addHours(g.start, -3);
  const sw = sportWords(g.sport || "kayak");
  const what = g.kind === "expedition"
    ? `Expedition${route && route.name ? `: ${route.name}` : ""}${route && route.level ? `, ${route.level} or above` : ""}.`
    : `${sw.line ? `${sw.line} ` : ""}${needs ? `${needs} or above (for the rental here).` : "All levels welcome."}`;
  const lines = [
    `${sw.emoji} ${sw.name} kakis wanted! ${dayTitle(g.start)}, ${shortRange(g.start, g.end)}${where ? ` at ${where}` : ""}`,
    "",
    `Join ${organiser ? "my" : "our"} group on WaterSports Kaki, so nobody goes alone. ${what}${g.women_only ? " Women only." : ""}`,
    "",
    `\ud83d\udc49 Join: ${link}`,
    `(group code ${g.code})`,
    "",
    "How it works:",
    "1. Open the link and sign in with Google",
    `2. Answer one question and tap ${asks ? "Ask to join (the organiser approves)" : "Join"}`,
    "3. Before the day, the organiser picks the operator and shares the meet-up time and place",
    `4. From ${shortWhen(opens)}, confirm "I'm going" by ${shortWhen(cutoff)}. No answer counts as not going.`,
    "",
    "Why sign in rather than DM: you can chat with the group, see who's going and get the meet-up details in one place, and you stay connected with your kakis, so they can invite you to the next trip after this one ends.",
    "",
    "Each person pays the operator directly. You can leave any time, no penalty.",
  ];
  return lines.join("\n");
}

/** What the Instagram story says (pure, for tests). */
export function storyContent(g, { spot, route = null, needs = null }) {
  const sw = sportWords(g.sport || "kayak");
  return {
    headline: `${sw.name} kakis wanted!`,
    chip: `${sw.emoji} ${sw.name} \u00b7 ${g.kind === "expedition" ? (route && route.level ? `${route.level} or above` : "Expedition") : needs ? `${needs} or above` : "All levels welcome"}`,
    day: dayTitle(g.start),
    time: shortRange(g.start, g.end).replace("\u2013", " \u2013 "),
    spot: (spot || "").replace(/\s*\(.*\)\s*$/, ""),
    note: [g.kind === "expedition" && route && route.name ? `${route.name}.` : sw.line, g.women_only ? "Women only." : null,
      "Each person pays the operator directly."].filter(Boolean),
    later: "More details when the group is confirmed.",
    code: g.code,
    footer: "Tap the link for details and to join",
  };
}

const W = 1080, H = 1920;
function wrap(ctx, text, max) {
  const words = text.split(" "), lines = [];
  let line = "";
  for (const w of words) {
    const t = line ? `${line} ${w}` : w;
    if (ctx.measureText(t).width > max && line) { lines.push(line); line = w; } else line = t;
  }
  if (line) lines.push(line);
  return lines;
}
function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}

/** Draws the 1080×1920 story on a canvas; resolves to a PNG Blob. The space above the footer is left for the link sticker. */
export async function drawStory(c, { doc = globalThis.document, logoSrc = "logo-emblem.png" } = {}) {
  try { await Promise.all(["900 80px Nunito", "800 40px Nunito", "700 110px Caveat", "400 34px Inter"].map((f) => doc.fonts.load(f))); } catch { /* fallback fonts */ }
  const logo = await new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = logoSrc; });
  const canvas = doc.createElement("canvas");
  canvas.width = W; canvas.height = H;
  const x = canvas.getContext("2d");
  x.fillStyle = "#eef5fd"; x.fillRect(0, 0, W, H);
  // logo
  x.save(); x.shadowColor = "rgba(13,44,91,.10)"; x.shadowBlur = 30; x.fillStyle = "#fff";
  x.beginPath(); x.arc(W / 2, 235, 115, 0, Math.PI * 2); x.fill(); x.restore();
  if (logo) x.drawImage(logo, W / 2 - 85, 150, 170, 170 * (logo.height / logo.width || 1));
  // headline
  x.textAlign = "center"; x.fillStyle = "#1e5bbf";
  let size = 120;
  do { x.font = `700 ${size}px Caveat, 'Segoe Script', cursive`; size -= 4; } while (x.measureText(c.headline).width > W - 120 && size > 60);
  x.fillText(c.headline, W / 2, 500);
  const hw = Math.min(x.measureText(c.headline).width * 0.8, W - 200);
  x.fillStyle = "#9ccbf4"; roundRect(x, W / 2 - hw / 2, 528, hw, 8, 4); x.fill();
  // card
  const cx = 90, cw = W - 180, pad = 60;
  x.textAlign = "left";
  x.font = "400 34px Inter, sans-serif";
  const noteLines = c.note.flatMap((n) => wrap(x, n, cw - pad * 2));
  const ch = 630 + noteLines.length * 46 + (c.later ? 58 : 0);          // chip, day, time, spot, notes, rule, code, padding
  const cy = 610;
  x.save(); x.shadowColor = "rgba(13,44,91,.12)"; x.shadowBlur = 40; x.shadowOffsetY = 14; x.fillStyle = "#fff";
  roundRect(x, cx, cy, cw, ch, 44); x.fill(); x.restore();
  let y = cy + pad;
  x.font = "800 34px Nunito, sans-serif";
  const chipW = x.measureText(c.chip).width + 56;
  x.fillStyle = "#e3f0fd"; roundRect(x, cx + pad, y, chipW, 58, 29); x.fill();
  x.fillStyle = "#1565c0"; x.fillText(c.chip, cx + pad + 28, y + 41);
  y += 58 + 100;
  x.fillStyle = "#0d2c5b"; x.font = "900 84px Nunito, sans-serif"; x.fillText(c.day, cx + pad, y);
  y += 82; x.fillStyle = "#1565c0"; x.font = "800 64px Nunito, sans-serif"; x.fillText(c.time, cx + pad, y);
  y += 82; x.fillStyle = "#0d2c5b"; x.font = "800 46px Nunito, sans-serif"; x.fillText(`\ud83d\udccd ${c.spot}`, cx + pad, y);
  y += 58; x.fillStyle = "#4b5d7c"; x.font = "400 34px Inter, sans-serif";
  for (const l of noteLines) { x.fillText(l, cx + pad, y); y += 46; }
  if (c.later) { y += 12; x.fillStyle = "#1565c0"; x.font = "600 34px Inter, sans-serif"; x.fillText(`\u24d8 ${c.later}`, cx + pad, y); y += 46; }
  y += 14; x.fillStyle = "#e3eaf5"; x.fillRect(cx + pad, y, cw - pad * 2, 2);
  y += 56; x.fillStyle = "#4b5d7c"; x.font = "400 30px Inter, sans-serif"; x.fillText("Group code", cx + pad, y);
  y += 56; x.fillStyle = "#0d2c5b"; x.font = "700 44px Menlo, 'DejaVu Sans Mono', monospace"; x.fillText(c.code, cx + pad, y);
  // footer and waves
  x.textAlign = "center"; x.fillStyle = "#0d2c5b"; x.font = "800 42px Nunito, sans-serif"; x.fillText(c.footer, W / 2, 1560);
  const waves = [["#c4e0fa", 70, 0, 120, 60], ["#7fbdf7", 130, 60, 170, 120], ["#2f7be0", 190, 130, 230, 180], ["#1d58c4", 250, 190, 290, 240], ["#0f2a5a", 290, 250, 330, 285]];
  const top = H - 330;
  for (const [col, a, b2, c2, d2] of waves) {
    x.fillStyle = col; x.beginPath(); x.moveTo(0, top + a);
    x.bezierCurveTo(250, top + b2, 450, top + c2, 700, top + (a + c2) / 2);
    x.bezierCurveTo(900, top + b2 + 10, 1000, top + d2 - 20, W, top + d2);
    x.lineTo(W, H); x.lineTo(0, H); x.closePath(); x.fill();
  }
  return new Promise((ok) => canvas.toBlob((b) => ok(b), "image/png"));
}

/** Whether this browser can share an image file (phones): then the story goes straight to the share menu. */
export function canShareFiles(nav = globalThis.navigator || {}) {
  try { return typeof nav.canShare === "function" && typeof File === "function" && nav.canShare({ files: [new File([""], "x.png", { type: "image/png" })] }); }
  catch { return false; }
}

/** The Story image button: on a phone, the share sheet with the image (choose Instagram › Story); else a download.
 *  The group's link is copied at the same tap, for Instagram's link sticker. */
export function storyButton(el, content, link, { doc = globalThis.document } = {}) {
  const wrapEl = el("div");
  const phone = canShareFiles();
  const label = phone ? "Post as Instagram story" : "Download Instagram story image";
  const btn = button(el, "wsk-gs-copy", label, async () => {
    const nav = globalThis.navigator || {};
    try { await nav.clipboard.writeText(link); } catch { /* not allowed: the hint still says where the link is */ }
    btn.textContent = "Making the image\u2026";
    const blob = await drawStory(content, { doc });
    const name = `${content.code}.png`;
    let done = "";
    try {
      const file = new File([blob], name, { type: "image/png" });
      if (nav.canShare && nav.canShare({ files: [file] })) { await nav.share({ files: [file] }); done = "shared"; }
    } catch { done = ""; }
    if (!done) {
      const a = doc.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = name; doc.body.appendChild(a); a.click(); a.remove();
      done = "downloaded";
    }
    btn.textContent = label;
    hint.textContent = done === "shared"
      ? "Choose Instagram \u203a Story, then add a Link sticker and paste: the group's link is already copied."
      : "Image saved. Post it as a Story from your phone, and add a Link sticker with the group's link.";
  });
  const hint = el("p", "wsk-gs-note", phone
    ? "Choose Instagram \u203a Story, then add a Link sticker and paste: the group's link is copied for you."
    : "Saves the image. Post it as a Story from your phone, with a Link sticker for the group's link.");
  wrapEl.appendChild(btn);
  wrapEl.appendChild(hint);
  return wrapEl;
}

/** One Share invitation button. On a phone it opens the share menu (WhatsApp, Telegram, Messages...); where there
 *  is none (most computers) it copies the invitation and offers WhatsApp Web. */
export function shareButtons(el, text, { onShared } = {}) {
  const nav = globalThis.navigator || {};
  const box = el("div", "wsk-share");
  const sheet = typeof nav.share === "function";
  const share = button(el, "wsk-gs-go", "Share invitation", async () => {
    let how = "";
    try {
      if (typeof nav.share === "function") { await nav.share({ text }); how = "shared"; }
      else { await nav.clipboard.writeText(text); how = "copied"; }
    } catch { how = ""; }
    if (how === "copied") { share.textContent = "Copied \u2713"; wa.hidden = false; }
    if (how && onShared) onShared(how);
  });
  box.appendChild(share);
  box.appendChild(el("p", "wsk-gs-note", sheet
    ? "Opens your phone's share menu: WhatsApp, Telegram, Messages and more."
    : "Copies the invitation, with the link, to paste anywhere."));
  const wa = el("a", "wsk-gp-link", "Or open WhatsApp Web \u203a");
  wa.href = waLink(text);
  wa.target = "_blank";
  wa.rel = "noopener";
  wa.hidden = true;
  box.appendChild(wa);
  return box;
}

/**
 * The Join questions for one group. page: GET /api/groups/{code} (public part). ctx: {levels, gender, nowIso, sportName,
 * spotName, routes}. h: api, onJoined(page), onDetails().
 */
export function openJoinSheet(page, ctx, h, { doc = globalThis.document, token = null } = {}) {
  const a = { sitOnTop: null, level: null, levelTick: false, routeLevel: page.level_required };
  let error = "", busy = false;
  const route = routeOf(ctx.routes, page.route);
  function draw() {
    const { d, inner, el } = sheet(doc, "wsk-group-join", "Join this group");
    const head = el("div", "wsk-gs-box");
    const tag = el("p", "wsk-gs-note");
    tag.appendChild(el("span", "wsk-gs-code", page.code));
    if (page.women_only) tag.appendChild(el("span", "wsk-gr-wo", "WOMEN ONLY"));
    head.appendChild(tag);
    head.appendChild(el("h3", null, `${dayTitle(page.start)} \u00b7 ${rangeText(page.start, page.end)}`));
    head.appendChild(el("p", "wsk-gs-note", [ctx.sportName, ctx.spotName, page.kind === "expedition" ? (route ? route.name : "Expedition") : "Recreational"].filter(Boolean).join(" \u00b7 ")));
    head.appendChild(el("p", "wsk-gs-note", `${page.joined} of ${page.maximum} joined \u00b7 goes ahead with ${page.minimum} going${page.started_by ? ` \u00b7 started by ${page.started_by}` : ""}`));
    if (page.invited_by) head.appendChild(el("p", "wsk-gs-note", `${page.invited_by} invited you`));
    inner.appendChild(head);

    if (page.women_only && ctx.gender !== "woman") {
      const box = el("div", "wsk-gs-box");
      box.appendChild(el("h3", null, "This group is for women"));
      box.appendChild(el("p", "wsk-gs-note", "To join, set your gender to Female in My details. It's your own statement: WSK doesn't check it, and members never see it next to your name, only in the group's totals."));
      box.appendChild(el("p", "wsk-gs-note", "Please only choose Female if it's true for you. It keeps women-only groups feeling safe for everyone in them."));
      box.appendChild(button(el, "wsk-gs-copy", "Open My details", () => { d.close(); h.onDetails && h.onDetails(); }));
      inner.appendChild(box);
      show(d);
      return;
    }

    const box = el("div", "wsk-gs-box");
    if (page.kind === "expedition") {
      box.appendChild(tick(el, a.levelTick, `I hold ${levelName(ctx.levels, page.level_required)} or above for kayak.`,
        "Your own statement: WSK doesn't check certificates. Only the organiser sees it next to your name.", (v) => { a.levelTick = v; }));
    } else {
      box.appendChild(sitOnTopBlock(el, a, ctx.levels, draw));
      const rent = ctx.rentalFor ? ctx.rentalFor(page.spot) : "";
      if (rent) box.appendChild(el("p", "wsk-gs-warn", rent));
    }
    const who = el("p", "wsk-gs-note");
    who.style.borderTop = "1px solid #e6ecf5";
    who.style.paddingTop = "10px";
    who.style.marginTop = "12px";
    who.appendChild(el("b", null, "Who sees what. "));
    who.appendChild(el("span", null, WHO_SEES));
    box.appendChild(who);
    inner.appendChild(box);

    const opens = addHours(page.start, -24), cutoff = addHours(page.start, -3);
    const asked = ctx.nowIso && asDate(opens) <= asDate(ctx.nowIso);
    if (page.asks) {
      inner.appendChild(el("div", "wsk-gs-box info",
        `This group is invite only, so ${page.started_by || "the organiser"} (the organiser) approves each new member. We'll email you when you're in.`));
      const ask = button(el, "wsk-gs-go", "Ask to join", submit);
      ask.disabled = busy;
      inner.appendChild(ask);
      if (error) {
        const e = el("p", "wsk-gs-err", error);
        e.setAttribute("role", "alert");
        inner.appendChild(e);
      }
      show(d);
      return;
    }
    inner.appendChild(el("div", "wsk-gs-box info", asked
      ? `It's within a day of the start, so answer "Are you going?" on the group's page once you've joined. Answer by ${shortWhen(cutoff)}: no answer counts as not going.`
      : `${shortWhen(opens)} we'll email you "Are you going?" with tomorrow's conditions. Answer by ${shortWhen(cutoff)}: no answer counts as not going.`));
    const go = button(el, "wsk-gs-go", "Join", submit);
    go.disabled = busy;
    inner.appendChild(go);
    inner.appendChild(el("p", "wsk-gs-note", "You can leave without any penalty."));
    if (error) {
      const e = el("p", "wsk-gs-err", error);
      e.setAttribute("role", "alert");
      inner.appendChild(e);
    }
    show(d);
  }
  async function submit() {
    error = joinProblem(a, page.kind);
    if (error) return draw();
    busy = true;
    draw();
    const body = joinBody(a, page.kind);
    if (token) body.t = token;
    const r = await h.api("POST", `/api/groups/${encodeURIComponent(page.code)}/join`, body);
    busy = false;
    if (!r.ok || !r.json) { error = problemText(r); return draw(); }
    doc.getElementById("wsk-group-join").close();
    h.onJoined && h.onJoined(r.json);
  }
  draw();
}

/** Open to: "I'm open to any kayak · Pasir Ris" with days and times. h: api, onSaved(list). */
export function openOpenToSheet(ctx, h, { doc = globalThis.document } = {}) {
  const f = { days: "weekends", parts: ["am", "pm"] };
  let error = "", done = false;
  function draw() {
    const { d, inner, el } = sheet(doc, "wsk-open-to", "I'm open to any");
    const box = el("div", "wsk-gs-box");
    box.appendChild(el("b", null, `${ctx.sportName} \u00b7 ${ctx.spotName}`));
    box.appendChild(el("span", "wsk-gs-lab", "Days"));
    box.appendChild(seg(el, [["weekends", "Weekends"], ["weekdays", "Weekdays"], ["any", "Any day"]], f.days, (v) => { f.days = v; draw(); }));
    box.appendChild(el("span", "wsk-gs-lab", "Time"));
    const chips = el("div", "wsk-gs-chips");
    for (const [k, label] of [["am", "Morning"], ["pm", "Afternoon"]]) {
      const on = f.parts.includes(k);
      const c = button(el, `wsk-gs-chip${on ? " on" : ""}`, label, () => {
        f.parts = on ? f.parts.filter((x) => x !== k) : [...f.parts, k].sort();
        draw();
      });
      c.setAttribute("aria-pressed", String(on));
      chips.appendChild(c);
    }
    box.appendChild(chips);
    box.appendChild(el("p", "wsk-gs-note", "Each evening at 6pm we email you the new public groups that match. You're never added to a group by yourself: you choose which to join. Pause or remove it any time in Account."));
    inner.appendChild(box);
    if (done) {
      inner.appendChild(el("div", "wsk-gs-box info", "Saved. We'll email you when a matching group appears."));
    } else {
      const go = button(el, "wsk-gs-go", "Save", submit);
      go.disabled = !f.parts.length;
      inner.appendChild(go);
    }
    if (error) {
      const e = el("p", "wsk-gs-err", error);
      e.setAttribute("role", "alert");
      inner.appendChild(e);
    }
    show(d);
  }
  async function submit() {
    const r = await h.api("POST", "/api/me/open-to", { sport: ctx.sportSlug, spot: ctx.spotSlug, days: f.days, parts: f.parts });
    if (!r.ok) { error = problemText(r); return draw(); }
    error = "";
    done = true;
    draw();
    h.onSaved && h.onSaved(r.json && r.json.open_to);
  }
  draw();
}
