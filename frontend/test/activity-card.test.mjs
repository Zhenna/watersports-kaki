import test from "node:test";
import assert from "node:assert/strict";
import { conditionsUrl, forecastUrl, levelTag } from "../lib.js";
import { craftNote, craftsFor, resolveCraft, expeditionLevelNote, linkNamesSelection, loadSaved, renderLevelChips, SAVED_KEY, saveSelection, shortLevelLabel, summaryLines } from "../activity-card.js";

const KAYAK = [
  { key: "no_cert", label: "No certification" }, { key: "star_1", label: "1 Star" },
  { key: "star_2", label: "2 Star" }, { key: "star_3_plus", label: "3 Star and above" },
];
const SETTINGS = { routes: [{ slug: "a", min_level: "star_2" }, { slug: "b", min_level: "star_3_plus" }] };

function mk(tag) {
  const n = { tag, children: [], attrs: {}, listeners: {}, className: "", textContent: "" };
  n.setAttribute = (k, v) => { n.attrs[k] = v; };
  n.appendChild = (c) => { n.children.push(c); return c; };
  n.replaceChildren = (...cs) => { n.children = [...cs]; };
  n.addEventListener = (t, f) => { (n.listeners[t] ||= []).push(f); };
  n.click = () => (n.listeners.click || []).forEach((f) => f());
  return n;
}
function memoryStorage(initial = {}) {
  const m = new Map(Object.entries(initial));
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => { m.set(k, String(v)); }, map: m };
}

test("chip labels fit four across a phone, and the full name stays as the accessible name", () => {
  assert.equal(shortLevelLabel("No certification"), "No cert");
  assert.equal(shortLevelLabel("3 Star and above"), "3 Star+");
  assert.equal(shortLevelLabel("2 Star"), "2 Star");
  assert.equal(shortLevelLabel("Dinghy Level 1"), "Level 1");
  assert.equal(shortLevelLabel("Dinghy Level 2"), "Level 2");
  assert.equal(shortLevelLabel("Beginner"), "Beginner");
  assert.equal(shortLevelLabel(null), "");
  globalThis.document = { createElement: mk };
  const host = mk("div");
  renderLevelChips(host, KAYAK, "star_2", () => {});
  assert.deepEqual(host.children.map((b) => b.textContent), ["No cert", "1 Star", "2 Star", "3 Star+"]);
  assert.equal(host.children[0].attrs["aria-label"], "No certification");
  assert.equal(host.children[1].attrs["aria-label"], undefined);
});

test("one chip is pressed, and pressing another calls back with its key; pressing the pressed one does nothing", () => {
  globalThis.document = { createElement: mk };
  const host = mk("div");
  const picked = [];
  renderLevelChips(host, KAYAK, "star_2", (k) => picked.push(k));
  assert.deepEqual(host.children.map((b) => [b.className, b.attrs["aria-pressed"], b.attrs.type]), [
    ["tab", "false", "button"], ["tab", "false", "button"], ["tab on", "true", "button"], ["tab", "false", "button"]]);
  host.children[2].click();
  host.children[0].click();
  assert.deepEqual(picked, ["no_cert"]);
  renderLevelChips(host, [null, { label: "no key" }, ...KAYAK.slice(0, 1)], "x", null);
  assert.equal(host.children.length, 1);
  host.children[0].click();                     // no callback: nothing breaks
});

test("below the lowest expedition level, the card says which level can go; at or above it, nothing", () => {
  assert.equal(expeditionLevelNote(SETTINGS, KAYAK, "no_cert"), "Expeditions here need 2 Star or above.");
  assert.equal(expeditionLevelNote(SETTINGS, KAYAK, "star_1"), "Expeditions here need 2 Star or above.");
  assert.equal(expeditionLevelNote(SETTINGS, KAYAK, "star_2"), null);
  assert.equal(expeditionLevelNote(SETTINGS, KAYAK, "star_3_plus"), null);
  assert.equal(expeditionLevelNote({ routes: [{ min_level: "star_3_plus" }] }, KAYAK, "star_2"), "Expeditions here need 3 Star and above.");
  assert.equal(expeditionLevelNote({ routes: [{ min_level: "x" }] }, [{ key: "a", label: "A" }, { key: "x", label: "Level 3+" }], "a"), "Expeditions here need Level 3+.");
  for (const s of [null, {}, { routes: [] }, { routes: [{ min_level: "unknown" }] }]) assert.equal(expeditionLevelNote(s, KAYAK, "no_cert"), null);
  assert.equal(expeditionLevelNote(SETTINGS, KAYAK, "not_a_level"), null);
});

test("the summary names the sport and place, then the level and any expedition route", () => {
  assert.deepEqual(summaryLines({ sport: "Kayaking", spot: "Pasir Ris Beach (Carpark E)", levelLabel: "2 Star", routeName: null }),
    { title: "Kayaking · Pasir Ris Beach (Carpark E)", detail: "2 Star" });
  assert.deepEqual(summaryLines({ sport: "Kayaking", spot: "Sembawang", levelLabel: "2 Star", routeName: "Round Pulau Seletar (loop)" }),
    { title: "Kayaking · Sembawang", detail: "2 Star · Expedition: Round Pulau Seletar (loop)" });
  assert.deepEqual(summaryLines({ sport: null, spot: undefined, levelLabel: "", routeName: null }), { title: "", detail: "" });
});

test("a selection saved in this browser comes back as it was, cleaned", () => {
  const st = memoryStorage();
  assert.equal(saveSelection(st, { activity: "kayak", spot: "pasir-ris-beach-carpark-e", level: "star_2", trip: "exp", route: "pulau-ubin-via-pulau-ketam", craft: null }), true);
  assert.deepEqual(loadSaved(st), { activity: "kayak", spot: "pasir-ris-beach-carpark-e", level: "star_2", trip: "exp", route: "pulau-ubin-via-pulau-ketam", craft: null });
  saveSelection(st, { activity: "sailing", spot: "pasir-ris-beach-carpark-e", level: "dinghy_1", trip: "anything", route: "Bad Slug!", craft: "laser" });
  assert.deepEqual(loadSaved(st), { activity: "sailing", spot: "pasir-ris-beach-carpark-e", level: "dinghy_1", trip: "rec", route: null, craft: "laser" });
  assert.ok(st.map.has(SAVED_KEY));
});

test("nothing usable saved, or storage blocked, means nothing saved, and saving never throws", () => {
  for (const raw of [null, "", "not json", "[]", "null", JSON.stringify({ activity: "kayak" }), JSON.stringify({ activity: "k", spot: "s", level: "<b>" }), "x".repeat(3000)]) {
    assert.equal(loadSaved(memoryStorage(raw === null ? {} : { [SAVED_KEY]: raw })), null, String(raw).slice(0, 30));
  }
  const throwing = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("full"); } };
  assert.equal(loadSaved(throwing), null);
  assert.equal(loadSaved(null), null);
  assert.equal(saveSelection(throwing, { activity: "kayak", spot: "s", level: "star_2" }), false);
  assert.equal(saveSelection(null, { activity: "kayak", spot: "s", level: "star_2" }), false);
  assert.equal(saveSelection(memoryStorage(), { activity: "kayak", spot: null, level: "star_2" }), false);
});

test("a link names a selection when it carries any part of one; other parameters do not count", () => {
  for (const q of ["?craft=pico", "?activity=kayak", "?spot=x", "?level=star_2", "?trip=expedition", "?route=a", "?activity=kayak&tab=plan"]) assert.equal(linkNamesSelection(q), true, q);
  for (const q of ["", "?", "?tab=plan", "?day=2026-12-14&slot=AM", "?utm_source=wa", null]) assert.equal(linkNamesSelection(q), false, String(q));
});

test("the boats come from the spot, checked again; anything odd means no list", () => {
  const good = { crafts: [{ key: "pico", label: " Pico " }, { key: "laser", label: "Laser" }] };
  assert.deepEqual(craftsFor(good), [{ key: "pico", label: "Pico" }, { key: "laser", label: "Laser" }]);
  const one = { key: "pico", label: "Pico" };
  for (const bad of [null, {}, { crafts: "pico" }, { crafts: [] }, { crafts: [one, one] }, { crafts: [one, { key: "Laser", label: "L" }] },
    { crafts: [one, { key: "laser" }] }, { crafts: [one, { key: "laser", label: "  " }] }, { crafts: [one, { key: "laser", label: "x".repeat(31) }] },
    { crafts: Array.from({ length: 7 }, (_, i) => ({ key: `b${i}`, label: "B" })) }]) {
    assert.deepEqual(craftsFor(bad), [], JSON.stringify(bad).slice(0, 60));
  }
});

test("the wanted boat if the spot has it, else the first; none when the spot lists none", () => {
  const crafts = [{ key: "pico", label: "Pico" }, { key: "laser", label: "Laser" }];
  assert.equal(resolveCraft("laser", crafts), "laser");
  assert.equal(resolveCraft("opti", crafts), "pico");
  assert.equal(resolveCraft(null, crafts), "pico");
  assert.equal(resolveCraft("laser", []), null);
});

test("one boat is named instead of asked; two or none say nothing", () => {
  assert.equal(craftNote([{ key: "laser", label: "Laser" }]), "Laser is the only boat here.");
  assert.equal(craftNote([{ key: "pico", label: "Pico" }, { key: "laser", label: "Laser" }]), null);
  assert.equal(craftNote([]), null);
});

test("the summary puts the boat before the level", () => {
  assert.deepEqual(summaryLines({ sport: "Sailing", spot: "Pasir Ris Beach (Carpark E)", craftLabel: "Pico", levelLabel: "Dinghy Level 1", routeName: null }),
    { title: "Sailing \u00b7 Pasir Ris Beach (Carpark E)", detail: "Pico \u00b7 Dinghy Level 1" });
});

test("the Wind card names the level and the sport; a dinghy grade reads Level 1 dinghy", () => {
  assert.equal(levelTag("Dinghy Level 1", "Sailing"), "Level 1 dinghy");
  assert.equal(levelTag("Dinghy Level 2", "Sailing"), "Level 2 dinghy");
  assert.equal(levelTag("2 Star", "Kayaking"), "2 Star kayaking");
  assert.equal(levelTag("Beginner", "Windsurfing"), "Beginner windsurfing");
  assert.equal(levelTag("3 Star and above", "Kayaking"), "3 Star and above kayaking");
  assert.equal(levelTag("", "Sailing"), "sailing");
  assert.equal(levelTag("Beginner", "Stand-Up Paddleboarding (SUP)"), "Beginner Stand-Up Paddleboarding (SUP)");
  assert.equal(levelTag(null, null), "");
});

test("the conditions and forecast addresses carry the boat only when there is one", () => {
  const cfg = { API_BASE: "https://api.example" };
  assert.equal(conditionsUrl(cfg, { spot: "p", activity: "sailing", level: "dinghy_1", craft: "laser" }), "https://api.example/api/spots/p/conditions?activity=sailing&level=dinghy_1&craft=laser");
  assert.equal(forecastUrl(cfg, { spot: "p", activity: "sailing", level: "dinghy_1", craft: "pico" }), "https://api.example/api/spots/p/forecast?activity=sailing&level=dinghy_1&craft=pico");
  assert.equal(conditionsUrl(cfg, { spot: "p", activity: "kayak", level: "star_2", craft: null }), "https://api.example/api/spots/p/conditions?activity=kayak&level=star_2");
  assert.equal(forecastUrl(cfg, { spot: "p", activity: "kayak", level: "star_2" }), "https://api.example/api/spots/p/forecast?activity=kayak&level=star_2");
});

test("long level labels go two by two; short ones stay on one row", async () => {
  const { chipRows } = await import("../activity-card.js");
  const SUP = ["Never tried", "Beginner", "Intermediate", "Advanced"];
  assert.equal(chipRows(SUP), 2);
  assert.equal(chipRows(KAYAK.map((l) => l.label)), 1);                       // No cert, 1 Star, 2 Star, 3 Star+
  assert.equal(chipRows(["No certification", "Dinghy Level 1", "Dinghy Level 2"]), 1);
  assert.equal(chipRows(["Beginner", "Intermediate"]), 1);                    // two always fit
  assert.equal(chipRows([]), 1);
  const host = mk("div");
  renderLevelChips(host, SUP.map((label, i) => ({ key: `k${i}`, label })), "k1", () => {});
  assert.equal(host.attrs["data-rows"], "2");
  renderLevelChips(host, KAYAK, "star_1", () => {});
  assert.equal(host.attrs["data-rows"], "1");
});
