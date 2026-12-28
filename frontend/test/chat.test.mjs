import test from "node:test";
import assert from "node:assert/strict";
import { ALBUM_HINT, closesLine, linkParts, makeChat, reminderLine, stamp } from "../chat.js";

function node(tag) {
  const n = { tag, children: [], attrs: {}, listeners: {}, style: {}, className: "", _t: "", hidden: false, value: "", disabled: false };
  Object.defineProperty(n, "textContent", { get: () => n._t + n.children.map((c) => c.textContent).join(""), set: (v) => { n._t = v ?? ""; n.children = []; } });
  n.setAttribute = (k, v) => { n.attrs[k] = String(v); };
  n.appendChild = (c) => { n.children.push(c); return c; };
  n.replaceChildren = (...cs) => { n.children = [...cs]; };
  n.addEventListener = (t, f) => { (n.listeners[t] ||= []).push(f); };
  n.fire = (t, e = {}) => (n.listeners[t] || []).forEach((f) => f(e));
  n.click = () => n.fire("click", { stopPropagation() {} });
  return n;
}
const find = (n, pred, out = []) => { if (pred(n)) out.push(n); n.children.forEach((c) => find(c, pred, out)); return out; };
const doc = () => { const head = node("head"); return { head, createElement: node, createTextNode: (t) => { const x = node("#text"); x.textContent = t; return x; }, getElementById: (id) => find(head, (x) => x.id === id)[0] || null }; };
const tick = () => new Promise((r) => setTimeout(r, 0));

test("links can be tapped, and nothing else becomes HTML", () => {
  assert.deepEqual(linkParts("Photos here https://photos.app.goo.gl/AbC1. Enjoy"), [{ text: "Photos here " }, { link: "https://photos.app.goo.gl/AbC1" }, { text: ". Enjoy" }]);
  assert.deepEqual(linkParts("<b>hi</b> javascript:alert(1)"), [{ text: "<b>hi</b> javascript:alert(1)" }]);
  assert.deepEqual(linkParts(""), []);
});

test("the words: times, the closing date, the day-before reminder, the album hint", () => {
  assert.equal(stamp("2027-01-02T01:12:00+00:00"), "Sat 9:12am");
  assert.equal(closesLine("2027-01-10T12:00:00"), "Only members see this. Open until Sun 10 Jan, then deleted.");
  assert.equal(reminderLine("2027-01-10T12:00:00"), "\u23f3 This chat is deleted tomorrow (Sun 10 Jan). Copy any messages or album links you want to keep.");
  assert.match(ALBUM_HINT, /Got photos\? Share an album link \(Google Photos or iCloud\) so everyone can save them\./);
});

const MSGS = [
  { id: 1, kind: "system", body: "Mei T. joined", at: "2027-01-02T01:00:00+00:00" },
  { id: 2, kind: "text", body: "Parking at Carpark E?", who: "Mei T.", mine: false, ref: "r1", at: "2027-01-02T01:12:00+00:00" },
  { id: 3, kind: "text", body: "Yes 🙂", who: "You", mine: true, ref: null, at: "2027-01-02T01:20:00+00:00" },
];

test("the chat: messages, new count, sending, and the message menu", async () => {
  const d = doc(), calls = [];
  const reports = [], blocks = [], copies = [];
  const api = async (m, path, body) => {
    calls.push([m, path, body]);
    if (m === "GET") return { ok: true, json: { messages: path.endsWith("after=0") ? MSGS : [], new: 2, closes: "2027-01-10T12:00:00", remind: false, started: false } };
    return { ok: true, json: { messages: [{ id: 4, kind: "text", body: body.body, who: "You", mine: true, ref: null, at: "2027-01-02T02:00:00+00:00" }], new: 0, closes: "2027-01-10T12:00:00", remind: true, started: true } };
  };
  const c = makeChat({ code: "KAYAK-0103-1000-JBR" }, { api, onReport: (m) => reports.push(m.id), onBlock: (m) => blocks.push(m.who), copy: (t) => copies.push(t) }, { doc: d, poll: false });
  c.start();
  await tick(); await tick();
  const t = c.el.textContent;
  assert.match(t, /^Group chat2 newOnly members see this\. Open until Sun 10 Jan, then deleted\./);
  assert.match(t, /Mei T\. joinedMei T\.Parking at Carpark E\?Sat 9:12amYes 🙂Sat 9:20am/);
  assert.equal(calls[0][1], "/api/groups/KAYAK-0103-1000-JBR/chat?after=0");
  // the menu on someone else's message: Copy, Report, Block; on mine: Copy only
  const bubbles = find(c.el, (x) => x.className === "wsk-ch-b");
  bubbles[0].click();
  const labels = find(c.el, (x) => x.tag === "button" && x.className !== "wsk-ch-b" && x.className !== "wsk-ch-go").map((x) => x.textContent);
  assert.deepEqual(labels, ["Copy text", "Report this message", "Block Mei T."]);
  find(c.el, (x) => x.textContent === "Report this message" && x.tag === "button")[0].click();
  assert.deepEqual(reports, [2]);
  find(c.el, (x) => x.className === "wsk-ch-b")[1].click();
  assert.deepEqual(find(c.el, (x) => x.tag === "button" && x.className !== "wsk-ch-b" && x.className !== "wsk-ch-go").map((x) => x.textContent), ["Copy text"]);
  // sending
  const input = find(c.el, (x) => x.tag === "textarea")[0];
  input.value = "  See you at 9:45  ";
  find(c.el, (x) => x.className === "wsk-ch-go")[0].click();
  await tick(); await tick();
  assert.deepEqual(calls.at(-1), ["POST", "/api/groups/KAYAK-0103-1000-JBR/chat?after=3", { body: "See you at 9:45" }]);
  assert.equal(input.value, "");
  assert.match(c.el.textContent, /See you at 9:45/);
  assert.match(c.el.textContent, /This chat is deleted tomorrow \(Sun 10 Jan\)/);
  assert.match(c.el.textContent, /Got photos\?/);
  c.stop();
});

test("not a member, or closed: the reason, and no sending", async () => {
  const d = doc();
  const c = makeChat({ code: "K" }, { api: async () => ({ ok: false, status: 403, json: { detail: "Join the group to chat with it." } }) }, { doc: d, poll: false });
  c.start();
  await tick(); await tick();
  assert.match(c.el.textContent, /Join the group to chat with it\./);
  assert.equal(find(c.el, (x) => x.className === "wsk-ch-go")[0].disabled, true);
});
