import test from "node:test";
import assert from "node:assert/strict";

import { SPOT_SLUG_ALIASES, pickOption, pickSpotOption } from "../lib.js";

const OLD = "east-coast-parkway-carpark-e5";
const NEW = "east-coast-carpark-f3";
const spot = (slug) => ({ slug, name: slug });
const withOld = [spot("changi-beach-carpark-2"), spot("changi-coast-walk"), spot(OLD)];
const withNew = [spot("changi-beach-carpark-2"), spot("changi-coast-walk"), spot(NEW)];

test("a link with the slug the catalog has opens that spot", () => {
  assert.equal(pickSpotOption(withNew, NEW).slug, NEW);
  assert.equal(pickSpotOption(withOld, OLD).slug, OLD);
});

test("a link with the old slug still opens the renamed spot", () => {
  assert.equal(pickSpotOption(withNew, OLD).slug, NEW);
});

test("a link with the new slug opens the spot while the catalog still has the old one", () => {
  assert.equal(pickSpotOption(withOld, NEW).slug, OLD);       // so publishing the page before the rename is safe
});

test("an exact match always wins over an alias", () => {
  const both = [spot(OLD), spot(NEW)];
  assert.equal(pickSpotOption(both, OLD).slug, OLD);
  assert.equal(pickSpotOption(both, NEW).slug, NEW);
});

test("anything else falls back to the first spot, as pickOption does", () => {
  for (const wanted of [null, undefined, "", "nope", 5, {}, "constructor", "__proto__", "toString"]) {
    assert.equal(pickSpotOption(withNew, wanted).slug, "changi-beach-carpark-2", String(wanted));
    assert.equal(pickSpotOption(withNew, wanted), pickOption(withNew, "nope"));
  }
});

test("an alias is used only if its spot is in the list", () => {
  const without = [spot("changi-beach-carpark-2"), spot("changi-coast-walk")];
  assert.equal(pickSpotOption(without, OLD).slug, "changi-beach-carpark-2");
});

test("an empty or odd list gives nothing, and odd entries do not throw", () => {
  for (const bad of [[], null, undefined, "x", 5, {}]) assert.equal(pickSpotOption(bad, NEW), null);
  assert.equal(pickSpotOption([null, spot(NEW)], OLD).slug, NEW);
});

test("the two slugs are each other's alias and nothing else is", () => {
  assert.deepEqual(SPOT_SLUG_ALIASES, { [OLD]: NEW, [NEW]: OLD });
});
