// The website's copy of the app is made by scripts/sync_app.sh from a fixed list of files. A module the app
// imports but the list leaves out is missing on the website, and the whole app fails to start there.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const front = join(here, "..");
const script = readFileSync(join(front, "..", "scripts", "sync_app.sh"), "utf8");
const listed = new Set((/for f in ([^;]+); do/.exec(script) || [, ""])[1].trim().split(/\s+/));

test("every module the app imports is copied to the website", () => {
  const seen = new Set(), queue = ["app.js"];
  while (queue.length) {
    const f = queue.pop();
    if (seen.has(f)) continue;
    seen.add(f);
    const src = readFileSync(join(front, f), "utf8");
    for (const m of src.matchAll(/(?:import|export)\s[^"']*?from\s*["']\.\/([^"']+)["']|import\(\s*["']\.\/([^"']+)["']\s*\)/g)) queue.push(m[1] || m[2]);
  }
  for (const f of seen) assert.ok(listed.has(f), `${f} is imported by the app but scripts/sync_app.sh does not copy it`);
});

test("every file index.html preloads or loads is copied to the website", () => {
  const html = readFileSync(join(front, "index.html"), "utf8");
  for (const m of html.matchAll(/(?:href|src)="([a-z0-9-]+\.(?:js|css|png))"/g)) assert.ok(listed.has(m[1]), `${m[1]} is used by index.html but not copied`);
});

test("the copy list only names files that exist", () => {
  const have = new Set(readdirSync(front));
  for (const f of listed) assert.ok(have.has(f), `scripts/sync_app.sh lists ${f}, which is not in frontend/`);
});
