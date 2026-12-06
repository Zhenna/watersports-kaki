import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const html = readFileSync(fileURLToPath(new URL("../index.html", import.meta.url)), "utf8");
const found = /<p class="pilot[^"]*">([\s\S]*?)<\/p>/.exec(html);
const text = found ? found[1].replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim() : "";

test("the pilot note is on the page", () => {
  assert.ok(found, "no <p class=\"pilot\"> in index.html");
  assert.ok(text.length > 20);
});

test("the pilot note says windsurfing and names no place, because the picker lists the places", () => {
  assert.match(text, /^A pilot for windsurfing\./);
  assert.doesNotMatch(text, /East Coast|Changi|Marina|Sentosa|Bedok|Pasir Ris|Sembawang|Lazarus|Pulau|Ski360/i);
});

test("the pilot note still says more sports and places are on the way", () => {
  assert.match(text, /More sports and places are on the way as more people ask for them\./);
});
