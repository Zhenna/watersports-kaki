// Notifications: the banner above Conditions and Discover, from GET /api/me/notifications. It shows only what needs
// you (answer, post the plan, a request, check in) and changes to your groups (moved, cancelled, didn't go ahead).
// The most urgent shows; the rest fold under "N more". Changes can be dismissed; that is remembered in this browser.
import { dayTitle, shortWhen, sportWords, timeText } from "./groups.js";

const DISMISSED = "wsk-dismissed";

export function loadDismissed(store = safeStorage()) {
  try { const v = JSON.parse((store && store.getItem(DISMISSED)) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}
export function saveDismissed(keys, store = safeStorage()) {
  try { if (store) store.setItem(DISMISSED, JSON.stringify(keys.slice(-50))); } catch { /* fine */ }
}
function safeStorage() { try { return globalThis.localStorage || null; } catch { return null; } }

/** "Kayak · Pasir Ris · Sat 2 Jan, 10:00am" (today: "today, 10:00am"). */
function where(i, spotName, nowIso, { day = true } = {}) {
  const today = (nowIso || "").slice(0, 10) === (i.start || "").slice(0, 10);
  const when = day ? `${today ? "today" : dayTitle(i.start)}, ${timeText(i.start)}` : null;
  return [sportWords(i.sport).name, spotName(i.spot), when].filter(Boolean).join(" \u00b7 ");
}

/** One banner row per item: { key, urgency, title, lines, note, buttons: [{label, primary, do}], dismiss }. do is
 *  ["act", code, action, body] or ["open", code]. */
export function noticeRows(items, { spotName = (s) => s, nowIso = "", dismissed = [] } = {}) {
  const rows = [];
  for (const i of items || []) {
    if (i.key && dismissed.includes(i.key)) continue;
    const open = { label: "Open \u203a", link: true, do: ["open", i.code] };
    const base = { key: i.key || `${i.kind}:${i.code}:${i.member || ""}`, urgency: i.urgency, dismiss: !!i.key };
    if (i.kind === "going") {
      rows.push({ ...base, title: "Are you going?", lines: [where(i, spotName, nowIso)],
        due: `Answer by ${shortWhen(i.due)}.`, after: "No answer counts as not going.",
        note: "Up for food after? Tick it on the group page.",
        buttons: [{ label: "I'm going", primary: true, do: ["act", i.code, "going", { seen_version: i.schedule_version }] },
          { label: "I'm out", do: ["act", i.code, "out", {}] }, open] });
    } else if (i.kind === "plan") {
      rows.push({ ...base, title: "Post the day plan", lines: [where(i, spotName, nowIso),
        `Answers open ${shortWhen(i.opens)}. Post the operator and meet-up before then.`],
      buttons: [{ label: "Post the plan", primary: true, do: ["open", i.code] }] });
    } else if (i.kind === "request") {
      rows.push({ ...base, title: `${i.name} asked to join`,
        lines: [[i.invited_by ? `Invited by ${i.invited_by}` : null, where(i, spotName, nowIso)].filter(Boolean).join(" \u00b7 ")],
        buttons: [{ label: "Let in", primary: true, do: ["act", i.code, "approve", { member: i.member }] },
          { label: "Decline", do: ["act", i.code, "decline", { member: i.member }] }] });
    } else if (i.kind === "here") {
      const meet = i.meet_at || i.meet_time
        ? `Meet ${[i.meet_time ? timeText(`2000-01-01T${i.meet_time}`) : null, i.meet_at ? `at ${i.meet_at}` : null].filter(Boolean).join(" ")}.` : null;
      rows.push({ ...base, title: `At ${spotName(i.spot)}? Tap I'm here`,
        lines: [where(i, spotName, nowIso), meet, "Check in together to appear in each other's My kakis."].filter(Boolean),
        buttons: [{ label: "I'm here", primary: true, do: ["act", i.code, "check_in", {}] }, open] });
    } else if (i.kind === "moved") {
      rows.push({ ...base, title: `Moved to ${dayTitle(i.start)}, ${timeText(i.start)}`,
        lines: [`${where(i, spotName, nowIso, { day: false })}. You're still in. Check you can make the new time.`], buttons: [open] });
    } else if (i.kind === "cancelled") {
      rows.push({ ...base, title: `Cancelled: ${dayTitle(i.start)} ${sportWords(i.sport).name}`,
        lines: ["The organiser cancelled it. The chat stays open for 7 days."], buttons: [open] });
    } else if (i.kind === "didnt_form") {
      rows.push({ ...base, title: `Not going ahead: ${dayTitle(i.start)} ${sportWords(i.sport).name}`,
        lines: ["Too few people are going. The chat stays open for 7 days."], buttons: [open] });
    }
  }
  return rows;
}

export const NOTICES_CSS = `
.wsk-nt{background:#fff;border:1px solid var(--line,#dbe6f5);border-radius:16px;margin:0 0 1rem;overflow:hidden}
.wsk-nt-head{display:flex;align-items:center;gap:.5rem;padding:.6rem 1rem;background:#FFF6D6;border-bottom:1px solid #F3E2A3}
.wsk-nt-head b{font-family:'Nunito',sans-serif;font-weight:900;color:var(--navy,#0D2C5B);font-size:.95rem}
.wsk-nt-n{background:#F5B700;color:var(--navy,#0D2C5B);font-weight:800;font-size:.75rem;border-radius:999px;padding:0 .45rem;line-height:1.35rem}
.wsk-nt-more{margin-left:auto;width:auto;min-height:0;border:none;background:none;padding:.2rem 0;font-weight:600;font-size:.85rem;color:var(--blue,#1565C0);cursor:pointer}
.wsk-nt-i{display:flex;gap:.7rem;padding:.8rem 1rem;border-top:1px solid var(--line,#dbe6f5)}
.wsk-nt-i:first-of-type{border-top:none}
.wsk-nt-dot{flex:none;width:.6rem;height:.6rem;border-radius:50%;margin-top:.45rem;background:#F5B700}
.wsk-nt-i.alert .wsk-nt-dot{background:#E8503A}
.wsk-nt-b{flex:1;min-width:0}
.wsk-nt-t{font-weight:700;color:var(--navy,#0D2C5B);font-size:.95rem;line-height:1.3}
.wsk-nt-s{color:var(--mist,#5A6B85);font-size:.8125rem;line-height:1.35;margin:.15rem 0 0}
.wsk-nt-s strong{color:#9a3412;font-weight:600}
.wsk-nt-btns{display:flex;gap:.45rem;margin-top:.55rem;flex-wrap:wrap;align-items:center}
.wsk-nt-btn{width:auto;min-height:0;padding:.4rem .85rem;font-size:.85rem;font-weight:700;border-radius:9px;border:1px solid #c5d3e8;background:#fff;color:var(--navy,#0D2C5B);cursor:pointer}
.wsk-nt-btn.p{background:var(--blue,#1565C0);border-color:var(--blue,#1565C0);color:#fff}
.wsk-nt-btn.l{border:none;background:none;padding:.4rem .2rem;font-weight:600;color:var(--blue,#1565C0)}
.wsk-nt-btn[disabled]{opacity:.55}
.wsk-nt-x{flex:none;width:auto;min-height:0;border:none;background:none;padding:0 .1rem;color:#9aa8bd;font-size:1.2rem;line-height:1;align-self:flex-start;cursor:pointer}
.wsk-nt-err{color:#b3261e;font-size:.8125rem;margin:.4rem 0 0}
.wsk-nt-note{color:var(--mist,#5A6B85);font-size:.75rem;margin:.4rem 0 0}
`;

function injectCss(doc) {
  if (!doc.head || doc.getElementById("wsk-nt-css")) return;
  const s = doc.createElement("style");
  s.id = "wsk-nt-css";
  s.textContent = NOTICES_CSS;
  doc.head.appendChild(s);
}

/** Draws the banner. rows from noticeRows; h: act(code, action, body) → Promise<{ok, json}>, open(code),
 *  dismiss(key), toggle(), done(). state: { expanded, errors: {key: text}, busy }. Hidden when there are no rows. */
export function renderNotices(host, rows, h, state = {}, { doc = globalThis.document } = {}) {
  if (!host) return;
  if (!rows || !rows.length) { host.hidden = true; host.replaceChildren(); return; }
  injectCss(doc);
  const el = (tag, cls, text) => {
    const n = doc.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  };
  const btn = (cls, text, fn) => { const b = el("button", cls, text); b.type = "button"; b.addEventListener("click", fn); return b; };
  const box = el("section", "wsk-nt");
  box.setAttribute("aria-label", "Notifications");
  const head = el("div", "wsk-nt-head");
  head.appendChild(el("b", null, "Notifications"));
  head.appendChild(el("span", "wsk-nt-n", String(rows.length)));
  if (rows.length > 1) {
    const more = btn("wsk-nt-more", state.expanded ? "Show less \u25b4" : `${rows.length - 1} more \u25be`, () => h.toggle());
    more.setAttribute("aria-expanded", String(!!state.expanded));
    head.appendChild(more);
  }
  box.appendChild(head);
  for (const r of state.expanded ? rows : rows.slice(0, 1)) {
    const row = el("div", `wsk-nt-i ${r.urgency === "alert" ? "alert" : "action"}`);
    row.appendChild(el("span", "wsk-nt-dot"));
    const b = el("div", "wsk-nt-b");
    b.appendChild(el("div", "wsk-nt-t", r.title));
    for (const l of r.lines) b.appendChild(el("p", "wsk-nt-s", l));
    if (r.due) {
      const p = el("p", "wsk-nt-s");
      p.appendChild(el("strong", null, r.due));
      p.appendChild(el("span", null, ` ${r.after || ""}`.trimEnd()));
      b.appendChild(p);
    }
    const bs = el("div", "wsk-nt-btns");
    for (const x of r.buttons) {
      const n = btn(`wsk-nt-btn${x.primary ? " p" : ""}${x.link ? " l" : ""}`, x.label, async () => {
        if (x.do[0] === "open") { h.open(x.do[1]); return; }
        if (state.busy) return;
        state.busy = true;
        for (const o of bs.children) o.disabled = true;
        let res = null;
        try { res = await h.act(x.do[1], x.do[2], x.do[3]); } catch { res = null; }
        state.busy = false;
        if (!res || !res.ok) {
          state.errors = { ...(state.errors || {}), [r.key]: (res && res.json && res.json.detail) || "That didn't work. Open the group and try again." };
        } else if (state.errors) delete state.errors[r.key];
        h.done();
      });
      bs.appendChild(n);
    }
    b.appendChild(bs);
    if (r.note) b.appendChild(el("p", "wsk-nt-note", r.note));
    if (state.errors && state.errors[r.key]) b.appendChild(el("p", "wsk-nt-err", typeof state.errors[r.key] === "string" ? state.errors[r.key] : "That didn't work."));
    row.appendChild(b);
    if (r.dismiss) {
      const x = btn("wsk-nt-x", "\u00d7", () => h.dismiss(r.key));
      x.setAttribute("aria-label", "Dismiss");
      row.appendChild(x);
    }
    box.appendChild(row);
  }
  host.replaceChildren(box);
  host.hidden = false;
}
