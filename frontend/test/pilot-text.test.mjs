import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { pilotSentence } from "../lib.js";

const named = (...names) => names.map((name) => ({ slug: name.toLowerCase(), name }));

test("one sport", () => {
  assert.equal(pilotSentence(named("Windsurfing")), "A pilot for windsurfing.");
});

test("two sports, in alphabetical order whichever way round the catalog lists them", () => {
  assert.equal(pilotSentence(named("Kayaking", "Windsurfing")), "A pilot for kayaking and windsurfing.");
  assert.equal(pilotSentence(named("Windsurfing", "Kayaking")), "A pilot for kayaking and windsurfing.");
});

test("three or more sports read as a list", () => {
  assert.equal(pilotSentence(named("Windsurfing", "Kayaking", "Diving")), "A pilot for diving, kayaking and windsurfing.");
  assert.equal(pilotSentence(named("E", "D", "C", "B", "A")), "A pilot for A, B, C, D and E.");        // single capitals are left alone
});

test("a name that is not a plain single word is left as it is", () => {
  assert.equal(pilotSentence(named("Stand-Up Paddleboarding (SUP)", "Windsurfing")), "A pilot for Stand-Up Paddleboarding (SUP) and windsurfing.");
  assert.equal(pilotSentence(named("SUP", "Windsurfing")), "A pilot for SUP and windsurfing.");
});

test("a repeated name counts once", () => {
  assert.equal(pilotSentence(named("Windsurfing", "Windsurfing")), "A pilot for windsurfing.");
});

test("more than five sports is not a long list", () => {
  assert.equal(pilotSentence(named("Aa", "Bb", "Cc", "Dd", "Ee", "Ff")), "A pilot for several sports.");
  assert.notEqual(pilotSentence(named("Aa", "Bb", "Cc", "Dd", "Ee")), "A pilot for several sports.");
});

test("odd entries are skipped, and nothing usable gives null so the page keeps its own sentence", () => {
  assert.equal(pilotSentence([null, undefined, 5, {}, { name: 5 }, { name: "" }, { name: "   " }, { name: "x".repeat(41) }, { name: "a\u0000b" }, { name: "Windsurfing" }]), "A pilot for windsurfing.");
  for (const bad of [[], null, undefined, "x", 5, {}, [null], [{ name: "" }]]) assert.equal(pilotSentence(bad), null, JSON.stringify(bad));
});

test("the sentence is plain text with no markup or place names", () => {
  const s = pilotSentence(named("Kayaking", "Windsurfing"));
  assert.doesNotMatch(s, /[<>&]/);
  assert.doesNotMatch(s, /East Coast|Changi|Pasir Ris|Carpark/i);
});

test("the sentence the page is built with is what today's catalog produces", () => {
  const html = readFileSync(fileURLToPath(new URL("../index.html", import.meta.url)), "utf8");
  const found = /<span id="pilot-text">([^<]*)<\/span>/.exec(html);
  assert.ok(found, 'index.html needs <span id="pilot-text"> around the first sentence of the pilot note');
  assert.equal(found[1], "A pilot for windsurfing.");
  assert.equal(found[1], pilotSentence(named("Windsurfing")));
});
