// The "Your activity" card: skill levels as chips, a line about who can take an expedition, the one-line summary a
// returning visitor sees, and the last selection kept in this browser. No network, no innerHTML.
import { routesForLevel } from "./expedition.js";

// Chip labels must fit four across a phone. The full label stays in the chip's accessible name.
const SHORT_LABELS = { "No certification": "No cert", "No certificate": "No cert", "3 Star and above": "3 Star+", "Dinghy Level 1": "Level 1", "Dinghy Level 2": "Level 2" };
export function shortLevelLabel(label) {
  if (typeof label !== "string") return "";
  return SHORT_LABELS[label] || label;
}

// Long labels (SUP's Never tried, Beginner, Intermediate, Advanced) don't fit four across a phone: lay them out two by
// two instead. Short ones (kayak's No cert, 1 Star, 2 Star, 3 Star+) stay on one row.
export const ONE_ROW_MAX_CHARS = 30;
export function chipRows(labels) {
  const shorts = (Array.isArray(labels) ? labels : []).map(shortLevelLabel);
  const total = shorts.reduce((n, s) => n + s.length, 0);
  return shorts.length >= 3 && total > ONE_ROW_MAX_CHARS ? 2 : 1;
}

// The boats a spot offers for this sport (spot config "crafts", cleaned by the API), checked again here: anything odd
// means no list, so the page asks nothing rather than offer a wrong boat.
const CRAFT_KEY = /^[a-z][a-z0-9_]{0,19}$/;
export function craftsFor(config) {
  const raw = config && typeof config === "object" ? config.crafts : null;
  if (!Array.isArray(raw) || raw.length === 0 || raw.length > 6) return [];
  const out = [], seen = new Set();
  for (const c of raw) {
    if (!c || typeof c.key !== "string" || !CRAFT_KEY.test(c.key) || seen.has(c.key) || typeof c.label !== "string") return [];
    const label = c.label.replace(/\s+/g, " ").trim();
    if (!label || label.length > 30 || /[\u0000-\u001f]/.test(label)) return [];
    seen.add(c.key);
    out.push({ key: c.key, label });
  }
  return out;
}

// The boat to use: the wanted one if the spot offers it, otherwise the first. null when the spot lists none.
export function resolveCraft(wanted, crafts) {
  if (!Array.isArray(crafts) || crafts.length === 0) return null;
  return crafts.some((c) => c.key === wanted) ? wanted : crafts[0].key;
}

// With one boat there is nothing to choose: say which it is instead.
export function craftNote(crafts) {
  return Array.isArray(crafts) && crafts.length === 1 ? `${crafts[0].label} is the only boat here.` : null;
}

// Draw a row of chips into host, one per {key, label}: the skill levels, or the boats. onPick(key) runs when a
// different chip is pressed.
export function renderLevelChips(host, levels, current, onPick) {
  if (!host) return;
  host.replaceChildren();
  host.setAttribute("data-rows", String(chipRows((Array.isArray(levels) ? levels : []).map((l) => l && l.label))));
  for (const l of Array.isArray(levels) ? levels : []) {
    if (!l || typeof l.key !== "string") continue;
    const on = l.key === current;
    const b = document.createElement("button");
    b.className = on ? "tab on" : "tab";
    b.setAttribute("type", "button");
    b.setAttribute("aria-pressed", String(on));
    b.setAttribute("data-k", l.key);
    const short = shortLevelLabel(l.label);
    if (short !== l.label) b.setAttribute("aria-label", l.label);
    b.textContent = short;
    b.addEventListener("click", () => { if (!on && typeof onPick === "function") onPick(l.key); });
    host.appendChild(b);
  }
}

// When this level can take no expedition here but a higher one can, say which: hiding the Trip choice should not hide
// that expeditions exist. null when there is nothing to say.
export function expeditionLevelNote(settings, levels, level) {
  const keys = Array.isArray(levels) ? levels.map((l) => l && l.key) : [];
  if (!settings || !Array.isArray(settings.routes) || settings.routes.length === 0) return null;
  if (routesForLevel(settings, keys, level).length > 0) return null;
  const idx = settings.routes.map((r) => keys.indexOf(r && r.min_level)).filter((i) => i >= 0);
  if (idx.length === 0 || keys.indexOf(level) < 0) return null;
  const lowest = Math.min(...idx);
  if (lowest <= keys.indexOf(level)) return null;
  const label = levels[lowest].label;
  const above = /(and above|or above|\+)$/i.test(label) ? "" : " or above";       // "3 Star and above" says it already
  return `Expeditions here need ${label}${above}.`;
}

// The two lines of the collapsed summary.
export function summaryLines({ sport, spot, craftLabel, levelLabel, routeName }) {
  const title = [sport, spot].filter((x) => typeof x === "string" && x).join(" · ");
  const detail = [craftLabel, levelLabel, routeName ? `Expedition: ${routeName}` : null].filter((x) => typeof x === "string" && x).join(" · ");
  return { title, detail };
}

// ---------- the last selection, kept in this browser ----------
export const SAVED_KEY = "wsk.activity.v1";
const SLUG = /^[a-z0-9_-]{1,80}$/;
const slugOrNull = (x) => (typeof x === "string" && SLUG.test(x) ? x : null);

// What was saved, cleaned, or null. Anything unreadable counts as nothing saved.
export function loadSaved(storage) {
  let raw = null;
  try { raw = storage ? storage.getItem(SAVED_KEY) : null; } catch (e) { return null; }
  if (typeof raw !== "string" || raw.length > 2000) return null;
  let v;
  try { v = JSON.parse(raw); } catch (e) { return null; }
  if (!v || typeof v !== "object") return null;
  const out = { activity: slugOrNull(v.activity), spot: slugOrNull(v.spot), level: slugOrNull(v.level), trip: v.trip === "exp" ? "exp" : "rec", route: slugOrNull(v.route), craft: slugOrNull(v.craft) };
  return out.activity && out.spot && out.level ? out : null;
}

// Save the selection. A full or blocked storage is not an error: the page works without it.
export function saveSelection(storage, sel) {
  const clean = { activity: slugOrNull(sel && sel.activity), spot: slugOrNull(sel && sel.spot), level: slugOrNull(sel && sel.level), trip: sel && sel.trip === "exp" ? "exp" : "rec", route: slugOrNull(sel && sel.route), craft: slugOrNull(sel && sel.craft) };
  if (!clean.activity || !clean.spot || !clean.level) return false;
  try { storage.setItem(SAVED_KEY, JSON.stringify(clean)); return true; } catch (e) { return false; }
}

// A link names a selection when it carries any of these. Then the link wins over what was saved.
export function linkNamesSelection(search) {
  const q = new URLSearchParams(typeof search === "string" ? search : "");
  return ["activity", "spot", "level", "trip", "route", "craft"].some((k) => q.has(k));
}
