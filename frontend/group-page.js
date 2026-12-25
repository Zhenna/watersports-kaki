// Groups (Phase 2A), part B: a group's own page, and Account's My details and Open to.
// What a page shows comes from GET /api/groups/{code}: outsiders get the public details or Not available, members
// get the members, roles, totals and the actions the rules allow right now. Every button is an action the server
// listed; a refusal comes back as a sentence and is shown as it is.
//
// Everything is set with textContent, never innerHTML.

import { STATUS_LABELS, addHours, dayTitle, problemText, rangeText, shortWhen, startTimes, timeText, ui, waLink } from "./groups.js";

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
.wsk-gs .wsk-gp-switch{appearance:none;-webkit-appearance:none;width:46px;height:28px;margin:0;border-radius:999px;background:#c5d3e8;position:relative;flex:none;cursor:pointer;transition:background .15s}
.wsk-gs .wsk-gp-switch::before{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.2);transition:left .15s}
.wsk-gs .wsk-gp-switch:checked{background:#1565c0}
.wsk-gs .wsk-gp-switch:checked::before{left:21px}
.wsk-gs .wsk-gp-switch:focus-visible{outline:3px solid #2a6fdb;outline-offset:2px}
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
  let page = null, error = "", confirmCancel = false, moving = null, busy = false;

  async function load() {
    const q = ctx.token ? `?t=${encodeURIComponent(ctx.token)}` : "";
    const r = await h.api("GET", `/api/groups/${encodeURIComponent(ctx.code)}${q}`);
    if (!r.ok || !r.json) { page = { code: ctx.code, available: false, problem: r.status === 404 ? null : problemText(r) }; }
    else page = r.json;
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

  function draw() {
    const { d, inner, el } = ui.sheet(doc, "wsk-group-page", !page ? "Group" : page.available === false ? "Not available" : page.member ? "Your group" : page.request ? "Your request" : "Group");
    if (!d.dataset.wired) {
      d.dataset.wired = "1";
      d.addEventListener("close", () => h.onClose && h.onClose());
    }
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
        ask.appendChild(el("p", "wsk-gs-note", "If that changes, tell the group with I can't make it."));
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
    role("Check with the operator", page.operator_check || `Before the day, checks the operator is open, has enough ${equipment} for everyone, and lets each member pay for themselves. Please don't pay for others.`,
      holder(ro.operator, "operator"), a.take_operator ? b("wsk-gs-sm", "I'll do it", () => act("check_with_operator")) : null);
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
      people.appendChild(row);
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

    // share, and leaving
    if (page.invite_token) {
      const link = h.link(page.code, page.invite_token);
      const inv = el("div", "wsk-gs-box");
      inv.appendChild(el("h3", null, "Invite someone"));
      inv.appendChild(el("p", "wsk-gs-note", page.invite_needs_approval
        ? `This group is invite only. People who open your link ask to join, and ${page.started_by || "the organiser"} (the organiser) approves each one.`
        : "People who open your link join straight away."));
      inv.appendChild(el("p", "wsk-gp-linkbox", link));
      const pair = el("div", "wsk-gp-pair");
      const cp = b("wsk-gs-go", "Copy my link", async () => { cp.textContent = (await copyText(link)) ? "Copied" : "Copy my link"; });
      pair.appendChild(cp);
      const wa = el("a", "wsk-gp-out", "WhatsApp");
      wa.href = waLink(`Join my kayak group on WaterSports Kaki, ${dayTitle(page.start)} ${timeText(page.start)}: ${link}`);
      wa.target = "_blank";
      wa.rel = "noopener";
      wa.style.textAlign = "center";
      wa.style.textDecoration = "none";
      pair.appendChild(wa);
      inv.appendChild(pair);
      inv.appendChild(el("p", "wsk-gs-note", "Your link stops working once the first person says I'm going."));
      inner.appendChild(inv);
    } else if (page.visibility !== "invite_only" && ["gathering", "confirming"].includes(page.status) && !page.locked) {
      const share = b("wsk-gs-copy", "Share the code and link", async () => {
        const ok = await copyText(`${page.code} \u00b7 ${h.link(page.code)}`);
        share.textContent = ok ? "Copied" : h.link(page.code);
      });
      inner.appendChild(share);
    }
    const foot = el("div", "wsk-gp-foot");
    if (a.leave && page.you !== "going") foot.appendChild(b("wsk-gp-link", "Leave this group", () => act("leave")));
    else if (a.out && page.you === "going") foot.appendChild(b("wsk-gp-link", "I can't make it", () => act("out")));
    if (foot.children && foot.children.length) inner.appendChild(foot);
    ui.show(d);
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
