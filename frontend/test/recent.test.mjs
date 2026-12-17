import { test } from "node:test";
import assert from "node:assert/strict";
import { MAX_RECENT, choiceLabel, sameChoice, shortSpot } from "../recent.js";

test("the chip names the sport and the place, no car park, no level", () => {
  assert.equal(shortSpot("Pasir Ris Beach (Carpark E)"), "Pasir Ris Beach");
  assert.equal(shortSpot("Sembawang Park"), "Sembawang Park");
  assert.equal(shortSpot("(odd)"), "(odd)");
  assert.equal(choiceLabel({ sport: "Kayaking", spot: "Pasir Ris Beach (Carpark E)" }), "Kayaking · Pasir Ris Beach");
  assert.equal(choiceLabel({ sport: "Kayaking", spot: "Pasir Ris Beach (Carpark E)", route: "Round Pulau Ubin" }), "Kayaking · Round Pulau Ubin");
  assert.ok(choiceLabel({ sport: "S", spot: "x".repeat(100) }).length <= 60);
});

test("one chip per sport, spot, trip, route and craft; the level doesn't split it", () => {
  const a = { activity: "kayak", spot: "pasir-ris-beach", level: "1_star", trip: "rec", route: null, craft: "single" };
  assert.ok(sameChoice(a, { ...a, level: "2_star" }));
  assert.ok(sameChoice(a, { ...a, route: "round-pulau-ubin" }));          // a route doesn't count on a recreational trip
  assert.ok(!sameChoice(a, { ...a, craft: "double" }));
  assert.ok(!sameChoice(a, { ...a, trip: "exp", route: "round-pulau-ubin" }));
  const e = { ...a, trip: "exp", route: "round-pulau-ubin" };
  assert.ok(!sameChoice(e, { ...e, route: "coney" }));
  assert.ok(!sameChoice(a, null));
  assert.equal(MAX_RECENT, 5);
});
