// Discover: the public groups anyone can join in the next 7 days, across sports and spots (GET /api/discover).
// Conditions stays the default tab; Discover sits beside it with a count, and Conditions links to its spot's groups.
// Tapping a group opens its page (signed in) or its preview (signed out). Everything is set with textContent.

import { dayTitle, rangeText, sportWords, timeText, ui } from "./groups.js";

const CSS = `
.wsk-dc-intro{margin:0 0 10px;color:#4b5d7c;font-size:.9rem;line-height:1.45}
.wsk-dc-chips{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 8px}
.wsk-dc-chip{width:auto;min-height:0;border:1.5px solid #cfdbea;border-radius:999px;padding:5px 12px;font:inherit;font-size:.84rem;font-weight:700;color:#0d2c5b;background:#fff;cursor:pointer}
.wsk-dc-chip.on{background:#1565c0;border-color:#1565c0;color:#fff}
.wsk-dc-head{display:flex;justify-content:space-between;align-items:baseline;margin:14px 0 4px}
.wsk-dc-head h2{margin:0;font-size:1.05rem;color:#0d2c5b}
.wsk-dc-link{width:auto;min-height:0;flex:none;border:none;background:none;padding:0;font:inherit;font-size:.88rem;font-weight:700;color:#1565c0;cursor:pointer}
.wsk-dc-day{margin:14px 0 6px;font-size:.74rem;font-weight:800;letter-spacing:.07em;text-transform:uppercase;color:#6b7a93}
.wsk-dc-card{min-height:0;display:flex;gap:12px;align-items:flex-start;width:100%;text-align:left;background:#fff;border:1px solid #dbe3f0;border-radius:16px;padding:13px 14px;margin:0 0 8px;font:inherit;color:inherit;cursor:pointer}
.wsk-dc-card:hover{border-color:#9cc0ea}
.wsk-dc-em{font-size:1.5rem;line-height:1}
.wsk-dc-tx{display:block;flex:1;min-width:0}
.wsk-dc-tx b{display:block;color:#0d2c5b;font-size:.98rem}
.wsk-dc-tx small{display:block;color:#5b6b86;font-size:.82rem;margin-top:2px;line-height:1.35}
.wsk-dc-tag{display:inline-block;font-size:.68rem;font-weight:800;border-radius:6px;padding:1px 6px;margin:5px 4px 0 0}
.wsk-dc-tag.lv{background:#e2f4e6;color:#1d6b34}.wsk-dc-tag.ex{background:#fff1d6;color:#7a5200}.wsk-dc-tag.wo{background:#fde8f1;color:#9b2160}
.wsk-dc-bar{display:block;height:6px;border-radius:9px;background:#e3eaf5;margin-top:8px;overflow:hidden}
.wsk-dc-bar i{display:block;height:100%;background:#1565c0;border-radius:9px}
.wsk-dc-empty{background:#fff;border:1px dashed #b9c7de;border-radius:16px;padding:16px;text-align:center;color:#4b5d7c;font-size:.92rem;line-height:1.45}
.wsk-dc-empty .wsk-dc-link{display:inline-block;margin-top:6px}
.wsk-dc-for{display:flex;justify-content:space-between;align-items:center;gap:10px;background:#fff;border:1px solid #dbe3f0;border-radius:12px;padding:8px 12px;font-size:.85rem;color:#4b5d7c;margin:0 0 8px}
.wsk-dc-for b{color:#0d2c5b}
.wsk-dc-good{background:linear-gradient(180deg,#eaf6ec,#fff);border:1px solid #cde9d3;border-radius:16px;padding:13px 14px;margin:0 0 8px}
.wsk-dc-good .wsk-dc-gtop{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.wsk-dc-good .wsk-dc-gtop b{color:#0d2c5b;font-size:.98rem}
.wsk-dc-ok{flex:none;font-size:.68rem;font-weight:800;color:#1d6b34;background:#d6f0dc;border-radius:7px;padding:2px 7px}
.wsk-dc-good p{margin:4px 0 0;font-size:.85rem;color:#3c4d6a;line-height:1.4}
.wsk-dc-good p.ppl{color:#1565c0;font-weight:700}
.wsk-dc-good p.first{color:#5b6b86;font-weight:600}
.wsk-dc-two{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}
.wsk-dc-two button{min-height:0;width:100%;border-radius:11px;padding:9px 6px;font:inherit;font-size:.86rem;font-weight:800;cursor:pointer}
.wsk-dc-two .p{background:#1565c0;border:1.5px solid #1565c0;color:#fff}
.wsk-dc-two .s{background:#fff;border:1.5px solid #cfdbea;color:#1565c0}
.wsk-dc-sport{background:#fff;border:1px solid #dbe3f0;border-radius:16px;overflow:hidden;margin:0 0 8px}
.wsk-dc-sport .hd{background:#e3f0fd;padding:12px 14px;display:flex;gap:10px;align-items:center}
.wsk-dc-sport .hd b{display:block;color:#0d2c5b;font-size:1rem}.wsk-dc-sport .hd small{display:block;color:#3c4d6a;font-size:.82rem;line-height:1.35}
.wsk-dc-facts{padding:8px 14px 12px}
.wsk-dc-facts div{display:flex;justify-content:space-between;gap:10px;font-size:.85rem;padding:5px 0;border-bottom:1px solid #eef2f8}
.wsk-dc-facts span{color:#5b6b86}.wsk-dc-facts b{color:#0d2c5b;text-align:right}
.wsk-dc-wide{display:block;width:100%;min-height:0;margin-top:10px;border-radius:11px;padding:9px;font:inherit;font-size:.88rem;font-weight:800;cursor:pointer;background:#1565c0;border:1.5px solid #1565c0;color:#fff}
.wsk-dc-idea{background:#fff;border:1px solid #dbe3f0;border-radius:16px;padding:13px 14px;margin:0 0 8px}
.wsk-dc-idea .hd{display:flex;gap:10px;align-items:flex-start}
.wsk-dc-idea .hd b{display:block;color:#0d2c5b;font-size:.98rem}
.wsk-dc-idea dl{display:grid;grid-template-columns:auto 1fr;gap:3px 12px;margin:8px 0 0;font-size:.85rem}
.wsk-dc-idea dt{color:#5b6b86}.wsk-dc-idea dd{margin:0;color:#0d2c5b;font-weight:600}.wsk-dc-idea dd.tbd{color:#8a6200}
.wsk-dc-cnt{display:flex;align-items:center;gap:10px;margin-top:10px}
.wsk-dc-cnt .n{flex:1;font-size:.85rem;font-weight:700;color:#1565c0}.wsk-dc-cnt .n.m{color:#5b6b86;font-weight:600}
.wsk-dc-go{width:auto;min-height:0;border-radius:11px;padding:8px 14px;font:inherit;font-size:.86rem;font-weight:800;cursor:pointer;background:#1565c0;border:1.5px solid #1565c0;color:#fff;white-space:nowrap}
.wsk-dc-go.done{background:#e2f4e6;border-color:#e2f4e6;color:#1d6b34}
.wsk-dc-org{width:auto;min-height:0;border:none;background:none;padding:6px 0 0;font:inherit;font-size:.84rem;font-weight:700;color:#1565c0;cursor:pointer}
.wsk-dc-tag.ab{background:#ece6fb;color:#5b3aa6}
.wsk-dc-sug{display:block;width:100%;min-height:0;border:1.5px dashed #b9c7de;background:transparent;border-radius:14px;padding:12px;font:inherit;font-size:.92rem;font-weight:800;color:#1565c0;cursor:pointer;margin-top:2px}
.wsk-dc-peek{min-height:0;display:flex;gap:10px;align-items:center;width:100%;text-align:left;background:#fff;border:1.5px solid #1565c0;border-radius:16px;padding:12px 14px;margin:0 0 14px;font:inherit;color:inherit;cursor:pointer}
.wsk-dc-peek b{display:block;color:#0d2c5b;font-size:.92rem}
.wsk-dc-peek small{display:block;color:#5b6b86;font-size:.8rem;margin-top:2px}
.wsk-dc-peek .see{margin-left:auto;color:#1565c0;font-weight:800;font-size:.86rem;white-space:nowrap}
`;

function injectCss(doc) {
  if (!doc.head || doc.getElementById("wsk-dc-css")) return;
  const s = doc.createElement("style");
  s.id = "wsk-dc-css";
  s.textContent = CSS;
  doc.head.appendChild(s);
}

// ---------- words (pure) ----------
/** "Pasir Ris Beach (Carpark E)" -> "Pasir Ris Beach". */
export function spotLabel(name) { return (name || "").replace(/\s*\(.*\)\s*$/, ""); }

export function isWeekend(iso) { const d = new Date(`${(iso || "").slice(0, 10)}T00:00:00Z`).getUTCDay(); return d === 0 || d === 6; }
export function beginnerFriendly(g) { return g.kind !== "expedition" && !g.level_required; }

/** The filters' effect. f: {sport: slug|null, beginner: bool, when: "weekend"|"weekday"|null}. */
export function applyFilters(groups, f = {}) {
  return (groups || []).filter((g) => (!f.sport || g.sport === f.sport) && (!f.beginner || beginnerFriendly(g))
    && (!f.when || (f.when === "weekend") === isWeekend(g.start)));
}

/** [{day: "2027-01-02", title: "Sat 2 Jan", groups: [...]}], soonest first. */
export function byDay(groups) {
  const out = [];
  for (const g of [...(groups || [])].sort((a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : 0))) {
    const day = g.start.slice(0, 10);
    if (!out.length || out[out.length - 1].day !== day) out.push({ day, title: dayTitle(g.start), groups: [] });
    out[out.length - 1].groups.push(g);
  }
  return out;
}

/** The sports that have at least one group, for the chips. */
export function sportsIn(groups) { return [...new Set((groups || []).map((g) => g.sport))]; }

/** One card's words. */
export function cardWords(g) {
  const sw = sportWords(g.sport);
  const where = g.kind === "expedition" && g.route_name ? `${spotLabel(g.spot_name)} \u2192 ${g.route_name}` : spotLabel(g.spot_name);
  const kind = g.kind === "expedition" ? `${sw.name} expedition` : `${sw.name} \u00b7 recreational`;
  const tags = [];
  if (g.women_only) tags.push(["wo", "WOMEN ONLY"]);
  if (g.kind === "expedition") tags.push(["ex", g.level_name ? `${g.level_name.toUpperCase()} OR ABOVE` : "EXPEDITION"]);
  else tags.push(["lv", "ALL LEVELS"]);
  return { emoji: sw.emoji, title: `${rangeText(g.start, g.end)} \u00b7 ${where}`,
    sub: [kind, g.started_by ? `started by ${g.started_by}` : null].filter(Boolean).join(" \u00b7 "),
    tags, joined: `${g.joined} of ${g.maximum} joined`, fill: Math.min(1, g.maximum ? g.joined / g.maximum : 0) };
}

/** The badge on the Discover tab: "4 groups", or nothing. */
export function badgeText(groups) { const n = (groups || []).length; return n ? `${n} group${n === 1 ? "" : "s"}` : ""; }

/** Conditions' link to its spot's groups: {title, sub} or null when there are none. */
export function peekWords(groups, sport, spot, spotName) {
  const here = (groups || []).filter((g) => g.sport === sport && g.spot === spot);
  if (!here.length) return null;
  const next = here.slice().sort((a, b) => (a.start < b.start ? -1 : 1))[0];
  const n = here.length;
  return { emoji: sportWords(sport).emoji, title: `${n} group${n === 1 ? "" : "s"} at ${spotLabel(spotName || next.spot_name)} this week`,
    sub: `Next: ${dayTitle(next.start)}, ${timeText(next.start)} \u00b7 ${next.joined} of ${next.maximum} joined` };
}

// ---------- Good days to go (pure) ----------
const KMH_PER_KN = 1.852;
const PART = { AM: "morning", PM: "afternoon" };

/** "6–8 knots", from the model's wind for the slot, or the day's NEA range. */
export function windText(day, slot) {
  const w = day && day.slots && day.slots[slot] && day.slots[slot].wind;
  let lo = null, hi = null;
  if (w && typeof w.knots_low === "number") { lo = w.knots_low; hi = w.knots_high; }
  else if (day && day.wind && typeof day.wind.kmh_low === "number") { lo = day.wind.kmh_low / KMH_PER_KN; hi = day.wind.kmh_high / KMH_PER_KN; }
  if (lo === null || hi === null) return null;
  const a = Math.round(lo), b = Math.round(hi);
  return a === b ? `about ${a} knots` : `${a}\u2013${b} knots`;
}

/** The weather words for a slot, shortened: "Partly cloudy". */
export function weatherText(day, slot) {
  const t = (day && day.slots && day.slots[slot] && day.slots[slot].text) || (day && day.weather) || "";
  return t.replace(/\s*\(.*\)\s*$/, "").trim() || null;
}

/** A slot already over today: the morning from 11am, the afternoon from 4pm. */
function slotOver(dateIso, slot, nowIso) {
  if (dateIso !== nowIso.slice(0, 10)) return dateIso < nowIso.slice(0, 10);
  const h = Number(nowIso.slice(11, 13));
  return slot === "AM" ? h >= 11 : h >= 16;
}

/**
 * The best windows: slots rated Good for this level, soonest first, at most one per spot, up to max.
 * forecasts: [{spot: {slug, name}, payload}] (GET /api/spots/{slug}/forecast for the sport and level).
 */
export function goodWindows(forecasts, nowIso, max = 3) {
  const all = [];
  for (const f of forecasts || []) {
    for (const day of (f.payload && f.payload.days) || []) {
      const slots = day && day.rating && day.rating.slots;
      if (!slots || !day.date) continue;
      for (const slot of ["AM", "PM"]) {
        if (!slots[slot] || slots[slot].band !== "good" || slotOver(day.date, slot, nowIso)) continue;
        all.push({ spot: f.spot.slug, spotName: f.spot.name, date: day.date, slot,
          when: `${dayTitle(`${day.date}T00:00:00`)}, ${PART[slot]}`, wind: windText(day, slot), weather: weatherText(day, slot) });
      }
    }
  }
  all.sort((a, b) => (a.date + a.slot < b.date + b.slot ? -1 : 1));
  const out = [], seen = new Set();
  for (const w of all) {
    if (seen.has(w.spot)) continue;
    seen.add(w.spot);
    out.push(w);
    if (out.length >= max) break;
  }
  return out;
}

/** "5 people are open to kayaking here on weekends", from GET /api/discover/open-to; null under 3. */
export function openToLine(counts, w, sportNoun) {
  const spot = counts && counts.spots && counts.spots[w.spot];
  const kind = isWeekend(w.date) ? "weekend" : "weekday";
  const n = spot && spot[kind] ? spot[kind][w.slot === "AM" ? "am" : "pm"] : 0;
  return n ? `${n} people are open to ${(sportNoun || "it").toLowerCase()} here on ${kind}s` : null;
}

// ---------- Try a sport, and What should we try next? (pure) ----------
// Only what WSK can stand behind without operators: no prices. Sports show when the catalog has them.
export const TRY = {
  kayak: { line: "The easiest start. Sit-on-top kayaks are stable, and you paddle from the first minute.", beginners: "Yes, all levels", best: "Light wind" },
  sailing: { line: "Small boats with a sail. Most operators ask for a basic course first.", beginners: "After a basic course", best: "A steady breeze" },
  sup: { line: "Stand on a big board and paddle. Best on calm water.", beginners: "Yes, on calm days", best: "Calm, little wind" },
  windsurf: { line: "A board with a sail. It takes a lesson or two to get going.", beginners: "After a lesson or two", best: "A steady breeze" },
};

/** The Try a sport cards for the catalog's sports. activities: [{slug, name}] */
export function trySports(activities, groups) {
  return (activities || []).filter((a) => TRY[a.slug]).map((a) => {
    const n = (groups || []).filter((g) => g.sport === a.slug).length;
    return { slug: a.slug, name: a.name, emoji: sportWords(a.slug).emoji, ...TRY[a.slug], groups: n };
  });
}

/** "6 would go · enough for a group", "3 would go · 1 more for a group", "4 would go", or "Be one of the first". */
export function ideaCountText(i) {
  const start = i.starters ? ` \u00b7 ${i.starters} would start it` : "";
  if (!i.count) return (i.mine ? "You're one of the first" : "Be one of the first") + start;
  if (!i.group_size) return `${i.count} would go${start}`;
  const more = i.group_size - i.count;
  return (more > 0 ? `${i.count} would go \u00b7 ${more} more for a group` : `${i.count} would go \u00b7 enough for a group`) + start;
}

// ---------- drawing ----------
const mk = (doc) => (tag, cls, text) => {
  const n = doc.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  return n;
};
function btn(el, cls, text, fn) { const b = el("button", cls, text); b.type = "button"; b.addEventListener("click", fn); return b; }

/**
 * Draws Discover into host. state: {status: "loading"|"ok"|"error", groups, filters}
 * h: onOpen(code), onStart(), onFilters(filters)
 */
export function renderDiscover(host, state, h, { doc = globalThis.document } = {}) {
  if (!host) return;
  injectCss(doc);
  const el = mk(doc);
  const f = state.filters || {};
  const all = state.groups || [];
  const nodes = [];
  nodes.push(el("p", "wsk-dc-intro", "Groups anyone can join in the next 7 days. Each person rents and pays the operator directly."));

  const set = (patch) => h.onFilters({ ...f, ...patch });
  const sports = sportsIn(all);
  if (sports.length > 1) {
    const row = el("div", "wsk-dc-chips");
    row.appendChild(btn(el, `wsk-dc-chip${!f.sport ? " on" : ""}`, "All sports", () => set({ sport: null })));
    for (const s of sports) {
      const w = sportWords(s);
      row.appendChild(btn(el, `wsk-dc-chip${f.sport === s ? " on" : ""}`, `${w.emoji} ${w.name}`, () => set({ sport: f.sport === s ? null : s })));
    }
    nodes.push(row);
  }
  const row2 = el("div", "wsk-dc-chips");
  row2.appendChild(btn(el, `wsk-dc-chip${f.beginner ? " on" : ""}`, "Beginner-friendly", () => set({ beginner: !f.beginner })));
  row2.appendChild(btn(el, `wsk-dc-chip${f.when === "weekend" ? " on" : ""}`, "Weekend", () => set({ when: f.when === "weekend" ? null : "weekend" })));
  row2.appendChild(btn(el, `wsk-dc-chip${f.when === "weekday" ? " on" : ""}`, "Weekday", () => set({ when: f.when === "weekday" ? null : "weekday" })));
  for (const b of row2.children) b.setAttribute("aria-pressed", String(b.className.includes(" on")));
  nodes.push(row2);

  if (state.note) nodes.push(el("div", "wsk-dc-empty", state.note));
  const head = el("div", "wsk-dc-head");
  head.appendChild(el("h2", null, "Groups you can join"));
  head.appendChild(btn(el, "wsk-dc-link", "Start a group", () => h.onStart()));
  nodes.push(head);

  if (state.status === "loading" && !all.length) {
    nodes.push(el("p", "wsk-dc-intro", "Loading groups\u2026"));
  } else if (state.status === "error" && !all.length) {
    nodes.push(el("div", "wsk-dc-empty", "Can't load groups right now. Try again shortly."));
  } else {
    const shown = applyFilters(all, f);
    if (!shown.length) {
      const e = el("div", "wsk-dc-empty");
      if (all.length) {
        e.appendChild(el("span", null, "No groups match these filters."));
        e.appendChild(el("br"));
        e.appendChild(btn(el, "wsk-dc-link", "Show all groups", () => h.onFilters({})));
      } else {
        e.appendChild(el("span", null, "No groups this week yet. Start one, and people open to it hear about it at 6pm."));
        e.appendChild(el("br"));
        e.appendChild(btn(el, "wsk-dc-link", "Start a group", () => h.onStart()));
      }
      nodes.push(e);
    }
    for (const d of byDay(shown)) {
      nodes.push(el("p", "wsk-dc-day", d.title));
      for (const g of d.groups) {
        const w = cardWords(g);
        const c = btn(el, "wsk-dc-card", null, () => h.onOpen(g.code));
        c.setAttribute("aria-label", `${d.title}, ${w.title}. ${w.joined}. Open the group`);
        c.appendChild(el("span", "wsk-dc-em", w.emoji));
        const tx = el("span", "wsk-dc-tx");
        tx.appendChild(el("b", null, w.title));
        tx.appendChild(el("small", null, w.sub));
        for (const [cls, t] of w.tags) tx.appendChild(el("span", `wsk-dc-tag ${cls}`, t));
        const bar = el("span", "wsk-dc-bar");
        const fill = el("i");
        fill.style.width = `${Math.round(w.fill * 100)}%`;
        bar.appendChild(fill);
        tx.appendChild(bar);
        tx.appendChild(el("small", null, w.joined));
        c.appendChild(tx);
        nodes.push(c);
      }
    }
  }
  if (state.good) goodPart(nodes, el, state.good, h);
  if (state.tries && state.tries.length) tryPart(nodes, el, state.tries, h);
  if (state.ideas) ideasPart(nodes, el, state.ideas, h);
  host.replaceChildren(...nodes);
}

/** Good days to go. g: {status, items, counts, forText, levelLabel, sportNoun, canStart} */
function goodPart(nodes, el, g, h) {
  const head = el("div", "wsk-dc-head");
  head.appendChild(el("h2", null, "Good days to go"));
  nodes.push(head);
  const f = el("div", "wsk-dc-for");
  const tx = el("span");
  tx.appendChild(el("span", null, "For "));
  tx.appendChild(el("b", null, g.forText));
  tx.appendChild(el("span", null, ", from Your activity"));
  f.appendChild(tx);
  f.appendChild(btn(el, "wsk-dc-link", "Change", () => h.onChangeActivity()));
  nodes.push(f);
  if (g.status === "loading" && !(g.items || []).length) { nodes.push(el("p", "wsk-dc-intro", "Checking the forecast\u2026")); return; }
  if (!(g.items || []).length) {
    nodes.push(el("div", "wsk-dc-empty", g.status === "error"
      ? "Can't check the forecast right now. Try again shortly."
      : `No good windows for ${g.forText} in the next few days. Check again tomorrow, or change Your activity.`));
    return;
  }
  for (const w of g.items) {
    const c = el("div", "wsk-dc-good");
    const top = el("div", "wsk-dc-gtop");
    top.appendChild(el("b", null, w.when));
    top.appendChild(el("span", "wsk-dc-ok", `GOOD FOR ${(g.levelLabel || "YOUR LEVEL").toUpperCase()}`));
    c.appendChild(top);
    c.appendChild(el("p", null, [spotLabel(w.spotName), w.wind, w.weather].filter(Boolean).join(" \u00b7 ")));
    const ppl = openToLine(g.counts, w, g.sportNoun);
    c.appendChild(el("p", ppl ? "ppl" : "first", ppl || (g.canStart ? "Be the first to start one here" : "Be the first to say you're open to it")));
    const two = el("div", "wsk-dc-two");
    if (g.canStart) {
      two.appendChild(btn(el, "p", "Start a group here", () => h.onGoodStart(w)));
      two.appendChild(btn(el, "s", "See conditions", () => h.onGoodConditions(w)));
    } else {
      two.appendChild(btn(el, "p", "I'm open to this", () => h.onGoodOpenTo(w)));
      two.appendChild(btn(el, "s", "See conditions", () => h.onGoodConditions(w)));
    }
    c.appendChild(two);
    nodes.push(c);
  }
  nodes.push(el("p", "wsk-dc-intro", "The soonest good windows in the forecast for your sport and level, at most one per spot. Counts of people open to it show from 3, never who."));
}

function tryPart(nodes, el, tries, h) {
  const head = el("div", "wsk-dc-head");
  head.appendChild(el("h2", null, "Try a sport"));
  nodes.push(head);
  nodes.push(el("p", "wsk-dc-intro", "New to watersports? Start here."));
  for (const t of tries) {
    const c = el("div", "wsk-dc-sport");
    const hd = el("div", "hd");
    hd.appendChild(el("span", "wsk-dc-em", t.emoji));
    const tx = el("span");
    tx.appendChild(el("b", null, t.name));
    tx.appendChild(el("small", null, t.line));
    hd.appendChild(tx);
    c.appendChild(hd);
    const facts = el("div", "wsk-dc-facts");
    for (const [k, v] of [["Beginners", t.beginners], ["Best in", t.best], ["Groups this week", t.groups ? String(t.groups) : "None yet"]]) {
      const r = el("div");
      r.appendChild(el("span", null, k));
      r.appendChild(el("b", null, v));
      facts.appendChild(r);
    }
    facts.appendChild(btn(el, "wsk-dc-wide", t.groups ? `See ${t.groups} group${t.groups === 1 ? "" : "s"}` : "Check the conditions", () => h.onTry(t)));
    c.appendChild(facts);
    nodes.push(c);
  }
  nodes.push(el("p", "wsk-dc-intro", "You rent from an operator at the spot and pay them directly."));
}

/** ideas: {status, items, signedIn} */
function ideasPart(nodes, el, st, h) {
  const head = el("div", "wsk-dc-head");
  head.appendChild(el("h2", null, "What should we try next?"));
  nodes.push(head);
  nodes.push(el("p", "wsk-dc-intro", "Tap I'd go on anything you'd join. It never commits you: when someone organises it, everyone who tapped it hears."));
  if (st.status === "loading" && !(st.items || []).length) { nodes.push(el("p", "wsk-dc-intro", "Loading ideas\u2026")); return; }
  for (const i of st.items || []) {
    const c = el("div", "wsk-dc-idea");
    const hd = el("div", "hd");
    hd.appendChild(el("span", "wsk-dc-em", i.emoji || "\ud83c\udf0a"));
    const tx = el("span");
    tx.appendChild(el("b", null, i.title));
    if (i.women_only) tx.appendChild(el("span", "wsk-dc-tag wo", "WOMEN ONLY"));
    if (i.abroad) tx.appendChild(el("span", "wsk-dc-tag ab", i.abroad.toUpperCase()));
    if (i.level_tag) tx.appendChild(el("span", "wsk-dc-tag lv", i.level_tag.toUpperCase()));
    hd.appendChild(tx);
    c.appendChild(hd);
    const dl = el("dl");
    for (const [k, v] of [["Where", i.place], ["When", i.when], ["Group", i.group_size ? `${i.group_size} people` : null]]) {
      if (k === "Where" && i.abroad && !v) continue;
      dl.appendChild(el("dt", null, k));
      dl.appendChild(el("dd", v ? null : "tbd", v || "To be decided"));
    }
    c.appendChild(dl);
    const cnt = el("div", "wsk-dc-cnt");
    cnt.appendChild(el("span", i.count ? "n" : "n m", ideaCountText(i)));
    const go = btn(el, i.mine ? "wsk-dc-go done" : "wsk-dc-go", i.mine ? "\u2713 You'd go" : "I'd go", () => h.onIdeaToggle(i));
    go.setAttribute("aria-pressed", String(!!i.mine));
    cnt.appendChild(go);
    c.appendChild(cnt);
    if (i.groups_open) c.appendChild(btn(el, "wsk-dc-org", "I'll organise this", () => h.onIdeaOrganise(i)));
    else {
      const w = btn(el, "wsk-dc-org", i.mine_start ? "\u2713 You'd be willing to start it" : "I'd be willing to start it", () => h.onIdeaStart(i));
      w.setAttribute("aria-pressed", String(!!i.mine_start));
      c.appendChild(w);
    }
    nodes.push(c);
  }
  nodes.push(btn(el, "wsk-dc-sug", "+ Suggest an idea", () => h.onSuggest()));
  nodes.push(el("p", "wsk-dc-intro", "Counts show from 3 people, never who. \"Willing to start it\" means someone may organise it with others; WSK doesn't run trips."));
}

/** A short form in a sheet: a few words, then Send. opts: {title, lead, placeholder, required, sendLabel, done} */
export function openNoteSheet(opts, send, { doc = globalThis.document } = {}) {
  let error = "", busy = false, sent = false, words = "";
  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-idea-note", opts.title);
    if (sent) {
      inner.appendChild(el("div", "wsk-gs-box info", opts.done));
      inner.appendChild(ui.button(el, "wsk-gs-go", "Done", () => d.close()));
      ui.show(d);
      return;
    }
    inner.appendChild(el("p", "wsk-gs-note", opts.lead));
    const t = el("textarea", "wsk-gs-input");
    t.rows = 4;
    t.maxLength = 500;
    t.placeholder = opts.placeholder || "";
    t.value = words;
    t.setAttribute("aria-label", opts.title);
    t.addEventListener("input", () => { words = t.value; });
    inner.appendChild(t);
    if (error) inner.appendChild(el("p", "wsk-gs-err", error));
    inner.appendChild(ui.button(el, "wsk-gs-go", busy ? "Sending\u2026" : opts.sendLabel || "Send", async () => {
      if (busy) return;
      if (opts.required && !words.trim()) { error = "Write a few words first."; return draw(); }
      busy = true; error = ""; draw();
      const r = await send(words.trim());
      busy = false;
      if (r && r.ok) sent = true; else error = (r && r.json && r.json.detail) || "Couldn't send. Try again shortly.";
      draw();
    }));
    ui.show(d);
  }
  draw();
}

/** Conditions' link to the spot's groups on Discover; hidden when there are none. */
export function renderPeek(host, words, onSee, { doc = globalThis.document } = {}) {
  if (!host) return;
  injectCss(doc);
  if (!words) { host.replaceChildren(); host.hidden = true; return; }
  const el = mk(doc);
  const b = btn(el, "wsk-dc-peek", null, onSee);
  b.appendChild(el("span", "wsk-dc-em", words.emoji || "\ud83c\udf0a"));
  const tx = el("span");
  tx.appendChild(el("b", null, words.title));
  tx.appendChild(el("small", null, words.sub));
  b.appendChild(tx);
  b.appendChild(el("span", "see", "See \u203a"));
  host.replaceChildren(b);
  host.hidden = false;
}
