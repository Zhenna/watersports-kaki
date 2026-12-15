import { test } from "node:test";
import assert from "node:assert/strict";
import { accountsOn, suggestedName, errorText, returnUrl, initAccount, SUPABASE_JS } from "../account.js";

const store = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k) }; };
const CFG = { SUPABASE_URL: "https://p.supabase.co", SUPABASE_KEY: "pub", ACCOUNTS: "preview", API_BASE: "x" };
const at = (host, search = "") => ({ hostname: host, search });

test("account screens: off without Supabase settings, on locally, or with ?accounts=1 in preview", () => {
  assert.equal(accountsOn({ ...CFG, SUPABASE_URL: "" }, at("localhost"), store()), false);
  assert.equal(accountsOn(CFG, at("localhost"), store()), true);
  assert.equal(accountsOn(CFG, at("www.watersportskaki.sg"), store()), false);
  const s = store();
  assert.equal(accountsOn(CFG, at("www.watersportskaki.sg", "?accounts=1"), s), true);
  assert.equal(accountsOn(CFG, at("www.watersportskaki.sg"), s), true);            // remembered in this browser
  assert.equal(accountsOn(CFG, at("www.watersportskaki.sg", "?accounts=0"), s), false);
  assert.equal(accountsOn({ ...CFG, ACCOUNTS: "on" }, at("www.watersportskaki.sg"), store()), true);
  assert.equal(accountsOn({ ...CFG, ACCOUNTS: "off" }, at("localhost"), store()), false);
  assert.equal(accountsOn(CFG, at("example.com", "?accounts=1"), { getItem() { throw new Error("blocked"); } }), false);
});

test("the suggested display name is the first name Google gave, at most 30 characters", () => {
  assert.equal(suggestedName({ full_name: "Zhenna Lu" }), "Zhenna");
  assert.equal(suggestedName({ name: "  Alex  " }), "Alex");
  assert.equal(suggestedName({ full_name: "x".repeat(40) }).length, 30);
  assert.equal(suggestedName(null), "");
});

test("API answers become plain messages", () => {
  assert.equal(errorText(403, { code: "not_in_pilot", message: "Accounts are open to pilot members only for now." }),
    "Accounts are open to pilot members only for now.");
  assert.equal(errorText(422, "Your display name needs at least 2 characters."), "Your display name needs at least 2 characters.");
  assert.equal(errorText(422, [{ loc: ["body"], msg: "x" }]), "Check the form and try again.");
  assert.equal(errorText(500, null), "Something went wrong. Try again.");
});

test("Google sends the person back to the same page, without old sign-in leftovers", () => {
  assert.equal(returnUrl("https://www.watersportskaki.sg/app/?activity=kayak&code=abc&accounts=1#x"),
    "https://www.watersportskaki.sg/app/?activity=kayak");
});

test("nothing starts when accounts are off, and the library version is pinned", () => {
  assert.equal(initAccount({ config: { ...CFG, SUPABASE_URL: "" }, doc: {}, win: { location: at("localhost") } }), null);
  assert.match(SUPABASE_JS, /@supabase\/supabase-js@\d+\.\d+\.\d+\/\+esm$/);
});

test("the first-time form needs a name and both ticks before it sends anything", async () => {
  const { setupProblem } = await import("../account.js");
  assert.equal(setupProblem("Zhenna", true, true), null);
  assert.equal(setupProblem(" Z ", true, true), "Your display name needs at least 2 characters.");
  assert.match(setupProblem("x".repeat(31), true, true), /at most 30/);
  assert.equal(setupProblem("Zhenna", false, true), "Confirm that you're 18 or older.");
  assert.equal(setupProblem("Zhenna", true, false), "Agree to the terms and privacy notice to continue.");
});
