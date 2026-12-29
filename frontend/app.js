import { CONFIG } from "./config.js";
import {
  DEFAULT_LEVELS, rentalNote, levelsFor, levelHintFor, pilotSentence, resolveLevel, levelLabelFor, levelTag, selectionFromQuery, pickOption, pickSpotOption, catalogActivitiesUrl,
  catalogSpotsUrl, conditionsUrl, forecastUrl, buildView, planDayView, forecastDates, forecastBands, bandLabels, errorMessage,
  FAIL_CLOSED_NOTE, upcomingDays, formHint,
  sourcesModel,
} from "./lib.js";
import { createWindDiagram, directionState } from "./wind-diagram.js";
import { initAccount } from "./account.js";
import { choiceLabel, renderRecent } from "./recent.js";
import { createTideCard } from "./tide-card.js";
import { NEVER_TRIED, STARTER_LEVEL, starterLevel, WHEN_OPTIONS, panesFor, entryCard, learnerForm, interestLink, countView,
  spotRules, selfLaunchCard, lessonSpots } from "./entry-requirements.js";
import { renderEntryCard } from "./entry-card.js";
import { renderPlanCard } from "./plan-card.js";
import { factsGroup, fillThunderOutlook, fillWindOutlook, outlookModel, renderOutlookAlerts, thunderDetailElements } from "./outlook-card.js";
import {
  createExpeditionNowView, createExpeditionView, inviteLinkFor, inviteText, launchTagFor, nowWindModel, routeFacts, routesForLevel, snapStart,
  thunderCounted, windowKey,
} from "./expedition.js";
import { inviteFromQuery, inviteLink, inviteMessage, waShareUrl } from "./session-share.js";
import { renderWaterZones, waterZonesParts } from "./water-zones.js";
import { countsByDay, groupLine, groupLink, groupsModel, markChips, openJoinSheet, openOpenToSheet, openStartSheet,
  inAppBrowser, problemText, renderGroupsCard, sgtNowIso, sportWords, GROUP_SPORTS } from "./groups.js";
import { loadDismissed, noticeRows, renderNotices, saveDismissed } from "./notices.js";
import { badgeText, goodWindows, openNoteSheet, peekWords, renderDiscover, renderPeek, trySports } from "./discover.js";
import { leaveAppWords, openBlockedList, openGroupPage, openGroupPreview, openKakisList, openMyDetails, openOpenToList } from "./group-page.js";
import { craftNote, craftsFor, expeditionLevelNote, linkNamesSelection, loadSaved, renderLevelChips, resolveCraft, saveSelection, summaryLines } from "./activity-card.js";

const $ = (id) => document.getElementById(id);
const windDiagram = createWindDiagram($("wind-diagram-panel"));
const tideCard = createTideCard($("tide-panel"), { onDetailsOpened: () => track("conditions_details_opened", { detail_type: "tide" }) });

// All API text goes in through textContent, never innerHTML.
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

const state = {
  activities: [], spots: [], activity: null, spot: null, craft: null, level: "beginner", levels: DEFAULT_LEVELS, tab: "now",
  trip: "rec", route: null, startH: null,   // recreational or expedition, which route, and the start time (hours)
  nowWind: null,                            // the latest live wind reading, for the expedition's route cards
  nowDirection: null,                       // guidance.direction with it: how the wind meets the shore at the launch
  plan: { days: [], dayIdx: 0, invite: null, slot: "am", sessionOpen: false, focus: null },
  forecast: { key: null, status: "idle", payload: null },
  windTab: null,   // which wind sub-tab is open: null, 0 (summary) or 1 (sources and limits)
};
let lastLoad = 0;
let inflight = null;
let entryKey = null;   // which selection the "never tried" card was last shown for
let whenChoice = null; // weekend, weekday or flexible, for the card in view
let pendingView = true; // a conditions view is counted once per page load or selection change, never for a refresh

// ---------- small helpers ----------
async function getJson(url, timeoutMs = 25000) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort("timeout"), timeoutMs);
  try {
    const res = await fetch(url, { signal: ctrl.signal, headers: { Accept: "application/json" } });
    if (!res.ok) return { ok: false, status: res.status };
    return { ok: true, data: await res.json() };
  } catch (e) {
    return { ok: false, kind: ctrl.signal.reason === "timeout" ? "timeout" : "network" };
  } finally {
    clearTimeout(timer);
  }
}

function fillSelect(select, options, selectedSlug) {
  select.replaceChildren();
  for (const o of options) {
    const opt = el("option", null, o.name);
    opt.value = o.slug;
    select.appendChild(opt);
  }
  select.value = selectedSlug ?? "";
}

function updateUrl() {
  const url = new URL(location.href);
  if (state.activity) url.searchParams.set("activity", state.activity.slug);
  if (state.spot) url.searchParams.set("spot", state.spot.slug);
  url.searchParams.set("level", state.level);
  if (state.craft) url.searchParams.set("craft", state.craft);
  else url.searchParams.delete("craft");
  if (state.tab === "plan") url.searchParams.set("tab", "plan");
  else url.searchParams.delete("tab");
  const route = isExpedition() ? currentRoute() : null;
  if (route) {
    url.searchParams.set("trip", "expedition");
    url.searchParams.set("route", route.slug);
    url.searchParams.set("start", String(state.startH));
  } else {
    for (const k of ["trip", "route", "start"]) url.searchParams.delete(k);
  }
  history.replaceState(null, "", url);
  if (recent.length) drawRecent();
  if (state.activity && state.spot) {
    saveSelection(browserStorage(), { activity: state.activity.slug, spot: state.spot.slug, level: state.level, trip: route ? "exp" : "rec", route: route ? route.slug : null, craft: state.craft });
  }
  renderSummary();
}

// ---------- the Your activity card ----------
// The browser's storage, or null where it is blocked (private modes, some embedded views). The page works without it.
function browserStorage() {
  try { return window.localStorage || null; } catch (e) { return null; }
}

function drawLevels() {
  renderLevelChips($("level"), state.levels, state.level, (key) => {
    state.level = key;
    track("skill_changed");
    drawLevels();
    refreshAll();
  });
  paintRental();
}

// The rental at this spot needs a level above the one picked (Pasir Ris Beach, Sembawang: 1 Star): say so under the
// level picker and above the conditions.
function paintRental() {
  try {
    const text = state.spot && !isExpedition() ? rentalNote(state.spot, state.levels, state.level) : "";
    for (const id of ["rental-note", "rental-banner"]) {
      const el = $(id);
      if (el) { el.textContent = text; el.hidden = !text; }
    }
    if (text) track("rental_note_shown");
  } catch { /* never breaks the page */ }
}

/** The level a group's spot's rental needs, as its label ("1 Star"), or null: invitations say "1 Star or above". */
function needsFor(slug) {
  try {
    const sp = (state.spots || []).find((x) => x.slug === slug);
    const min = sp && sp.config && sp.config.rental_min_level;
    return min ? levelLabelFor(state.levels, min) || null : null;
  } catch { return null; }
}

/** The same rule for a group's spot, for anyone joining or starting one (no level known yet). */
function rentalFor(slug) {
  try {
    const sp = (state.spots || []).find((x) => x.slug === slug);
    return sp && state.activity && GROUP_SPORTS.includes(state.activity.slug) ? rentalNote(sp, state.levels, null) : "";
  } catch { return ""; }
}

function renderSummary() {
  if (!$("summary-title")) return;
  const route = isExpedition() ? currentRoute() : null;
  const lvl = state.levels.find((l) => l.key === state.level);
  const craft = craftsFor(spotConfig()).find((c) => c.key === state.craft);
  const { title, detail } = summaryLines({
    sport: state.activity && state.activity.name, spot: state.spot && state.spot.name,
    craftLabel: craft ? craft.label : null, levelLabel: lvl ? lvl.label : "", routeName: route ? route.name : null,
  });
  $("summary-title").textContent = title;
  $("summary-detail").textContent = detail;
}

// The boats this spot offers for this sport: chips when there is a choice, a line when there is one, nothing when the
// spot lists none. The wind limits depend on the boat (sailing), so picking one loads the conditions and the forecast again.
function applyCraft() {
  const crafts = craftsFor(spotConfig());
  state.craft = resolveCraft(state.craft, crafts);
  setShown("craft-row", crafts.length > 1);
  const note = craftNote(crafts);
  if ($("craft-note")) $("craft-note").textContent = note || "";
  setShown("craft-note", !!note);
  if (crafts.length > 1) {
    renderLevelChips($("craft"), crafts, state.craft, (key) => {
      state.craft = key;
      refreshAll();          // applyCraft runs in it, and the link, the summary and the saved choice follow
    });
  }
}

// Collapsed: the one-line summary and Change. Open: the whole card and Done.
function setCollapsed(collapsed) {
  setShown("activity-summary", collapsed);
  setShown("activity-form", !collapsed);
  if ($("activity-change")) $("activity-change").setAttribute("aria-expanded", String(!collapsed));
}

// ---------- recent choices (signed in) ----------
// The list lives on the member's account. Saved on Done and on a recent chip; signed out, nothing here shows.
let account = null;
let recent = [];

function currentChoice() {
  if (!state.activity || !state.spot || !state.level) return null;
  const route = isExpedition() ? currentRoute() : null;
  return {
    activity: state.activity.slug, spot: state.spot.slug, level: state.level,
    trip: route ? "exp" : "rec", route: route ? route.slug : null, craft: state.craft || null,
    label: choiceLabel({ sport: state.activity.name, spot: state.spot.name, route: route ? route.name : null }),
  };
}

function drawRecent() {
  const on = !!(account && account.signedIn() && recent.length);
  setShown("recent-row", on);
  if (on) renderRecent($("recent"), recent, currentChoice(), pickRecent);
}

async function loadRecent() {
  if (!account || !account.signedIn()) { recent = []; drawRecent(); return; }
  const r = await account.api("GET", "/api/me/recent");
  recent = r.ok && r.json && Array.isArray(r.json.recent) ? r.json.recent : [];
  drawRecent();
}

// Clear, next to Recent: asks once, then empties the list on the account.
function confirmClear(show) {
  setShown("recent-confirm", show);
  if ($("recent-clear")) $("recent-clear").hidden = show;
  if (show && $("recent-clear-yes")) $("recent-clear-yes").focus();
}

async function clearRecent() {
  if (!account || !account.signedIn()) return;
  const r = await account.api("DELETE", "/api/me/recent");
  confirmClear(false);
  if (r.status === 204) { recent = []; drawRecent(); }
}

async function saveRecent() {
  const c = currentChoice();
  if (!c || !account || !account.signedIn()) return;
  const r = await account.api("PUT", "/api/me/recent", c);
  if (r.ok && r.json && Array.isArray(r.json.recent)) { recent = r.json.recent; drawRecent(); }
}

// One tap: switch everything the card holds to that choice, close the settings, and move it to the front.
async function pickRecent(c) {
  const act = state.activities.find((a) => a.slug === c.activity);
  if (!act) return;
  state.activity = act;
  fillSelect($("sport"), state.activities, act.slug);
  state.craft = c.craft || null;
  if (!applyActivityLevels(c.level)) return;
  if (!(await loadSpots(c.spot))) return;
  state.trip = c.trip === "exp" ? "exp" : "rec";
  state.route = c.route || null;
  refreshAll();
  setCollapsed(true);
  if ($("activity-change")) $("activity-change").focus();
  track("recent_choice_used");
  saveRecent().catch(() => {});
}

function clearNow() {
  for (const id of ["wind-panel", "lightning-panel"]) $(id).replaceChildren();
  $("lightning-panel").className = "card";
  renderOutlookAlerts($("outlook-alerts"), null);
  windDiagram.clear();
  windDiagram.merge(null);
  renderWaterZones($("water-zones-panel"), {});
  tideCard.clear();
  state.nowWind = null;
  state.nowDirection = null;
  expeditionNowView.clear();
}

function showBanner(message, kind, withNote = false) {
  const b = $("banner");
  b.hidden = false;
  b.className = `banner ${kind}`;
  b.replaceChildren(el("p", kind === "error" ? "strong" : null, message));
  if (withNote) b.appendChild(el("p", null, FAIL_CLOSED_NOTE));
}

function hideBanner() {
  const b = $("banner");
  b.hidden = true;
  b.replaceChildren();
}

function setNowStatus(message, kind) {
  const s = $("now-status");
  if (!message) {
    s.hidden = true;
    s.replaceChildren();
    return;
  }
  s.hidden = false;
  s.className = `banner ${kind}`;
  s.replaceChildren(el("p", kind === "error" ? "strong" : null, message));
  if (kind === "error") s.appendChild(el("p", null, FAIL_CLOSED_NOTE));
}

// A problem with the sport or location lists blocks everything.
function showFatal(message, withNote = true) {
  clearNow();
  $("plan").replaceChildren();
  $("updated").textContent = "";
  setNowStatus(null);
  showBanner(message, "error", withNote);
  renderAboutShort();
}

// ---------- tabs ----------
function setTab(tab) {
  state.tab = tab;
  $("tab-now").className = tab === "now" ? "tab on" : "tab";
  $("tab-plan").className = tab === "plan" ? "tab on" : "tab";
  $("tab-now").setAttribute("aria-selected", String(tab === "now"));
  $("tab-plan").setAttribute("aria-selected", String(tab === "plan"));
  // setShown, not .hidden: applyLevelMode hides a pane with an inline display:none, and the hidden attribute
  // alone cannot undo that, so the pane you switched to stayed blank until something re-ran applyLevelMode.
  setShown("pane-now", tab === "now");
  setShown("pane-plan", tab === "plan");
  updateUrl();
  if (tab === "plan") ensureForecast();
}

// ---------- right now ----------
function block(title) {
  const b = el("div", "block");
  b.appendChild(el("h3", null, title));
  return b;
}

function advisoryLink(v) {
  const a = v.advisories[0];
  if (!a) return null;
  const link = el("a", null, a.label);
  link.href = a.url;
  link.target = "_blank";
  link.rel = "noopener";
  const p = el("p", "small", "Official advisories: ");
  p.appendChild(link);
  return p;
}

function renderWindPanel(v, ctx, om) {
  const s = $("wind-panel");
  s.replaceChildren();
  // With an outlook the card is grouped (top, outlook, foot), so the two cards can line up. Without one it is built
  // exactly as it always was, with the same parts directly inside the card.
  const grouped = !!om;
  // The card's own class is only touched when it becomes grouped, or stops being grouped. Otherwise it is left alone.
  if (grouped || (s.className || "").split(" ").includes("ol-aligned")) s.className = grouped ? "card ol-aligned" : "card";
  const top = grouped ? el("div", "ol-top") : s;
  const mid = grouped ? el("div", "ol-mid") : null;
  const foot = grouped ? el("div", "ol-foot") : s;
  if (grouped) { s.appendChild(top); s.appendChild(mid); s.appendChild(foot); }
  const tagrow = el("div", "tagrow");
  tagrow.appendChild(el("span", "chip-tag", "Wind"));
  tagrow.appendChild(el("span", "small", levelTag(levelLabelFor(state.levels, state.level), ctx.activityName)));
  top.appendChild(tagrow);
  top.appendChild(el("p", "headline", v.headline || "Wind data unavailable"));
  top.appendChild(el("span", "pill", v.guidance.statusLabel));
  if (v.windLine) {
    const line = el("p", "windline", v.windLine);
    if (v.windSource === "model") line.appendChild(el("span", "wl-src", "Model"));   // says where the headline speed comes from
    top.appendChild(line);
  }
  if (v.stationsNow) top.appendChild(el("p", "wl-stations", v.stationsNow));          // the stations stand beside the model
  if (v.guidance.summary) top.appendChild(el("p", "summary", v.guidance.summary));
  if (!v.wind && v.windMessage) top.appendChild(el("p", "muted", v.windMessage));
  if (mid) fillWindOutlook(mid, om);

  const summaryBox = el("div");
  if (v.guidance.detail) summaryBox.appendChild(el("p", null, v.guidance.detail));
  else summaryBox.appendChild(el("p", "small", v.guidance.summary || "No assessment available."));
  // The offshore cautions show in the wind direction card instead, but only when that card was drawn.
  const flags = ctx.directionCard ? v.guidance.flags.filter((f) => !f.toDirection) : v.guidance.flags;
  if (flags.length) {
    const ul = el("ul", "flags");
    for (const f of flags) {
      const li = el("li", `flag ${f.severity}`);
      li.appendChild(el("span", "flag-label", f.label));
      li.appendChild(el("span", null, f.message));
      ul.appendChild(li);
    }
    summaryBox.appendChild(ul);
  }

  const sourceBox = renderSources(sourcesModel(v, om));

  const wrap = el("div", "subtabs-wrap");
  foot.appendChild(wrap);
  fillWindTabs(wrap, [["Conditions summary", summaryBox], ["Sources and limits", sourceBox]]);
}

// "Sources and limits": short headed parts, each fact once (lib.js sourcesModel says what goes in each).
function renderSources(m) {
  const box = el("div", "src");
  const part = (title, aside) => {
    const sec = el("div", "src-part");
    const head = el("div", "src-head");
    head.appendChild(el("h3", "src-h", title));
    if (aside) head.appendChild(aside);
    sec.appendChild(head);
    box.appendChild(sec);
    return sec;
  };
  if (m.headline) {
    const sec = part("Headline speed");
    sec.appendChild(el("p", null, m.headline.text));
    if (m.headline.meta) sec.appendChild(el("p", "small src-meta", m.headline.meta));
  }
  const st = m.stations;
  let aside = null;
  if (st.observed) {
    aside = el("span", "small src-meta", st.observed);
    if (st.stale) aside.appendChild(el("span", "tag", "Out of date"));
  }
  const sec = part(st.rows.length === 1 ? "Nearby station" : "Nearby stations", aside);
  if (st.message) sec.appendChild(el("p", "small", st.message));
  if (st.rows.length) {
    const table = el("table", "src-st");
    const thead = el("thead");
    const hr = el("tr");
    for (const [t, n] of [["Station", false], ["Away", true], ["Wind", true], ["From", true]]) {
      const th = el("th", n ? "n" : null, t);
      th.setAttribute("scope", "col");
      hr.appendChild(th);
    }
    thead.appendChild(hr);
    const tbody = el("tbody");
    for (const r of st.rows) {
      const tr = el("tr");
      const name = el("td", null, r.name);
      for (const t of r.tags) name.appendChild(el("span", "src-tag", t));
      tr.appendChild(name);
      for (const x of [r.away, r.wind, r.from]) tr.appendChild(el("td", "n", x));
      tbody.appendChild(tr);
    }
    table.appendChild(thead);
    table.appendChild(tbody);
    sec.appendChild(table);
  }
  if (st.note) sec.appendChild(el("p", "small src-meta", st.note));
  if (st.serverNote) sec.appendChild(el("p", "small src-meta", st.serverNote));
  if (m.outlook) part("Today's outlook").appendChild(el("p", null, m.outlook));
  if (m.limits.length) {
    const ul = el("ul", "src-limits");
    for (const l of m.limits) ul.appendChild(el("li", null, l));
    part("Limits").appendChild(ul);
  }
  if (m.sources) box.appendChild(el("p", "small src-meta", m.sources));
  return box;
}

// Two tabs, closed by default. Tapping the open tab again closes it.
function fillWindTabs(wrap, tabs) {
  wrap.replaceChildren();
  const row = el("div", "subtabs");
  row.setAttribute("role", "tablist");
  tabs.forEach(([label], i) => {
    const on = state.windTab === i;
    const b = el("button", on ? "subtab on" : "subtab", label);
    b.type = "button";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", String(on));
    b.addEventListener("click", () => {
      if (!on) track("conditions_details_opened", { detail_type: i === 0 ? "conditions_summary" : "sources_limits" });
      state.windTab = on ? null : i;
      fillWindTabs(wrap, tabs);
    });
    row.appendChild(b);
  });
  wrap.appendChild(row);
  if (state.windTab !== null) {
    const body = el("div", "subtab-body");
    body.setAttribute("role", "tabpanel");
    body.appendChild(tabs[state.windTab][1]);
    wrap.appendChild(body);
  }
}

// Lightning is real time only, so it has its own panel and never appears in the forecast.
function renderLightningPanel(v, om) {
  const s = $("lightning-panel");
  const c = v.lightningCard;
  s.replaceChildren();
  const grouped = !!om;                // grouped only with an outlook, as the Wind card is
  s.className = (c.kind === "alert" ? "card alert" : c.kind === "unavailable" ? "card unavailable" : "card") + (grouped ? " ol-aligned" : "");
  const top = grouped ? el("div", "ol-top") : s;
  const mid = grouped ? el("div", "ol-mid") : null;
  const foot = grouped ? el("div", "ol-foot") : s;
  if (grouped) { s.appendChild(top); s.appendChild(mid); s.appendChild(foot); }

  const tagrow = el("div", "tagrow");
  tagrow.appendChild(el("span", "chip-tag", "Lightning"));
  tagrow.appendChild(el("span", "small", "Live"));
  top.appendChild(tagrow);
  top.appendChild(el("p", "headline", c.headline));
  top.appendChild(el("span", "pill", c.pill));
  if (c.line) top.appendChild(el("p", "windline", c.line));
  if (c.kind !== "quiet") {
    const link = advisoryLink(v);
    if (link) top.appendChild(link);
  }
  if (mid) fillThunderOutlook(mid, om);

  const d = el("details");
  d.appendChild(el("summary", null, "Details"));
  const b = el("div", "block");
  if (c.facts) {                       // grouped label and value rows; the lag note goes last, under both groups
    if (c.facts.lead) b.appendChild(el("p", "small", c.facts.lead));
    for (const p of factsGroup("Lightning", c.facts.rows)) b.appendChild(p);
  } else {
    for (const line of c.detail) b.appendChild(el("p", "small", line));
  }
  for (const p of thunderDetailElements(om)) b.appendChild(p);   // the next 2 hours' small print lives here, not on the card
  if (c.facts && c.facts.note) b.appendChild(el("p", "facts-note", c.facts.note));
  d.appendChild(b);
  d.addEventListener("toggle", () => { if (d.open) track("conditions_details_opened", { detail_type: "lightning" }); });
  foot.appendChild(d);
}

function renderAboutShort() {
  const s = $("about");
  const p = el("p", "small", "For information only. Not safety advice. ");
  const link = el("a", null, "Privacy");
  link.href = "https://www.watersportskaki.sg/privacy.html";
  link.target = "_blank";
  link.rel = "noopener";
  p.appendChild(link);
  s.replaceChildren(p);
}

function renderNow(v, ctx) {
  setNowStatus(null);
  hideBanner();
  $("context").textContent = isExpedition() ? "Conditions along your route" : `Conditions at ${ctx.spotName}`;
  $("updated").textContent = v.updated ? `Updated ${v.updated} SGT` : "";
  const om = outlookModel(ctx.outlook, { expedition: isExpedition() });   // null when the switch is off or the outlook is unavailable
  renderWindPanel(v, ctx, om);
  renderLightningPanel(v, om);
  renderOutlookAlerts($("outlook-alerts"), om);
  renderAboutShort();
}

// ---------- plan ahead ----------
function planSub() {
  return state.activity && state.spot ? `${state.activity.name} \u00b7 ${state.spot.name} \u00b7 ${levelLabelFor(state.levels, state.level)}` : "";
}

// The invitation for the chosen day and time. Null until the sport and place are known.
function currentInvite(view) {
  const day = state.plan.days[state.plan.dayIdx];
  if (!day || !state.activity || !state.spot) return null;
  const slot = state.plan.slot;
  const link = inviteLink({ activity: state.activity.slug, spot: state.spot.slug, day: day.iso, slot });
  const thundery = view && view.state === "ok" ? Object.fromEntries(view.periods.map((p) => [p.key, p.thundery])) : {};
  const message = inviteMessage({
    sportName: state.activity.name, sportSlug: state.activity.slug, spotName: state.spot.name,
    dayShort: day.label.replace(",", ""), slot, thundery, link,
  });
  return message ? { message, shareUrl: waShareUrl(message) } : null;
}

function resetPlanPanels() {
  state.plan.sessionOpen = false;
}

async function copyText(text) {
  try {
    if (typeof navigator === "undefined" || !navigator.clipboard || typeof navigator.clipboard.writeText !== "function") return false;
    await navigator.clipboard.writeText(text);
    return true;
  } catch (e) {
    return false;
  }
}

function renderPlan() {
  renderPlanOnly();
  renderGroups();
}

function renderPlanOnly() {
  if (isExpedition()) { renderExpedition(); return; }
  setShown("expedition-plan", false);
  setShown("plan", true);
  const s = $("plan");
  const day = state.plan.days[state.plan.dayIdx];
  const f = state.forecast;
  const withForecast = f.status === "ok" ? forecastDates(f.payload) : new Set();
  const bands = f.status === "ok" ? forecastBands(f.payload) : new Map();
  const view = f.status === "ok" ? planDayView(f.payload, day, { showTide: spotShowsTide() }) : null;
  const invite = currentInvite(view);
  const focus = state.plan.focus;
  state.plan.focus = null;
  renderPlanCard(s, {
    sub: planSub(),
    days: state.plan.days.map((d) => ({ iso: d.iso, short: d.short, num: d.num, label: d.label, has: withForecast.has(d.iso), bands: bands.get(d.iso) || null })),
    bandLabels: f.status === "ok" ? bandLabels(f.payload) : null,
    selected: state.plan.dayIdx,
    status: f.status,
    errorText: `Forecast unavailable right now. ${FAIL_CLOSED_NOTE}`,
    view,
    dayLabel: day ? day.label : "",
    invited: state.plan.invite,
    // With groups on, Start a group and I'm open to this (in the groups box under this card) replace the old
    // "Create a session" link and the interest form; the footnotes go into Details.
    session: invite && !account ? { open: state.plan.sessionOpen, slot: state.plan.slot, message: invite.message, shareUrl: invite.shareUrl } : null,
    interest: account ? null : {
      href: CONFIG.INTEREST_URL,
      text: "Prefer to be matched with others? Register your interest \u203a",
      hint: formHint(day, ["AM", "PM"]),
    },
    tidy: !!account,
    focus,
  }, {
    onDay: (i) => { state.plan.dayIdx = i; state.plan.invite = null; resetPlanPanels(); state.plan.focus = `day-${i}`; renderPlan(); },
    onSession: () => {
      state.plan.sessionOpen = !state.plan.sessionOpen;
      if (state.plan.sessionOpen) track("session_create_clicked");
      state.plan.focus = "session";
      renderPlan();
    },
    onSlot: (key) => { state.plan.slot = key; state.plan.focus = `slot-${key}`; renderPlan(); },
    onShare: () => track("session_share_clicked", { slot: state.plan.slot }),
    onCopy: async () => {
      const inv = currentInvite(view);
      const ok = inv ? await copyText(inv.message) : false;
      if (ok) track("session_copy_clicked", { slot: state.plan.slot });
      return ok;
    },
    onDetailsOpened: () => track("conditions_details_opened", { detail_type: "forecast" }),
    onInterest: () => track("plan_interest_clicked"),
  });
}

// ---------- groups (Phase 2A) ----------
// Signed-in pilot accounts see groups for the sport and spot under Plan ahead (the chosen day) and Right now (today).
// Nothing shows when accounts are off or the sport has no groups yet; a failure here never affects conditions.
const groups = { cache: new Map(), message: null, messageFor: null, counts: {} };

function spotShort(name) { return (name || "").replace(/\s*\(.*\)\s*$/, "").replace(/\s+Beach$/, ""); }
function groupsOn() { return !!(account && state.activity && state.spot && GROUP_SPORTS.includes(state.activity.slug)); }
function todayIso() { return sgtNowIso().slice(0, 10); }
function groupsKey(day) { return `${state.activity.slug}|${state.spot.slug}|${day}`; }

function loadGroups(day, { force = false } = {}) {
  const key = groupsKey(day);
  const have = groups.cache.get(key);
  if (have && !force && (have.status === "loading" || Date.now() - have.at < 60000)) return have;
  const entry = { status: "loading", resp: have ? have.resp : null, at: Date.now() };
  groups.cache.set(key, entry);
  const q = new URLSearchParams({ sport: state.activity.slug, spot: state.spot.slug, day });
  account.api("GET", `/api/groups?${q}`).then((r) => {
    entry.status = r.ok && r.json ? "ok" : "error";
    entry.resp = r.ok ? r.json : null;
    entry.at = Date.now();
  }, () => { entry.status = "error"; }).then(() => renderGroups());
  return entry;
}

function groupsCtx() {
  const routes = (expeditionSettings() || {}).routes || [];
  return { routes, spots: state.spots, sportName: state.activity.name, sportSlug: state.activity.slug, spotShort: spotShort(state.spot.name) };
}

function paintGroups(hostId, day, today) {
  const host = $(hostId);
  if (!host) return null;
  // Not signed in: Plan ahead shows a "Paddle with others" card with Sign in (groupsModel's "signin"); Right now nothing.
  const signedIn = account.signedIn();
  if (!groupsOn() || (!signedIn && hostId !== "groups-plan")) { renderGroupsCard(host, null); return null; }
  const entry = signedIn && day ? loadGroups(day) : null;
  const m = groupsModel({ ...groupsCtx(), resp: entry && entry.resp, status: entry ? (entry.resp ? "ok" : entry.status) : "idle",
    dayIso: day, signedIn, today });
  const message = groups.messageFor === hostId ? groups.message : null;
  renderGroupsCard(host, m, {
    onSignIn: () => { const b = $("account-btn"); if (b) b.click(); },
    onJoin: (code) => startJoin(code, hostId),
    onStart: () => startGroup(day),
    onOpenTo: () => openTo(),
    onOpen: (code) => openGroup(code),
  }, { message });
  return entry;
}

function renderGroups() {
  paintRental();
  try {
    const day = state.plan.days[state.plan.dayIdx];
    const entry = paintGroups("groups-plan", day ? day.iso.slice(0, 10) : null, day && day.iso.slice(0, 10) === todayIso());
    paintGroups("groups-now", todayIso(), true);
    groups.counts = entry && entry.resp ? countsByDay(entry.resp) : {};
    markGroupChips();
    paintDiscover();
  } catch { /* groups never break the conditions page */ }
}

// "N groups" under the day chips, on both the recreational and the expedition card.
function markGroupChips() {
  try {
    for (const sel of ["#plan .wsk-pc-chip", "#expedition-plan .wsk-ex-chip"]) {
      markChips([...document.querySelectorAll(sel)], state.plan.days.map((d) => d.iso), groupsOn() && account.signedIn() ? groups.counts || {} : {});
    }
  } catch { /* never breaks the page */ }
}

function forgetGroups() { groups.cache.clear(); disc.at = 0; loadDiscover(); loadNotices(true); }

// Notifications: what needs you across your groups, above Conditions and Discover. Signed-in only.
const notes = { items: [], at: 0, loading: false, view: { expanded: false, errors: {}, busy: false } };
function loadNotices(force = false) {
  if (!account || !account.signedIn()) { notes.items = []; paintNotices(); return; }
  if (notes.loading || (!force && notes.at && Date.now() - notes.at < 60000)) return;
  notes.loading = true;
  account.api("GET", "/api/me/notifications").then((r) => {
    if (r.ok && r.json) notes.items = r.json.items || [];
    notes.at = Date.now();
  }, () => {}).then(() => { notes.loading = false; paintNotices(); });
}
function paintNotices() {
  try {
    const rows = account && account.signedIn()
      ? noticeRows(notes.items, { spotName: (slug) => spotShort(spotNameFor(slug)), nowIso: sgtNowIso(), dismissed: loadDismissed() }) : [];
    renderNotices($("notices"), rows, {
      act: (code, action, body) => { track("notice_action", { action }); return account.api("POST", `/api/groups/${code}/${action}`, body); },
      open: (code) => { track("notice_opened"); openGroup(code); },
      dismiss: (key) => { saveDismissed([...loadDismissed(), key]); paintNotices(); },
      toggle: () => { notes.view.expanded = !notes.view.expanded; paintNotices(); },
      done: () => { groups.cache.clear(); disc.at = 0; loadDiscover(); renderGroups(); notes.at = 0; loadNotices(true); groupPage && groupPage.reload && groupPage.reload(); },
    }, notes.view);
  } catch { /* notifications never break the page */ }
}

async function startGroup(day, atSpot = null, from = {}) {
  track("group_start_opened");
  const det = await account.api("GET", "/api/me/details");
  const ctx = groupsCtx();
  const sp = atSpot || state.spot, here = sp.slug === state.spot.slug;     // Good days to go can start one at another spot
  openStartSheet({
    sport: { slug: state.activity.slug, name: state.activity.name },
    spot: { slug: sp.slug, name: sp.name, short: spotShort(sp.name) },
    days: [{ iso: todayIso(), short: "Today", num: Number(todayIso().slice(8, 10)) }, ...state.plan.days], dayIso: day || todayIso(), nowIso: sgtNowIso(),
    routes: here ? ctx.routes : [], levels: state.levels,
    equipment: "kayaks", kind: here && isExpedition() ? "expedition" : "recreational", route: here && isExpedition() ? (currentRoute() || {}).slug : null,
    gender: det.ok && det.json ? det.json.gender : null, idea: from.idea || null, womenOnly: !!from.womenOnly, rentalFor, needsFor,
    alreadyFor: async (d) => {
      const r = await account.api("GET", `/api/groups?${new URLSearchParams({ sport: state.activity.slug, spot: sp.slug, day: d })}`);
      return r.ok && r.json ? (r.json.groups || []).map((c) => groupLine(c, { routes: ctx.routes })) : [];
    },
  }, {
    api: account.api,
    onJoin: (code) => startJoin(code, "groups-plan"),
    onOpen: (code) => openGroup(code),
    onCreated: () => { track("group_started"); forgetGroups(); renderGroups(); },
    link: (code, token) => groupLink(location.href, code, token),
  });
}

async function startJoin(code, hostId) {
  track("group_join_opened");
  const [page, det] = await Promise.all([account.api("GET", `/api/groups/${encodeURIComponent(code)}`), account.api("GET", "/api/me/details")]);
  if (!page.ok || !page.json || page.json.available === false) {
    groups.message = { text: page.ok ? "That group isn't available any more." : problemText(page), error: true };
    groups.messageFor = hostId;
    forgetGroups();
    renderGroups();
    return;
  }
  openJoinSheet(page.json, { rentalFor,
    levels: state.levels, gender: det.ok && det.json ? det.json.gender : null, nowIso: sgtNowIso(),
    sportName: state.activity.name, spotName: state.spot.name, routes: groupsCtx().routes,
  }, {
    api: account.api,
    onJoined: (p) => {
      track("group_joined");
      groups.message = { text: p.request ? `You've asked to join ${p.code}. We'll email you when the organiser approves.`
        : `You've joined the ${p.code} group. It's under Your groups.` };
      groups.messageFor = hostId;
      forgetGroups();
      renderGroups();
    },
    onDetails: () => { const b = $("account-btn"); if (b) b.click(); },
  });
}

function openTo() {
  track("open_to_opened");
  openOpenToSheet({ sportName: state.activity.name, sportSlug: state.activity.slug, spotName: spotShort(state.spot.name), spotSlug: state.spot.slug },
    { api: account.api, onSaved: () => track("open_to_saved") });
}

// A group's own page, over the conditions page. ?group=CODE (and &t= for an invite-only link) opens it on arrival.
let groupPage = null;
function spotNameFor(slug) {
  const s = (state.spots || []).find((x) => x.slug === slug);
  if (s) return s.name;
  const g = (disc.groups || []).find((x) => x.spot === slug);          // a group found on Discover, at another spot
  return g ? g.spot_name : slug;
}
function openGroup(code, token = null, joinNow = false) {
  if (!account) return;
  try {
    const u = new URL(location.href);
    u.searchParams.set("group", code);
    if (token) u.searchParams.set("t", token); else u.searchParams.delete("t");
    history.replaceState(null, "", u);
  } catch { /* the address bar just doesn't follow */ }
  track("group_page_opened");
  groupPage = openGroupPage({
    code, token, joinNow, sportName: state.activity ? state.activity.name : "Kayak", spotName: spotNameFor,
    routes: (expeditionSettings() || {}).routes || [], levels: state.levels, nowIso: sgtNowIso, needsFor,
  }, {
    api: account.api,
    link: (c, t) => groupLink(location.href, c, t),
    onJoin: async (pg, t) => {
      const det = await account.api("GET", "/api/me/details");
      openJoinSheet(pg, { rentalFor, levels: state.levels, gender: det.ok && det.json ? det.json.gender : null, nowIso: sgtNowIso(),
        sportName: state.activity ? state.activity.name : "Kayak", spotName: spotNameFor(pg.spot), routes: (expeditionSettings() || {}).routes || [] },
      { api: account.api, onJoined: () => { track("group_joined", { via: t ? "link" : "page" }); forgetGroups(); renderGroups(); groupPage && groupPage.reload(); },
        onDetails: () => openMyDetails({ api: account.api }) }, { token: t });
    },
    onChanged: (action) => { track("group_action", { action }); forgetGroups(); renderGroups(); },
    onClose: () => {
      try {
        const u = new URL(location.href);
        u.searchParams.delete("group");
        u.searchParams.delete("t");
        u.searchParams.delete("join");
        history.replaceState(null, "", u);
      } catch { /* fine */ }
    },
  });
}

// Arriving with ?group=CODE: open it once signed in; before that, the group's preview (no sign-in needed), which
// signs in from its own button, or explains how to leave Instagram's browser first.
const arriving = (() => {
  try {
    const q = new URLSearchParams(location.search);
    const code = (q.get("group") || "").trim().toUpperCase();
    return /^[A-Z]{2,12}-\d{4}-\d{4}-[2-9A-HJKMNP-Z]{3}$/.test(code) ? { code, token: q.get("t"), join: q.get("join") === "1" } : null;
  } catch { return null; }
})();
let arrivalAsked = false, arrivalOpened = false, arrivalWaits = 0;
function openArrival() {
  if (!arriving || !account || arrivalOpened) return;
  if (account.signedIn()) {
    if (!state.spots.length && arrivalWaits++ < 20) { setTimeout(openArrival, 300); return; }   // names come from the catalog
    arrivalOpened = true;
    openGroup(arriving.code, arriving.token, arriving.join);
  } else if (!arrivalAsked) {
    arrivalAsked = true;
    previewGroup(arriving.code);
  }
}

// A group's preview, before signing in (from a shared link or from Discover). Sign in comes back to the group.
function previewGroup(code) {
  track("group_preview_opened", { in_app: inAppBrowser() ? inAppBrowser().app : "no" });
  try {
    const u = new URL(location.href);
    u.searchParams.set("group", code);
    history.replaceState(null, "", u);
  } catch { /* fine */ }
  const g = (disc.groups || []).find((x) => x.code === code);
  openGroupPreview({
    code, sportName: g ? sportWords(g.sport).name : state.activity ? state.activity.name : "Kayak",
    spotName: (slug) => (g && g.spot === slug ? g.spot_name : spotNameFor(slug)),
    routes: (expeditionSettings() || {}).routes || [], href: location.href, aboutUrl: "https://www.watersportskaki.sg/about.html", rentalFor,
  }, {
    api: account.api,
    onSignIn: () => { track("group_preview_sign_in"); const b = $("signin-google"); if (b) b.click(); },
  });
}

// ---------- Discover (Phase 2A) ----------
// Every public group in the next 7 days, across sports and spots (GET /api/discover, no sign-in). Conditions stays the
// default tab; Discover sits beside it with a count, and Conditions shows a link to its spot's groups.
const disc = { status: "idle", groups: [], at: 0, filters: {}, view: "conditions", note: null, good: null };
const ideasState = { status: "idle", items: [], at: 0, signedIn: null };

// What should we try next? Signed in, it also says which ones you tapped.
function loadIdeas(force = false) {
  if (!account) return;
  const signedIn = account.signedIn();
  if (ideasState.status === "loading" || (!force && ideasState.signedIn === signedIn && Date.now() - ideasState.at < 120000)) return;
  ideasState.status = "loading";
  ideasState.signedIn = signedIn;
  account.api("GET", signedIn ? "/api/me/ideas" : "/api/ideas").then((r) => {
    ideasState.status = r.ok && r.json ? "ok" : "error";
    if (r.ok && r.json) ideasState.items = r.json.ideas || [];
    ideasState.at = Date.now();
  }, () => { ideasState.status = "error"; }).then(() => paintDiscover());
}

function needSignIn() {
  if (account.signedIn()) return false;
  const b = $("account-btn");
  if (b) b.click();
  return true;
}

const ideaHandlers = {
  onTry: (t) => {
    track("try_sport", { sport: t.slug });
    if (t.groups) { disc.filters = { sport: t.slug }; paintDiscover(); const tabs = $("main-tabs"); if (tabs) tabs.scrollIntoView({ behavior: "smooth" }); return; }
    try {
      const u = new URL(location.href);
      for (const k of [...u.searchParams.keys()]) u.searchParams.delete(k);
      u.searchParams.set("activity", t.slug);
      location.assign(u.toString());
    } catch { /* fine */ }
  },
  onIdeaToggle: async (i) => {
    track("idea_interest", { idea: i.slug, on: !i.mine });
    if (needSignIn()) return;
    const r = await account.api("POST", `/api/ideas/${encodeURIComponent(i.slug)}/interest`, { on: !i.mine });
    if (r.ok && r.json) ideasState.items = r.json.ideas || ideasState.items;
    paintDiscover();
  },
  onIdeaOrganise: (i) => {
    track("idea_organise", { idea: i.slug });
    if (needSignIn()) return;
    if (i.groups_open) {
      if (!state.activity || state.activity.slug !== i.sport) {
        disc.note = `To organise "${i.title}", choose ${sportWords(i.sport).name} in Your activity on the Conditions tab first, then come back here.`;
        paintDiscover();
        return;
      }
      startGroup(null, spotBySlug(i.spot) || null, { idea: i.slug, womenOnly: i.women_only });
      return;
    }
  },
  onIdeaStart: async (i) => {
    // Sports without groups in the app yet: counted beside "would go", with no promise from WSK.
    track("idea_would_start", { idea: i.slug, on: !i.mine_start });
    if (needSignIn()) return;
    const r = await account.api("POST", `/api/ideas/${encodeURIComponent(i.slug)}/interest`, { on: true, would_start: !i.mine_start });
    if (r.ok && r.json) ideasState.items = r.json.ideas || ideasState.items;
    paintDiscover();
  },
  onSuggest: () => {
    track("idea_suggest_opened");
    if (needSignIn()) return;
    openNoteSheet({ title: "Suggest an idea", required: true, sendLabel: "Send",
      lead: "What would you like to try, where, and with whom? We read every suggestion.",
      placeholder: "e.g. Night kayak at Pasir Ris, on weekends",
      done: "Thanks! If it fits, it'll appear here for others to tap I'd go." },
    (words) => account.api("POST", "/api/ideas/suggest", { note: words }));
  },
};
const goodCache = new Map();          // sport|level -> {status, items, counts, at}

// Good days to go: the forecast for each of the sport's spots at Your activity's level (the same request Plan ahead
// makes), and how many people are open to it. Remembered for 10 minutes.
function loadGood() {
  if (!state.activity || !(state.spots || []).length) return;
  const key = `${state.activity.slug}|${state.level}`;
  const have = goodCache.get(key);
  if (have && (have.status === "loading" || Date.now() - have.at < 600000)) return;
  const entry = { status: "loading", items: have ? have.items : [], counts: have ? have.counts : null, at: Date.now() };
  goodCache.set(key, entry);
  const spots = state.spots.slice(0, 8);
  const sport = state.activity.slug, level = state.level;
  Promise.all([
    Promise.all(spots.map((sp) => getJson(forecastUrl(CONFIG, { spot: sp.slug, activity: sport, level }))
      .then((r) => ({ spot: { slug: sp.slug, name: sp.name }, payload: r.ok ? r.data : null }), () => ({ spot: sp, payload: null })))),
    account.api("GET", `/api/discover/open-to?${new URLSearchParams({ sport })}`).then((r) => (r.ok ? r.json : null), () => null),
  ]).then(([forecasts, counts]) => {
    entry.items = goodWindows(forecasts.filter((f) => f.payload), sgtNowIso());
    entry.counts = counts;
    entry.status = forecasts.some((f) => f.payload) ? "ok" : "error";
    entry.at = Date.now();
  }, () => { entry.status = "error"; }).then(() => paintDiscover());
}

function goodState() {
  if (!state.activity) return null;
  const entry = goodCache.get(`${state.activity.slug}|${state.level}`) || { status: "loading", items: [] };
  const levelLabel = levelLabelFor(state.levels, state.level);
  return { ...entry, forText: [state.activity.name, levelLabel].filter(Boolean).join(" \u00b7 "), levelLabel,
    sportNoun: state.activity.name, canStart: GROUP_SPORTS.includes(state.activity.slug) };
}

function spotBySlug(slug) { return (state.spots || []).find((x) => x.slug === slug) || null; }

function goodConditions(w) {
  track("good_day_conditions");
  try {
    const u = new URL(location.href);
    u.searchParams.set("activity", state.activity.slug);
    u.searchParams.set("spot", w.spot);
    u.searchParams.set("level", state.level);
    u.searchParams.set("tab", "plan");
    u.searchParams.set("day", w.date);
    for (const k of ["view", "group", "t", "trip", "route", "start"]) u.searchParams.delete(k);
    location.assign(u.toString());
  } catch { /* fine */ }
}

function loadDiscover(force = false) {
  if (!account || (disc.status === "loading") || (!force && disc.at && Date.now() - disc.at < 60000)) return;
  disc.status = "loading";
  account.api("GET", "/api/discover").then((r) => {
    disc.status = r.ok && r.json ? "ok" : "error";
    if (r.ok && r.json) disc.groups = r.json.groups || [];
    disc.at = Date.now();
  }, () => { disc.status = "error"; }).then(() => paintDiscover());
}

function paintDiscover() {
  paintNotices();                                  // spot names may have arrived since
  try {
    const tabs = $("main-tabs");
    if (!tabs || !account) return;
    tabs.hidden = false;
    const badge = $("mt-badge"), text = badgeText(disc.groups);
    if (badge) { badge.textContent = text; badge.hidden = !text; }
    if (disc.view === "discover") {
      loadGood();
      loadIdeas();
      renderDiscover($("discover"), { ...disc, good: goodState(), tries: trySports(state.activities, disc.groups),
        ideas: { ...ideasState } }, {
        ...ideaHandlers,
        onChangeActivity: () => { track("good_day_change"); setView("conditions"); const c = $("activity-change"); if (c && c.getAttribute("aria-expanded") !== "true") c.click(); },
        onGoodStart: (w) => {
          track("good_day_start");
          if (!account.signedIn()) { const b = $("account-btn"); if (b) b.click(); return; }
          startGroup(w.date, spotBySlug(w.spot));
        },
        onGoodConditions: (w) => goodConditions(w),
        onGoodOpenTo: (w) => {
          track("good_day_open_to");
          if (!account.signedIn()) { const b = $("account-btn"); if (b) b.click(); return; }
          const sp = spotBySlug(w.spot) || state.spot;
          openOpenToSheet({ sportName: state.activity.name, sportSlug: state.activity.slug, spotName: spotShort(sp.name), spotSlug: sp.slug },
            { api: account.api, onSaved: () => track("open_to_saved") });
        },
        onOpen: (code) => { track("discover_group_opened"); if (account.signedIn()) openGroup(code); else previewGroup(code); },
        onStart: () => startFromDiscover(),
        onFilters: (f) => { disc.filters = f; disc.note = null; track("discover_filtered"); paintDiscover(); },
      });
    }
    renderPeek($("groups-peek"), state.activity && state.spot ? peekWords(disc.groups, state.activity.slug, state.spot.slug, state.spot.name) : null,
      () => { track("discover_peek_clicked"); disc.filters = { sport: state.activity.slug }; setView("discover"); });
  } catch { /* Discover never breaks the conditions page */ }
}

function setView(view) {
  disc.view = view === "discover" ? "discover" : "conditions";
  const on = disc.view === "discover";
  for (const [id, yes] of [["mt-conditions", !on], ["mt-discover", on]]) {
    const b = $(id);
    if (b) { b.className = yes ? "on" : ""; b.setAttribute("aria-selected", String(yes)); }
  }
  setShown("view-discover", on);
  setShown("view-conditions", !on);
  try {
    const u = new URL(location.href);
    if (on) u.searchParams.set("view", "discover"); else u.searchParams.delete("view");
    history.replaceState(null, "", u);
  } catch { /* fine */ }
  if (on) { track("discover_opened"); loadDiscover(); }
  paintDiscover();
}

function startFromDiscover() {
  track("discover_start_clicked");
  if (!account.signedIn()) { const b = $("account-btn"); if (b) b.click(); return; }
  if (!groupsOn()) {
    disc.note = "Groups are open for kayaking first. To start one, choose Kayaking in Your activity on the Conditions tab.";
    paintDiscover();
    return;
  }
  startGroup(null);
}

// In an app's own browser (Instagram, Facebook, ...) Google sign-in fails: say how to leave it, on the sign-in sheet.
function warnInAppSignIn() {
  const words = leaveAppWords(inAppBrowser());
  const g = $("signin-google");
  if (!words || !g || $("signin-inapp")) return;
  const p = document.createElement("p");
  p.id = "signin-inapp";
  p.className = "small form-error";
  p.textContent = `${words.lead.replace(" It takes two taps:", "")} ${words.chrome ? "Tap \u22ee at the top right, then Open in Chrome." : words.steps.join(" ")}`;
  g.parentNode.insertBefore(p, g);
}

// ---------- expedition ----------
// A trip is offered where the catalog says the spot has one for this sport, for skill levels from the route's minimum.
// The card is drawn by expedition.js from the same forecast the recreational card uses. Without the new elements in
// index.html none of this does anything, so the page works either way.
const expeditionView = createExpeditionView($("expedition-plan"), {
  onDay: (i) => { state.plan.dayIdx = i; resetPlanPanels(); renderPlan(); },
  onStart: (h) => { state.startH = h; updateUrl(); renderExpedition(); },
  onSession: () => {
    state.plan.sessionOpen = !state.plan.sessionOpen;
    if (state.plan.sessionOpen) track("session_create_clicked", { trip: "expedition" });
    renderExpedition();
  },
  onShare: () => track("session_share_clicked", { trip: "expedition" }),
  onCopy: async () => {
    const inv = expeditionInviteNow();
    const ok = inv ? await copyText(inv.message) : false;
    if (ok) track("session_copy_clicked", { trip: "expedition" });
    return ok;
  },
});
const expeditionNowView = createExpeditionNowView($("expedition-now"), $("expedition-now-end"));

// The invitation for the chosen day and start: the text, the share link, and whether thunder is forecast in the window.
function expeditionInviteNow() {
  const settings = expeditionSettings(), route = currentRoute(), day = state.plan.days[state.plan.dayIdx];
  if (!settings || !route || !day || !state.activity || !state.spot) return null;
  const startH = snapStart(state.startH, settings.start);
  const f = state.forecast;
  const key = windowKey(startH, route.window_hours, settings.morning_ends_hour);
  const min = state.levels.find((l) => l.key === route.min_level);
  const link = inviteLinkFor(`${location.origin}${location.pathname}`, {
    activity: state.activity.slug, spot: state.spot.slug, level: route.min_level, route: route.slug, startH, dayIso: day.iso,
  });
  const thundery = f.status === "ok" && thunderCounted(f.payload, day.iso, key).length > 0;
  const message = inviteText({
    routeName: route.name, spotName: state.spot.name, dayShort: day.label.replace(",", ""), startH,
    minPaddlers: route.min_paddlers, levelLabel: min ? min.label : route.min_level, thundery, link,
  });
  return { message, shareUrl: waShareUrl(message), thundery };
}
function expeditionReady() { return !!($("trip-row") && $("trip-exp") && $("expedition-plan")); }
function expeditionSettings() { const c = spotConfig(); return c && c.expedition ? c.expedition : null; }
function expeditionRoutes() { return expeditionReady() ? routesForLevel(expeditionSettings(), state.levels.map((l) => l.key), state.level) : []; }
function isExpedition() { return state.trip === "exp" && expeditionRoutes().length > 0; }
function currentRoute() { const rs = expeditionRoutes(); return rs.find((r) => r.slug === state.route) || rs[0] || null; }

function applyTripControls() {
  if (!expeditionReady()) return;
  const routes = expeditionRoutes();
  if (routes.length === 0) state.trip = "rec";
  setShown("trip-row", routes.length > 0);
  const note = expeditionLevelNote(expeditionSettings(), state.levels, state.level);
  if ($("trip-note")) $("trip-note").textContent = note || "";
  setShown("trip-note", !!note);
  for (const [id, on] of [["trip-rec", state.trip === "rec"], ["trip-exp", state.trip === "exp"]]) {
    $(id).className = on ? "tab on" : "tab";
    $(id).setAttribute("aria-pressed", String(on));
  }
  const exp = isExpedition();
  setShown("route-row", exp);
  if (exp) {
    if (!routes.some((r) => r.slug === state.route)) state.route = routes[0].slug;
    fillSelect($("route"), routes.map((r) => ({ slug: r.slug, name: r.name })), state.route);
    const { facts, status } = routeFacts(currentRoute());
    $("route-facts").textContent = facts;
    $("route-status").textContent = status || "";
    setShown("route-status", !!status);
    state.startH = snapStart(state.startH, expeditionSettings().start);
  }
  if (state.spot) $("context").textContent = exp ? "Conditions along your route" : `Conditions at ${state.spot.name}`;
  renderExpeditionNow();
}

function setTrip(trip) {
  if (state.trip === trip) return;
  state.trip = trip;
  track("trip_changed", { trip });
  applyTripControls();
  updateUrl();
  renderPlan();
  loadConditions();       // the tide card and the route cards on Right now follow the trip
}

function renderExpedition() {
  const settings = expeditionSettings(), route = currentRoute();
  if (!settings || !route) return;
  const f = state.forecast;
  const min = state.levels.find((l) => l.key === route.min_level);
  setShown("plan", false);
  setShown("expedition-plan", true);
  expeditionView.update({
    status: f.status, payload: f.status === "ok" ? f.payload : null,
    errorText: `Forecast unavailable right now. ${FAIL_CLOSED_NOTE}`,
    sub: planSub(), route, settings, minLevelLabel: min ? min.label : null, spotName: state.spot ? state.spot.name : "",
    days: state.plan.days, dayIdx: state.plan.dayIdx, startH: snapStart(state.startH, settings.start),
    session: account ? null : (() => { const inv = expeditionInviteNow(); return inv ? { open: state.plan.sessionOpen, message: inv.message, shareUrl: inv.shareUrl, thundery: inv.thundery } : null; })(),
  });
  markGroupChips();
}

// The route cards on Right now: from the latest live wind reading, or emptied when this is not an expedition.
function renderExpeditionNow() {
  const route = isExpedition() ? currentRoute() : null;
  const w = nowWindModel(state.nowWind);
  // The launch tag comes from the same reading as the arrows, so it is left out when that reading is not usable.
  const usable = !!w && !w.stale && w.fromDeg !== null;
  expeditionNowView.update(route ? { route, wind: w, spotName: state.spot ? state.spot.name : "", launchTag: usable ? launchTagFor(directionState(state.nowDirection)) : null } : null);
}

function forecastKey() {
  return `${state.activity?.slug}|${state.spot?.slug}|${state.level}|${state.craft || ""}`;
}

// What this spot says about itself for the sport (lessons, rental, which levels see conditions), from the catalog.
const spotConfig = () => (state.spot && state.spot.config) || null;
function spotShowsTide() { const c = spotConfig(); return !(c && c.show_tide === false); }       // a spot can switch the tide off for a sport
const conditionsAllowed = () => panesFor(state.level, spotConfig(), state.levels).conditions;

async function loadForecast() {
  if (!state.activity || !state.spot || !conditionsAllowed()) return;
  const key = forecastKey();
  state.forecast = { key, status: "loading", payload: null };
  renderPlan();
  const res = await getJson(forecastUrl(CONFIG, {
    spot: state.spot.slug, activity: state.activity.slug, level: state.level, craft: state.craft,
  }));
  if (state.forecast.key !== key) return;   // the selection changed while this was loading
  state.forecast = res.ok
    ? { key, status: "ok", payload: res.data, loadedAt: Date.now() }
    : { key, status: "error", payload: null };
  renderPlan();
}

// Opening Plan ahead loads the forecast if it has never loaded for this selection, if the last try failed,
// or if what is on screen is old. A request still loading is left alone, so repeated taps do not pile up.
const FORECAST_MAX_AGE_MS = 10 * 60 * 1000;

function ensureForecast() {
  const f = state.forecast;
  const stale = f.status === "ok" && Date.now() - (f.loadedAt || 0) > FORECAST_MAX_AGE_MS;
  if (f.key !== forecastKey() || f.status === "error" || stale) loadForecast();
}

// ---------- never tried ----------
// A first-timer sees a card, not conditions: a wind range could read as "go". See entry-requirements.js.
function track(name, extra) {
  try {
    if (typeof window !== "undefined" && typeof window.wskTrack === "function") {
      window.wskTrack(name, { sport: state.activity && state.activity.slug, location: state.spot && state.spot.slug, skill_level: state.level, ...extra });
    }
  } catch (e) { /* counting a click must never break the page */ }
}

function renderEntry() {
  const host = $("entry-panel");
  if (!host) return;
  host.replaceChildren();
  const config = spotConfig();
  const card = entryCard({
    sportSlug: state.activity && state.activity.slug, sportName: state.activity && state.activity.name, level: state.level, levels: state.levels,
    lessonsHere: config && typeof config.lessons_here === "boolean" ? config.lessons_here : undefined,   // no fact means no change
  });
  if (!card) return;
  const key = `${state.activity && state.activity.slug}|${state.spot && state.spot.slug}|${state.level}`;
  const fresh = entryKey !== key;
  if (fresh) whenChoice = null;   // a new selection starts with no answer
  const form = learnerForm(CONFIG.LEARNER_FORM);

  renderEntryCard(host, {
    card,
    count: countView(CONFIG.INTEREST_COUNTS, state.activity && state.activity.slug, Date.now()),
    options: form ? WHEN_OPTIONS : [],   // shown only when the choice can reach the form
    selected: whenChoice,
    place: state.spot && state.spot.name,
  }, {
    href: () => interestLink(form, CONFIG.INTEREST_URL, whenChoice, {
      sport: state.activity && state.activity.name, place: state.spot && state.spot.name,
    }),
    onPick: (slug) => { whenChoice = slug; },
    onRegister: () => track("interest_card_clicked", { when: whenChoice || "none" }),
    onDetailsOpened: () => track("conditions_details_opened", { detail_type: "requirements" }),
    onSwitch: () => {
      state.level = starterLevel(state.levels);
      drawLevels();
      refreshAll();
    },
  });
  if (fresh) {   // count a view once per selection, not on every redraw
    entryKey = key;
    track("interest_card_viewed");
  }
}

function switchSpot(slug) {
  state.spot = pickOption(state.spots, slug);
  $("spot").value = slug;
  refreshAll();
}

// At a self-launch spot, a level that is not shown conditions gets this card in place of them.
function renderSelfLaunch() {
  const host = $("entry-panel");
  if (!host) return;
  host.replaceChildren();
  const card = selfLaunchCard({
    spotName: state.spot && state.spot.name,
    config: spotConfig(),
    lessonSpots: lessonSpots(state.spots, state.spot && state.spot.slug),
    levels: state.levels,
  });
  const box = el("div", "card");
  box.appendChild(el("h3", null, card.heading));
  box.appendChild(el("p", null, card.body));
  box.appendChild(el("p", "strong", card.rescue));
  if (card.provisionalNote) box.appendChild(el("p", null, card.provisionalNote));
  if (card.learn) {
    box.appendChild(el("p", null, card.learn.text));
    const row = el("div", "subtabs");
    for (const o of card.learn.options) {
      const b = el("button", "subtab", o.label);
      b.setAttribute("type", "button");
      b.addEventListener("click", () => switchSpot(o.slug));
      row.appendChild(b);
    }
    box.appendChild(row);
  }
  if (card.footer) {
    box.appendChild(el("p", null, card.footer.question));
    const b = el("button", "subtab", card.footer.label);
    b.setAttribute("type", "button");
    b.addEventListener("click", () => {
      state.level = card.footer.level;
      drawLevels();
      refreshAll();
    });
    box.appendChild(b);
  }
  host.appendChild(box);
}

// One line under the heading for a spot that has something to say about itself, shown with the conditions.
function showSpotNote() {
  const rules = spotRules(spotConfig(), state.levels);
  if (!rules.note) return;
  showBanner(rules.note, "info");
  if (!rules.reviewed) $("banner").appendChild(el("p", null, "Provisional: not yet reviewed by an instructor."));
}

// The hidden attribute loses to a stylesheet rule such as display:flex, which kept the tabs on screen. So hide with both.
function setShown(id, shown) {
  const e = $(id);
  if (!e) return;
  e.hidden = !shown;
  e.setAttribute("style", shown ? "" : "display:none");
}

function applyLevelMode() {
  const panes = panesFor(state.level, spotConfig(), state.levels);
  const entry = $("entry-panel");
  if (panes.entry || panes.selfLaunch) {
    if (inflight) { inflight.abort(); inflight = null; }   // a late reply must not draw conditions for a first-timer
    for (const id of ["context", "tabs", "pane-now", "pane-plan"]) setShown(id, false);
    hideBanner();
    clearNow();
    setShown("entry-panel", true);
    if (panes.selfLaunch) renderSelfLaunch();
    else renderEntry();
  } else {
    entryKey = null;
    setShown("entry-panel", false);
    if (entry) entry.replaceChildren();
    for (const id of ["context", "tabs"]) setShown(id, true);
    setShown("pane-now", state.tab === "now");
    setShown("pane-plan", state.tab === "plan");
  }
}

// ---------- loading ----------
async function loadConditions() {
  if (!state.activity || !state.spot || !conditionsAllowed()) return;   // a card in place of conditions makes no requests
  if (inflight) inflight.abort();
  const ctrl = new AbortController();
  inflight = ctrl;
  const timer = setTimeout(() => ctrl.abort("timeout"), 25000);
  $("updated").textContent = "Loading conditions...";
  setNowStatus("Fetching the latest readings. This can take a few seconds.", "info");
  hideBanner();
  try {
    const res = await fetch(
      conditionsUrl(CONFIG, { spot: state.spot.slug, activity: state.activity.slug, level: state.level, craft: state.craft }),
      { signal: ctrl.signal, headers: { Accept: "application/json" } },
    );
    if (!res.ok) {
      clearNow();
      $("updated").textContent = "";
      setNowStatus(errorMessage("http", res.status), "error");
      return;
    }
    const payload = await res.json();
    const view = buildView(payload);
    // For an expedition, A on the route map is the launch, so the launch's own wind direction card is hidden, and the
    // offshore cautions stay in the wind card. Otherwise they move to the wind direction card if it draws.
    let directionCard = false;
    if (isExpedition()) windDiagram.clear();
    else directionCard = windDiagram.update(payload.observations && payload.observations.wind,
      payload.spot && payload.spot.launch_point, payload.guidance && payload.guidance.direction,
      view.guidance.flags.filter((f) => f.toDirection));
    renderNow(view, { activityName: state.activity.name, spotName: state.spot.name, outlook: payload.outlook, directionCard });
    showSpotNote();
    const obs = payload.observations || {};
    // Water zones go with a recreational trip only: an expedition shows its route map instead. Where the wind card
    // drew, the zones take its place inside it (one picture, the wind's words and cautions kept); otherwise they get
    // their own card.
    const zones = isExpedition() ? null
      : waterZonesParts({ spot: state.spot.slug, activity: state.activity.slug, level: state.level, wind: obs.wind || null });
    if (zones && directionCard && windDiagram.merge(zones.top, zones.bottom)) renderWaterZones($("water-zones-panel"), {});
    else {
      windDiagram.merge(null);
      if (zones) { $("water-zones-panel").replaceChildren(...zones.top, ...zones.bottom); $("water-zones-panel").hidden = false; }
      else renderWaterZones($("water-zones-panel"), {});
    }
    if (spotShowsTide() || isExpedition()) tideCard.update("tide" in obs ? obs.tide : undefined, obs.tide_message, payload.generated_at);
    else { tideCard.clear(); $("tide-panel").hidden = true; }
    state.nowWind = obs.wind || null;
    state.nowDirection = (payload.guidance && payload.guidance.direction) || null;
    renderExpeditionNow();
    lastLoad = Date.now();
    if (pendingView && state.tab === "now") {   // one count per selection, only when they are looking at Right now
      pendingView = false;
      track("conditions_view", { view_mode: "now" });
    }
  } catch (e) {
    if (inflight !== ctrl) return;  // replaced by a newer request
    clearNow();
    $("updated").textContent = "";
    setNowStatus(errorMessage(ctrl.signal.reason === "timeout" ? "timeout" : "network"), "error");
  } finally {
    clearTimeout(timer);
    if (inflight === ctrl) inflight = null;
  }
}

async function loadSpots(wantedSpot) {
  const res = await getJson(catalogSpotsUrl(CONFIG, state.activity.slug));
  if (!res.ok) {
    showFatal(errorMessage(res.kind ? res.kind : "http", res.status));
    return false;
  }
  state.spots = res.data.spots || [];
  state.spot = pickSpotOption(state.spots, wantedSpot);       // accepts a renamed spot's old or new slug
  fillSelect($("spot"), state.spots, state.spot?.slug);
  if (!state.spot) {
    showFatal("No locations are available for this sport yet.", false);
    return false;
  }
  return true;
}

// The skill levels belong to the activity (the catalog carries them). Keep the wanted level if the activity has it,
// otherwise start on the activity's own default. Returns false if the activity has no usable levels.
function applyActivityLevels(wantedLevel) {
  state.levels = levelsFor(state.activity);
  if (state.levels.length === 0) {
    showFatal("Skill levels aren't set up for this sport yet.", false);
    return false;
  }
  state.level = resolveLevel(wantedLevel, state.levels);
  drawLevels();
  const hint = levelHintFor(state.activity);          // what the levels mean for this activity, if it says
  const hintEl = $("level-hint");
  if (hintEl) {
    hintEl.textContent = hint;
    hintEl.hidden = !hint;
    hintEl.setAttribute("style", hint ? "" : "display:none");
  }
  return true;
}

function refreshAll() {
  pendingView = true;
  applyCraft();
  applyTripControls();
  applyLevelMode();
  updateUrl();
  state.forecast = { key: null, status: "idle", payload: null };
  if (state.tab === "plan") ensureForecast();
  else renderPlan();
  loadConditions();
}

async function init() {
  const wanted = selectionFromQuery(location.search);
  const fromLink = linkNamesSelection(location.search);
  const saved = fromLink ? null : loadSaved(browserStorage());       // a link wins over what this browser remembers
  if (saved) Object.assign(wanted, { activity: saved.activity, spot: saved.spot });
  state.craft = saved ? saved.craft : new URLSearchParams(location.search).get("craft");
  state.level = wanted.level;
  state.plan.days = upcomingDays();
  const invited = inviteFromQuery(location.search);       // a shared link names a day and a time
  const invitedIdx = invited.day ? state.plan.days.findIndex((d) => d.iso === invited.day) : -1;
  if (invitedIdx >= 0) {
    state.plan.dayIdx = invitedIdx;
    state.plan.invite = invited.slot;
    if (invited.slot) state.plan.slot = invited.slot;
  }
  renderAboutShort();
  $("more-sports").href = CONFIG.INTEREST_URL;

  const res = await getJson(catalogActivitiesUrl(CONFIG));
  if (!res.ok) {
    showFatal(errorMessage(res.kind ? res.kind : "http", res.status));
    return;
  }
  state.activities = res.data.activities || [];
  const pilot = pilotSentence(state.activities);          // "A pilot for ..." follows the sports the catalog lists
  const pilotEl = $("pilot-text");
  if (pilotEl && pilot) pilotEl.textContent = pilot;
  state.activity = pickOption(state.activities, wanted.activity);
  fillSelect($("sport"), state.activities, state.activity?.slug);
  if (!state.activity) {
    showFatal("No sports are available yet.", false);
    return;
  }
  if (!applyActivityLevels(saved ? saved.level : new URLSearchParams(location.search).get("level"))) return;
  if (!(await loadSpots(wanted.spot))) return;
  const link = new URLSearchParams(location.search);
  if (link.get("trip") === "expedition" || (saved && saved.trip === "exp")) state.trip = "exp";
  state.route = saved ? saved.route : link.get("route");
  state.startH = link.get("start");       // put on the slider's grid once the settings are known
  applyCraft();
  const sharedDay = link.get("day") ? state.plan.days.findIndex((d) => d.iso === link.get("day")) : -1;
  if (sharedDay >= 0 && (state.trip === "exp" || wanted.tab === "plan")) state.plan.dayIdx = sharedDay;    // an invitation, or Good days to go, opens on its day
  applyTripControls();
  setTab(wanted.tab);
  renderPlan();
  applyLevelMode();
  renderSummary();
  setCollapsed(fromLink || !!saved);       // a first visit sees the whole card; a returning one, the summary
  await loadConditions();
}

function setupControls() {
  $("sport").addEventListener("change", async () => {
    state.activity = pickOption(state.activities, $("sport").value);
    if (!applyActivityLevels(state.level)) return;
    if (!(await loadSpots(null))) return;
    refreshAll();
  });
  $("spot").addEventListener("change", () => {
    state.spot = pickOption(state.spots, $("spot").value);
    refreshAll();
  });
  if ($("activity-change")) $("activity-change").addEventListener("click", () => { setCollapsed(false); $("sport").focus(); });
  if ($("recent-clear")) $("recent-clear").addEventListener("click", () => confirmClear(true));
  if ($("recent-clear-no")) $("recent-clear-no").addEventListener("click", () => { confirmClear(false); $("recent-clear").focus(); });
  if ($("recent-clear-yes")) $("recent-clear-yes").addEventListener("click", () => { clearRecent().catch(() => {}); });
  if ($("activity-done")) $("activity-done").addEventListener("click", () => {
    setCollapsed(true);
    $("activity-change").focus();
    saveRecent().catch(() => {});
  });
  $("refresh").addEventListener("click", () => { track("refresh_clicked"); loadConditions(); });
  if ($("trip-rec")) $("trip-rec").addEventListener("click", () => setTrip("rec"));
  if ($("trip-exp")) $("trip-exp").addEventListener("click", () => setTrip("exp"));
  if ($("route")) $("route").addEventListener("change", () => { state.route = $("route").value; applyTripControls(); updateUrl(); renderPlan(); });
  const openPlan = () => { if (state.tab !== "plan") track("plan_ahead_opened"); setTab("plan"); };
  $("tab-now").addEventListener("click", () => setTab("now"));
  $("tab-plan").addEventListener("click", openPlan);
  $("go-plan").addEventListener("click", openPlan);
  $("go-now").addEventListener("click", () => setTab("now"));
  $("more-sports").addEventListener("click", () => track("next_sport_link_clicked"));
  const home = $("home-link");
  if (home) home.addEventListener("click", () => track("home_link_clicked", { source_page: "app", placement: "nav" }));
}

setupControls();
init();
// Sign-in (Phase 2). Shows nothing unless accounts are on (account.js accountsOn); a failure never affects conditions.
try {
  account = initAccount();
  warnInAppSignIn();
  if (account) {
    $("mt-conditions").addEventListener("click", () => setView("conditions"));
    $("mt-discover").addEventListener("click", () => setView("discover"));
    setView(new URLSearchParams(location.search).get("view") === "discover" ? "discover" : "conditions");
    loadDiscover();
    loadNotices();
  }
  if (account) account.onChange((signedIn) => {
    loadRecent().catch(() => {});
    forgetGroups();
    renderGroups();
    if (signedIn) openArrival(); else if (arriving) setTimeout(openArrival, 0);
  });
  const det = $("details-btn"), ot = $("opento-btn"), bl = $("blocked-btn"), kk = $("kakis-btn");
  if (account && kk) kk.addEventListener("click", () => { $("profile-dialog").close(); openKakisList({ api: account.api }); });
  if (account && bl) bl.addEventListener("click", () => { $("profile-dialog").close(); openBlockedList({ api: account.api }); });
  if (account && det) det.addEventListener("click", () => { $("profile-dialog").close(); openMyDetails({ api: account.api }); });
  if (account && ot) ot.addEventListener("click", () => {
    $("profile-dialog").close();
    openOpenToList({ api: account.api, sportName: (slug) => ((state.activities || []).find((a) => a.slug === slug) || { name: slug }).name, spotName: (slug) => spotShort(spotNameFor(slug)) });
  });
} catch { /* the conditions page works without it */ }
setInterval(() => { if (document.visibilityState === "visible") { loadConditions(); loadNotices(); } }, 120000);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && Date.now() - lastLoad > 60000) loadConditions();
});
