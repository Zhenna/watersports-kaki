// What the page says to someone who has never tried a sport, instead of showing them conditions.
//
// Conditions on this page are for people who have done the sport before. A first-timer who sees a wind range
// could read it as "go". So at the "never tried" level the page shows this card: what to do first, the entry
// requirement for the sport, and a way to say you are interested. It makes no requests for conditions.
//
// No operator is named. The sign-up button opens your existing interest form.

export const NEVER_TRIED = "never_tried";
export const STARTER_LEVEL = "beginner";    // where "I've tried it before" takes you

// Entry requirements by sport slug, then level. Only add a line here once an instructor has agreed the wording.
// A sport that is not listed gets the general card with no requirement line, never an invented one.
// Set reviewed to true when an instructor has signed the wording, and the "Provisional" note goes away.
// lessons is a claim that lessons exist, and it names nobody. Only add it for a sport where that is true.
// It was given by the site owner on 17 Nov 2026 for windsurfing at East Coast. Without it the card says only that
// WSK doesn't list a beginner course yet, which is true for every sport.
// It says "here", so the card shows it only at a spot where lessons are run (the catalog's lessons_here). A spot that
// says lessons_here is false gets the plain wording instead. A spot with no such fact keeps the line, as before.
//
// Kayaking has no entry here on purpose: its first level, No certification, means open-deck kayaks, which need no
// certificate, so it is shown conditions and has no learner card.
export const ENTRY_REQUIREMENTS = {
  windsurf: {
    never_tried: {
      requirements: ["Hold a recognised windsurfing proficiency certificate."],
      reviewed: false,
      lessons: "Lessons are run by instructors here.",
      footerQuestion: "Already certified to try windsurfing?",
    },
  },
  // From the Singapore Sailing Federation's ActiveSailing FAQ: Dinghy Level 1 lets a sailor rent or charter
  // single-handed dinghies at its affiliate clubs. Nothing here says lessons are run at a spot, so no lessons line.
  sailing: {
    no_cert: {
      requirements: ["Hold a Singapore Sailing Federation Dinghy Level 1 certificate to rent a single-handed dinghy."],
      reviewed: false,
      footerQuestion: "Already have Dinghy Level 1?",
    },
  },
};

// "When would you prefer to learn?" Flexible means either works, so a flexible person counts toward both sessions.
export const WHEN_OPTIONS = [
  { slug: "weekend", label: "Weekend" },
  { slug: "weekday", label: "Weekday" },
  { slug: "flexible", label: "Flexible" },
];

// The learner form is a Google Form made for this card, set in config.js as
//   LEARNER_FORM: { url: "https://docs.google.com/forms/d/e/<id>/viewform",
//                   when: { param: "entry.1234567890", values: { weekend: "Weekend", weekday: "Weekday", flexible: "Flexible" } },
//                   sport: { param: "entry.2222222222" },     // optional: filled with the sport's name, for one form shared by every sport
//                   place: { param: "entry.3333333333" } }    // optional: filled with the spot's name
// The values must match the form's answer options exactly. Anything missing or odd means no choice is shown, because a
// choice that never reaches the form would mislead the visitor. Short forms.gle links are refused: they cannot carry an answer.
export function learnerForm(cfg) {
  try {
    if (!cfg || typeof cfg.url !== "string" || !cfg.when) return null;
    const u = new URL(cfg.url);
    if (u.protocol !== "https:" || u.hostname !== "docs.google.com" || !u.pathname.startsWith("/forms/")) return null;
    const { param, values } = cfg.when;
    if (typeof param !== "string" || !/^entry\.\d{3,}$/.test(param) || !values || typeof values !== "object") return null;
    // sport and place are optional, but if one is given it must be right. A half-set answer would quietly lose data.
    const extra = {};
    for (const key of ["sport", "place"]) {
      if (cfg[key] === undefined) { extra[key] = null; continue; }
      const p = cfg[key] && cfg[key].param;
      if (typeof p !== "string" || !/^entry\.\d{3,}$/.test(p)) return null;
      extra[key] = p;
    }
    const all = [param, extra.sport, extra.place].filter(Boolean);
    if (new Set(all).size !== all.length) return null;       // two questions cannot share one entry number
    const clean = {};
    for (const o of WHEN_OPTIONS) {
      const v = Object.prototype.hasOwnProperty.call(values, o.slug) ? values[o.slug] : null;
      if (typeof v !== "string" || v.length < 1 || v.length > 60 || /[\u0000-\u001f]/.test(v)) return null;
      clean[o.slug] = v;
    }
    return { url: u.toString(), param, values: clean, sportParam: extra.sport, placeParam: extra.place };
  } catch (e) {
    return null;
  }
}

// A sport or place name, trimmed, or null if it is empty, too long or odd.
export function cleanText(v) {
  if (typeof v !== "string") return null;
  const t = v.replace(/\s+/g, " ").trim();
  return t.length >= 1 && t.length <= 80 && !/[\u0000-\u001f]/.test(t) ? t : null;
}

// Where the Register button goes. With a valid learner form, whatever the page knows is filled in for the visitor: the
// time they chose, and (if the form has those questions) the sport and place. With nothing to fill it opens the form
// as it is. With no learner form it opens fallbackUrl, as before.
export function interestLink(form, fallbackUrl, choice, fill = {}) {
  if (!form) return fallbackUrl;
  const u = new URL(form.url);
  let filled = false;
  if (typeof choice === "string" && Object.prototype.hasOwnProperty.call(form.values, choice)) {
    u.searchParams.set(form.param, form.values[choice]);
    filled = true;
  }
  const sport = form.sportParam ? cleanText(fill && fill.sport) : null;
  if (sport) { u.searchParams.set(form.sportParam, sport); filled = true; }
  const place = form.placeParam ? cleanText(fill && fill.place) : null;
  if (place) { u.searchParams.set(form.placeParam, place); filled = true; }
  if (filled) u.searchParams.set("usp", "pp_url");
  return u.toString();
}

// What is true of one sport at one spot, from the catalog (the server cleans it: services/spot_config.py).
// levels is null when the spot puts no limit on who is shown conditions. When it is a list, only those levels are,
// and never "never tried". A bad value means an empty list, so conditions are shown to nobody, never to everybody.
const LEVEL_NAMES = ["never_tried", "beginner", "intermediate", "advanced"];

// The level lists below are the activity's own, from the catalog: [{ key, label, learner }]. With none given, an
// activity has the original four and "never tried" is its only learner level, as it always was.
function levelKeys(levels) {
  return Array.isArray(levels) ? levels.filter((l) => l && typeof l.key === "string").map((l) => l.key) : LEVEL_NAMES;
}

export function isLearnerLevel(level, levels) {
  if (!Array.isArray(levels)) return level === NEVER_TRIED;
  return levels.some((l) => l && l.key === level && l.learner === true);
}

// Where "Already tried it?" takes you: the first level that is not the learner level.
export function starterLevel(levels) {
  if (!Array.isArray(levels)) return STARTER_LEVEL;
  const first = levels.find((l) => l && typeof l.key === "string" && l.learner !== true);
  return first ? first.key : STARTER_LEVEL;
}

export function spotRules(config, levels) {
  const c = config && typeof config === "object" ? config : {};
  const limited = Object.prototype.hasOwnProperty.call(c, "conditions_levels");
  const known = levelKeys(levels);
  const levelList = !limited ? null
    : Array.isArray(c.conditions_levels) ? c.conditions_levels.filter((l) => known.includes(l)) : [];
  const note = typeof c.note === "string" ? c.note.replace(/\s+/g, " ").trim() : "";
  return {
    selfLaunch: c.self_launch === true,
    lessonsHere: c.lessons_here === true,
    equipmentRental: c.equipment_rental === true,
    levels: levelList,
    note: note.length >= 1 && note.length <= 240 && !/[\u0000-\u001f]/.test(note) ? note : "",
    reviewed: c.review_status === "reviewed",
  };
}

// Which blocks of the page show at a level, and at a spot if its facts are given. With no spot facts, or none that
// limit the levels, this is as it always was. At a spot that limits the levels, a level that is not listed gets the
// self-launch card in place of conditions.
export function panesFor(level, config, levels) {
  const rules = spotRules(config, levels);
  const learner = isLearnerLevel(level, levels);
  if (rules.levels) {
    if (!learner && rules.levels.includes(level)) return { conditions: true, entry: false };
    // When the activity's own level list is given, a learner at a spot that is not self-launch gets the learner card.
    // At a self-launch spot, and whenever no list is given, any level not shown conditions gets the self-launch card,
    // as it always did.
    if (learner && !rules.selfLaunch && Array.isArray(levels)) return { conditions: false, entry: true };
    return { conditions: false, entry: false, selfLaunch: true };
  }
  return learner ? { conditions: false, entry: true } : { conditions: true, entry: false };
}

// The other spots where lessons are run for this sport, from the catalog list. Never the spot you are on.
export function lessonSpots(spots, currentSlug) {
  if (!Array.isArray(spots)) return [];
  return spots
    .filter((s) => s && typeof s.slug === "string" && s.slug !== currentSlug && typeof s.name === "string"
      && s.config && s.config.lessons_here === true)
    .map((s) => ({ slug: s.slug, name: s.name }));
}

function joinOr(items) {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} or ${items[items.length - 1]}`;
}

// The card for a level that is not shown conditions at a self-launch spot. No place is named in the wording
// except the spot itself, and the lessons button is built from the catalog, not from the text.
export function selfLaunchCard({ spotName, config, lessonSpots: places, levels }) {
  const rules = spotRules(config, levels);
  const name = cleanText(spotName) || "This spot";
  const options = (Array.isArray(places) ? places : [])
    .filter((p) => p && typeof p.slug === "string" && cleanText(p.name))
    .map((p) => ({ slug: p.slug, name: cleanText(p.name) }));
  const missing = [];
  if (!rules.lessonsHere) missing.push("lessons");
  if (!rules.equipmentRental) missing.push("equipment rental");
  if (rules.selfLaunch) missing.push("staff");
  const viewLevel = (rules.levels || []).find((l) => !isLearnerLevel(l, levels)) || null;
  return {
    heading: `${name} is a self-launch spot`,
    body: `${missing.length ? `There are no ${joinOr(missing)} at this launch. ` : ""}Conditions here are for windsurfers who bring their own equipment and a way to get it there.`,
    rescue: "They should not need a rescue service.",
    provisionalNote: rules.reviewed ? "" : "Provisional: not yet reviewed by an instructor.",
    learn: options.length
      ? {
          text: "Want to learn? Lessons are run at other locations.",
          options: options.length === 1
            ? [{ slug: options[0].slug, name: options[0].name, label: "Check out other locations" }]
            : options.map((o) => ({ slug: o.slug, name: o.name, label: o.name })),
        }
      : null,
    footer: viewLevel ? { question: "Already experienced?", label: "View conditions", level: viewLevel } : null,
  };
}

function cleanName(name) {
  const n = typeof name === "string" ? name.replace(/\s+/g, " ").trim().slice(0, 40) : "";
  return n || "this sport";
}

// "Windsurfing" reads better as "windsurfing" in a sentence. A name like "SUP / Paddleboarding" is left as it is.
function inline(name) {
  return /^[A-Z][a-z]/.test(name) ? name[0].toLowerCase() + name.slice(1) : name;
}

// How many people have registered, from config.js: INTEREST_COUNTS: { windsurf: { count: 12, asOf: "2026-11-17" } }.
// You set it by hand from your summary sheet. Nothing is shown unless it is a real whole number from 2 up with a valid
// date that is not in the future. Below that, or if anything is missing, the card says "Be one of the first".
export const MIN_COUNT_SHOWN = 2;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function countView(counts, sportSlug, nowMs) {
  try {
    if (!counts || typeof counts !== "object" || typeof sportSlug !== "string") return null;
    if (!Object.prototype.hasOwnProperty.call(counts, sportSlug)) return null;
    const e = counts[sportSlug];
    if (!e || typeof e.count !== "number" || !Number.isInteger(e.count) || e.count < MIN_COUNT_SHOWN || e.count > 1_000_000) return null;
    const m = typeof e.asOf === "string" ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(e.asOf) : null;
    if (!m) return null;
    const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
    const t = Date.UTC(y, mo - 1, d);
    const check = new Date(t);
    if (check.getUTCFullYear() !== y || check.getUTCMonth() !== mo - 1 || check.getUTCDate() !== d) return null;   // not a real date
    if (typeof nowMs !== "number" || t > nowMs + 24 * 3600e3) return null;                                        // not from the future
    return { number: e.count, asOf: `${d} ${MONTHS[mo - 1]} ${y}` };
  } catch (err) {
    return null;
  }
}

// The card for a sport and level, or null if the level is not "never tried".
export function entryCard({ sportSlug, sportName, level, lessonsHere, levels }) {
  if (!isLearnerLevel(level, levels)) return null;
  const name = inline(cleanName(sportName));
  const entry = typeof sportSlug === "string" && Object.prototype.hasOwnProperty.call(ENTRY_REQUIREMENTS, sportSlug)
    ? (ENTRY_REQUIREMENTS[sportSlug][level] || null) : null;
  const requirements = entry ? entry.requirements.slice() : [];
  const lessons = entry && entry.lessons && lessonsHere !== false ? entry.lessons : null;
  const group = "If you'd rather learn in a small group with other first-timers, tell us when suits you and we'll let you know if we organise a session.";
  return {
    chip: `New to ${name}?`,
    heading: `Learn ${name} together`,
    intro: lessons
      ? `${lessons} ${group}`
      : `WSK doesn't list a beginner course here yet. ${group.replace("If you'd rather", "If you'd like to")}`,
    noCount: "Be one of the first to register your interest.",
    registeredLabel: "registered",
    registeredText: `have registered interest in a beginner ${name} session`,
    countNote: "Counts only, from our sign-up form.",
    whenLabel: "When would you prefer to learn?",
    whenHelp: "Flexible means either works for you.",
    cta: "I'm interested \u2192",
    note: "Interest only. Nothing is booked or paid. We never share your name or contact details without your say-so.",
    detailsTitle: "Before you go out on your own",
    requirements,
    provisionalNote: entry && entry.reviewed !== true ? "Provisional: not yet reviewed by an instructor." : "",
    footerQuestion: entry && entry.footerQuestion ? entry.footerQuestion : `Already tried ${name}?`,
    footerLink: "View conditions",
  };
}
