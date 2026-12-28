// Group chat on a group's page (members only; GET/POST /api/groups/{code}/chat). Text only, links can be tapped.
// New messages arrive every few seconds while the page is open and the tab is visible. No email for chat.
// The chat closes 7 days after the group ends, then its messages are deleted; the day before, the thread says so.
// Report a message opens the ordinary Report with the message quoted; Block is the ordinary Block.
// One element per open group page: the group page moves it into each redraw, so the draft and scroll survive.

import { dayTitle, timeText } from "./groups.js";

const CSS = `
.wsk-ch{background:#fff;border:1px solid #dbe3f0;border-radius:16px;padding:12px;margin:12px 0}
.wsk-ch-hd{display:flex;justify-content:space-between;align-items:center;gap:8px}
.wsk-ch-hd h3{margin:0;font-size:1.02rem;color:#0d2c5b}
.wsk-ch-new{font-size:.7rem;font-weight:800;color:#fff;background:#1565c0;border-radius:999px;padding:2px 8px}
.wsk-ch-sub{margin:2px 0 8px;font-size:.8rem;color:#5b6b86;line-height:1.4}
.wsk-ch-list{max-height:380px;overflow-y:auto;padding:2px 0;overscroll-behavior:contain}
.wsk-ch-empty{text-align:center;font-size:.85rem;color:#5b6b86;padding:14px 4px}
.wsk-ch-sys{text-align:center;font-size:.76rem;color:#6b7a93;margin:8px 6px;line-height:1.4}
.wsk-ch-m{display:flex;flex-direction:column;align-items:flex-start;margin:6px 0;max-width:84%}
.wsk-ch-m.me{margin-left:auto;align-items:flex-end}
.wsk-ch-who{font-size:.72rem;font-weight:800;color:#5b6b86;margin:0 0 2px 4px}
.wsk-ch-b{display:block;width:auto;min-height:0;text-align:left;font:inherit;font-size:.9rem;line-height:1.38;color:#0d2c5b;background:#eef3fa;border:none;border-radius:14px 14px 14px 4px;padding:8px 11px;white-space:pre-wrap;overflow-wrap:anywhere;cursor:pointer}
.wsk-ch-m.me .wsk-ch-b{background:#1565c0;color:#fff;border-radius:14px 14px 4px 14px}
.wsk-ch-b a{color:inherit;text-decoration:underline}
.wsk-ch-t{font-size:.66rem;color:#8a97ab;margin:2px 6px 0}
.wsk-ch-menu{display:flex;flex-direction:column;background:#fff;border:1px solid #dbe3f0;border-radius:12px;box-shadow:0 8px 24px rgba(13,44,91,.16);padding:4px;margin:4px 0}
.wsk-ch-menu button{width:auto;min-height:0;border:none;background:none;text-align:left;font:inherit;font-size:.86rem;padding:8px 12px;border-radius:8px;color:#0d2c5b;cursor:pointer}
.wsk-ch-menu button.r{color:#a32020}
.wsk-ch-send{display:flex;gap:6px;align-items:flex-end;margin-top:8px}
.wsk-ch-in{flex:1;box-sizing:border-box;font:inherit;font-size:.95rem;border:1.5px solid #cfdbea;border-radius:12px;padding:9px 11px;resize:none;min-height:42px;max-height:120px;color:#0d2c5b}
.wsk-ch-go{width:auto;min-height:42px;border:none;border-radius:12px;padding:0 16px;font:inherit;font-weight:800;font-size:.9rem;background:#1565c0;color:#fff;cursor:pointer}
.wsk-ch-go[disabled]{opacity:.55;cursor:default}
.wsk-ch-hint{margin:8px 0 0;font-size:.8rem;color:#3c4d6a;background:#f3f6fa;border-radius:10px;padding:8px 10px;line-height:1.4}
.wsk-ch-err{margin:6px 0 0;font-size:.82rem;color:#a32020}
.wsk-ch-count{margin:4px 2px 0;font-size:.72rem;color:#8a97ab;text-align:right}
`;

const POLL_MS = 5000;
const MAX = 500;

// ---------- pure ----------
/** Splits text into [{text}|{link}] so links can be tapped without ever writing HTML. */
export function linkParts(body) {
  const out = [];
  const re = /\bhttps?:\/\/[^\s<>"]+/gi;
  let i = 0, m;
  while ((m = re.exec(body || "")) !== null) {
    let url = m[0];
    while (/[).,!?;:'\]]$/.test(url)) url = url.slice(0, -1);         // "see photos.app/x." keeps the dot outside
    if (m.index > i) out.push({ text: body.slice(i, m.index) });
    out.push({ link: url });
    i = m.index + url.length;
    re.lastIndex = i;
  }
  if (i < (body || "").length) out.push({ text: body.slice(i) });
  return out;
}

/** "Sat 9:12am" */
export function stamp(iso) {
  if (!iso) return "";
  const local = new Date(new Date(iso).getTime() + 8 * 3600e3).toISOString().slice(0, 19);
  return `${dayTitle(local).split(" ")[0]} ${timeText(local)}`;
}

/** "Open until Sun 10 Jan, then deleted." */
export function closesLine(closesIso) {
  return closesIso ? `Only members see this. Open until ${dayTitle(closesIso)}, then deleted.` : "Only members see this.";
}

/** The day-before reminder. */
export function reminderLine(closesIso) {
  return `\u23f3 This chat is deleted tomorrow (${dayTitle(closesIso)}). Copy any messages or album links you want to keep.`;
}

export const ALBUM_HINT = "\ud83d\udcf7 Got photos? Share an album link (Google Photos or iCloud) so everyone can save them.";

// ---------- the element ----------
/**
 * ctx: {code}; h: api(method, path, body), onReport(msg), onBlock(msg), copy(text) -> Promise<bool>
 * Returns {el, start(), stop()}.
 */
export function makeChat(ctx, h, { doc = globalThis.document, poll = true } = {}) {
  if (doc.head && !doc.getElementById("wsk-ch-css")) {
    const s = doc.createElement("style");
    s.id = "wsk-ch-css";
    s.textContent = CSS;
    doc.head.appendChild(s);
  }
  const el = (tag, cls, text) => {
    const n = doc.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  };
  const st = { messages: [], last: 0, newCount: 0, closes: null, remind: false, started: false, error: "", sending: false, menu: null, stopped: false, loaded: false, gone: false };
  let timer = null;
  const later = (fn) => { const t = setTimeout(fn, POLL_MS); if (t && typeof t.unref === "function") t.unref(); return t; };   // never keeps a test run alive

  const root = el("section", "wsk-ch");
  root.setAttribute("aria-label", "Group chat");
  const hd = el("div", "wsk-ch-hd");
  hd.appendChild(el("h3", null, "Group chat"));
  const badge = el("span", "wsk-ch-new");
  badge.hidden = true;
  hd.appendChild(badge);
  root.appendChild(hd);
  const sub = el("p", "wsk-ch-sub", closesLine(null));
  root.appendChild(sub);
  const list = el("div", "wsk-ch-list");
  list.setAttribute("aria-live", "polite");
  root.appendChild(list);
  const remindEl = el("p", "wsk-ch-sys");
  remindEl.hidden = true;
  root.appendChild(remindEl);
  const row = el("div", "wsk-ch-send");
  const input = el("textarea", "wsk-ch-in");
  input.rows = 1;
  input.maxLength = MAX;
  input.placeholder = "Message the group\u2026";
  input.setAttribute("aria-label", "Message the group");
  const go = el("button", "wsk-ch-go", "Send");
  go.type = "button";
  row.appendChild(input);
  row.appendChild(go);
  root.appendChild(row);
  const count = el("p", "wsk-ch-count");
  count.hidden = true;
  root.appendChild(count);
  const err = el("p", "wsk-ch-err");
  err.hidden = true;
  root.appendChild(err);
  const hint = el("p", "wsk-ch-hint", ALBUM_HINT);
  hint.hidden = true;
  root.appendChild(hint);

  input.addEventListener("input", () => {
    const n = input.value.length;
    count.hidden = n < MAX - 100;
    count.textContent = `${n} / ${MAX}`;
    if (typeof input.style === "object") { input.style.height = "auto"; if (input.scrollHeight) input.style.height = `${Math.min(120, input.scrollHeight)}px`; }
  });
  input.addEventListener("focus", () => { st.newCount = 0; paint(); });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault && e.preventDefault(); send(); } });
  go.addEventListener("click", () => send());

  function nearBottom() { return !list.scrollHeight || list.scrollHeight - list.scrollTop - list.clientHeight < 80; }
  function toBottom() { if (list.scrollHeight) list.scrollTop = list.scrollHeight; }

  function bubble(m) {
    if (m.kind === "system") return el("p", "wsk-ch-sys", m.body);
    const box = el("div", `wsk-ch-m${m.mine ? " me" : ""}`);
    if (!m.mine) box.appendChild(el("span", "wsk-ch-who", m.who));
    const b = el("button", "wsk-ch-b");
    b.type = "button";
    b.setAttribute("aria-label", `${m.mine ? "Your message" : `Message from ${m.who}`}. Options`);
    for (const p of linkParts(m.body)) {
      if (p.link) {
        const a = el("a", null, p.link);
        a.href = p.link;
        a.target = "_blank";
        a.rel = "noopener noreferrer nofollow";
        a.addEventListener("click", (e) => e.stopPropagation && e.stopPropagation());
        b.appendChild(a);
      } else b.appendChild(doc.createTextNode ? doc.createTextNode(p.text) : el("span", null, p.text));
    }
    b.addEventListener("click", () => { st.menu = st.menu === m.id ? null : m.id; paint(false); });
    box.appendChild(b);
    box.appendChild(el("span", "wsk-ch-t", stamp(m.at)));
    if (st.menu === m.id) {
      const menu = el("div", "wsk-ch-menu");
      const item = (label, cls, fn) => { const x = el("button", cls, label); x.type = "button"; x.addEventListener("click", () => { st.menu = null; paint(false); fn(); }); menu.appendChild(x); };
      item("Copy text", null, () => h.copy && h.copy(m.body));
      if (!m.mine && m.ref) {
        item("Report this message", "r", () => h.onReport && h.onReport(m));
        item(`Block ${m.who}`, "r", () => h.onBlock && h.onBlock(m));
      }
      box.appendChild(menu);
      openMenu = menu;
    }
    return box;
  }

  let openMenu = null;
  function paint(stick = true) {
    const keep = stick && nearBottom();
    openMenu = null;
    badge.hidden = !st.newCount;
    badge.textContent = `${st.newCount} new`;
    sub.textContent = closesLine(st.closes);
    const nodes = st.messages.map(bubble);
    if (!nodes.length) nodes.push(el("p", "wsk-ch-empty", st.loaded ? "No messages yet. Say hi to the group!" : "Loading the chat\u2026"));
    list.replaceChildren(...nodes);
    remindEl.hidden = !(st.remind && st.closes);
    if (!remindEl.hidden) remindEl.textContent = reminderLine(st.closes);
    hint.hidden = !st.started;
    err.hidden = !st.error;
    err.textContent = st.error;
    input.disabled = st.gone;
    go.disabled = st.gone || st.sending;
    go.textContent = st.sending ? "Sending\u2026" : "Send";
    if (keep) toBottom();
    if (openMenu && typeof openMenu.scrollIntoView === "function") openMenu.scrollIntoView({ block: "nearest" });
  }

  function take(json, first = false) {
    if (!json) return;
    const have = new Set(st.messages.map((m) => m.id));
    const add = (json.messages || []).filter((m) => !have.has(m.id));
    st.messages = st.messages.concat(add).slice(-400);
    for (const m of add) st.last = Math.max(st.last, m.id);
    if (first) st.newCount = json.new || 0;
    st.closes = json.closes || st.closes;
    st.remind = !!json.remind;
    st.started = !!json.started;
  }

  async function load(first = false) {
    if (st.stopped || st.gone) return;
    const r = await h.api("GET", `/api/groups/${encodeURIComponent(ctx.code)}/chat?after=${st.last}`);
    if (r.ok && r.json) { take(r.json, first); st.loaded = true; if (st.error && !st.sending) st.error = ""; }
    else if (r.status === 403 || r.status === 410) { st.gone = true; st.loaded = true; st.error = (r.json && r.json.detail) || "This chat isn't open to you."; }
    paint();
    if (first) toBottom();
  }

  async function send() {
    const body = input.value.trim();
    if (!body || st.sending || st.gone) return;
    st.sending = true;
    st.error = "";
    paint(false);
    const r = await h.api("POST", `/api/groups/${encodeURIComponent(ctx.code)}/chat?after=${st.last}`, { body });
    st.sending = false;
    if (r.ok && r.json) {
      take(r.json);
      input.value = "";
      count.hidden = true;
      if (typeof input.style === "object") input.style.height = "";
    } else st.error = (r.json && r.json.detail) || "Couldn't send. Check your connection and try again.";
    paint();
    toBottom();
  }

  function tick() {
    if (st.stopped) return;
    const visible = !doc.visibilityState || doc.visibilityState === "visible";
    if (visible) load();
    timer = later(tick);
  }

  paint();
  return {
    el: root,
    start() { st.stopped = false; load(true).then(() => { if (poll && !timer && !st.stopped) timer = later(tick); }); },
    stop() { st.stopped = true; if (timer) clearTimeout(timer); timer = null; },
    state: st,
    send,
    refresh: () => load(),
  };
}
