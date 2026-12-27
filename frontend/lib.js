// Pure helpers: no DOM and no network, so they can be tested with `npm test`.

export const LEVELS = ["never_tried", "beginner", "intermediate", "advanced"];
export const LEVEL_LABELS = {
  never_tried: "Never tried",
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
};

// Labels for the levels some activities set for themselves (kayaking). Used where only a level key is known.
export const EXTRA_LEVEL_LABELS = {
  no_cert: "No certification",
  star_1: "1 Star",
  star_2: "2 Star",
  star_3_plus: "3 Star and above",
};

export const DEFAULT_LEVELS = LEVELS.map((key) => ({ key, label: LEVEL_LABELS[key], learner: key === "never_tried" }));

export const STATUS_LABELS = {
  flagged: "Flags raised",
  unavailable: "Assessment unavailable",
  outside_reference_range: "Outside reference range",
  within_reference_range: "Within reference range",
  inconclusive: "Wind varies across stations",
  wind_not_applicable: "Wind limits not applicable",
  not_published: "Awaiting instructor review",
};
// Unknown statuses fall back to "Assessment unavailable": never to something favourable.
const UNKNOWN_STATUS = STATUS_LABELS.unavailable;

export const SEVERITY_LABELS = {
  hazard: "Important",
  advise_against: "Advice",
  caution: "Caution",
  info: "Note",
};

export const DEFAULT_DISCLAIMER =
  "WSK shows weather data and reference ranges for information only. It is not safety advice " +
  "and does not replace official advisories or your operator's decisions.";

export const FAIL_CLOSED_NOTE = "Check official advisories and conditions on site.";

const CARDINALS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
                   "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];

export function degreesToCardinal(deg) {
  if (typeof deg !== "number" || !Number.isFinite(deg)) return null;
  const d = ((deg % 360) + 360) % 360;
  return CARDINALS[Math.round(d / 22.5) % 16];
}

// The standard Beaufort names, in whole knots. A plain description of the wind itself.
const BEAUFORT = [[1, "Calm"], [4, "Light air"], [7, "Light breeze"], [11, "Gentle breeze"],
                  [17, "Moderate breeze"], [22, "Fresh breeze"], [28, "Strong breeze"],
                  [34, "Near gale"], [41, "Gale"], [48, "Strong gale"], [56, "Storm"],
                  [64, "Violent storm"]];

export function beaufortName(knots) {
  if (typeof knots !== "number" || !Number.isFinite(knots) || knots < 0) return null;
  const k = Math.round(knots);
  for (const [limit, name] of BEAUFORT) if (k < limit) return name;
  return "Hurricane force";
}

// "3pm", "12pm", "9am". Only a whole hour of the day: anything else gives null, never a guess.
export function hourText(h) {
  if (!Number.isInteger(h) || h < 0 || h > 23) return null;
  return `${h % 12 === 0 ? 12 : h % 12}${h >= 12 ? "pm" : "am"}`;
}

export function formatTimeSGT(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Singapore", hour: "2-digit", minute: "2-digit", hour12: false,
  }).format(d);
}

export function agoText(min) {
  if (typeof min !== "number" || !Number.isFinite(min) || min < 0) return null;
  if (min < 1) return "just now";
  const m = Math.round(min);
  if (m < 60) return `${m} min ago`;
  const h = Math.floor(m / 60);
  const r = m % 60;
  return r ? `${h} h ${r} min ago` : `${h} h ago`;
}

export function levelFromQuery(search) {
  const v = new URLSearchParams(search).get("level");
  return LEVELS.includes(v) ? v : "beginner";
}

// The skill levels for an activity from the catalog. An activity with no "levels" has the four it always had. One that
// sets its own gets exactly that list, checked again here: anything odd means no levels at all, never the old four.
const LEVEL_KEY = /^[a-z][a-z0-9_]{0,19}$/;
export function levelsFor(activity) {
  if (!activity || typeof activity !== "object" || !Object.prototype.hasOwnProperty.call(activity, "levels")) {
    return DEFAULT_LEVELS.map((l) => ({ ...l }));
  }
  const raw = activity.levels;
  if (!Array.isArray(raw) || raw.length < 1 || raw.length > 8) return [];
  const out = [];
  const seen = new Set();
  for (const item of raw) {
    if (!item || typeof item !== "object") return [];
    const { key, label } = item;
    if (typeof key !== "string" || !LEVEL_KEY.test(key) || seen.has(key)) return [];
    const clean = typeof label === "string" ? label.replace(/\s+/g, " ").trim() : "";
    if (clean.length < 1 || clean.length > 40 || /[\u0000-\u001f]/.test(clean)) return [];
    if (item.learner !== undefined && typeof item.learner !== "boolean") return [];
    seen.add(key);
    out.push({ key, label: clean, learner: item.learner === true });
  }
  return out;
}

// The level a visitor starts on: the first that is not the learner level.
export function defaultLevelKey(levels) {
  if (!Array.isArray(levels) || levels.length === 0) return null;
  const first = levels.find((l) => l && !l.learner);
  return (first || levels[0]).key;
}

// The first sentence of the pilot note, built from the activities the catalog lists, so it is right whichever sports are
// live: "A pilot for windsurfing." today, "A pilot for kayaking and windsurfing." once kayaking is public. Returns null when
// there is nothing usable, and the page keeps the sentence it was built with.
export function pilotSentence(activities) {
  if (!Array.isArray(activities)) return null;
  const names = [];
  for (const a of activities) {
    const raw = a && typeof a.name === "string" ? a.name.replace(/\s+/g, " ").trim() : "";
    if (raw.length < 1 || raw.length > 40 || /[\u0000-\u001f]/.test(raw)) continue;
    const name = /^[A-Z][a-z]+$/.test(raw) ? raw.toLowerCase() : raw;     // "Kayaking" reads as "kayaking"; "SUP" is left alone
    if (!names.includes(name)) names.push(name);
  }
  if (names.length === 0) return null;
  names.sort((x, y) => x.toLowerCase().localeCompare(y.toLowerCase()));
  if (names.length > 5) return "A pilot for several sports.";
  if (names.length === 1) return `A pilot for ${names[0]}.`;
  return `A pilot for ${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}.`;
}

// A short line to show under the level picker, from the catalog (activities.config.level_hint, cleaned by the server and
// again here). It explains what the levels mean for the activity. Anything that is not a short plain line is "".
export function levelHintFor(activity) {
  const raw = activity && typeof activity === "object" ? activity.level_hint : null;
  if (typeof raw !== "string") return "";
  const text = raw.replace(/\s+/g, " ").trim();
  return text.length >= 1 && text.length <= 160 && !/[\u0000-\u001f]/.test(text) ? text : "";
}

// A wanted level if this activity has it, otherwise the activity's default. Never invented.
export function resolveLevel(raw, levels) {
  if (Array.isArray(levels) && levels.some((l) => l && l.key === raw)) return raw;
  return defaultLevelKey(levels);
}

// The level and the sport as one phrase, for the Wind card: "Beginner windsurfing", "2 Star kayaking". A level that is a
// grade of a kind of boat, such as "Dinghy Level 1", reads "Level 1 dinghy": the boat already says what the sport is.
export function levelTag(levelLabel, activityName) {
  const label = typeof levelLabel === "string" ? levelLabel.trim() : "";
  const m = /^([A-Za-z]+) (Level \d+)$/.exec(label);
  if (m) return `${m[2]} ${m[1].toLowerCase()}`;
  const raw = typeof activityName === "string" ? activityName.trim() : "";
  const sport = /^[A-Z][a-z]+$/.test(raw) ? raw.toLowerCase() : raw;     // as the pilot line: "kayaking", but "SUP" stays
  return [label, sport].filter(Boolean).join(" ");
}

export function levelLabelFor(levels, key) {
  const hit = Array.isArray(levels) ? levels.find((l) => l && l.key === key) : null;
  return hit ? hit.label : (LEVEL_LABELS[key] ?? EXTRA_LEVEL_LABELS[key] ?? String(key || ""));
}

export function isSafeHttpsUrl(u) {
  try {
    return new URL(u).protocol === "https:";
  } catch {
    return false;
  }
}

function base(config) {
  return config.API_BASE.replace(/\/+$/, "");
}

export function catalogActivitiesUrl(config) {
  return `${base(config)}/api/catalog/activities`;
}

export function catalogSpotsUrl(config, activity) {
  return `${base(config)}/api/catalog/spots?${new URLSearchParams({ activity })}`;
}

// craft is the boat, for a sport whose limits depend on it (sailing). Left out when there is none, so every other
// sport asks exactly what it always did.
export function conditionsUrl(config, { spot, activity, level, craft }) {
  const q = new URLSearchParams({ activity, level });
  if (craft) q.set("craft", craft);
  return `${base(config)}/api/spots/${encodeURIComponent(spot)}/conditions?${q}`;
}

export function forecastUrl(config, { spot, activity, level, craft }) {
  const q = new URLSearchParams({ activity, level });
  if (craft) q.set("craft", craft);
  return `${base(config)}/api/spots/${encodeURIComponent(spot)}/forecast?${q}`;
}

export function selectionFromQuery(search) {
  const q = new URLSearchParams(search);
  return {
    activity: q.get("activity"),
    spot: q.get("spot"),
    level: levelFromQuery(search),
    tab: q.get("tab") === "plan" ? "plan" : "now",
  };
}

// Use the wanted option if it exists, otherwise the first one. Never invent a value.
export function pickOption(options, wantedSlug) {
  if (!Array.isArray(options) || options.length === 0) return null;
  return options.find((o) => o.slug === wantedSlug) ?? options[0];
}

// A spot that was renamed has an old and a new slug. A link or bookmark with either still opens the same spot, whichever
// of the two the catalog has, so a rename never silently sends someone to the first spot in the list.
export const SPOT_SLUG_ALIASES = {
  "east-coast-parkway-carpark-e5": "east-coast-carpark-f3",
  "east-coast-carpark-f3": "east-coast-parkway-carpark-e5",
};

export function pickSpotOption(options, wantedSlug) {
  if (!Array.isArray(options) || options.length === 0) return null;
  const exact = options.find((o) => o && o.slug === wantedSlug);
  if (exact) return exact;
  const alias = typeof wantedSlug === "string" && Object.prototype.hasOwnProperty.call(SPOT_SLUG_ALIASES, wantedSlug)
    ? SPOT_SLUG_ALIASES[wantedSlug] : null;
  return (alias && options.find((o) => o && o.slug === alias)) || options[0];
}

export function errorMessage(kind, status) {
  if (kind === "http") {
    if (status === 404) return "This spot isn't available yet.";
    if (status === 422) return "That sport or level isn't supported at this spot.";
    return "Conditions are unavailable right now.";
  }
  if (kind === "timeout") return "Conditions took too long to load.";
  return "Couldn't reach the conditions service.";
}

// Shown elsewhere (the lightning alert, the limits line), so not repeated as flags.
const HIDDEN_FLAG_CODES = new Set([
  "lightning_observed", "no_strikes_observed",
  "gusts_not_available", "direction_not_assessed", "wind_direction_unavailable",
  "rules_unreviewed",
]);

// Cautions about the wind against the shore. With guidance.direction they can move to the wind direction card, next to
// the picture that shows why; the page moves them only when that card is drawn (see app.js), so they're never lost.
export const DIRECTION_FLAG_CODES = new Set(["offshore_wind", "offshore_wind_beginner"]);

const ASSESSED_STATUSES = new Set(["within", "outside", "inconclusive"]);

export function pillLabel(g) {
  if (g.status === "not_published") return STATUS_LABELS.not_published;
  const range = g.review_status === "unreviewed" ? "provisional range" : "reference range";
  switch (g.wind_status) {
    case "within": return `Within ${range}`;
    case "outside":
      return g.wind_position === "below" ? `Below ${range}`
           : g.wind_position === "above" ? `Above ${range}`
           : `Outside ${range}`;
    case "inconclusive": return STATUS_LABELS.inconclusive;
    case "not_applicable": return STATUS_LABELS.wind_not_applicable;
    case "unavailable": return STATUS_LABELS.unavailable;
    default: return STATUS_LABELS[g.status] ?? UNKNOWN_STATUS;  // older API responses
  }
}

export function notAssessed(g) {
  if (!ASSESSED_STATUSES.has(g.wind_status)) return [];
  const out = [];
  if (!g.scope?.gusts) out.push("gusts");
  if (!g.scope?.direction) out.push("wind direction relative to the shore");
  return out;
}

function provisional(text, g) {
  return g.review_status === "unreviewed" ? text.replace(/WSK reference range/g, "provisional reference range") : text;
}

// A short line, only where the pill and the figures do not already say it.
function guidanceSummary(g) {
  if (g.status === "not_published") return "Guidance awaits instructor review.";
  switch (g.wind_status) {
    case "within":
    case "outside": return null;
    case "inconclusive": return "Nearby stations fall on both sides of the range.";
    case "not_applicable": return "Wind limits do not apply to this activity.";
    case "unavailable": {
      const why = (g.wind_reasons || []).join("; ");
      return `Wind assessment unavailable${why ? `: ${why}` : ""}. ${FAIL_CLOSED_NOTE}`;
    }
    default: return g.summary || "Assessment unavailable.";
  }
}

// The full sentence, kept for "View observation details".
function guidanceDetail(g) {
  if (!ASSESSED_STATUSES.has(g.wind_status)) return null;
  return provisional(g.wind_summary || g.summary || "", g) || null;
}

// One alert, shown once, at the top. Lightning data that is missing or old is also an alert.
export function buildAlert(li) {
  if (!li) {
    return { kind: "unavailable", title: "Lightning data unavailable", text: "Check official advisories before going out." };
  }
  if (li.stale !== false) {
    return { kind: "unavailable", title: "Lightning data is out of date", text: "Check official advisories before going out." };
  }
  const n = li.strikes_within_radius ?? 0;
  if (n > 0) {
    const near = li.nearest_km != null ? ` Nearest: ${li.nearest_km} km.` : "";
    return {
      kind: "lightning",
      title: "Lightning detected nearby",
      text: `${n} strike${n === 1 ? "" : "s"} within ${li.radius_km} km in the last ${li.lookback_min} min.${near} ` +
            "Follow official advisories and your operator's procedures.",
    };
  }
  return null;
}

function withAge(prefix, iso, ageMin) {
  const t = formatTimeSGT(iso);
  const ago = agoText(ageMin);
  if (!t && !ago) return null;
  return [t ? `${prefix} ${t} SGT` : prefix, ago].filter(Boolean).join(", ");
}

const kn = (x) => Number(x).toFixed(1);

// One line in the station list. The station's id follows its name, so a reading can be checked on
// weather.gov.sg or data.gov.sg. A station with no name shows just its id, never "S199 (S199)".
export function stationLine(r) {
  const base = r.station_name || r.station_id || "Station";
  const name = r.station_id && base !== r.station_id ? `${base} (${r.station_id})` : base;
  const dist = r.distance_km != null ? `, ${r.distance_km} km away` : "";
  const card = degreesToCardinal(r.direction_deg);
  const from = card ? `, from ${card}` : "";
  const mapped = r.selection === "mapped" ? ", mapped to this spot" : "";
  return `${name}${dist}: ${kn(r.knots)} kn (${kn(r.kmh)} km/h)${from}${mapped}`;
}

// One station as a table row. Tags: "this spot" for the station mapped to the spot, "direction" for the one the
// direction comes from. The station id is shown only when there is no name.
export function stationRow(r, directionId) {
  const tags = [];
  if (r.selection === "mapped") tags.push("this spot");
  if (directionId && r.station_id === directionId) tags.push("direction");
  const num = (x) => (typeof x === "number" && Number.isFinite(x) ? x : null);
  return {
    name: r.station_name || r.station_id || "Station",
    tags,
    away: num(r.distance_km) != null ? `${r.distance_km} km` : "",
    wind: num(r.knots) != null ? `${kn(r.knots)} kn` : "",
    from: degreesToCardinal(r.direction_deg) || "",
  };
}

// The model's wind, when the server says it heads the card and sent a usable value. Anything else keeps the stations.
function modelWind(wind) {
  const m = wind && wind.source === "model" ? wind.model : null;
  if (!m || typeof m.knots !== "number" || !Number.isFinite(m.knots) || m.knots < 0) return null;
  const at = hourText(m.hour);
  return at ? { knots: m.knots, at } : null;
}

function windHeadline(wind) {
  const lo = beaufortName(wind.knots_min ?? wind.knots);
  const hi = beaufortName(wind.knots_max ?? wind.knots);
  if (!lo) return null;
  return lo === hi ? lo : `${lo} to ${hi.toLowerCase()}`;
}

// Station details are already in the "Source" figure, so this only says what was not covered.
function limitationsText(p, g) {
  const parts = [];
  const na = notAssessed(g);
  if (na.length === 2) parts.push("Wind speed only", "Gusts and shore-relative direction not assessed");
  else if (na[0] === "gusts") parts.push("Gusts not assessed");
  else if (na.length === 1) parts.push("Shore-relative direction not assessed");
  if (g.review_status === "unreviewed" && g.status !== "not_published") parts.push("Ranges provisional");
  return parts.length ? `${parts.join(". ")}.` : null;
}

// ---------- planner: upcoming weekend days and AM or PM ----------
const DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAY_LONG = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTH_LONG = ["January", "February", "March", "April", "May", "June", "July", "August",
                    "September", "October", "November", "December"];

// AM and PM only, so a small number of people are not spread across many time cells.
export const SLOTS = [{ key: "AM", sub: "Morning" }, { key: "PM", sub: "Afternoon" }];

// The next days after today, by the Singapore calendar date. NEA's outlook reaches 4 days ahead,
// so a rolling week lets people check the days a forecast exists for, and still see the weekend.
export function upcomingDays(now = new Date(), count = 7) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Singapore", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(now);
  const get = (t) => Number(parts.find((p) => p.type === t).value);
  const y = get("year"), m = get("month"), d = get("day");
  const out = [];
  for (let i = 1; i <= count; i++) {
    const dt = new Date(Date.UTC(y, m - 1, d + i));
    const wd = dt.getUTCDay();
    out.push({
      iso: dt.toISOString().slice(0, 10),
      short: DAY_NAMES[wd],
      num: dt.getUTCDate(),
      weekend: wd === 6 || wd === 0,
      label: `${DAY_NAMES[wd]}, ${dt.getUTCDate()} ${MONTH_NAMES[dt.getUTCMonth()]}`,
      long: `${DAY_LONG[wd]}, ${dt.getUTCDate()} ${MONTH_LONG[dt.getUTCMonth()]}`,
    });
  }
  return out;
}

const asList = (x) => (Array.isArray(x) ? x : [x]);

export function planSummary(day, slotKeys) {
  return day ? `${day.long ?? day.label} \u00b7 ${asList(slotKeys).join(" and ")}` : "";
}

// The early-access form lists "Sat AM", "Sat PM", "Sun AM" and "Sun PM". There are no evening slots,
// and the form has no weekday times yet, so weekdays say so instead of pointing at an option.
export function formHint(day, slotKeys) {
  if (!day) return "";
  if (!day.weekend) return "Weekday times aren't in the form yet.";
  return `In the form, tick ${asList(slotKeys).map((k) => `${day.short} ${k}`).join(" and ")}.`;
}

// Lightning is real time only and has its own panel: a headline, one line, and details.
const LIGHTNING_SOURCE =
  "Source: NEA lightning observations via data.gov.sg. Each point is a detected strike, not a station.";

// The same facts as label and value rows, for the Details fold: what it covers, when it was checked, where it comes from.
const LIGHTNING_FACT_SOURCE = "NEA lightning observations, data.gov.sg. Each point is a detected strike.";
const LIGHTNING_LAG = "Lightning data can lag by a few minutes.";

function checkedAt(li) {
  const t = formatTimeSGT(li.fetched_at);
  const ago = agoText(li.age_min);
  return [t, ago].filter(Boolean).join(", ") || null;
}

function lightningFacts(li, spotName, lead, strikesRow) {
  const rows = [];
  if (strikesRow) rows.push(["Strikes", strikesRow]);
  else if (li.nearest_km != null) rows.push(["Nearest", `${li.nearest_km} km from the spot`]);
  const checked = checkedAt(li);
  if (checked) rows.push(["Checked", checked]);
  rows.push(["Area", `${li.radius_km} km around ${spotName}`]);
  rows.push(["Source", LIGHTNING_FACT_SOURCE]);
  return { lead, rows, note: LIGHTNING_LAG };
}

function lightningCard(li, spotName = "this spot") {
  const a = buildAlert(li);
  if (a && a.kind === "lightning") {
    const n = li.strikes_within_radius;
    const near = li.nearest_km != null ? ` \u00b7 nearest ${li.nearest_km} km` : "";
    return {
      kind: "alert",
      headline: a.title,
      pill: "Follow official advisories",
      line: `${n} strike${n === 1 ? "" : "s"} within ${li.radius_km} km of this spot${near}`,
      detail: [
        `${n} strike${n === 1 ? "" : "s"} within ${li.radius_km} km of ${spotName} in the last ${li.lookback_min} minutes.`,
        "Follow official advisories and your operator's procedures.",
        withAge("Checked", li.fetched_at, li.age_min),
        LIGHTNING_SOURCE,
      ].filter(Boolean),
      facts: lightningFacts(li, spotName, "Follow official advisories and your operator's procedures.",
        `${n} within ${li.radius_km} km, last ${li.lookback_min} min${li.nearest_km != null ? ` \u00b7 nearest ${li.nearest_km} km` : ""}`),
    };
  }
  if (a) {
    return { kind: "unavailable", headline: a.title, pill: "Check official advisories", line: null, detail: [a.text] };
  }
  const checked = withAge("Checked", li.fetched_at, li.age_min);
  return {
    kind: "quiet",
    headline: "No strikes observed",
    pill: "Not an all-clear",
    line: `Within ${li.radius_km} km of this spot, last ${li.lookback_min} min`,
    detail: [
      `No strikes within ${li.radius_km} km of ${spotName} in the last ${li.lookback_min} minutes. This is not an all-clear.`,
      li.nearest_km != null ? `Nearest strike: ${li.nearest_km} km from the spot.` : null,
      checked ? `${checked}.` : null,
      "Lightning data can lag by a few minutes.",
      LIGHTNING_SOURCE,
    ].filter(Boolean),
    // The headline and badge already say "no strikes, not an all-clear", so the rows don't repeat it.
    facts: lightningFacts(li, spotName, null, null),
  };
}

// Turn the API payload into plain strings and flags for the page to display.
export function buildView(p) {
  const wind = p?.observations?.wind ?? null;
  const li = p?.observations?.lightning ?? null;
  const g = p?.guidance ?? {};

  const model = modelWind(wind);
  let windView = null;
  if (wind) {
    const readings = wind.readings?.length
      ? wind.readings
      : [{ station_name: wind.station?.station_name, distance_km: wind.station?.distance_km,
           selection: wind.station?.selection, kmh: wind.kmh, knots: wind.knots }];
    const multi = readings.length > 1;
    const card = degreesToCardinal(wind.from_deg);
    const ds = readings.map((r) => r.distance_km).filter((d) => d != null);
    windView = {
      big: multi ? `${kn(wind.knots_min)} to ${kn(wind.knots_max)} kn` : `${kn(wind.knots)} kn`,
      sub: multi ? `${kn(wind.kmh_min)} to ${kn(wind.kmh_max)} km/h` : `${kn(wind.kmh)} km/h`,
      directionShort: card ? `From ${card} \u00b7 ${Math.round(wind.from_deg)}\u00b0` : "Direction unavailable",
      source: multi ? `${readings.length} nearby stations` : (readings[0].station_name || "Nearby station"),
      sourceSub: ds.length
        ? (multi ? `${Math.min(...ds)} to ${Math.max(...ds)} km from spot` : `${ds[0]} km from spot`)
        : "Distance unknown",
      stations: readings.map(stationLine),
      // The same readings as table rows for "Sources and limits".
      rows: readings.map((r) => stationRow(r, wind.direction_station && wind.direction_station.station_id)),
      observed: withAge("Observed", wind.observed_at, wind.age_min),
      stale: wind.stale !== false,  // anything but an explicit false is treated as stale
      note: wind.note || null,
    };
  }

  return {
    spotName: p?.spot?.name ?? "",
    levelLabel: LEVEL_LABELS[p?.level] ?? EXTRA_LEVEL_LABELS[p?.level] ?? String(p?.level || ""),
    updated: formatTimeSGT(p?.generated_at),
    headline: wind ? (model ? beaufortName(model.knots) : windHeadline(wind)) : null,
    windLine: windView ? `${model ? `${kn(model.knots)} kn at ${model.at}` : windView.big} \u00b7 ${windView.directionShort}` : null,
    // "model" when MET Norway's forecast for the nearest hour heads the card, and the stations stand beside it
    windSource: model && windView ? "model" : "stations",
    modelAt: model && windView ? model.at : null,
    stationsNow: model && windView ? `Stations now: ${windView.big}` : null,
    modelNote: model && windView
      ? `The speed in the headline, and the range check, is MET Norway's forecast for ${model.at}: a model value for a grid square about 9 km wide, not a reading at the spot. Weather data from MET Norway.`
      : null,
    // Said under the station list, so it is read with the readings it explains. The stations are no longer the headline, and there is no warning when they differ.
    stationsNote: model && windView
      ? `The stations listed here are at sheltered sites, so they tend to read lower than the wind over the water. They are shown for comparison, and a gap between them and the model is expected.${wind.direction_station?.station_name ? ` The direction is from ${wind.direction_station.station_name}.` : ""}`
      : null,
    wind: windView,
    windMessage: windView ? null : (p?.observations?.wind_message || "Wind data unavailable."),
    lightningCard: lightningCard(li, p?.spot?.name || "this spot"),
    guidance: {
      status: g.status || "unavailable",
      statusLabel: pillLabel(g),
      summary: guidanceSummary(g),
      detail: guidanceDetail(g),
      limitations: limitationsText(p, g),
      limitFacts: { notAssessed: notAssessed(g), provisional: g.review_status === "unreviewed" && g.status !== "not_published" },
      // The cross-shore note moves to the wind direction card when the API sends guidance.direction.
      // Without it (an older API), the note stays here so nothing is lost.
      flags: (g.flags || [])
        .filter((f) => !HIDDEN_FLAG_CODES.has(f.code))
        .filter((f) => !(f.code === "cross_shore_wind" && g.direction))
        .map((f) => ({
          severity: f.severity,
          label: SEVERITY_LABELS[f.severity] ?? "Note",
          message: f.message,
          toDirection: Boolean(g.direction) && DIRECTION_FLAG_CODES.has(f.code),
        })),
    },
    sources: Array.isArray(p?.sources) ? p.sources : [],
    advisories: (p?.official_advisories || []).filter((a) => isSafeHttpsUrl(a.url)),
    disclaimer: p?.disclaimer || DEFAULT_DISCLAIMER,
  };
}

// The dates that have a forecast, so the date row can mark them.
export function forecastDates(payload) {
  return payload?.available === true ? new Set((payload.days || []).map((d) => d.date)) : new Set();
}

// ---------- suitability bands ----------
// The /forecast response carries a "rating" for each day and slot when ratings are on. Everything here is checked again:
// an unknown band, a missing piece or an odd shape means "not rated", never a favourable band. The day takes the better
// of its two slots, worked out from the slots here, so a day and its slots can never disagree on the page.
export const BANDS = ["good", "marginal", "not_suitable"];
const BAND_FALLBACK = { good: "Good on average wind", marginal: "Marginal", not_suitable: "Not suitable" };
const BAND_RANK = { good: 0, marginal: 1, not_suitable: 2 };
const SLOT_NAME = { AM: "Morning", PM: "Afternoon" };

function cleanLabels(meta) {
  const l = meta && typeof meta.labels === "object" && meta.labels ? meta.labels : {};
  const out = {};
  for (const b of BANDS) out[b] = typeof l[b] === "string" && l[b].trim() ? l[b].trim() : BAND_FALLBACK[b];
  return out;
}

function slotRating(s, labels) {
  if (s && typeof s === "object" && s.rated === true && BANDS.includes(s.band)) {
    return { rated: true, band: s.band, label: labels[s.band],
             reason: typeof s.reason === "string" && s.reason.trim() ? s.reason.trim() : null };
  }
  const why = s && typeof s === "object" && typeof s.not_rated_reason === "string" && s.not_rated_reason.trim()
    ? s.not_rated_reason.trim() : "Not enough forecast";
  return { rated: false, band: null, label: null, reason: null, notRated: why };
}

// The labels to show for the three bands, or null when the forecast carries no rating.
export function bandLabels(payload) {
  const meta = payload && typeof payload.rating === "object" && payload.rating ? payload.rating : null;
  return meta ? cleanLabels(meta) : null;
}

// One day's rating for the page, or null when there is none (ratings off, or this day has no rating).
export function ratingView(payload, iso) {
  const meta = payload && typeof payload.rating === "object" && payload.rating ? payload.rating : null;
  const f = Array.isArray(payload?.days) ? payload.days.find((d) => d && d.date === iso) : null;
  const r = f && typeof f.rating === "object" && f.rating ? f.rating : null;
  if (!meta || !r || typeof r.slots !== "object" || !r.slots) return null;
  const labels = cleanLabels(meta);
  const slots = { AM: slotRating(r.slots.AM, labels), PM: slotRating(r.slots.PM, labels) };
  const rated = ["AM", "PM"].filter((k) => slots[k].rated);
  let day;
  if (!rated.length) {
    day = { rated: false, band: null, label: null, reason: null, split: false, scope: null,
            notRated: slots.AM.notRated || slots.PM.notRated || "Not enough forecast" };
  } else {
    const bestRank = Math.min(...rated.map((k) => BAND_RANK[slots[k].band]));
    const best = rated.filter((k) => BAND_RANK[slots[k].band] === bestRank);
    const first = slots[best[0]];
    const same = rated.length === 2 && slots.AM.band === slots.PM.band && slots.AM.reason === slots.PM.reason;
    const split = slots.AM.band !== slots.PM.band;
    day = {
      rated: true, band: first.band, label: first.label,
      reason: same || rated.length === 1 ? first.reason : null,
      split,
      scope: split && best.length === 1 ? `${SLOT_NAME[best[0]]} only` : null,
      notRated: null,
    };
  }
  const provisional = meta.provisional !== false;
  const notes = Array.isArray(meta.notes) ? meta.notes.filter((n) => typeof n === "string" && n.trim()).map((n) => n.trim()) : [];
  const last = typeof meta.last_reviewed === "string" && meta.last_reviewed.trim() ? meta.last_reviewed.trim() : null;
  const tail = [provisional ? "Provisional: numbers set by the site owner, not reviewed by an instructor." : null,
    `Last reviewed: ${last || "not yet"}.`].filter(Boolean).join(" ");
  return { provisional, note: [notes.join(" \u00b7 "), tail].filter(Boolean).join(" \u00b7 "), day, slots };
}

// For the date row: each rated day's two bands, so the dot can be coloured. Days with no rating are left out.
export function forecastBands(payload) {
  const out = new Map();
  if (payload?.available !== true || !Array.isArray(payload.days)) return out;
  for (const d of payload.days) {
    const v = d && typeof d.date === "string" ? ratingView(payload, d.date) : null;
    if (!v || !v.day.rated) continue;
    const am = v.slots.AM.band, pm = v.slots.PM.band;
    const text = am && pm && am !== pm
      ? `morning ${v.slots.AM.label}, afternoon ${v.slots.PM.label}`
      : (v.slots.AM.rated ? v.slots.AM.label : v.slots.PM.label);
    out.set(d.date, { am, pm, text });
  }
  return out;
}

// The plan-ahead view for one chosen day and one or both of AM and PM, from the /forecast response.
// Thunder comes first, then wind. Lightning is not here: it is checked live, under Right now.
export function buildForecastView(payload, day, slotKeys) {
  if (!payload || payload.available !== true) {
    return { state: "none", message: "Forecast unavailable right now." };
  }
  if (!day) return { state: "none", message: "Choose a day." };
  const f = (payload.days || []).find((d) => d.date === day.iso);
  if (!f) {
    return {
      state: "none",
      message: `Forecast not yet available for ${day.label}. NEA's outlook covers the next ${payload.horizon_days ?? 4} days. ` +
               "You can still show interest in this day.",
    };
  }
  const g = f.guidance || {};
  const w = f.wind;
  const slots = asList(slotKeys).map((k) => ({
    name: SLOTS.find((x) => x.key === k)?.sub ?? k,
    text: f.slots?.[k]?.text ?? null,
    thundery: !!f.slots?.[k]?.thundery,
  }));
  const thunder = slots.filter((x) => x.thundery);
  const range = w
    ? (w.knots_low === w.knots_high ? `${kn(w.knots_low)} kn` : `${kn(w.knots_low)} to ${kn(w.knots_high)} kn`)
    : null;
  return {
    state: "ok",
    thunderNotice: thunder.length
      ? `Thundery showers forecast for the ${thunder.map((x) => x.name.toLowerCase()).join(" and ")}.`
      : null,
    weatherLines: slots.filter((x) => !x.thundery && x.text).map((x) => `${x.name}: ${x.text}`),
    headline: w ? windHeadline({ knots_min: w.knots_low, knots_max: w.knots_high }) : null,
    pill: g.wind_status === "inconclusive" ? "Spans the range" : pillLabel(g),
    windLine: range ? `${range}${w.direction ? ` \u00b7 From ${w.direction}` : ""}` : null,
    summary: g.wind_status === "inconclusive" ? null : guidanceSummary(g),
    small: [payload.note, limitationsText(null, g)].filter(Boolean).join(" "),
    stale: !!f.stale,
  };
}

// ---------- the AM / PM cards ----------
// The two periods match NEA's own forecast periods. Their hours are labels, and the tide word is worked out for exactly these hours.
export const PLAN_PERIODS = [
  { key: "am", slot: "AM", label: "AM", sub: "morning", hours: "6am \u2013 12pm" },
  { key: "pm", slot: "PM", label: "PM", sub: "afternoon", hours: "12pm \u2013 6pm" },
];

const DIR_DEG = {
  N: 0, NNE: 22.5, NE: 45, ENE: 67.5, E: 90, ESE: 112.5, SE: 135, SSE: 157.5,
  S: 180, SSW: 202.5, SW: 225, WSW: 247.5, W: 270, WNW: 292.5, NW: 315, NNW: 337.5,
};
const DIR_WORDS = { north: "N", northeast: "NE", east: "E", southeast: "SE", south: "S", southwest: "SW", west: "W", northwest: "NW" };

// The compass direction the wind comes FROM, in degrees, or null if it is not recognised.
export function windDirectionDeg(dir) {
  if (typeof dir !== "string") return null;
  const t = dir.trim();
  const code = Object.prototype.hasOwnProperty.call(DIR_DEG, t.toUpperCase()) ? t.toUpperCase()
    : (Object.prototype.hasOwnProperty.call(DIR_WORDS, t.toLowerCase()) ? DIR_WORDS[t.toLowerCase()] : null);
  return code ? DIR_DEG[code] : null;
}

// "Partly Cloudy (Day)" -> "Partly cloudy". Null if there is nothing to show.
export function weatherTitle(text) {
  if (typeof text !== "string") return null;
  const t = text.replace(/\([^)]*\)/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  return t ? t[0].toUpperCase() + t.slice(1) : null;
}

// Which small picture to draw for a forecast text.
export function weatherIcon(text) {
  const t = typeof text === "string" ? text.toLowerCase() : "";
  if (/thunder|lightning/.test(t)) return "thunder";
  if (/shower|rain|drizzle/.test(t)) return "rain";
  if (/partly|intervals/.test(t)) return "partly";
  if (/fair|sunny|clear/.test(t)) return "sun";
  if (/cloud|overcast|haze|hazy|mist|fog/.test(t)) return "cloud";
  return "none";
}

// Everything the AM / PM cards show for one day, from the /forecast response. Fails closed: whatever is missing is null,
// and the card says "Not available" for it. It builds on buildForecastView, so the thunder note and the guidance wording stay the same.
// The model's wind for one card of a later day, when the server gave it: a range over the card's hours (hourly days) or one value
// for the time given (6-hourly days). The direction stays NEA's. Anything that does not add up gives null and the card keeps NEA's range.
function modelSlotWind(w, direction, deg) {
  if (!w || w.source !== "model") return null;
  const lo = w.knots_low, hi = w.knots_high;
  if (typeof lo !== "number" || typeof hi !== "number" || !Number.isFinite(lo) || !Number.isFinite(hi) || lo < 0 || hi < lo) return null;
  let note = null;
  if (w.kind === "hourly") {
    const a = hourText(w.from_hour), b = hourText(w.to_hour);
    if (!a || !b) return null;
    note = `${a} to ${b}`;
  } else if (w.kind === "six_hourly") {
    const at = hourText(w.at);
    if (!at) return null;
    note = `about ${at}`;
  } else return null;
  return { range: lo === hi ? `${kn(lo)} kn` : `${kn(lo)} to ${kn(hi)} kn`, direction, deg, source: "model", kind: w.kind, note };
}

const MODEL_NOTE = {
  hourly: "Wind in the cards and in the bar is MET Norway's forecast, hourly from 9am to 5pm. Weather data from MET Norway.",
  six_hourly: "From this day on, MET Norway's forecast gives one wind value every 6 hours, so each card shows one value for the time given, not a range. Forecasts also get less certain the further ahead you look. Weather data from MET Norway.",
};

export function planDayView(payload, day, opts) {
  const showTide = !(opts && opts.showTide === false);          // a spot can switch the tide off for a sport; anything else shows it
  const base = buildForecastView(payload, day, ["AM", "PM"]);
  if (base.state !== "ok") return { state: "none", message: base.message };
  const f = (payload.days || []).find((d) => d.date === day.iso);
  const w = f.wind;
  const low = Number(w?.knots_low), high = Number(w?.knots_high);
  const wind = w && Number.isFinite(low) && Number.isFinite(high)
    ? {
      range: low === high ? `${kn(low)} kn` : `${kn(low)} to ${kn(high)} kn`,
      direction: typeof w.direction === "string" && w.direction.trim() ? w.direction.trim() : null,
      deg: windDirectionDeg(w.direction),
    }
    : null;
  const rating = ratingView(payload, day.iso);
  const modelDay = f.model && typeof f.model === "object" ? f.model : null;
  const periods = PLAN_PERIODS.map((p) => {
    const text = f.slots?.[p.slot]?.text ?? null;
    const own = modelSlotWind(f.slots?.[p.slot]?.wind, wind ? wind.direction : null, wind ? wind.deg : null);
    return {
      key: p.key, label: p.label, sub: p.sub, hours: p.hours,
      ...(own ? { wind: own } : {}),                       // the card's own wind row, when the model gave one; otherwise the day's NEA range
      title: weatherTitle(text), icon: weatherIcon(text), thundery: !!f.slots?.[p.slot]?.thundery,
      scope: f.slots?.[p.slot]?.source === "daily" ? "day" : null,   // the text is for the whole day, not for this period
      tide: showTide && typeof f.tide?.[p.key] === "string" && f.tide[p.key] ? f.tide[p.key] : null,
      hideTide: !showTide,                                   // the card leaves the Tide row out altogether, not "Not available"
      ...(rating ? { rating: rating.slots[p.slot] } : {}),
    };
  });
  return {
    state: "ok",
    thunderNotice: base.thunderNotice,
    wind,
    periods,
    // the outlook block for a day with hourly model wind, and the line that says where the wind came from
    outlook: modelDay && modelDay.outlook && typeof modelDay.outlook === "object" ? modelDay.outlook : null,
    modelNote: periods.some((p) => p.wind) && MODEL_NOTE[modelDay && modelDay.kind] ? MODEL_NOTE[modelDay.kind] : null,
    assessment: base.headline || base.pill ? { headline: base.headline, pill: base.pill } : null,
    summary: base.summary,
    small: base.small,
    stale: base.stale,
    tidePredicted: showTide && periods.some((p) => p.tide),          // true when a tide word is shown, so the card can say it is a prediction
    tideNote: showTide && typeof payload.tide_note === "string" ? payload.tide_note : null,
    ...(rating ? { rating } : {}),
  };
}

// "Sources and limits" in four short parts, each fact said once. v = buildView(); om = outlookModel() or null. Pure.
//   headline: what the big number is (only when the model heads the card), with the model's times
//   stations: the readings as a table, when they were observed, and why they read low
//   outlook:  one paragraph on the window and how to read the line
//   limits:   what isn't assessed, and what isn't reviewed yet
//   sources:  one line, each source once
export const SHELTERED_NOTE = "Sheltered sites, so they usually read lower than the wind on the water.";
export function sourcesModel(v, om) {
  const info = om && om.info ? om.info : null;
  const meta = info ? [info.updated && `Model updated ${info.updated}`, info.fetched && `fetched ${info.fetched}`].filter(Boolean).join(" \u00b7 ") : "";
  const headline = v.modelAt ? {
    text: `MET Norway's forecast for ${v.modelAt}: a model value for a grid square about 9 km wide, not a reading at the spot.`,
    meta: meta ? meta.charAt(0).toUpperCase() + meta.slice(1) : null,
  } : null;

  const stations = v.wind ? {
    observed: v.wind.observed || null, stale: v.wind.stale, rows: v.wind.rows || [],
    note: v.modelAt ? SHELTERED_NOTE : null, serverNote: v.wind.note || null, message: null,
  } : { observed: null, stale: false, rows: [], note: null, serverNote: null, message: v.windMessage || "Wind data unavailable." };

  let outlook = null;
  if (info) {
    // "the same model" only when the card above shows the model too; with the stations on the card, name the model.
    const model = v.modelAt ? "the same model" : "MET Norway's model";
    const parts = [info.window ? `The strongest window from ${model}, rated with the same ranges.` : `A forecast from ${model}.`];
    if (info.line === "line") parts.push(info.window
      ? "On the line: knots above, hours below; the blue band is that window, whatever its rating. Grey hours have gone and have no values."
      : "On the line: knots above, hours below. Grey hours have gone and have no values.");
    if (info.line === "evening") parts.push("The grey line has no values: the hours from 9am to 5pm have gone.");
    if (info.expedition) parts.push("Wind for the area around the launch, not along the route.");
    outlook = parts.join(" ");
  }

  const facts = (v.guidance && v.guidance.limitFacts) || { notAssessed: [], provisional: false };
  const limits = [];
  if (facts.notAssessed.includes("gusts")) limits.push("Gusts aren't assessed.");
  else if (info) limits.push("The outlook doesn't include gusts.");
  if (facts.notAssessed.some((x) => x !== "gusts")) limits.push("Shore-relative direction isn't assessed here.");
  if (facts.provisional && info) limits.push("Ranges and outlook settings are provisional, not yet reviewed by an instructor.");
  else if (facts.provisional) limits.push("Ranges are provisional, not yet reviewed by an instructor.");
  else if (info) limits.push("Outlook settings are provisional, not yet reviewed by an instructor.");

  const list = [...(Array.isArray(v.sources) ? v.sources : [])];
  const credit = info ? info.credit : (v.modelAt ? "Weather data from MET Norway" : null);
  if (credit) list.push(credit);
  const seen = new Set();
  const sources = list.filter((x) => typeof x === "string" && x.trim() && !seen.has(x) && seen.add(x));
  return { headline, stations, outlook, limits, sources: sources.length ? `Sources: ${sources.join(" \u00b7 ")}` : null };
}

// ---------- the rental's level at a spot (spot_activities.config.rental_min_level / rental_operator) ----------
// "At Pasir Ris Beach, PAssion WaVe's rental needs a 1 Star or above." Empty when the spot has no such rule, or when
// levelKey is given and is at or above it.
export function rentalNote(spot, levels, levelKey = null) {
  const cfg = spot && spot.config;
  const min = cfg && typeof cfg.rental_min_level === "string" ? cfg.rental_min_level : null;
  if (!min || !Array.isArray(levels)) return "";
  const at = (k) => levels.findIndex((l) => l && l.key === k);
  if (at(min) < 0) return "";
  if (levelKey !== null && at(levelKey) >= at(min)) return "";
  const where = String(spot.name || "").replace(/\s*\(.*\)\s*$/, "");
  const who = cfg.rental_operator ? `${cfg.rental_operator}'s rental` : "the rental";
  return `At ${where}, ${who} needs a ${levelLabelFor(levels, min)} or above.`;
}
