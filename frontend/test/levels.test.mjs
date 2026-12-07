import test from "node:test";
import assert from "node:assert/strict";

import { DEFAULT_LEVELS, EXTRA_LEVEL_LABELS, LEVELS, LEVEL_LABELS, defaultLevelKey, levelHintFor, levelLabelFor, levelsFor, resolveLevel } from "../lib.js";
import { ENTRY_REQUIREMENTS, entryCard, isLearnerLevel, panesFor, selfLaunchCard, spotRules, starterLevel } from "../entry-requirements.js";

const KAYAK = [
  { key: "no_cert", label: "No certification" },
  { key: "star_1", label: "1 Star" },
  { key: "star_2", label: "2 Star" },
  { key: "star_3_plus", label: "3 Star and above" },
];
const kayak = () => levelsFor({ slug: "kayak", levels: KAYAK });
const PASIR_RIS = { conditions_levels: ["no_cert", "star_1", "star_2", "star_3_plus"], equipment_rental: true };
const LEARNER_LIST = [{ key: "first", label: "First", learner: true }, { key: "next", label: "Next" }];

// ================= lib.js =================
test("an activity with no levels has the original four, and a copy of them", () => {
  const a = levelsFor({ slug: "windsurf", name: "Windsurfing" });
  assert.deepEqual(a.map((l) => l.key), LEVELS);
  assert.deepEqual(a.map((l) => l.label), LEVELS.map((k) => LEVEL_LABELS[k]));
  assert.deepEqual(a.filter((l) => l.learner).map((l) => l.key), ["never_tried"]);
  a[0].label = "changed";
  assert.equal(DEFAULT_LEVELS[0].label, "Never tried");
  for (const bad of [null, undefined, "x", 5]) assert.deepEqual(levelsFor(bad).map((l) => l.key), LEVELS);
});

test("an activity that sets its own levels gets exactly those, in order", () => {
  const got = kayak();
  assert.deepEqual(got.map((l) => l.key), ["no_cert", "star_1", "star_2", "star_3_plus"]);
  assert.deepEqual(got.map((l) => l.learner), [false, false, false, false]);
  assert.equal(got[3].label, "3 Star and above");
  assert.ok(!got.some((l) => l.key === "beginner"));
});

test("odd levels mean no levels at all, never the old four", () => {
  const bad = ["x", 5, null, {}, [], [null], ["star_1"], [{ key: "star_1" }], [{ label: "x" }], [{ key: "Star", label: "x" }],
    [{ key: "a b", label: "x" }], [{ key: "ok", label: "" }], [{ key: "ok", label: "x".repeat(41) }],
    [{ key: "ok", label: "x", learner: "yes" }], [{ key: "a", label: "A" }, { key: "a", label: "B" }],
    Array.from({ length: 9 }, (_, i) => ({ key: `l${i}`, label: "L" })), [...KAYAK, { key: "BAD", label: "x" }]];
  for (const levels of bad) assert.deepEqual(levelsFor({ slug: "kayak", levels }), [], JSON.stringify(levels));
});

test("the default level is the first that is not the learner level", () => {
  assert.equal(defaultLevelKey(levelsFor({})), "beginner");
  assert.equal(defaultLevelKey(kayak()), "no_cert");
  assert.equal(defaultLevelKey(levelsFor({ levels: LEARNER_LIST })), "next");
  assert.equal(defaultLevelKey([]), null);
  assert.equal(defaultLevelKey(null), null);
});

test("a wanted level is kept only if the activity has it", () => {
  assert.equal(resolveLevel("advanced", levelsFor({})), "advanced");
  assert.equal(resolveLevel("bogus", levelsFor({})), "beginner");
  assert.equal(resolveLevel(null, levelsFor({})), "beginner");
  assert.equal(resolveLevel("star_2", kayak()), "star_2");
  assert.equal(resolveLevel("beginner", kayak()), "no_cert");    // an old windsurfing level in a link never lands on a kayak level
  assert.equal(resolveLevel("star_1", levelsFor({})), "beginner");
  assert.equal(resolveLevel("star_1", []), null);
});

test("labels come from the activity's levels, and fall back to the known ones", () => {
  assert.equal(levelLabelFor(kayak(), "star_1"), "1 Star");
  assert.equal(levelLabelFor(levelsFor({}), "beginner"), "Beginner");
  assert.equal(levelLabelFor(null, "beginner"), "Beginner");
  assert.equal(levelLabelFor(null, "star_2"), "2 Star");
  assert.equal(levelLabelFor(null, "zzz"), "zzz");
  assert.deepEqual(Object.keys(EXTRA_LEVEL_LABELS), ["no_cert", "star_1", "star_2", "star_3_plus"]);
  for (const l of KAYAK) assert.equal(EXTRA_LEVEL_LABELS[l.key], l.label);
});

// ================= entry-requirements.js =================
test("with no level list, the panes are exactly as they were", () => {
  assert.deepEqual(panesFor("never_tried", null), { conditions: false, entry: true });
  assert.deepEqual(panesFor("beginner", null), { conditions: true, entry: false });
  assert.deepEqual(panesFor("advanced", {}), { conditions: true, entry: false });
  const changi = { conditions_levels: ["advanced"], self_launch: true };
  assert.deepEqual(panesFor("advanced", changi), { conditions: true, entry: false });
  for (const l of ["never_tried", "beginner", "intermediate"]) assert.deepEqual(panesFor(l, changi), { conditions: false, entry: false, selfLaunch: true }, l);
  assert.equal(isLearnerLevel("never_tried"), true);
  assert.equal(isLearnerLevel("beginner"), false);
  assert.equal(starterLevel(), "beginner");
});

test("at a kayak spot every level, including no certification, is shown conditions and none gets a learner card", () => {
  const levels = kayak();
  for (const l of ["no_cert", "star_1", "star_2", "star_3_plus"]) assert.deepEqual(panesFor(l, PASIR_RIS, levels), { conditions: true, entry: false }, l);
});

test("a level the spot does not list gets no conditions", () => {
  const only3 = { conditions_levels: ["star_3_plus"] };
  const levels = kayak();
  assert.equal(panesFor("star_1", only3, levels).conditions, false);
  assert.equal(panesFor("star_2", only3, levels).conditions, false);
  assert.equal(panesFor("no_cert", only3, levels).conditions, false);
  assert.equal(panesFor("star_3_plus", only3, levels).conditions, true);
});

test("the kayak keys are known only when the kayak levels are passed", () => {
  assert.deepEqual(spotRules(PASIR_RIS, kayak()).levels, ["no_cert", "star_1", "star_2", "star_3_plus"]);
  assert.deepEqual(spotRules(PASIR_RIS).levels, []);                                  // the four original names do not include them
  assert.deepEqual(spotRules({ conditions_levels: ["beginner"] }, kayak()).levels, []);
  assert.equal(spotRules({}, kayak()).levels, null);                                   // no limit stays no limit
});

test("a bad conditions_levels still shows conditions to nobody", () => {
  const levels = kayak();
  assert.deepEqual(panesFor("star_1", { conditions_levels: "star_1" }, levels), { conditions: false, entry: false, selfLaunch: true });
  assert.equal(panesFor("star_1", { conditions_levels: [] }, levels).conditions, false);
});

test("the learner is whichever level the activity says, and the starter level follows", () => {
  const levels = kayak();
  for (const l of ["no_cert", "star_1", "star_2", "star_3_plus"]) assert.equal(isLearnerLevel(l, levels), false, l);   // kayaking has no learner level
  assert.equal(isLearnerLevel("never_tried", levels), false);        // not a kayak level
  assert.equal(starterLevel(levels), "no_cert");
  const own = levelsFor({ levels: LEARNER_LIST });
  assert.equal(isLearnerLevel("first", own), true);
  assert.equal(isLearnerLevel("next", own), false);
  assert.equal(starterLevel(own), "next");
  assert.equal(starterLevel(levelsFor({})), "beginner");
  assert.equal(starterLevel([]), "beginner");
});

test("no kayak level gets a learner card, and kayaking has no entry requirements of its own", () => {
  for (const l of ["no_cert", "star_1", "star_2", "star_3_plus"]) assert.equal(entryCard({ sportSlug: "kayak", sportName: "Kayaking", level: l, levels: kayak() }), null, l);
  assert.equal(Object.prototype.hasOwnProperty.call(ENTRY_REQUIREMENTS, "kayak"), false);
});

test("windsurfing's learner card is unchanged", () => {
  assert.equal(entryCard({ sportSlug: "windsurf", sportName: "Windsurfing", level: "beginner" }), null);
  const w = entryCard({ sportSlug: "windsurf", sportName: "Windsurfing", level: "never_tried" });
  assert.deepEqual(w.requirements, ["Hold a recognised windsurfing proficiency certificate."]);
  assert.equal(w.footerQuestion, "Already certified to try windsurfing?");
  // a sport with no entry still gets the general card with no invented requirement
  assert.deepEqual(entryCard({ sportSlug: "sup", sportName: "SUP", level: "never_tried" }).requirements, []);
});

test("an activity's own learner level still gets the general learner card", () => {
  const card = entryCard({ sportSlug: "sup", sportName: "SUP", level: "first", levels: levelsFor({ levels: LEARNER_LIST }) });
  assert.ok(card);
  assert.deepEqual(card.requirements, []);
  assert.equal(entryCard({ sportSlug: "sup", sportName: "SUP", level: "next", levels: levelsFor({ levels: LEARNER_LIST }) }), null);
});

test("the old learner level does not get a kayak card", () => {
  assert.equal(entryCard({ sportSlug: "kayak", sportName: "Kayaking", level: "never_tried", levels: kayak() }), null);
});

test("the self-launch card finds its 'view conditions' level among the activity's own", () => {
  const c = selfLaunchCard({ spotName: "X", config: { conditions_levels: ["star_3_plus"], self_launch: true }, lessonSpots: [], levels: kayak() });
  assert.equal(c.footer.level, "star_3_plus");
});

test("a learner at a limiting spot gets the learner card only when the activity's levels are given and it is not self-launch", () => {
  const limited = { conditions_levels: ["advanced"] };
  assert.deepEqual(panesFor("never_tried", limited), { conditions: false, entry: false, selfLaunch: true });          // no list: as always
  assert.deepEqual(panesFor("never_tried", limited, levelsFor({})), { conditions: false, entry: true });             // list given, not self-launch
  const selfLaunch = { conditions_levels: ["advanced"], self_launch: true };
  assert.deepEqual(panesFor("never_tried", selfLaunch, levelsFor({})), { conditions: false, entry: false, selfLaunch: true });   // self-launch wins
});

test("the line under the level picker is a short plain line, or nothing", () => {
  const hint = "No certification means open-deck kayaks. Closed-deck kayaks need a 1 Star or above.";
  assert.equal(levelHintFor({ level_hint: hint }), hint);
  assert.equal(levelHintFor({ level_hint: "  two   spaces\nand a break " }), "two spaces and a break");
  assert.equal(levelHintFor({ level_hint: "x".repeat(160) }), "x".repeat(160));
  for (const bad of [undefined, null, 5, [], {}, "", "   ", "x".repeat(161), "a\u0000b"]) assert.equal(levelHintFor({ level_hint: bad }), "", String(bad));
  for (const a of [null, undefined, "x", 5, {}, { levels: [] }]) assert.equal(levelHintFor(a), "");
});
