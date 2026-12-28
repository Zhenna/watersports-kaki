// Groups (Phase 2A), part B: a group's own page, and Account's My details and Open to.
// What a page shows comes from GET /api/groups/{code}: outsiders get the public details or Not available, members
// get the members, roles, totals and the actions the rules allow right now. Every button is an action the server
// listed; a refusal comes back as a sentence and is shown as it is.
//
// Everything is set with textContent, never innerHTML.

import { makeChat } from "./chat.js";
import { STATUS_LABELS, addHours, chromeIntent, dayTitle, inAppBrowser, problemText, rangeText, recallPhone, rememberPhone, shareButtons, shareText, shortWhen, storyButton, storyContent, startTimes, timeText, ui } from "./groups.js";

const PAGE_CSS = `
.wsk-gs .wsk-gp-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.wsk-gs .wsk-gp-st{font-size:.7rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;border-radius:8px;padding:3px 9px;background:#e3eaf5;color:#0d2c5b}
.wsk-gs .wsk-gp-st.formed,.wsk-gs .wsk-gp-st.completed{background:#e2f4e6;color:#1d6b34}
.wsk-gs .wsk-gp-st.needs_lead{background:#fff1d6;color:#7a5200}
.wsk-gs .wsk-gp-st.didnt_form,.wsk-gs .wsk-gp-st.cancelled{background:#f1f1f1;color:#555}
.wsk-gs .wsk-gp-code{margin-left:auto;font-family:ui-monospace,Menlo,monospace;font-size:.78rem;font-weight:700;color:#1565c0;background:#e3f0fd;border-radius:8px;padding:3px 8px}
.wsk-gs .wsk-gp-copy{border:none;background:none;color:#1565c0;font:inherit;font-weight:700;font-size:.85rem;padding:0;cursor:pointer}
.wsk-gs .wsk-gp-when{margin:2px 0 4px;font-size:1.3rem;font-weight:800;color:#0d2c5b}
.wsk-gs .wsk-gp-row{display:flex;align-items:center;gap:8px;padding:9px 0;border-top:1px solid #e6ecf5;font-size:.95rem}
.wsk-gs .wsk-gp-row:first-of-type{border-top:none}
.wsk-gs .wsk-gp-row .nm{flex:1;min-width:0}
.wsk-gs .wsk-gp-row .nm small{display:block;color:#5b6b86;font-size:.78rem}
.wsk-gs .wsk-gp-tag{display:inline-block;margin-left:6px;font-size:.72rem;font-weight:700;color:#1565c0;background:#e3f0fd;border-radius:6px;padding:1px 6px}
.wsk-gs .wsk-gp-state{font-size:.82rem;font-weight:600;color:#5b6b86;text-align:right}
.wsk-gs .wsk-gp-state.going{color:#1d7a3a}
.wsk-gs .wsk-gp-role{display:flex;gap:10px;align-items:center;padding:10px 0;border-top:1px solid #e6ecf5}
.wsk-gs .wsk-gp-role:first-of-type{border-top:none}
.wsk-gs .wsk-gp-role .tx{flex:1;font-size:.9rem;line-height:1.4;color:#2b3d5c}
.wsk-gs .wsk-gp-role .tx b{display:block;color:#0d2c5b}
.wsk-gs .wsk-gp-who{font-weight:700;font-size:.9rem;text-align:right}
.wsk-gs .wsk-gp-link{border:none;background:none;color:#1565c0;text-decoration:underline;font:inherit;font-size:.9rem;padding:0;cursor:pointer}
.wsk-gs .wsk-gp-tot{display:grid;grid-template-columns:70px 1fr;gap:4px 10px;font-size:.9rem;margin-top:6px}
.wsk-gs .wsk-gp-tot span:nth-child(odd){color:#5b6b86}
.wsk-gs .wsk-gp-tot span:nth-child(even){font-weight:600}
.wsk-gs .wsk-gp-ask{border:1.5px solid #1565c0}
.wsk-gs .wsk-gp-foot{display:flex;justify-content:center;gap:22px;margin-top:14px;flex-wrap:wrap}
.wsk-gs .wsk-gp-pair{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:4px}
.wsk-gs .wsk-gp-pair button{width:100%}
.wsk-gs .wsk-gp-out{border:1.5px solid #c5d3e8;background:#fff;color:#1565c0;font:inherit;font-weight:700;font-size:1.05rem;border-radius:14px;padding:12px;cursor:pointer}
.wsk-gs .wsk-gp-danger{color:#a32020}
.wsk-gs .wsk-gp-input{width:100%;font:inherit;font-size:1rem;padding:10px 12px;border:1.5px solid #c5d3e8;border-radius:12px;background:#fff;color:#0d2c5b;box-sizing:border-box}
.wsk-gs .wsk-gp-linkbox{font:600 .78rem ui-monospace,Menlo,monospace;color:#0d2c5b;background:#f1f5fb;border:1px solid #dbe3f0;border-radius:10px;padding:8px 10px;margin-top:8px;word-break:break-all}
.wsk-gs .wsk-gp-req{display:flex;align-items:center;gap:8px;padding:9px 0;border-top:1px solid #e6ecf5}
.wsk-gs .wsk-gp-req:first-of-type{border-top:none}
.wsk-gs .wsk-gp-req .nm{flex:1;min-width:0;line-height:1.3}
.wsk-gs .wsk-gp-req .nm small{display:block;color:#5b6b86;font-size:.78rem}
.wsk-gs .wsk-gp-req .go{background:#1565c0;border-color:#1565c0;color:#fff}
.wsk-gs .wsk-gp-done{flex:none;font-size:.82rem;font-weight:700;color:#1d7a3a;background:#e2f4e6;border-radius:10px;padding:6px 12px}
.wsk-gs .wsk-gp-dots{flex:none;width:30px;height:30px;padding:0;border-radius:8px;border:1px solid #dbe3f0;background:#fff;color:#5b6b86;font-weight:800;cursor:pointer;margin-left:4px}
.wsk-gs .wsk-gp-dots.on{border-color:#1565c0;color:#1565c0;background:#e3f0fd}
.wsk-gs .wsk-gp-menu{margin:0 0 8px auto;width:230px;border:1px solid #dbe3f0;border-radius:14px;background:#fff;box-shadow:0 6px 20px rgba(13,44,91,.15);overflow:hidden}
.wsk-gs .wsk-gp-menu button{display:block;width:100%;text-align:left;border:none;background:#fff;padding:11px 14px;font:inherit;font-weight:600;color:#0d2c5b;cursor:pointer}
.wsk-gs .wsk-gp-menu button+button{border-top:1px solid #e6ecf5}
.wsk-gs .wsk-gp-menu button.red{color:#a32020}
.wsk-gs .wsk-gp-opt{display:flex;gap:10px;align-items:flex-start;padding:9px 0;border-top:1px solid #e6ecf5;font-size:.94rem;cursor:pointer}
.wsk-gs .wsk-gp-opt input{width:18px;height:18px;margin:2px 0 0;accent-color:#1565c0;flex:none}
.wsk-gs .wsk-gp-sos{background:#fdecec;border:1px solid #f3c2c2;color:#7a1f1f;border-radius:14px;padding:11px 13px;font-size:.88rem;line-height:1.4;margin-top:12px}
.wsk-gs textarea.wsk-gp-input{min-height:90px;resize:vertical}
.wsk-gs .wsk-gp-switch{appearance:none;-webkit-appearance:none;width:46px;height:28px;margin:0;border-radius:999px;background:#c5d3e8;position:relative;flex:none;cursor:pointer;transition:background .15s}
.wsk-gs .wsk-gp-switch::before{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.2);transition:left .15s}
.wsk-gs .wsk-gp-switch:checked{background:#1565c0}
.wsk-gs .wsk-gp-switch:checked::before{left:21px}
.wsk-gs .wsk-gp-switch:focus-visible{outline:3px solid #2a6fdb;outline-offset:2px}
.wsk-gs .wsk-gp-kv{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-top:1px solid #e6ecf5;font-size:.94rem}
.wsk-gs .wsk-gp-kv:first-of-type{border-top:none}
.wsk-gs .wsk-gp-kv span{color:#5b6b86}
.wsk-gs .wsk-gp-kv b{color:#0d2c5b;text-align:right}
.wsk-gs .wsk-gp-later{margin:10px 0 0;background:#f3f6fa;border-radius:12px;padding:10px 12px;font-size:.88rem;color:#2b3d5c}
.wsk-gs .wsk-gp-call{margin:10px 0 0}
.wsk-gs .wsk-gp-call b{display:block}
.wsk-gs .wsk-gp-call a{display:flex;align-items:center;justify-content:center;text-decoration:none;box-sizing:border-box}
.wsk-gs .wsk-gp-steps{margin:4px 0 0;padding:0;list-style:none}
.wsk-gs .wsk-gp-steps li{display:flex;gap:10px;align-items:flex-start;padding:6px 0;font-size:.92rem;line-height:1.4;color:#2b3d5c}
.wsk-gs .wsk-gp-num{flex:none;width:24px;height:24px;border-radius:50%;background:#e3f0fd;color:#1565c0;font-weight:800;font-size:.8rem;display:flex;align-items:center;justify-content:center}
.wsk-gs .wsk-gp-lock{font-size:.84rem;color:#5b6b86;margin:10px 0 0;line-height:1.4}
.wsk-gs .wsk-gp-g{display:flex;align-items:center;justify-content:center;gap:10px}
.wsk-gs .wsk-gp-gdot{width:18px;height:18px;border-radius:50%;background:conic-gradient(#ea4335 0 25%,#fbbc05 0 50%,#34a853 0 75%,#4285f4 0);flex:none}
.wsk-gs .wsk-gp-out-btn{display:block;text-align:center;text-decoration:none;box-sizing:border-box}
`;

function css(doc) {
  ui.injectCss(doc);
  if (!doc.head || doc.getElementById("wsk-gp-css")) return;
  const s = doc.createElement("style");
  s.id = "wsk-gp-css";
  s.textContent = PAGE_CSS;
  doc.head.appendChild(s);
}

// ---------- words (pure) ----------
const REPORT_REASONS = [["unsafe", "Unsafe on the water, or put others at risk"], ["harassment", "Harassment or unwanted contact"],
  ["not_who_they_say", "Not who they say they are (name, gender, level)"], ["money", "Asked for money, or a payment problem"],
  ["other", "Something else"]];
const SOS = "If anyone is in danger now, call 999 (Police, including the Police Coast Guard) or 995 (ambulance).";
const STATE_WORDS = { going: "Going", joined: "Joined", not_answered: "Not answered yet" };

/** "Kayak · Pasir Ris Beach (Carpark E) · Recreational", or the route and its level. */
export function whatLine(p, { sportName, spotName, routes }) {
  const route = (routes || []).find((r) => r.slug === p.route);
  const kind = p.kind === "expedition" ? [route ? route.name : "Expedition", p.level_name ? `${p.level_name} or above` : null] : ["Recreational"];
  return [sportName, spotName, ...kind].filter(Boolean).join(" \u00b7 ");
}

/** The numbers line under the time. */
export function countLine(p) {
  const lead = p.kind === "expedition" ? ` and a Lead` : "";
  if (p.status === "gathering" && !p.locked) {
    return `${p.joined} of ${p.maximum} joined \u00b7 goes ahead with ${p.minimum} going${p.started_by ? ` \u00b7 started by ${p.started_by}` : ""}`;
  }
  if (p.status === "confirming" || p.status === "gathering") {
    return `${p.going} going of ${p.joined} \u00b7 needs ${p.minimum}${lead}${p.locked ? " \u00b7 closed to new people" : ""}`;
  }
  if (["formed", "needs_lead", "completed"].includes(p.status)) return `${p.going} going \u00b7 needs ${p.minimum}${lead}`;
  return `${p.joined} joined`;
}

/** "2 × 3 Star and above · 2 × 2 Star", "2 female · 1 male · 1 not specified", "20s: 1 · 30s: 2". */
export function totalsLines(t) {
  if (!t) return [];
  const lv = Object.entries(t.levels || {}).map(([k, n]) => `${n} \u00d7 ${k}`).join(" \u00b7 ");
  const g = t.gender || {};
  const gender = [g.female ? `${g.female} female` : null, g.male ? `${g.male} male` : null, g.not_specified ? `${g.not_specified} not specified` : null]
    .filter(Boolean).join(" \u00b7 ");
  const age = Object.entries(t.ages || {}).map(([k, n]) => `${k}: ${n}`).join(" \u00b7 ");
  return [["Level", lv], ["Gender", gender], ["Age", age]].filter(([, v]) => v);
}

/** The line in the blue box: what happens next, for this stage. */
export function nextLine(p, nowIso) {
  const opens = p.confirm_opens, cutoff = p.cutoff;
  if (p.status === "gathering" && nowIso < opens) return `${shortWhen(opens)}: everyone is asked "Are you going?". Answer by ${shortWhen(cutoff)}.`;
  if (p.status === "formed") return p.kind === "expedition" ? "The expedition is on. See you there." : "The group is on. See you there.";
  if (p.status === "didnt_form") return "This group didn't go ahead: not enough people were going by the cut-off.";
  if (p.status === "cancelled") return "This group was cancelled.";
  if (p.status === "completed") return "This group has finished.";
  return "";
}

// ---------- the group's page ----------
/**
 * Opens a group's page. ctx: {code, token, sportName, spotName(slug), routes, levels, nowIso(), gender}
 * h: api, link(code, token), onJoin(page, token) (the Join sheet), onChanged(), onClose()
 */
export function openGroupPage(ctx, h, { doc = globalThis.document } = {}) {
  css(doc);
  let page = null, error = "", confirmCancel = false, moving = null, busy = false, menuFor = null, blockedName = null;
  let planEdit = null, planError = "";
  let chatBox = null;
  const stopChat = () => { if (chatBox) { chatBox.stop(); chatBox = null; } };

  // The group chat: made once per open page and moved into each redraw, so the draft and scroll survive.
  function chatPart(inner) {
    if (ctx.noChat) return;
    if (!chatBox) {
      chatBox = makeChat({ code: page.code }, {
        api: h.api, copy: copyText,
        onReport: (m) => openReport({ name: m.who, ref: m.ref }, `Message in the group chat: "${m.body}"`),
        onBlock: (m) => openBlock({ name: m.who, ref: m.ref }),
      }, { doc, poll: ctx.chatPoll !== false });
      chatBox.start();
    }
    inner.appendChild(chatBox.el);
  }

  async function load() {
    const q = ctx.token ? `?t=${encodeURIComponent(ctx.token)}` : "";
    const r = await h.api("GET", `/api/groups/${encodeURIComponent(ctx.code)}${q}`);
    if (!r.ok || !r.json) { page = { code: ctx.code, available: false, problem: r.status === 404 ? null : problemText(r) }; }
    else page = r.json;
    if (ctx.joinNow && !page.member && page.available !== false && page.actions && page.actions.join) {
      ctx.joinNow = false;                   // from an invitation's Join: straight to the questions
      const d = doc.getElementById("wsk-group-page");
      if (d && d.open) d.close();
      h.onJoin(page, ctx.token);
      return;
    }
    ctx.joinNow = false;
    if (page.member) loadKakis();
    draw();
  }

  // past kakis to invite (members only)
  let kakis = null;
  async function loadKakis() {
    if (!["gathering", "confirming"].includes(page.status) || page.locked) { kakis = null; return; }
    const r = await h.api("GET", `/api/groups/${encodeURIComponent(page.code)}/kakis`);
    kakis = r.ok && r.json && r.json.can_invite ? r.json.kakis : null;
    draw();
  }
  async function inviteKaki(k) {
    const r = await h.api("POST", `/api/groups/${encodeURIComponent(page.code)}/invite`, { kaki: k.ref });
    if (r.ok && r.json) { kakis = r.json.can_invite ? r.json.kakis : null; error = ""; h.onChanged && h.onChanged("invite", page); }
    else error = problemText(r);
    draw();
  }

  async function act(action, body = {}) {
    if (busy) return;
    busy = true;
    error = "";
    const r = await h.api("POST", `/api/groups/${encodeURIComponent(page.code)}/${action}`, body);
    busy = false;
    if (r.ok && r.json) {
      page = r.json;
      confirmCancel = false;
      moving = null;
      h.onChanged && h.onChanged(action, page);
      if (action === "withdraw") return load();     // back to the link's own page, where they can ask again
    } else error = problemText(r);
    draw();
  }

  async function postPlan(body) {
    if (busy) return;
    busy = true;
    planError = "";
    const r = await h.api("POST", `/api/groups/${encodeURIComponent(page.code)}/plan`, body);
    busy = false;
    if (r.ok && r.json) {
      page = r.json;
      planEdit = null;
      if (body.phone) rememberPhone(body.phone);
      h.onChanged && h.onChanged("plan", page);
    } else planError = problemText(r);
    draw();
  }

  function dayPlanBox(el, b) {
    const box = el("div", "wsk-gs-box");
    box.appendChild(el("h3", null, "Day plan"));
    const dp = page.day_plan;
    if (planEdit) {
      const field = (label, key, type = "text", placeholder = "") => {
        box.appendChild(el("span", "wsk-gs-lab", label));
        const i = el("input", "wsk-gs-input");
        i.type = type;
        if (placeholder) i.placeholder = placeholder;
        i.value = planEdit[key] || "";
        i.setAttribute("aria-label", label);
        i.addEventListener("input", () => { planEdit[key] = i.value; });
        box.appendChild(i);
      };
      field("Operator", "operator_name", "text", "Who you're renting from");
      field("Meet at", "meet_at");
      field("Meet time", "meet_time", "time");
      field("Note (optional)", "note", "text", "e.g. Say you're with the WSK group");
      field("Your number (optional)", "phone", "tel", "9123 4567");
      box.appendChild(el("p", "wsk-gs-note", page.phone_role === "organiser"
        ? "Optional. Members can message you in the group chat. Add a number only if you're happy to take a call on the day. Only people going see it, once the group is confirmed."
        : "Shown only if the organiser isn't going: to people going, once the group is confirmed."));
      const pair = el("div", "wsk-gp-pair");
      pair.appendChild(b("wsk-gs-go", "Post plan", () => postPlan({ ...planEdit })));
      pair.appendChild(b("wsk-gp-out", "Cancel", () => { planEdit = null; planError = ""; draw(); }));
      box.appendChild(pair);
      box.appendChild(el("p", "wsk-gs-note", "Members see it straight away, and it goes in the \"Are you going?\" email."));
      if (planError) box.appendChild(el("p", "wsk-gs-err", planError));
      return box;
    }
    if (dp) {
      const rows = [["Operator", dp.operator], ["Meet at", dp.meet_at], ["Meet time", dp.meet_time ? timeText(`2000-01-01T${dp.meet_time}:00`) : null], ["Note", dp.note]];
      for (const [k, v] of rows) {
        if (!v) continue;
        const r = el("div", "wsk-gp-kv");
        r.appendChild(el("span", null, k));
        r.appendChild(el("b", null, v));
        box.appendChild(r);
      }
      if (dp.posted_by) box.appendChild(el("p", "wsk-gs-note", `Posted by ${dp.posted_by}`));
    } else {
      const who = page.plan_by ? (page.plan_by === "You" ? "You're" : `${page.plan_by}${page.plan_by_organiser ? " (organiser)" : ""} is`) : null;
      box.appendChild(el("p", "wsk-gs-note", who
        ? `Coming before the day: which operator, and where and when to meet. ${who} checking with the operator.`
        : "Coming before the day: which operator, and where and when to meet."));
    }
    if (page.contact) {
      const c = page.contact;
      const n = el("div", "wsk-gs-box info wsk-gp-call");
      n.appendChild(el("b", null, "Can't find the group?"));
      n.appendChild(el("span", null, `${c.name === "You" ? "Your number" : c.name} (${c.role}) \u00b7 ${c.phone}`));
      if (c.name !== "You") {
        const digits = c.phone.replace(/[^\d+]/g, "");
        const pair = el("div", "wsk-gp-pair");
        const call = el("a", "wsk-gs-go", "Call");
        call.href = `tel:${digits}`;
        const wa = el("a", "wsk-gp-out", "WhatsApp");
        wa.href = `https://wa.me/${digits.replace("+", "")}`;
        wa.target = "_blank";
        wa.rel = "noopener";
        pair.appendChild(call);
        pair.appendChild(wa);
        n.appendChild(pair);
      }
      box.appendChild(n);
    } else if (page.contact_chat) {
      const n = el("div", "wsk-gs-box info wsk-gp-call");
      n.appendChild(el("b", null, "Can't find the group?"));
      n.appendChild(el("span", null, "Message them in the group chat."));
      box.appendChild(n);
    } else if (page.contact_later) {
      box.appendChild(el("p", "wsk-gp-later", `\ud83d\udcde ${page.contact_later === "You" ? "Your" : `${page.contact_later}'s`} number shows here once the group is confirmed.`));
    }
    if (page.can_post_plan) {
      box.appendChild(b("wsk-gs-copy", dp ? "Change the day plan" : "Post the day plan", () => {
        planEdit = {
          operator_name: (dp && dp.operator) || "", meet_at: (dp && dp.meet_at) || ctx.spotName(page.spot) || "",
          meet_time: (dp && dp.meet_time) || page.meet_default || "", note: (dp && dp.note) || "",
          phone: page.my_phone || recallPhone(),
        };
        planError = "";
        draw();
      }));
    }
    return box;
  }

  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-group-page", !page ? "Group" : page.available === false ? "Not available" : page.member ? "Your group" : page.request ? "Your request" : "Group");
    if (!d.dataset.wired) {
      d.dataset.wired = "1";
      d.addEventListener("close", () => h.onClose && h.onClose());
    }
    d.addEventListener("close", stopChat, { once: true });
    const b = (cls, text, fn) => ui.button(el, cls, text, fn);
    if (!page) { inner.appendChild(el("p", "wsk-gs-note", "Loading the group\u2026")); ui.show(d); return; }
    if (page.available === false) {
      inner.appendChild(el("div", "wsk-gs-box", page.problem || "This group isn't available. If someone shared it with you, ask them for its link."));
      ui.show(d);
      return;
    }
    const nowIso = ctx.nowIso();
    const member = !!page.member;

    // the head
    const head = el("div", "wsk-gs-box");
    const top = el("div", "wsk-gp-top");
    top.appendChild(el("span", `wsk-gp-st ${page.status}`, STATUS_LABELS[page.status] || page.status));
    if (page.women_only) top.appendChild(el("span", "wsk-gr-wo", "WOMEN ONLY"));
    top.appendChild(el("span", "wsk-gp-code", page.code));
    const copy = b("wsk-gp-copy", "Copy", async () => { copy.textContent = (await copyText(page.code)) ? "Copied" : page.code; });
    copy.setAttribute("aria-label", "Copy the group's code");
    top.appendChild(copy);
    head.appendChild(top);
    head.appendChild(el("p", "wsk-gp-when", `${dayTitle(page.start)} \u00b7 ${rangeText(page.start, page.end)}`));
    head.appendChild(el("p", "wsk-gs-note", whatLine(page, { sportName: ctx.sportName, spotName: ctx.spotName(page.spot), routes: ctx.routes })));
    head.appendChild(el("p", "wsk-gs-note", countLine(page)));
    inner.appendChild(head);

    if (!member) {           // someone looking in: the details and Join, nothing else
      if (page.request) {             // asked through a member's link, waiting for the organiser
        const box = el("div", "wsk-gs-box");
        box.appendChild(el("h3", null, "Waiting for the organiser"));
        box.appendChild(el("p", "wsk-gs-note", `${page.started_by || "The organiser"} has your request${page.request.invited_by ? ` (invited by ${page.request.invited_by})` : ""}. We'll email you when you're in. If it isn't approved before the group closes to new people (the first I'm going), it lapses.`));
        box.appendChild(b("wsk-gp-link", "Withdraw my request", () => act("withdraw")));
        inner.appendChild(box);
        if (error) inner.appendChild(el("p", "wsk-gs-err", error));
      } else if (page.actions && page.actions.join) {
        if (page.invited_by) head.appendChild(el("p", "wsk-gs-note", `${page.invited_by} invited you`));
        inner.appendChild(b("wsk-gs-go", page.asks ? "Ask to join" : "Join", () => h.onJoin(page, ctx.token)));
        inner.appendChild(el("p", "wsk-gs-note", page.asks
          ? "This group is invite only: the organiser approves each new member."
          : "You'll answer a question or two first."));
      } else {
        inner.appendChild(el("div", "wsk-gs-box info", page.full ? "This group is full." : "This group isn't open to new people."));
      }
      ui.show(d);
      return;
    }

    const a = page.actions || {};
    if (blockedName) {
      const note = el("div", "wsk-gs-box info");
      note.appendChild(el("b", null, `${blockedName} is blocked. `));
      note.appendChild(el("span", null, "You're both still in this group. If you'd rather not paddle with them, you can leave without any penalty. "));
      if (a.leave && page.you !== "going") note.appendChild(b("wsk-gp-link", "Leave this group", () => act("leave")));
      else if (a.out) note.appendChild(b("wsk-gp-link", "I can't make it", () => act("out")));
      inner.appendChild(note);
    }
    if (page.organiser_line) inner.appendChild(el("div", "wsk-gs-box info", page.organiser_line));
    if (page.status === "needs_lead") {
      inner.appendChild(el("div", "wsk-gs-warn",
        `This expedition needs a Lead. It goes ahead only if someone going offers to lead, or a guide is booked, before ${timeText(page.start)}. Otherwise it doesn't go ahead.`));
    }
    const next = nextLine(page, nowIso);

    // Are you going?
    if (a.going || a.out) {
      const ask = el("div", "wsk-gs-box wsk-gp-ask");
      if (page.you === "going") {
        ask.appendChild(el("h3", null, "You're going"));
        ask.appendChild(el("p", "wsk-gs-note", "If that changes, tap I can't make it so the group knows. If too few are left going, the group won't go ahead and everyone is emailed."));
        if (a.out) ask.appendChild(b("wsk-gp-link", "I can't make it", () => act("out")));
      } else {
        ask.appendChild(el("h3", null, "Are you going?"));
        const pair = el("div", "wsk-gp-pair");
        if (a.going) pair.appendChild(b("wsk-gs-go", "I'm going", () => act("going", { seen_version: page.schedule_version })));
        if (a.out) pair.appendChild(b("wsk-gp-out", "I'm out", () => act("out")));
        ask.appendChild(pair);
        ask.appendChild(el("p", "wsk-gs-note", `Answer by ${shortWhen(page.cutoff)}. No answer counts as not going. I'm out has no penalty.`));
      }
      ask.appendChild(ui.tick(el, a.food, "Up for food or drinks after", null, (v) => act("food", { on: v })));
      inner.appendChild(ask);
    } else if (next) {
      inner.appendChild(el("div", "wsk-gs-box info", next));
    }
    if (!["didnt_form", "cancelled", "completed"].includes(page.status)) inner.appendChild(dayPlanBox(el, b));
    if (member) chatPart(inner);
    else stopChat();
    if (a.check_in) {
      inner.appendChild(ui.button(el, "wsk-gs-go", "I'm here", () => act("check_in")));
    }
    if (error) {
      const e = el("p", "wsk-gs-err", error);
      e.setAttribute("role", "alert");
      inner.appendChild(e);
    }

    // requests waiting for the organiser
    if ((page.requests || []).length) {
      const req = el("div", "wsk-gs-box blue");
      req.appendChild(el("h3", null, `Waiting to join \u00b7 ${page.requests.length}`));
      for (const r of page.requests) {
        const row = el("div", "wsk-gp-req");
        const nm = el("span", "nm", r.name);
        if (r.invited_by) nm.appendChild(el("small", null, `invited by ${r.invited_by}`));
        if (r.said) nm.appendChild(el("small", null, r.said));
        row.appendChild(nm);
        const ok = b("wsk-gs-sm go", "Approve", () => act("approve", { member: r.member }));
        ok.setAttribute("aria-label", `Approve ${r.name}`);
        const no = b("wsk-gs-sm", "Decline", () => act("decline", { member: r.member }));
        no.setAttribute("aria-label", `Decline ${r.name}`);
        row.appendChild(ok);
        row.appendChild(no);
        req.appendChild(row);
      }
      req.appendChild(el("p", "wsk-gs-note", "Decline is quiet: they see Not available. Requests still waiting when the first person says I'm going lapse."));
      inner.appendChild(req);
    }

    // roles
    const roles = el("div", "wsk-gs-box");
    roles.appendChild(el("h3", null, "Roles"));
    const role = (title, text, who, actionBtn) => {
      const r = el("div", "wsk-gp-role");
      const tx = el("div", "tx");
      tx.appendChild(el("b", null, title));
      tx.appendChild(el("span", null, text));
      r.appendChild(tx);
      if (actionBtn) r.appendChild(actionBtn);
      else if (who) r.appendChild(who);
      roles.appendChild(r);
    };
    const holder = (name, roleKey) => {
      const w = el("span", "wsk-gp-who", name || "Nobody yet");
      if (name === "You" && roleKey) {
        w.appendChild(el("span", null, " \u00b7 "));
        w.appendChild(b("wsk-gp-link", "Step down", () => act("step_down", { role: roleKey })));
      }
      return w;
    };
    const ro = page.roles || {};
    const equipment = (page.equipment || "kayaks");
    if (page.kind === "expedition") {
      role("Lead", `Needed unless a guide is booked. A member going at ${levelLabel(ctx.levels, "star_2")} or above. Nobody is ever assigned.`,
        holder(ro.lead, "lead"), a.lead ? b("wsk-gs-sm", "I'll lead", () => act("lead")) : null);
      role("Sweep", "Optional. Paddles at the back so nobody is left behind. Not the Lead.",
        holder(ro.sweep, "sweep"), a.sweep ? b("wsk-gs-sm", "I'll sweep", () => act("sweep")) : null);
    }
    const operatorHolder = ro.operator ? holder(ro.operator, "operator")
      : page.plan_by ? el("span", "wsk-gp-who", `${page.plan_by} (organiser)`) : holder(null, "operator");
    role("Check with the operator", page.operator_check || `Before the day, checks the operator is open, has enough ${equipment} for everyone, and lets each member pay for themselves. Please don't pay for others.`,
      operatorHolder, a.take_operator ? b("wsk-gs-sm", "I'll do it", () => act("check_with_operator")) : null);
    if (page.kind === "expedition") {
      role("Guide booked", "Reported by the organiser.", el("span", "wsk-gp-who", ro.guide_booked ? "Yes" : "No"),
        a.guide_booked ? b("wsk-gs-sm", "Mark as booked", () => act("guide_booked")) : null);
    }
    inner.appendChild(roles);

    // members
    const people = el("div", "wsk-gs-box");
    people.appendChild(el("h3", null, ["formed", "needs_lead", "completed"].includes(page.status) ? "Going" : "Members"));
    const removable = new Set((a.remove || []).map((x) => x.member));
    for (const m of page.members || []) {
      const row = el("div", "wsk-gp-row");
      const nm = el("span", "nm", m.name);
      if (m.organiser) nm.appendChild(el("span", "wsk-gp-tag", "Organiser"));
      if (m.lead) nm.appendChild(el("span", "wsk-gp-tag", "Lead"));
      if (m.sweep) nm.appendChild(el("span", "wsk-gp-tag", "Sweep"));
      if (m.checks_with_operator) nm.appendChild(el("span", "wsk-gp-tag", "Checks with operator"));
      if (m.level) nm.appendChild(el("small", null, m.level));
      row.appendChild(nm);
      if (m.member && removable.has(m.member)) {
        const rm = b("wsk-gp-link wsk-gp-danger", "Remove", () => act("remove", { member: m.member }));
        rm.setAttribute("aria-label", `Remove ${m.name}`);
        row.appendChild(rm);
      }
      row.appendChild(el("span", `wsk-gp-state ${m.state}`, STATE_WORDS[m.state] || ""));
      if (m.ref && page.can_report) {
        const dots = b(`wsk-gp-dots${menuFor === m.ref ? " on" : ""}`, "\u22ef", () => { menuFor = menuFor === m.ref ? null : m.ref; draw(); });
        dots.setAttribute("aria-label", `More for ${m.name}`);
        dots.setAttribute("aria-expanded", String(menuFor === m.ref));
        row.appendChild(dots);
      }
      people.appendChild(row);
      if (m.ref && menuFor === m.ref) {
        const menu = el("div", "wsk-gp-menu");
        menu.appendChild(b(null, `Report ${m.name}`, () => { menuFor = null; draw(); openReport(m); }));
        menu.appendChild(b("red", `Block ${m.name}`, () => { menuFor = null; draw(); openBlock(m); }));
        people.appendChild(menu);
      }
    }
    const t = page.totals;
    if (t) {
      people.appendChild(el("span", "wsk-gs-lab", "The group"));
      if (t.up_for_food) {
        const f = el("p", "wsk-gs-note");
        f.appendChild(el("b", null, `${t.up_for_food} up for food after`));
        f.appendChild(el("span", null, " \u00b7 sort it out together on the day"));
        people.appendChild(f);
      }
      const grid = el("div", "wsk-gp-tot");
      for (const [k, v] of totalsLines(t)) { grid.appendChild(el("span", null, k)); grid.appendChild(el("span", null, v)); }
      people.appendChild(grid);
    }
    inner.appendChild(people);

    // the organiser's tools
    const org = "reschedule" in a;
    if (org && (a.close || a.reopen || a.reschedule || a.cancel)) {
      const tools = el("div", "wsk-gs-box");
      tools.appendChild(el("h3", null, "Organiser"));
      if (a.close) tools.appendChild(b("wsk-gs-copy", "Close to new people", () => act("close")));
      if (a.reopen) tools.appendChild(b("wsk-gs-copy", "Open to new people again", () => act("reopen")));
      if (a.reschedule) {
        if (!moving) tools.appendChild(b("wsk-gs-copy", "Change the time", () => { moving = { day: page.start.slice(0, 10), start: page.start }; draw(); }));
        else {
          tools.appendChild(el("span", "wsk-gs-lab", "New day and time"));
          const days = el("select");
          days.setAttribute("aria-label", "Day");
          for (let i = 0; i < 8; i++) {
            const iso = addHours(`${nowIso.slice(0, 10)}T00:00:00`, 24 * i).slice(0, 10);
            const o = el("option", null, dayTitle(iso));
            o.value = iso;
            if (iso === moving.day) o.selected = true;
            days.appendChild(o);
          }
          days.addEventListener("change", () => { moving.day = days.value; draw(); });
          tools.appendChild(days);
          const times = startTimes(moving.day, nowIso);
          const sel = el("select");
          sel.setAttribute("aria-label", "Start time");
          sel.style.marginTop = "8px";
          for (const x of times) {
            const o = el("option", null, x.label);
            o.value = x.iso;
            if (x.iso === moving.start) o.selected = true;
            sel.appendChild(o);
          }
          if (!times.some((x) => x.iso === moving.start)) moving.start = (times[0] || {}).iso || null;
          sel.addEventListener("change", () => { moving.start = sel.value; });
          tools.appendChild(sel);
          tools.appendChild(el("p", "wsk-gs-note", "The group gets a new code. Members see the new time on the group's page, and \"Are you going?\" comes a day before the new time."));
          const pair = el("div", "wsk-gp-pair");
          const go = b("wsk-gs-go", "Move the group", () => moving.start && act("reschedule", { start: moving.start }));
          go.disabled = !moving.start;
          pair.appendChild(go);
          pair.appendChild(b("wsk-gp-out", "Keep it", () => { moving = null; draw(); }));
          tools.appendChild(pair);
        }
      }
      if (a.cancel) {
        if (!confirmCancel) tools.appendChild(b("wsk-gs-copy wsk-gp-danger", "Cancel the group", () => { confirmCancel = true; draw(); }));
        else {
          tools.appendChild(el("p", "wsk-gs-note", "Cancel it for everyone? This can't be undone."));
          const pair = el("div", "wsk-gp-pair");
          pair.appendChild(b("wsk-gs-go", "Cancel the group", () => act("cancel")));
          pair.appendChild(b("wsk-gp-out", "Keep it", () => { confirmCancel = false; draw(); }));
          tools.appendChild(pair);
        }
      }
      inner.appendChild(tools);
    }

    // past kakis
    if (kakis && kakis.length) {
      const kb = el("div", "wsk-gs-box");
      kb.appendChild(el("h3", null, "Invite someone you've paddled with"));
      for (const k of kakis) {
        const row = el("div", "wsk-gp-row");
        const nm = el("span", "nm", k.name);
        nm.appendChild(el("small", null, [k.spot ? k.spot.replace(/\s*\(.*\)\s*$/, "") : null, k.last ? dayTitle(k.last) : null].filter(Boolean).join(" \u00b7 ")));
        row.appendChild(nm);
        if (k.invited) row.appendChild(el("span", "wsk-gp-done", "Invited"));
        else {
          const inv = b("wsk-gs-sm", "Invite", () => inviteKaki(k));
          inv.setAttribute("aria-label", `Invite ${k.name}`);
          row.appendChild(inv);
        }
        kb.appendChild(row);
      }
      kb.appendChild(el("p", "wsk-gs-note", page.visibility === "invite_only" && page.invite_needs_approval
        ? "They get an email. The organiser approves people you invite."
        : "They get an email, and joining is up to them."));
      inner.appendChild(kb);
    }

    // share, and leaving
    function routeInfo() {
      const route = (ctx.routes || []).find((r) => r.slug === page.route);
      return route ? { name: route.name, level: page.level_name } : null;
    }
    function invitation(link, asks) {
      return shareText(page, { link, spot: ctx.spotName(page.spot), asks, needs: ctx.needsFor ? ctx.needsFor(page.spot) : null, organiser: page.members && page.members.some((m) => m.you && m.organiser),
        route: routeInfo() });
    }
    const story = (link) => storyButton(el, storyContent(page, { spot: ctx.spotName(page.spot), route: routeInfo(), needs: ctx.needsFor ? ctx.needsFor(page.spot) : null }), link, { doc });
    if (page.invite_token) {
      const link = h.link(page.code, page.invite_token);
      const inv = el("div", "wsk-gs-box");
      inv.appendChild(el("h3", null, "Invite someone"));
      inv.appendChild(el("p", "wsk-gs-note", page.invite_needs_approval
        ? `This group is invite only. People who open your link ask to join, and ${page.started_by || "the organiser"} (the organiser) approves each one.`
        : "People who open your link join straight away."));
      inv.appendChild(el("p", "wsk-gp-linkbox", link));
      inv.appendChild(shareButtons(el, invitation(link, !!page.invite_needs_approval)));
      inv.appendChild(story(link));
      inv.appendChild(el("p", "wsk-gs-note", "Your link stops working once the first person says I'm going."));
      inner.appendChild(inv);
    } else if (page.visibility !== "invite_only" && ["gathering", "confirming"].includes(page.status) && !page.locked) {
      const box = el("div", "wsk-gs-box");
      box.appendChild(el("h3", null, "Invite people"));
      box.appendChild(el("p", "wsk-gs-note", "The invitation has the day, the link and how to join."));
      box.appendChild(shareButtons(el, invitation(h.link(page.code), false)));
      box.appendChild(story(h.link(page.code)));
      inner.appendChild(box);
    }
    const foot = el("div", "wsk-gp-foot");
    if (a.leave && page.you !== "going") foot.appendChild(b("wsk-gp-link", "Leave this group", () => act("leave")));
    else if (a.out && page.you === "going") foot.appendChild(b("wsk-gp-link", "I can't make it", () => act("out")));
    if (page.can_report) foot.appendChild(b("wsk-gp-link", "Report this group", () => openReport(null)));
    if (foot.children && foot.children.length) inner.appendChild(foot);
    ui.show(d);
  }

  // ---------- Report and Block ----------
  function openReport(m, preset = "") {
    const f = { reason: null, note: preset, block: !!m };
    let problem = "", done = false, sending = false;
    const who = m ? m.name : "this group";
    function drawReport() {
      const { d, inner, el } = ui.sheet(doc, "wsk-report", done ? "Thanks for telling us" : `Report ${who}`,
        done ? null : `Only WaterSports Kaki sees this.${m ? ` ${m.name} isn't told.` : ""}`);
      if (done) {
        inner.appendChild(el("div", "wsk-gs-box", `We read every report and may email you to ask more.${m ? ` ${m.name} isn't told who reported.` : ""}`
          + (f.block && m ? ` ${m.name} is blocked.` : "")));
        inner.appendChild(ui.button(el, "wsk-gs-go", "Done", () => d.close()));
        inner.appendChild(el("div", "wsk-gp-sos", SOS));
        ui.show(d);
        return;
      }
      const box = el("div", "wsk-gs-box");
      box.appendChild(el("span", "wsk-gs-lab", "What happened?"));
      for (const [k, label] of REPORT_REASONS) {
        const opt = el("label", "wsk-gp-opt");
        const r = el("input");
        r.type = "radio";
        r.name = "wsk-report-reason";
        r.checked = f.reason === k;
        r.addEventListener("change", () => { f.reason = k; problem = ""; });
        opt.appendChild(r);
        opt.appendChild(el("span", null, label));
        box.appendChild(opt);
      }
      const nl = el("label", "wsk-gs-lab", "Tell us more (optional)");
      nl.htmlFor = "wsk-report-note";
      box.appendChild(nl);
      const note = el("textarea", "wsk-gp-input");
      note.id = "wsk-report-note";
      note.maxLength = 1000;
      note.rows = 4;
      note.placeholder = "What happened, and when\u2026";
      note.value = f.note;
      note.addEventListener("input", () => { f.note = note.value; });
      box.appendChild(note);
      if (m) box.appendChild(ui.tick(el, f.block, `Also block ${m.name}`, "You won't see each other's groups. Nobody is told.", (v) => { f.block = v; }));
      const go = ui.button(el, "wsk-gs-go", "Send report", send);
      go.disabled = sending;
      go.style.marginTop = "12px";
      box.appendChild(go);
      if (problem) {
        const e = el("p", "wsk-gs-err", problem);
        e.setAttribute("role", "alert");
        box.appendChild(e);
      }
      inner.appendChild(box);
      inner.appendChild(el("div", "wsk-gp-sos", SOS));
      ui.show(d);
    }
    async function send() {
      if (!f.reason) { problem = "Choose what happened."; return drawReport(); }
      sending = true;
      drawReport();
      const body = { reason: f.reason, note: f.note.trim() || null, block: !!(m && f.block) };
      if (m) body.member = m.ref;
      const r = await h.api("POST", `/api/groups/${encodeURIComponent(page.code)}/report`, body);
      sending = false;
      if (!r.ok) { problem = problemText(r); return drawReport(); }
      done = true;
      if (m && r.json && r.json.blocked) blockedName = m.name;
      drawReport();
      h.onChanged && h.onChanged("report", page);
      draw();
    }
    drawReport();
  }

  function openBlock(m) {
    let problem = "";
    function drawBlock() {
      const { d, inner, el } = ui.sheet(doc, "wsk-block", `Block ${m.name}?`);
      const box = el("div", "wsk-gs-box");
      box.appendChild(el("p", "wsk-gs-note", "From now on:"));
      for (const line of ["You can't join each other's groups, or see them in lists.", "Open to emails leave out their groups.",
        "Nobody is told. Groups you're both already in stay as they are."]) box.appendChild(el("p", "wsk-gs-note", `\u2022 ${line}`));
      const pair = el("div", "wsk-gp-pair");
      pair.appendChild(ui.button(el, "wsk-gs-go", "Block", async () => {
        const r = await h.api("POST", `/api/groups/${encodeURIComponent(page.code)}/block`, { member: m.ref });
        if (!r.ok) { problem = problemText(r); return drawBlock(); }
        blockedName = m.name;
        d.close();
        h.onChanged && h.onChanged("block", page);
        draw();
      }));
      pair.appendChild(ui.button(el, "wsk-gp-out", "Cancel", () => d.close()));
      box.appendChild(pair);
      if (problem) box.appendChild(el("p", "wsk-gs-err", problem));
      inner.appendChild(box);
      ui.show(d);
    }
    drawBlock();
  }

  draw();
  load();
  return { reload: load };
}

function levelLabel(levels, key) { const l = (levels || []).find((x) => x.key === key); return l ? l.label : key; }

async function copyText(t) {
  try { await globalThis.navigator.clipboard.writeText(t); return true; } catch { return false; }
}

// ---------- Account › My details ----------
const GENDER_NOTE = "Choose Female to see and join women-only groups. Leave it blank if you'd rather not say.";
const WHO_SEES = "Never next to your name. Members of a group you join see the group's totals, like \"2 female, 1 male, "
  + "1 not specified\". In a group of two, the other person can tell your answer from the totals.";

/** Checks a year of birth before sending: "", or the problem. */
export function yearProblem(raw, thisYear) {
  const v = String(raw || "").trim();
  if (!v) return "";
  if (!/^\d{4}$/.test(v)) return "Type the year as four digits, like 1992.";
  const y = Number(v);
  if (y > thisYear - 18 || y < thisYear - 100) return "That year of birth isn't possible for an adult account.";
  return "";
}

/** h: api, onSaved(details). */
export function openMyDetails(h, { doc = globalThis.document, thisYear = new Date().getFullYear() } = {}) {
  css(doc);
  const f = { year: "", gender: null };
  let msg = "", err = false, loaded = false;
  h.api("GET", "/api/me/details").then((r) => {
    if (r.ok && r.json) { f.year = r.json.birth_year ? String(r.json.birth_year) : ""; f.gender = r.json.gender || null; }
    loaded = true;
    draw();
  });
  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-my-details", "My details", "Both are optional. Change or clear them any time.");
    if (!loaded) { inner.appendChild(el("p", "wsk-gs-note", "Loading\u2026")); ui.show(d); return; }
    const box = el("div", "wsk-gs-box");
    const yl = el("label", "wsk-gs-lab", "Year of birth");
    yl.htmlFor = "wsk-md-year";
    box.appendChild(yl);
    const y = el("input", "wsk-gp-input");
    y.id = "wsk-md-year";
    y.inputMode = "numeric";
    y.maxLength = 4;
    y.placeholder = "e.g. 1992";
    y.value = f.year;
    y.addEventListener("input", () => { f.year = y.value; });
    box.appendChild(y);
    box.appendChild(el("p", "wsk-gs-note", "Members of your groups see age bands only, like \"30s: 2\"."));
    box.appendChild(el("span", "wsk-gs-lab", "Gender"));
    const chips = el("div", "wsk-gs-chips");
    for (const [k, label] of [["woman", "Female"], ["man", "Male"]]) {
      const on = f.gender === k;
      const c = ui.button(el, `wsk-gs-chip${on ? " on" : ""}`, label, () => { f.gender = on ? null : k; msg = ""; draw(); });
      c.setAttribute("aria-pressed", String(on));
      chips.appendChild(c);
    }
    box.appendChild(chips);
    box.appendChild(el("p", "wsk-gs-note", GENDER_NOTE));
    box.appendChild(el("p", "wsk-gs-note", "Please only choose Female if it's true for you. It keeps women-only groups feeling safe for everyone in them."));
    inner.appendChild(box);
    const who = el("div", "wsk-gs-box info");
    who.appendChild(el("b", null, "Who sees this. "));
    who.appendChild(el("span", null, WHO_SEES));
    inner.appendChild(who);
    inner.appendChild(ui.button(el, "wsk-gs-go", "Save", save));
    if (msg) {
      const p = el("p", err ? "wsk-gs-err" : "wsk-gs-note", msg);
      p.setAttribute("role", err ? "alert" : "status");
      inner.appendChild(p);
    }
    ui.show(d);
  }
  async function save() {
    const problem = yearProblem(f.year, thisYear);
    if (problem) { msg = problem; err = true; return draw(); }
    const r = await h.api("PUT", "/api/me/details", { birth_year: f.year.trim() ? Number(f.year) : null, gender: f.gender });
    err = !r.ok;
    msg = r.ok ? "Saved." : problemText(r);
    draw();
    if (r.ok && h.onSaved) h.onSaved(r.json);
  }
  draw();
}

// ---------- Account › Open to ----------
const DAY_WORDS = { weekends: "Weekends", weekdays: "Weekdays", any: "Any day" };
/** "Weekends · morning and afternoon", "Any day · morning · paused". */
export function openToLine(o) {
  const parts = (o.parts || []).map((p) => (p === "am" ? "morning" : "afternoon")).join(" and ");
  return [DAY_WORDS[o.days] || o.days, parts, o.active ? null : "paused"].filter(Boolean).join(" \u00b7 ");
}

/** h: api, sportName(slug), spotName(slug). */
export function openOpenToList(h, { doc = globalThis.document } = {}) {
  css(doc);
  let list = null, msg = "";
  const load = () => h.api("GET", "/api/me/open-to").then((r) => { list = r.ok && r.json ? r.json.open_to : []; msg = r.ok ? "" : problemText(r); draw(); });
  async function change(method, path, body) {
    const r = await h.api(method, path, body);
    if (r.ok && r.json) { list = r.json.open_to; msg = ""; } else msg = problemText(r);
    draw();
  }
  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-open-to-list", "Open to", "One email a day, at 6pm, only on days a new group fits.");
    if (list === null) { inner.appendChild(el("p", "wsk-gs-note", "Loading\u2026")); ui.show(d); return; }
    const box = el("div", "wsk-gs-box");
    if (!list.length) box.appendChild(el("p", "wsk-gs-note", "Nothing yet. On a conditions page, under Plan ahead, choose \"I'm open to any…\"."));
    for (const o of list) {
      const row = el("div", "wsk-gp-row");
      const nm = el("span", "nm", `${h.sportName(o.sport)} \u00b7 ${h.spotName(o.spot)}`);
      nm.appendChild(el("small", null, openToLine(o)));
      row.appendChild(nm);
      const rm = ui.button(el, "wsk-gp-link", "Remove", () => change("DELETE", `/api/me/open-to/${encodeURIComponent(o.id)}`));
      rm.setAttribute("aria-label", `Remove ${h.spotName(o.spot)}`);
      row.appendChild(rm);
      const sw = el("input", "wsk-gp-switch");
      sw.type = "checkbox";
      sw.checked = !!o.active;
      sw.setAttribute("aria-label", o.active ? "On: tap to pause" : "Paused: tap to turn on");
      sw.addEventListener("change", () => change("PATCH", `/api/me/open-to/${encodeURIComponent(o.id)}`, { active: sw.checked }));
      row.appendChild(sw);
      box.appendChild(row);
    }
    inner.appendChild(box);
    if (msg) {
      const p = el("p", "wsk-gs-err", msg);
      p.setAttribute("role", "alert");
      inner.appendChild(p);
    }
    ui.show(d);
  }
  draw();
  load();
}


// ---------- Account › Blocked people ----------
/** h: api. */
export function openBlockedList(h, { doc = globalThis.document } = {}) {
  css(doc);
  let list = null, msg = "";
  h.api("GET", "/api/me/blocks").then((r) => { list = r.ok && r.json ? r.json.blocks : []; msg = r.ok ? "" : problemText(r); draw(); });
  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-blocked", "Blocked people", "You can't join each other's groups or see them in lists. Nobody is told.");
    if (list === null) { inner.appendChild(el("p", "wsk-gs-note", "Loading\u2026")); ui.show(d); return; }
    const box = el("div", "wsk-gs-box");
    if (!list.length) box.appendChild(el("p", "wsk-gs-note", "Nobody. Block someone from the \u22ef next to their name on a group's page."));
    for (const x of list) {
      const row = el("div", "wsk-gp-row");
      const nm = el("span", "nm", x.name);
      if (x.since) nm.appendChild(el("small", null, `since ${dayTitle(x.since.slice(0, 10))}`));
      row.appendChild(nm);
      const un = ui.button(el, "wsk-gp-link", "Unblock", async () => {
        const r = await h.api("DELETE", `/api/me/blocks/${encodeURIComponent(x.ref)}`);
        if (r.ok && r.json) { list = r.json.blocks; msg = ""; } else msg = problemText(r);
        draw();
      });
      un.setAttribute("aria-label", `Unblock ${x.name}`);
      row.appendChild(un);
      box.appendChild(row);
    }
    if (list.length) box.appendChild(el("p", "wsk-gs-note", "Unblocking doesn't tell them either."));
    inner.appendChild(box);
    if (msg) inner.appendChild(el("p", "wsk-gs-err", msg));
    ui.show(d);
  }
  draw();
}


// ---------- Account › My kakis ----------
/** h: api. People who checked in with you at a group that went ahead; Remove takes you off each other's lists. */
export function openKakisList(h, { doc = globalThis.document } = {}) {
  css(doc);
  let list = null, msg = "";
  h.api("GET", "/api/me/kakis").then((r) => { list = r.ok && r.json ? r.json.kakis : []; msg = r.ok ? "" : problemText(r); draw(); });
  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-kakis", "My kakis", "People who checked in with you at a group that went ahead.");
    if (list === null) { inner.appendChild(el("p", "wsk-gs-note", "Loading\u2026")); ui.show(d); return; }
    const box = el("div", "wsk-gs-box");
    if (!list.length) box.appendChild(el("p", "wsk-gs-note", "Nobody yet. Check in with I'm here at your next group, and the others who check in become your kakis."));
    for (const k of list) {
      const row = el("div", "wsk-gp-row");
      const nm = el("span", "nm", k.name);
      nm.appendChild(el("small", null, `${k.times === 1 ? "once" : `${k.times} times`}${k.last ? ` \u00b7 last ${dayTitle(k.last)}` : ""}`));
      row.appendChild(nm);
      const rm = ui.button(el, "wsk-gp-link", "Remove", async () => {
        const r = await h.api("DELETE", `/api/me/kakis/${encodeURIComponent(k.ref)}`);
        if (r.ok && r.json) { list = r.json.kakis; msg = ""; } else msg = problemText(r);
        draw();
      });
      rm.setAttribute("aria-label", `Remove ${k.name}`);
      row.appendChild(rm);
      box.appendChild(row);
    }
    if (list.length) box.appendChild(el("p", "wsk-gs-note", "Remove takes you off each other's lists, both ways. Nobody is told. To stop seeing their groups too, use Block."));
    inner.appendChild(box);
    if (msg) inner.appendChild(el("p", "wsk-gs-err", msg));
    ui.show(d);
  }
  draw();
}

// ---------- before signing in: a shared link's preview ----------
/** The four steps under "What to expect", with this group's own times. Pure. */
export function expectSteps(p) {
  return [
    ["Now", "Join and answer one question."],
    ["Before the day", "A member checks with the operator and posts the day plan: which operator, where and when to meet."],
    [`${shortWhen(p.confirm_opens)} \u2013 ${shortWhen(p.cutoff)}`, "See the plan and tap I'm going."],
    ["On the day", "Meet at the time shown. Rent and pay the operator yourself."],
  ];
}

/** How to leave an app's own browser, where Google sign-in doesn't work. {title, steps, chrome} for this phone. */
export function leaveAppWords(inApp) {
  if (!inApp) return null;
  if (inApp.os === "android") {
    return { title: "Open in Chrome to join", lead: `${inApp.app}'s browser can't sign in with Google.`, chrome: true,
      steps: ["If nothing happens, tap \u22ee at the top right, then Open in Chrome."] };
  }
  return { title: "Open in your browser to join", lead: `${inApp.app}'s browser can't sign in with Google. It takes two taps:`, chrome: false,
    steps: ["Tap \u22ef at the top right.", "Tap Open in external browser (or Open in Safari). Your group will be there."] };
}

/**
 * A group's link opened before signing in. ctx: {code, sportName, spotName(slug), routes, href, aboutUrl, ua}
 * h: api (works signed out), onSignIn()
 */
export function openGroupPreview(ctx, h, { doc = globalThis.document } = {}) {
  css(doc);
  let page = null;
  const inApp = inAppBrowser(ctx.ua);

  async function load() {
    const r = await h.api("GET", `/api/groups/${encodeURIComponent(ctx.code)}/preview`);
    page = r.ok && r.json ? r.json : { code: ctx.code, available: false, problem: r.status === 404 ? null : problemText(r) };
    draw();
  }

  function joinPart(inner, el, b) {
    const words = leaveAppWords(inApp);
    if (words) {
      const box = el("div", "wsk-gs-box");
      box.appendChild(el("h3", null, words.title));
      box.appendChild(el("p", "wsk-gs-note", words.lead));
      if (words.chrome) {
        const a = el("a", "wsk-gs-go wsk-gp-out-btn", "Open in Chrome");
        a.href = chromeIntent(ctx.href) || ctx.href;
        box.appendChild(a);
        box.appendChild(el("p", "wsk-gs-note", words.steps[0]));
      } else {
        const ol = el("ol", "wsk-gp-steps");
        words.steps.forEach((t, i) => { const li = el("li"); li.appendChild(el("span", "wsk-gp-num", String(i + 1))); li.appendChild(el("span", null, t)); ol.appendChild(li); });
        box.appendChild(ol);
      }
      const copy = b("wsk-gp-out", "Copy the link instead", async () => { copy.textContent = (await copyText(ctx.href)) ? "Copied: paste it in your browser" : ctx.href; });
      copy.style.width = "100%";
      copy.style.marginTop = "10px";
      box.appendChild(copy);
      inner.appendChild(box);
      return;
    }
    const go = b("wsk-gs-go wsk-gp-g", null, () => h.onSignIn());
    go.appendChild(el("span", "wsk-gp-gdot"));
    go.appendChild(el("span", null, "Sign in with Google to join"));
    inner.appendChild(go);
  }

  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-group-page", page && page.invite_only ? "You're invited" : "Group");
    const b = (cls, text, fn) => ui.button(el, cls, text, fn);
    if (!page) { inner.appendChild(el("p", "wsk-gs-note", "Loading the group\u2026")); ui.show(d); return; }
    if (page.invite_only) {
      inner.appendChild(el("div", "wsk-gs-box", "This group is invite only. Sign in to see it: its details are only shown to people invited."));
      joinPart(inner, el, b);
      ui.show(d);
      return;
    }
    if (page.available === false) {
      inner.appendChild(el("div", "wsk-gs-box", page.problem || "This group isn't available. If someone shared it with you, ask them for its link."));
      ui.show(d);
      return;
    }
    const head = el("div", "wsk-gs-box");
    const top = el("div", "wsk-gp-top");
    top.appendChild(el("span", `wsk-gp-st ${page.status}`, STATUS_LABELS[page.status] || page.status));
    if (page.women_only) top.appendChild(el("span", "wsk-gr-wo", "WOMEN ONLY"));
    top.appendChild(el("span", "wsk-gp-code", page.code));
    head.appendChild(top);
    head.appendChild(el("p", "wsk-gs-note", "You're invited to a group"));
    head.appendChild(el("p", "wsk-gp-when", `${dayTitle(page.start)} \u00b7 ${rangeText(page.start, page.end)}`));
    head.appendChild(el("p", "wsk-gs-note", whatLine(page, { sportName: ctx.sportName, spotName: ctx.spotName(page.spot), routes: ctx.routes })));
    head.appendChild(el("p", "wsk-gs-note", countLine(page)));
    inner.appendChild(head);

    if (!page.open_to_new) {
      inner.appendChild(el("div", "wsk-gs-box info", page.status === "gathering" || page.status === "confirming"
        ? "This group isn't open to new people any more. Other groups are on the app's Plan ahead."
        : "This group isn't open to new people. Other groups are on the app's Plan ahead."));
      ui.show(d);
      return;
    }
    const exp = el("div", "wsk-gs-box");
    exp.appendChild(el("h3", null, "What to expect"));
    const ol = el("ol", "wsk-gp-steps");
    expectSteps(page).forEach(([when, what], i) => {
      const li = el("li");
      li.appendChild(el("span", "wsk-gp-num", String(i + 1)));
      const tx = el("span");
      tx.appendChild(el("b", null, when));
      tx.appendChild(el("span", null, ` \u00b7 ${what}`));
      li.appendChild(tx);
      ol.appendChild(li);
    });
    exp.appendChild(ol);
    exp.appendChild(el("div", "wsk-gs-box info", "Once you join, you can chat with the group. More details are shared when the group is confirmed."));
    inner.appendChild(exp);
    const rent = page.kind !== "expedition" && ctx.rentalFor ? ctx.rentalFor(page.spot) : "";
    if (rent) inner.appendChild(el("p", "wsk-gs-warn", rent));
    if (page.women_only) inner.appendChild(el("p", "wsk-gs-note", "Women only: to join, you'll set your gender to Female in My details."));
    joinPart(inner, el, b);
    inner.appendChild(el("p", "wsk-gp-lock", "\ud83d\udd12 Who's going stays private until you join. People in your groups see your display name, never your email. You can leave any time."));
    if (ctx.aboutUrl) {
      const a = el("a", "wsk-gp-link", "What is WaterSports Kaki?");
      a.href = ctx.aboutUrl;
      a.target = "_blank";
      a.rel = "noopener";
      const p = el("p", "wsk-gs-note");
      p.appendChild(a);
      inner.appendChild(p);
    }
    ui.show(d);
  }

  draw();
  load();
  return { reload: load };
}
