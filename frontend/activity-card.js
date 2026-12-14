// The "Your activity" card: skill levels as chips, a line about who can take an expedition, the one-line summary a
// returning visitor sees, and the last selection kept in this browser. No network, no innerHTML.
import { routesForLevel } from "./expedition.js";

// Chip labels must fit four across a phone. The full label stays in the chip's accessible name.
const SHORT_LABELS = { "No certification": "No cert", "No certificate": "No cert", "3 Star and above": "3 Star+", "Never tried": "Never tried" };
export function shortLevelLabel(label) {
  if (typeof label !== "string") return "";
  return SHORT_LABELS[label] || label;
}

// Draw the level chips into host. onPick(key) runs when a different level is pressed.
export function renderLevelChips(host, levels, current, onPick) {
  if (!host) return;
  host.replaceChildren();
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
export function summaryLines({ sport, spot, levelLabel, routeName }) {
  const title = [sport, spot].filter((x) => typeof x === "string" && x).join(" · ");
  const detail = [levelLabel, routeName ? `Expedition: ${routeName}` : null].filter((x) => typeof x === "string" && x).join(" · ");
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
  const out = { activity: slugOrNull(v.activity), spot: slugOrNull(v.spot), level: slugOrNull(v.level), trip: v.trip === "exp" ? "exp" : "rec", route: slugOrNull(v.route) };
  return out.activity && out.spot && out.level ? out : null;
}

// Save the selection. A full or blocked storage is not an error: the page works without it.
export function saveSelection(storage, sel) {
  const clean = { activity: slugOrNull(sel && sel.activity), spot: slugOrNull(sel && sel.spot), level: slugOrNull(sel && sel.level), trip: sel && sel.trip === "exp" ? "exp" : "rec", route: slugOrNull(sel && sel.route) };
  if (!clean.activity || !clean.spot || !clean.level) return false;
  try { storage.setItem(SAVED_KEY, JSON.stringify(clean)); return true; } catch (e) { return false; }
}

// A link names a selection when it carries any of these. Then the link wins over what was saved.
export function linkNamesSelection(search) {
  const q = new URLSearchParams(typeof search === "string" ? search : "");
  return ["activity", "spot", "level", "trip", "route"].some((k) => q.has(k));
}
