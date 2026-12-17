// Sign-in and the account, Phase 2 (WSK Phase 2 Specification v1.0). Off unless accountsOn() says so; the backend's
// WSK_ACCOUNTS and pilot list are the real gate, this only decides whether the screens appear.
//
// Supabase's library is loaded only when accounts are on, from a pinned version. It handles Google sign-in and keeps
// the session in this browser; every request to the WSK API carries its token, and the API checks it.
import { CONFIG } from "./config.js";

export const SUPABASE_JS = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.120.0/+esm";
export const PRIVACY_URL = "https://www.watersportskaki.sg/privacy.html";
export const TERMS_URL = "https://www.watersportskaki.sg/terms.html";
const FLAG_KEY = "wsk.accounts";
const NAME_MAX = 30;

function isLocal(loc) {
  const h = loc && loc.hostname;
  return h === "localhost" || h === "127.0.0.1";
}

// Whether to show the account screens. ?accounts=1 turns the preview on in this browser, ?accounts=0 off.
export function accountsOn(config, loc, storage) {
  if (!config || !config.SUPABASE_URL || !config.SUPABASE_KEY) return false;
  if (config.ACCOUNTS === "on") return true;
  if (config.ACCOUNTS !== "preview") return false;
  let flag = null;
  try {
    const q = new URLSearchParams((loc && loc.search) || "").get("accounts");
    if (q === "1") storage.setItem(FLAG_KEY, "1");
    else if (q === "0") storage.removeItem(FLAG_KEY);
    flag = storage.getItem(FLAG_KEY);
  } catch { /* no storage: the preview needs localhost then */ }
  return flag === "1" || isLocal(loc);
}

// A first name to suggest for the display name, from what Google gave Supabase. Only a suggestion: it's editable.
export function suggestedName(meta) {
  const full = meta && (meta.full_name || meta.name);
  if (typeof full !== "string") return "";
  const first = full.trim().split(/\s+/)[0] || "";
  return first.slice(0, NAME_MAX);
}

// The message to show for an API answer that isn't a success.
export function errorText(status, detail) {
  if (detail && typeof detail === "object" && !Array.isArray(detail) && typeof detail.message === "string") return detail.message;
  if (typeof detail === "string" && detail) return detail;
  if (status === 422) return "Check the form and try again.";
  if (status === 401) return "Your sign-in has expired. Sign in again.";
  return "Something went wrong. Try again.";
}

// The first-time form's own check before sending: the same rules the API applies, so most mistakes show at once.
export function setupProblem(name, adult, terms) {
  const n = typeof name === "string" ? name.trim().replace(/\s+/g, " ") : "";
  if (n.length < 2) return "Your display name needs at least 2 characters.";
  if (n.length > NAME_MAX) return `Your display name can have at most ${NAME_MAX} characters.`;
  if (adult !== true) return "Confirm that you're 18 or older.";
  if (terms !== true) return "Agree to the terms and privacy notice to continue.";
  return null;
}

// Where Google should send the person back: this page as it is, minus any old sign-in leftovers and the #fragment.
export function returnUrl(href) {
  const u = new URL(href);
  for (const k of ["code", "error", "error_code", "error_description", "accounts"]) u.searchParams.delete(k);
  u.hash = "";
  return u.toString();
}

function safeStorage(win) {
  try { return win.localStorage; } catch { return null; }
}

export function initAccount({ config = CONFIG, doc = globalThis.document, win = globalThis.window } = {}) {
  if (!doc || !win || !accountsOn(config, win.location, safeStorage(win))) return null;
  const $ = (id) => doc.getElementById(id);
  const btn = $("account-btn");
  if (!btn) return null;

  let client = null;
  let session = null;
  let profile = null;
  const listeners = [];
  const notify = () => { for (const fn of listeners) { try { fn(!!profile); } catch { /* one listener can't stop the rest */ } } };

  async function sb() {
    if (!client) {
      const { createClient } = await import(SUPABASE_JS);
      client = createClient(config.SUPABASE_URL, config.SUPABASE_KEY, {
        auth: { flowType: "pkce", detectSessionInUrl: true, persistSession: true, autoRefreshToken: true },
      });
    }
    return client;
  }

  async function api(method, path, body) {
    const { data } = await (await sb()).auth.getSession();
    const token = data && data.session && data.session.access_token;
    const headers = { Authorization: `Bearer ${token}` };
    if (body) headers["Content-Type"] = "application/json";
    let r;
    try {
      r = await fetch(config.API_BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
    } catch {
      return { ok: false, status: 0, json: { detail: "Can't reach WaterSports Kaki right now. Try again shortly." } };
    }
    let json = null;
    try { json = await r.json(); } catch { /* 204 or not JSON */ }
    return { ok: r.ok, status: r.status, json };
  }

  const open = (id) => { const d = $(id); if (d && !d.open) d.showModal(); };
  const close = (id) => { const d = $(id); if (d && d.open) d.close(); };
  function say(id, text) {
    const p = $(id);
    if (!p) return;
    p.textContent = text || "";
    p.hidden = !text;
  }

  function paintButton() {
    notify();
    btn.hidden = false;
    if (profile) {
      btn.textContent = profile.display_name;
      btn.setAttribute("aria-label", `Your account: ${profile.display_name}`);
      btn.classList.add("signed-in");
    } else {
      btn.textContent = "Sign in";
      btn.removeAttribute("aria-label");
      btn.classList.remove("signed-in");
    }
  }

  function openSetup() {
    const name = $("setup-name");
    if (name && !name.value) name.value = suggestedName(session && session.user && session.user.user_metadata);
    say("setup-error", "");
    open("setup-dialog");
  }

  function openProfile() {
    $("profile-name").value = profile ? profile.display_name : "";
    say("profile-status", "");
    const del = $("delete-details");
    if (del) del.open = false;
    paintRecentBox(null);
    open("profile-dialog");
    api("GET", "/api/me/recent").then((r) => paintRecentBox(r.ok && r.json ? (r.json.recent || []).length : null)).catch(() => {});
  }

  // Your account > Recent choices: how many are saved, and Clear.
  function paintRecentBox(count) {
    const text = $("recent-info");
    const clear = $("recent-clear");
    if (!text || !clear) return;
    if (count === null) { text.textContent = "Your recent conditions choices. Used for your shortcuts and group suggestions. Never shown to others."; clear.hidden = true; return; }
    text.textContent = count > 0
      ? `${count} saved. Used for your shortcuts and group suggestions. Never shown to others.`
      : "None saved. Your choices are saved as you check conditions.";
    clear.hidden = count === 0;
  }

  async function refresh() {
    const c = await sb();
    const { data } = await c.auth.getSession();
    session = data && data.session;
    profile = null;
    if (session) {
      const r = await api("GET", "/api/me");
      if (r.ok && r.json && r.json.profile) profile = r.json.profile;
      else if (r.ok && r.json && r.json.needs_setup) openSetup();
      else if (r.status === 401) await c.auth.signOut();
      else {
        say("signin-error", errorText(r.status, r.json && r.json.detail));
        $("signin-google").hidden = true;
        $("signin-out").hidden = false;
        open("signin-dialog");
      }
    }
    paintButton();
  }

  btn.addEventListener("click", () => {
    if (profile) return openProfile();
    if (session) return refresh();
    say("signin-error", "");
    $("signin-google").hidden = false;
    $("signin-out").hidden = true;
    open("signin-dialog");
  });

  $("signin-google").addEventListener("click", async () => {
    const c = await sb();
    const { error } = await c.auth.signInWithOAuth({ provider: "google", options: { redirectTo: returnUrl(win.location.href) } });
    if (error) say("signin-error", "Couldn't start Google sign-in. Try again.");
  });

  async function signOut() {
    await (await sb()).auth.signOut();
    session = null;
    profile = null;
    for (const id of ["signin-dialog", "setup-dialog", "profile-dialog"]) close(id);
    paintButton();
  }
  $("signin-out").addEventListener("click", signOut);
  $("setup-cancel").addEventListener("click", signOut);
  $("signout-btn").addEventListener("click", signOut);

  $("setup-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const local = setupProblem($("setup-name").value, $("setup-adult").checked, $("setup-terms").checked);
    if (local) return say("setup-error", local);
    const submit = $("setup-submit");
    submit.disabled = true;
    const r = await api("POST", "/api/me", {
      display_name: $("setup-name").value,
      adult_confirmed: $("setup-adult").checked,
      terms_accepted: $("setup-terms").checked,
    });
    submit.disabled = false;
    if (r.ok && r.json && r.json.profile) {
      profile = r.json.profile;
      close("setup-dialog");
      paintButton();
    } else {
      say("setup-error", errorText(r.status, r.json && r.json.detail));
    }
  });

  $("rename-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await api("PATCH", "/api/me", { display_name: $("profile-name").value });
    if (r.ok && r.json && r.json.profile) {
      profile = r.json.profile;
      paintButton();
      say("profile-status", "Saved.");
    } else {
      say("profile-status", errorText(r.status, r.json && r.json.detail));
    }
  });

  $("delete-btn").addEventListener("click", async () => {
    const r = await api("DELETE", "/api/me");
    if (r.status === 204) {
      await signOut();
      say("signin-error", "");
      return;
    }
    say("profile-status", errorText(r.status, r.json && r.json.detail));
  });

  if ($("recent-clear")) $("recent-clear").addEventListener("click", async () => {
    const r = await api("DELETE", "/api/me/recent");
    if (r.status === 204) {
      $("recent-info").textContent = "Cleared. New choices will be saved as you check conditions.";
      $("recent-clear").hidden = true;
      notify();
    } else {
      say("profile-status", errorText(r.status, r.json && r.json.detail));
    }
  });

  for (const b of doc.querySelectorAll("[data-close]")) {
    b.addEventListener("click", () => { const d = b.closest("dialog"); if (d) d.close(); });
  }

  refresh().catch(() => paintButton());
  sb().then((c) => c.auth.onAuthStateChange((event) => {
    if (event === "SIGNED_IN" && !profile) setTimeout(() => refresh().catch(() => {}), 0);
  })).catch(() => {});
  return {
    refresh,
    api,
    signedIn: () => !!profile,
    onChange: (fn) => { listeners.push(fn); },
  };
}
