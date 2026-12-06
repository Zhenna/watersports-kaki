import test from "node:test";
import assert from "node:assert/strict";

import { NEVER_TRIED, panesFor, spotRules, lessonSpots, selfLaunchCard } from "../entry-requirements.js";

const LEVELS = ["never_tried", "beginner", "intermediate", "advanced"];
const CHANGI = {
  lessons_here: false, equipment_rental: false, self_launch: true, conditions_levels: ["advanced"],
  note: "Self-launch: no lessons, equipment rental or staff here. For windsurfers with their own equipment and transport. They should not need a rescue service.",
  review_status: "unreviewed",
};
const EAST_COAST = { lessons_here: true, equipment_rental: true, review_status: "unreviewed" };
const ES = { slug: "east-coast-parkway-carpark-e5", name: "East Coast Parkway (Carpark E5)", config: EAST_COAST };
const CW = { slug: "changi-coast-walk", name: "Changi Coast Walk", config: { lessons_here: true } };
const CB = { slug: "changi-beach-carpark-2", name: "Changi Beach (Carpark 2)", config: CHANGI };

test("with no spot facts, or facts that limit nothing, the levels work as they always did", () => {
  for (const config of [undefined, null, {}, EAST_COAST, { lessons_here: true, note: "x" }, "junk", 5]) {
    assert.deepEqual(panesFor(NEVER_TRIED, config), { conditions: false, entry: true });
    for (const level of ["beginner", "intermediate", "advanced"]) {
      assert.deepEqual(panesFor(level, config), { conditions: true, entry: false });
    }
  }
  assert.deepEqual(panesFor(NEVER_TRIED), { conditions: false, entry: true });   // called as before, with no second argument
});

test("at a spot limited to advanced, only advanced is shown conditions", () => {
  assert.deepEqual(panesFor("advanced", CHANGI), { conditions: true, entry: false });
  for (const level of ["never_tried", "beginner", "intermediate"]) {
    assert.deepEqual(panesFor(level, CHANGI), { conditions: false, entry: false, selfLaunch: true }, level);
  }
});

test("never tried is never shown conditions, even if a spot lists it", () => {
  const cfg = { conditions_levels: ["never_tried", "advanced"] };
  assert.equal(panesFor("never_tried", cfg).conditions, false);
  assert.equal(panesFor("never_tried", cfg).selfLaunch, true);
  assert.equal(panesFor("advanced", cfg).conditions, true);
});

test("a bad list of levels fails closed: nobody is shown conditions", () => {
  for (const bad of [[], "advanced", 5, {}, null, ["nonsense"]]) {
    const cfg = { conditions_levels: bad };
    for (const level of LEVELS) {
      assert.equal(panesFor(level, cfg).conditions, false, `${JSON.stringify(bad)} ${level}`);
      assert.equal(panesFor(level, cfg).selfLaunch, true);
    }
  }
});

test("unknown level names in the list are ignored, the known ones still count", () => {
  const cfg = { conditions_levels: ["advanced", "expert", 7] };
  assert.equal(panesFor("advanced", cfg).conditions, true);
  assert.equal(panesFor("beginner", cfg).conditions, false);
  assert.deepEqual(spotRules(cfg).levels, ["advanced"]);
});

test("spotRules reads the facts, and a note only when it is a plain short line", () => {
  const r = spotRules(CHANGI);
  assert.equal(r.selfLaunch, true);
  assert.equal(r.lessonsHere, false);
  assert.equal(r.equipmentRental, false);
  assert.deepEqual(r.levels, ["advanced"]);
  assert.match(r.note, /rescue service/);
  assert.equal(r.reviewed, false);
  assert.equal(spotRules({ note: "  spaced   out  " }).note, "spaced out");
  for (const bad of ["", "   ", "x".repeat(241), "a\u0007b", 7, null]) assert.equal(spotRules({ note: bad }).note, "", String(bad));
  assert.equal(spotRules({ review_status: "reviewed" }).reviewed, true);
  assert.equal(spotRules({ review_status: "anything else" }).reviewed, false);
  assert.equal(spotRules(null).levels, null);
});

test("the lessons list is the other spots that run lessons, never the spot you are on", () => {
  const spots = [ES, CW, CB];
  assert.deepEqual(lessonSpots(spots, CB.slug).map((s) => s.slug), [ES.slug, CW.slug]);
  assert.deepEqual(lessonSpots(spots, ES.slug).map((s) => s.slug), [CW.slug]);
  assert.deepEqual(lessonSpots([CB], CB.slug), []);
  assert.deepEqual(lessonSpots(undefined, "x"), []);
  assert.deepEqual(lessonSpots([null, 5, {}, { slug: "a" }, { slug: "b", name: "B", config: { lessons_here: "yes" } }], "z"), []);
});

test("the card says what the spot has, in the agreed words", () => {
  const card = selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [] });
  assert.equal(card.heading, "Changi Beach (Carpark 2) is a self-launch spot");
  assert.equal(card.body, "There are no lessons, equipment rental or staff at this launch. Conditions here are for windsurfers who bring their own equipment and a way to get it there.");
  assert.equal(card.rescue, "They should not need a rescue service.");
});

test("the card says rental, never hire", () => {
  const text = JSON.stringify(selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [ES] }));
  assert.match(text, /equipment rental/);
  assert.doesNotMatch(text.toLowerCase(), /\bhire\b/);
});

test("the card names no other place in its wording, and no operator", () => {
  const card = selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [ES, CW] });
  const wording = JSON.stringify({ ...card, learn: card.learn && card.learn.text });
  assert.doesNotMatch(wording, /East Coast|Constant|PAssion|Aloha|NSRCC/i);
  assert.match(card.learn.text, /other locations/);
});

test("the card gives no verdict on the reader", () => {
  const text = JSON.stringify(selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [ES] })).toLowerCase();
  for (const word of ["not suitable", "dangerous", "unsafe", "do not go", "must not", "beginners should", "advanced only", "not for beginners"]) {
    assert.ok(!text.includes(word), word);
  }
});

test("one lessons spot gives one button, and several give their names", () => {
  const one = selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [ES] });
  assert.deepEqual(one.learn.options, [{ slug: ES.slug, name: ES.name, label: "Check out other locations" }]);
  const two = selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [ES, CW] });
  assert.deepEqual(two.learn.options.map((o) => o.label), [ES.name, CW.name]);
  assert.deepEqual(two.learn.options.map((o) => o.slug), [ES.slug, CW.slug]);
});

test("with no lessons anywhere, the card does not point anywhere", () => {
  assert.equal(selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [] }).learn, null);
  assert.equal(selfLaunchCard({ spotName: CB.name, config: CHANGI }).learn, null);
});

test("junk in the lessons list is dropped", () => {
  const card = selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [null, {}, { slug: 5, name: "x" }, { slug: "a", name: "  " }, ES] });
  assert.deepEqual(card.learn.options.map((o) => o.slug), [ES.slug]);
});

test("the wording is marked provisional until it is reviewed", () => {
  assert.match(selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [] }).provisionalNote, /not yet reviewed/);
  assert.equal(selfLaunchCard({ spotName: CB.name, config: { ...CHANGI, review_status: "reviewed" }, lessonSpots: [] }).provisionalNote, "");
});

test("the way back to conditions goes to the first level the spot shows, never never tried", () => {
  assert.deepEqual(selfLaunchCard({ spotName: CB.name, config: CHANGI, lessonSpots: [] }).footer,
    { question: "Already experienced?", label: "View conditions", level: "advanced" });
  const first = selfLaunchCard({ spotName: "S", config: { conditions_levels: ["never_tried", "intermediate", "advanced"] }, lessonSpots: [] });
  assert.equal(first.footer.level, "intermediate");
  assert.equal(selfLaunchCard({ spotName: "S", config: { conditions_levels: [] }, lessonSpots: [] }).footer, null);
});

test("the list of what is missing follows the facts", () => {
  const body = (config) => selfLaunchCard({ spotName: "S", config, lessonSpots: [] }).body;
  assert.match(body({ lessons_here: false, equipment_rental: false, self_launch: true }), /^There are no lessons, equipment rental or staff at this launch\./);
  assert.match(body({ lessons_here: true, equipment_rental: false, self_launch: true }), /^There are no equipment rental or staff at this launch\./);
  assert.match(body({ lessons_here: true, equipment_rental: true, self_launch: false }), /^Conditions here are for windsurfers/);
});

test("a missing spot name still gives a heading", () => {
  assert.equal(selfLaunchCard({ spotName: undefined, config: CHANGI, lessonSpots: [] }).heading, "This spot is a self-launch spot");
});

// ---- the learner card's lessons line says "here", and only where lessons are run ----
import { entryCard } from "../entry-requirements.js";

const learner = (extra = {}) => entryCard({ sportSlug: "windsurf", sportName: "Windsurfing", level: "never_tried", ...extra });

test("the lessons line says here, not a place", () => {
  const card = learner();
  assert.match(card.intro, /^Lessons are run by instructors here\. /);
  assert.doesNotMatch(card.intro, /East Coast/);
});

test("where lessons are run, the line shows", () => {
  assert.match(learner({ lessonsHere: true }).intro, /^Lessons are run by instructors here\./);
});

test("where lessons are not run, the line is left out and the plain wording stays", () => {
  const card = learner({ lessonsHere: false });
  assert.doesNotMatch(card.intro, /Lessons are run/);
  assert.match(card.intro, /^WSK doesn't list a beginner course here yet\. /);
});

test("with no fact about lessons, the card is as it was, line included", () => {
  for (const value of [undefined, null]) {
    assert.match(learner({ lessonsHere: value }).intro, /^Lessons are run by instructors here\./);
  }
});

test("the rest of the learner card does not change", () => {
  const a = learner({ lessonsHere: true });
  const b = learner({ lessonsHere: false });
  for (const key of ["chip", "heading", "cta", "note", "detailsTitle", "requirements", "footerQuestion", "footerLink"]) {
    assert.deepEqual(a[key], b[key], key);
  }
});

test("no other level gets a learner card", () => {
  for (const level of ["beginner", "intermediate", "advanced"]) {
    assert.equal(entryCard({ sportSlug: "windsurf", sportName: "Windsurfing", level, lessonsHere: true }), null);
  }
});
