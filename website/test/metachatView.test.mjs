// METACHAT DRAWN AND PRESSED (MetaChatView.jsx), on the real components with the server stood in: it opens on nothing, what
// it brings reads down the chat with its buttons under it, a card pressed elsewhere is that card with its outcome, and nothing is read but by his press. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const go = (m) => async (url, body, config) => ({ data: await globalThis.__serve(m, url, body, config), config: { url, method: m }, headers: {} });
    const a = { get: go("get"), post: go("post"), put: go("put"), patch: go("patch"), delete: go("delete"), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
const { JSDOM, VirtualConsole } = await import("jsdom");
const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
  "cancelAnimationFrame", "Event", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "CustomEvent", "localStorage", "sessionStorage"]) {
  try { globalThis[k] = typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
}
globalThis.matchMedia = window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
const sockets = []; globalThis.WebSocket = window.WebSocket = class { constructor() { this.readyState = 1; sockets.push(this); } close() {} send() {} };

const row = (rid, Status = "pending") => ({ ReviewId: rid, TaskId: rid, Kind: "slot", DraftText: "Hi - the agenda is below. Alex", Status, CreatedAt: "2026-12-27 09:00:00",
  Deliver: JSON.stringify({ channel: "email", to: [`p${rid}@northwind.example`], cc: [], subject: `Agenda ${rid}`, slot: `s${rid}` }), After: 1, DraftBy: "agent:agent" });
const d = (rid, title) => ({ id: `rv${rid}`, tid: rid, ref: `TQ-000${rid}`, title, kind: "approval", sort: "email", state: "pending", what: `the email to p${rid}@northwind.example`, rids: [rid], request: null, since: 1798380000 + rid });
const world = { decisions: [], status: {}, lists: {}, reads: [], rev: 0, posts: [] };
// ...the server's table, stood in: what was brought up (`shown`), and what comes next (`queue`)
Object.assign(world, { shown: [], walk: { on: false, focus: null }, queue: null, steps: [] });
const waitsNow = () => { const r = world.shown.find((x) => x.id === world.walk.focus); return !!r && !r.came && (!r.d || world.decisions.some((x) => x.id === r.d.id)); };
const put = (x) => { const r = { id: `s${world.shown.filter((x) => x.role === "shown").length}`, role: "shown", ...x }; world.shown = [...world.shown, r]; world.walk = { ...world.walk, focus: r.id }; };
const walks = ({ do: what, id, said, line_id, ...more }) => { if (said) world.shown = [...world.shown, { id: line_id, role: "user", text: said, at: "2026-12-30 09:00:00" }]; world.steps.push([what, id, ...(Object.keys(more).length ? [more] : [])]); if (world.fails-- > 0) throw no(500, "down"); world.rev += 1; if (what === "settle" && world.refuse) throw no(409, world.refuse); if (what === "did") return { ok: true };
  if (what === "word") { world.shown = world.shown.map((r) => (r.id === id ? { ...r, word: { ...r.word, ...Object.fromEntries(Object.entries(more.word).filter(([t, w]) => !w.was || [w, ...w.was].some((x) => x.is === (r.word?.[t] || r.sweep.find((s) => `${s.tid}` === t)).is)).map(([t, { is, until }]) => [t, { is, until }])) } } : r)); push("task-changed"); return { ok: true }; }
  if (what === "bring") return { ok: true };
  if (what === "show") { put({ d: world.decisions.find((x) => x.id === id) }); return { ok: true }; }
  if (what === "reopen") { world.shown = world.shown.map((r) => (r.id === id ? { ...r, came: { ...r.came, undone: true } } : r)); return { ok: true }; }
  if (what === "begin") world.walk.on = true; if (["move", "settle"].includes(what)) world.shown = world.shown.map((r) => (r.id === id ? { ...r, came: world.came || { did: "kept" } } : r));
  if (["move", "settle"].includes(what)) { world.walk = { ...world.walk, focus: null }; return { ok: true }; }           // ...the next is the page's to ask for
  if (world.queue?.length) put(world.queue.shift()); else world.walk = { ...world.walk, focus: null }; return { ok: true }; };
const fresh = () => Object.assign(world, { shown: [], walk: { on: false, focus: null }, queue: null, steps: [], came: null, fails: 0 });
const no = (status, detail) => Object.assign(new Error(detail), { response: { status, data: { detail } } }), noAnswer = () => { throw new Error("down"); };
globalThis.__serve = (m, url, body, config) => {
  if (m === "post" && url === "/api/metachat/focus") return world.hold && body.do === "word" ? world.hold.then(() => walks(body)) : walks(body);
  if (m !== "get") { world.posts.push([url, body, config]); if (world.answer) return world.answer(url, body); return { ok: true }; }
  if (world.down || world.cardless && /conversation/.test(url)) throw new Error("no answer"); world.reads.push(url);
  if (/^\/api\/metachat\/line\//.test(url)) { if (world.there?.includes(url.split("/").pop())) return {}; throw no(404, "That line never arrived."); }
  if (url === "/api/metachat") { world.since = body?.params?.since; return { elsewhere: world.elsewhere || null, earlier: world.earlier || 0, since: 0, rev: `r${world.rev}`, working: world.working || [], decisions: world.decisions, on_you: world.on_you || 0, inbox: world.inbox || {}, talk: [...(world.talk || []), ...world.shown], walk: { ...world.walk, ready: !!world.queue?.length && (!world.walk.on || !waitsNow()) }, busy: !!world.busy, old: !!world.old }; }
  if (/\/landing$/.test(url)) return { data: world.landing };
  const tid = Number(url.match(/^\/api\/tasks\/(\d+)\/conversation/)?.[1]); if (!tid) return {};
  if (world.lists[tid]) return { rev: `c${tid}.${world.rev}`, n: [world.rev, 1], pending: [], asked: {}, ...world.lists[tid] };
  const st = world.status[tid] || "pending";
  return { rev: `c${tid}.${world.rev}`, n: [world.rev, 1], items: [{ kind: "turn", id: "t:1", started: 1798380000, state: "done", steps: [], cards: [{ id: `r:${tid}`, kind: "card", review: tid, what: "slot", rids: [tid], status: st, stands: true,
    waits: st === "pending", row: row(tid, st), rows: [], view: { id: `rv${tid}`, state: st === "pending" ? "pending" : "withdrawn", waits: st === "pending", lit: st === "pending", presses: [] } }] }], pending: [], asked: {}, asking: null, hold: null, working: false };
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (f) => { for (let i = 0; i < 100; i++) { const v = f(); if (v) return v; await sleep(30); } return f(); };
const push = (kind, more = {}) => { world.rev += 1; for (const s of sockets) s.onmessage?.({ data: JSON.stringify({ type: kind, ...more }) }); };
let P_;
const mount = async () => {
  const { build } = await import("esbuild");
  P_ ||= build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { createRoot } from "react-dom/client"; import MetaChatView from "./src/MetaChatView.jsx";
      export const open = (onOpenTask) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el); r.render(<MetaChatView onOpenTask={onOpenTask} />); return { el, close: () => { r.unmount(); el.remove(); } }; };` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"', "import.meta.env.BASE_URL": '"/"' },
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } })
    .then((out) => { const f = join(mkdtempSync(join(tmpdir(), "tq-metachat-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text); return import(pathToFileURL(f).href); });
  return (await P_).open;
};
const $ = (el, s) => el.querySelector(s), ids = (el) => [...el.querySelectorAll("[data-tq-meta-decision]")].map((e) => e.getAttribute("data-tq-meta-decision"));
const fire = (e, type) => e.dispatchEvent(new window.MouseEvent(type, { bubbles: true }));

// "View all 16 individual chapters" threw three new users into another tab (2027-01-01)
test("a task named in what was said opens here, and at its own page only where it is no longer on his list", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.posts = []; fresh(); put({ news: [], why: "All sixteen are written: [the chapters](#task=7)." }); world.walk.on = true; world.rev += 1;
  const went = [], page = (await mount())((tid) => went.push(tid)), { el } = page; t.after(page.close);
  const link = () => el.querySelector('a[data-tq-task-link="7"]'); fire(await until(link), "click"); await until(() => world.steps.some(([w]) => w === "bring"));
  assert.deepEqual(world.steps.find(([w]) => w === "bring"), ["bring", null, { tid: 7 }]); await sleep(60); assert.deepEqual(went, [], "he stays in the conversation");
  world.fails = 1; fire(await until(link), "click"); await until(() => went.length); assert.deepEqual(went, [7]);
});

test("asked about something else, what waits stays where it stands: right over the one answer it is in plain sight, and once the talk has gone on a line under the answer leads back to it, its way on there and nowhere twice", { timeout: 60000 }, async (t) => {
  for (const kind of ["approval", "question"]) {
    fresh(); world.decisions = [{ ...d(1, "Offsite agenda"), kind }]; world.queue = [{ d: world.decisions[0], why: "Gail needs it today." }]; const page = (await mount())(() => {}), { el } = page;
    try {
      fire(await until(() => $(el, "[data-tq-meta-begin]")), "click"); await until(() => $(el, '[data-tq-meta-decision="rv1"]')); assert.ok(!$(el, "[data-tq-meta-standing]"), "the newest thing needs no way back to it");
      world.shown = [...world.shown, { id: "q1", role: "user", text: "What is left?", at: "2026-12-30 09:00:00" }, { id: "a1", role: "assistant", for: "q1", text: "Only this.", at: "2026-12-30 09:00:02" }]; push("task-changed", { task_id: 1 });
      await until(() => $(el, "[data-tq-meta-standing]")); assert.ok(!$(el, "[data-tq-meta-back]"), "no line on a thing he is looking at"); assert.equal(el.querySelectorAll("[data-tq-meta-move]").length, kind === "question" ? 0 : 1);
      world.shown = [...world.shown, { id: "q2", role: "user", text: "And Omar?", at: "2026-12-30 09:01:00" }, { id: "a2", role: "assistant", for: "q2", text: "He is fine.", at: "2026-12-30 09:01:02" }]; push("task-changed", { task_id: 1 });
      const line = (await until(() => $(el, "[data-tq-meta-back]"))).closest("[data-tq-meta-standing]"); assert.deepEqual(ids(el), ["rv1"], "drawn once"); assert.match(line.textContent, /^Offsite agenda still waits for you\. Go to it/);
      const answer = [...el.querySelectorAll("[data-tq-item]")].find((e) => /He is fine\./.test(e.textContent)); assert.ok(answer.compareDocumentPosition(line) & window.Node.DOCUMENT_POSITION_FOLLOWING, "under the answer");
      assert.equal(el.querySelectorAll("[data-tq-meta-move]").length, kind === "question" ? 0 : 1); fire($(line, "[data-tq-meta-back]"), "click"); assert.ok($(el, '[data-tq-meta-decision="rv1"]').contains(document.activeElement), "and it goes there");
    } finally { page.close(); }
  }
});

test("MetaChat, from nothing on the table to a card settled elsewhere", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = [d(1, "Offsite agenda"), d(2, "Venue")]; world.queue = [{ d: world.decisions[0], why: "Gail needs the agenda today. I would send it." }]; const open = await mount(), page = open(() => {}), { el } = page;
  t.after(() => page.close());
  const start = await until(() => $(el, "[data-tq-meta-begin]"));
  assert.deepEqual(ids(el), [], "nothing is on the table until he asks");
  assert.ok($(el, "[data-tq-one-box] textarea.tq-aui-input"), "his box here is the one box New and every task draw (AgentSummary.OneBox)");
  fire(start, "click"); const first = await until(() => $(el, '[data-tq-meta-decision="rv1"] [data-tq-review-card]') && $(el, '[data-tq-meta-decision="rv1"]'));
  // ...it reads down: whose it is and why, the card, and what he can do under it
  const [why, card, moves] = ["[data-tq-meta-why]", "[data-tq-review-card]", "[data-tq-meta-moves]"].map((s) => $(first, s)), after = (a, b) => !!(a.compareDocumentPosition(b) & window.Node.DOCUMENT_POSITION_FOLLOWING);
  assert.match(why.textContent, /^Offsite agenda\s*Gail needs the agenda today\. I would send it\./); assert.ok(after(why, card) && after(card, moves), "words, card, buttons");
  assert.ok([...el.querySelectorAll("button")].some((b) => /^Don.t send$/.test(b.textContent.trim())), "the task's own card, every press of it");

  // ...a hundred updates: no line added, the table and the focus where they were
  const at = document.activeElement, before = $(el, "[data-tq-meta-history]").textContent;
  for (let i = 0; i < 100; i++) push("task-changed", { task_id: 2 });
  await sleep(1500);
  assert.equal($(el, "[data-tq-meta-history]").textContent, before); assert.equal(document.activeElement, at); assert.deepEqual(ids(el), ["rv1"]);

  // ...he goes past it: a line where it stood, and Look brings it back whole, at the foot
  await showIt(el, "rv2"); await until(() => $(el, '[data-tq-meta-down="rv1"]')); assert.match($(el, '[data-tq-meta-down="rv1"]').textContent, /Offsite agenda still waits for you\. Look/); assert.deepEqual(ids(el), ["rv2"]);
  await look(el, "rv1"); await until(() => $(el, '[data-tq-meta-decision="rv1"] [data-tq-review-card]')); assert.deepEqual(ids(el), ["rv1"]);

  // ...settled in its task while it stands here: the same card, with what came of it
  world.status[1] = "rejected"; world.decisions = [d(2, "Venue")]; push("task-changed", { task_id: 1 });
  await until(() => /not sent/i.test($(el, '[data-tq-meta-decision="rv1"]').textContent)); assert.match($(el, '[data-tq-meta-decision="rv1"]').textContent, /not sent/i);
  await look(el, "rv2"); assert.deepEqual(ids(el), ["rv1", "rv2"], "the settled card stays above it");
});

const Q = (tid, n, text = "Which plan should I renew?") => ({ id: `${tid}:ask:${tid}:q1#${n}`, tid, ref: `TQ-000${tid}`, title: "Renew the plan", kind: "question", sort: "question", state: "pending", what: text, rids: [], request: "q1", target: `q1#${n}` });
const asked = (n, more = {}) => ({ request_id: "q1", target: `q1#${n}`, text: "Which plan should I renew?", choices: ["Basic", "Pro"], open: true, answer: null, ...more });
const turn = (tid, q, live = {}) => ({ items: [{ kind: "turn", id: "t:1", state: "done", steps: [], cards: [] }], asked: { "t:1": [q] }, asking: q.open ? { ...q, kind: "input_needed", sid: "old", ...live } : null });
const err = (el) => $(el, "[data-tq-line-failed]")?.textContent || "", said = (el) => [...el.querySelectorAll("[data-tq-chat-line]")].filter((e) => !e.closest('[data-tq-item^="t:"]')).map((e) => e.textContent);
const lines = () => world.posts.filter(([u]) => /metachat\/turn/.test(u)).map(([, b]) => b);
const box = (el) => $(el, "textarea.tq-aui-input"), sendIt = (el) => fire($(el, "[data-tq-send]"), "click");
const type = (e, v) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(e, v); e.dispatchEvent(new window.Event("input", { bubbles: true })); };
const press = (el, w) => fire([...el.querySelectorAll("button")].find((b) => b.textContent.trim() === w), "click");
// ...the coordinator brings one up, as his walk does; `look` is his own press on the line one he went past leaves
const showIt = async (el, id) => { await until(() => $(el, "[data-tq-meta-history]")); put({ d: world.decisions.find((x) => x.id === id) }); push("task-changed"); return until(() => $(el, `[data-tq-meta-decision="${id}"]`)); };
const look = async (el, id) => { fire(await until(() => $(el, `[data-tq-meta-show="${id}"]`)), "click"); return until(() => $(el, `[data-tq-meta-decision="${id}"]`)); };

test("his line is on the canvas the moment he sends it, the box empty: failed it stands there with why and Try again, by the same name, about what stood before him", { timeout: 60000 }, async (t) => {
  const q = Q(4, 1), other = d(5, "Offsite agenda");
  world.decisions = [q, other]; world.lists[4] = turn(4, asked(1)); world.posts = []; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = world.talk = null; localStorage.clear(); });
  await showIt(el, q.id); const at = world.walk.focus; await until(() => /Answer/.test(box(el).placeholder)); type(box(el), "Basic");
  await showIt(el, other.id); assert.equal(box(el).value, "Basic", "whatever comes up, what he types stays"); assert.equal(el.querySelectorAll("[data-tq-one-box]").length, 1);
  let done; world.answer = () => new Promise((_, no_) => { done = no_; }); sendIt(el);
  await until(() => said(el).length); assert.deepEqual([box(el).value, said(el)[0].includes("Basic"), lines()[0].at], ["", true, at], "gone from the box while its answer is still to come");
  await until(() => $(el, '[data-tq-item^="t:"]')); assert.ok($(el, '[data-tq-item^="t:"]'), "and it is worked on under it");
  type(box(el), "and tell Gail"); done(new Error("down")); await until(() => /did not arrive/.test(err(el))); assert.equal(box(el).value, "and tell Gail", "what he types since is his next line");
  world.answer = (_, b) => { world.talk = [{ id: b.line_id, role: "user", line: b.line_id, text: b.text, state: "done" }, { id: "c1", role: "assistant", text: "Basic it is." }]; world.rev += 1; return {}; };
  fire($(el, "[data-tq-try-again]"), "click"); await until(() => /Basic it is/.test(el.textContent)); const [a, b] = lines();
  assert.deepEqual([b.text, a.line_id === b.line_id, a.at === b.at, said(el).length], ["Basic", true, true, 1]); assert.equal($(el, `[data-tq-item="t:${b.line_id}:0"]`).textContent.includes("Basic it is."), true, "its answer is the turn it began");
});

test("MetaChat hears what he says, a receipt says who has it, and one that fits no task is his to place", { timeout: 60000 }, async (t) => {
  const his = { id: "l1", line: "l1", role: "user", text: "the totals are wrong\nOPTIONS: a | b", files: ["C:/x/20261228-101010-abcdef-totals.pdf"] };
  world.decisions = []; world.posts = []; world.talk = [{ ...his, state: "pick", among: [{ tid: 1, ref: "TQ-0001", title: "Invoices" }, { tid: 2, ref: "TQ-0002", title: "Invoices" }] }];
  world.working = [{ tid: 3, title: "Venue" }, { tid: 4, title: "Parking" }]; world.rev += 1; const went = [];
  fresh(); const page = (await mount())((tid) => went.push(tid)), { el } = page; t.after(() => { page.close(); world.talk = world.working = world.inbox = null; localStorage.clear(); sessionStorage.clear(); });
  const pick = await until(() => $(el, '[data-tq-meta-pick="2"]')); assert.equal(pick.textContent, "Send to TQ-0002 Invoices"); const line = $(el, "[data-tq-chat-line]").textContent; assert.ok(line.includes("OPTIONS: a | b") && line.includes("totals.pdf"), "the exact words and files that go stand over it");
  fire(pick, "click"); await until(() => world.posts.length); assert.deepEqual(world.posts[0].slice(0, 2), ["/api/metachat/line/l1", { tid: 2 }]);
  world.talk = [{ ...his, state: "has", tid: 2, ref: "TQ-0002", title: "Invoices" }]; push("task-changed", { task_id: 2 });
  await until(() => /Sent to the agent on TQ-0002 Invoices\./.test($(el, "[data-tq-meta-under]")?.textContent));
  type(box(el), "what is left?"); sendIt(el); await until(() => world.posts.length > 1); assert.deepEqual([world.posts[1][1].text, "to" in world.posts[1][1]], ["what is left?", false]);
  assert.equal($(el, "[data-tq-meta-head]").textContent, "No waiting cards. 2 agents are working.");
  // ...and beside it the agents at work, to look at only
  const side = $(el, "[data-tq-meta-now]"); assert.deepEqual([...side.querySelectorAll("[data-tq-meta-agent]")].map((e) => e.getAttribute("data-tq-meta-agent")), ["3", "4"]); assert.match(side.textContent, /2 working0 need you.*Working now.*VenueStarting/, "each thing says what it is"); assert.equal(side.querySelectorAll("button,a,[role=button],[tabindex]").length, 0, "nothing there is pressed"); assert.deepEqual(went, []);
  world.inbox = { task: { word: "Tasks", n: 2 }, fyi: { word: "FYI", n: 5 } }; push("feed-changed"); await until(() => $(side, "[data-tq-meta-inbox]")); assert.equal($(side, '[data-tq-meta-count="fyi"]').textContent, "5FYI");
  // ...and New chat puts it away, on his press alone
  fire($(el, "[data-tq-meta-new]"), "click"); await until(() => world.steps.some(([x]) => x === "fresh")); assert.ok(world.steps.some(([x]) => x === "fresh"));
});

test("a line pressed while its file uploads goes once the file is there, with it", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.posts = []; world.rev += 1; fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = null; sessionStorage.clear(); });
  let up; world.answer = (url) => (/prompt-file/.test(url) ? new Promise((r) => { up = r; }) : {}); await until(() => box(el)); type(box(el), "Pro, see the quote");
  const file = new window.File(["x"], "quote.pdf", { type: "application/pdf" }), drop = new window.Event("drop", { bubbles: true, cancelable: true });
  Object.defineProperty(drop, "dataTransfer", { value: { files: [file], types: ["Files"] } }); box(el).dispatchEvent(drop); await until(() => up); sendIt(el); await sleep(100); assert.deepEqual(lines(), []);
  up({ path: "C:/x/quote.pdf" }); await until(() => lines().length); assert.deepEqual([lines()[0].text, lines()[0].attachments], ["Pro, see the quote", ["C:/x/quote.pdf"]]);
});

test("a file picked while a line is on its way stays in the box for the next one", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = world.talk = null; sessionStorage.clear(); });
  let up, done; world.answer = (url) => new Promise((r) => { if (/prompt-file/.test(url)) up = r; else done = r; }); await until(() => box(el)); type(box(el), "what is left?"); sendIt(el); await until(() => done);
  const drop = new window.Event("drop", { bubbles: true, cancelable: true }); Object.defineProperty(drop, "dataTransfer", { value: { files: [new window.File(["x"], "quote.pdf", { type: "application/pdf" })], types: ["Files"] } });
  box(el).dispatchEvent(drop); await until(() => up); done({}); await until(() => box(el).value === ""); up({ path: "C:/x/quote.pdf" }); await sleep(200);
  world.answer = () => ({}); type(box(el), "and this one"); await until(() => !$(el, "[data-tq-send]").disabled); sendIt(el); await until(() => lines().length > 1);
  assert.deepEqual(lines().map((x) => x.attachments), [[], ["C:/x/quote.pdf"]]);
});

test("an answer lost on its way back is that line's row, never sent again, and let go from there", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = world.talk = null; sessionStorage.clear(); });
  await until(() => box(el)); type(box(el), "tell TQ-1 to add lunch"); let id;
  world.answer = (_, b) => { id = b.line_id; world.talk = [{ id, line: id, role: "user", text: b.text, files: [], state: "failed", why: "That task is closed.", tid: 1, ref: "TQ-0001", title: "Offsite", among: [{ tid: 1, ref: "TQ-0001", title: "Offsite" }] }]; world.rev += 1; return noAnswer(); };
  sendIt(el); await until(() => /Not sent to the agent on TQ-0001 Offsite\. That task is closed\./.test($(el, "[data-tq-meta-under]")?.textContent)); await until(() => box(el).value === "" && !err(el));
  assert.equal(world.posts.length, 1); assert.equal(el.querySelectorAll("[data-tq-chat-line]").length, 1);
  world.answer = null; fire($(el, "[data-tq-meta-letgo]"), "click"); await until(() => world.posts.length > 1); assert.deepEqual(world.posts[1].slice(0, 2), [`/api/metachat/line/${id}`, {}]);
});

test("closed on a line that never arrived, the page opens with his words in the box, and nothing goes by itself", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; localStorage.clear(); fresh(); const open = await mount(), a = open(() => {}); let b; t.after(() => { b?.close(); world.answer = world.talk = null; localStorage.clear(); });
  await until(() => box(a.el)); type(box(a.el), "what is left?"); world.answer = noAnswer; sendIt(a.el); await until(() => err(a.el)); a.close(); world.posts = []; world.answer = null;
  b = open(() => {}); await until(() => box(b.el)?.value); assert.equal(box(b.el).value, "what is left?"); await sleep(100); assert.deepEqual(lines(), []);
  // ...the page reloaded, which takes nothing down first
  localStorage.clear(); world.answer = noAnswer; sendIt(b.el); await until(() => err(b.el)); window.dispatchEvent(new window.Event("pagehide")); assert.match(Object.values({ ...localStorage }).join(), /what is left\?/);
});

test("whatever the Assistant answers, the page stays where he is: what it brings up is a link he presses", { timeout: 60000 }, async (t) => {
  world.decisions = [d(1, "Offsite agenda")]; world.talk = []; world.posts = []; world.rev += 1; const went = [], page = (await mount())((tid) => went.push(tid)), { el } = page, at = window.location.hash; t.after(() => { page.close(); world.answer = world.talk = null; localStorage.clear(); sessionStorage.clear(); });
  world.answer = (_, b) => { world.talk = [{ id: b.line_id, line: b.line_id, role: "user", text: b.text, state: "done" }, { id: "c2", role: "assistant", text: "Nothing was done. [Open Offsite agenda](#task=1)" }]; world.rev += 1; return { state: "done", open: "#task=1", show: 1 }; };
  await until(() => box(el)); type(box(el), "close the offsite one"); sendIt(el); const link = await until(() => [...el.querySelectorAll("a")].find((x) => x.textContent === "Open Offsite agenda")); await sleep(300);
  assert.deepEqual([window.location.hash, went, ids(el), link.getAttribute("href")], [at, [], [], "#task=1"]);
});

test("a count that may be behind says so at once, and nothing is said to be clear", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.old = true; world.rev += 1; fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.old = false; world.talk = null; });
  const behind = () => /Not up to date/.test($(el, "[data-tq-meta-head]")?.textContent); await until(() => $(el, "[data-tq-meta-head]")); await sleep(300); assert.ok(behind()); assert.equal($(el, "[data-tq-meta-unread]"), null);
  world.old = false; push("feed-changed"); await until(() => /No waiting cards/.test($(el, "[data-tq-meta-head]").textContent)); assert.match($(el, "[data-tq-meta-head]").textContent, /No waiting cards/);
});

test("a line that did not finish is read again by its own row", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.posts = []; world.talk = [{ id: "l9", role: "user", line: "l9", text: "clear the FYIs", state: "unfinished" }]; world.rev += 1;
  fresh(); const page = (await mount())(() => {}); t.after(() => { page.close(); world.talk = null; localStorage.clear(); });
  fire(await until(() => $(page.el, "[data-tq-meta-again]")), "click"); await until(() => world.posts.length); assert.deepEqual(world.posts[0].slice(0, 2), ["/api/metachat/line/l9", { again: true }]);
});

test("a press under his line that did not arrive says so there, and goes once it is heard", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.posts = []; world.talk = [{ id: "l9", role: "user", line: "l9", text: "clear the FYIs", state: "unfinished" }]; world.rev += 1;
  world.answer = (u) => { if (u.includes("/line/")) throw Object.assign(new Error("no"), { response: { status: 409, data: { detail: "That line was moved on already." } } }); return { ok: true }; };
  fresh(); const page = (await mount())(() => {}); t.after(() => { page.close(); world.talk = null; world.answer = null; localStorage.clear(); });
  fire(await until(() => $(page.el, "[data-tq-meta-again]")), "click"); assert.equal((await until(() => $(page.el, "[data-tq-meta-press-err]"))).textContent, "That line was moved on already.");
  world.answer = null; fire($(page.el, "[data-tq-meta-again]"), "click"); await until(() => !$(page.el, "[data-tq-meta-press-err]"));
});

test("a choice pressed on its card goes the one way his typed answer does, bound to the question he saw", { timeout: 60000 }, async (t) => {
  const q = Q(6, 0); world.decisions = [q]; world.lists[6] = turn(6, asked(0), { resting: true }); world.posts = []; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => page.close());
  await showIt(el, q.id); await until(() => [...el.querySelectorAll("button")].some((b) => b.textContent.trim() === "Pro")); press(el, "Pro"); await until(() => world.posts.length);
  assert.deepEqual(world.posts.map(([u, b]) => [u, b.text, b.to, b.target]), [["/api/metachat/turn", "Pro", 6, "q1#0"]]);
});

test("a card that cannot be read says so and offers Try again; what waits is asked for until it is read", { timeout: 60000 }, async (t) => {
  const a = d(7, "Venue"); world.decisions = [a]; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.cardless = false; });
  await until(() => $(el, "[data-tq-meta-history]")); world.cardless = true; await showIt(el, a.id);
  await until(() => $(el, '[data-tq-meta-decision] [data-tq-meta-unread]')); assert.equal($(el, "[data-tq-meta-over]"), null, "never said to be over");
  world.cardless = false; press($(el, "[data-tq-meta-decision]"), "Try again"); await until(() => $(el, "[data-tq-review-card]"));
});

test("a card not in the list yet is read for until it is, and one held whose list no longer comes says so", { timeout: 60000 }, async (t) => {
  const a = d(13, "Signage"); world.decisions = [a]; world.lists[13] = { items: [] }; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.down = false; });
  await showIt(el, a.id); await sleep(400); delete world.lists[13]; world.rev += 1;
  assert.ok(await until(() => $(el, "[data-tq-review-card]")) || (await sleep(1500), $(el, "[data-tq-review-card]")), "asked again with no write to say so");
  world.down = true; push("task-changed", { task_id: 13 }); await until(() => $(el, "[data-tq-meta-decision] [data-tq-meta-unread]"));
  assert.ok($(el, "[data-tq-meta-decision] [data-tq-meta-unread]") && $(el, "[data-tq-review-card]"), "the card stays, said as not read again");
});

test("a slow card takes the keyboard once: he has moved on, and it stays where he is", { timeout: 60000 }, async (t) => {
  const a = d(8, "Catering"); world.decisions = [a, d(9, "Parking")]; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.cardless = false; });
  world.cardless = true; await showIt(el, a.id); await showIt(el, "rv9"); await look(el, a.id); assert.ok(await until(() => $(el, "[data-tq-meta-decision]").contains(document.activeElement)));
  await until(() => [...$(el, "[data-tq-meta-decision]").querySelectorAll("button")].some((button) => button.textContent === "Try again"));
  const next = $(el, '[data-tq-meta-show="rv9"]'); next.focus(); world.cardless = false; press($(el, "[data-tq-meta-decision]"), "Try again");
  await until(() => $(el, "[data-tq-review-card]")); await sleep(60); assert.equal(document.activeElement, next);
});

test("a permission its terminal stands on says where he gives it, with the way there, and that it is over once it is given", { timeout: 60000 }, async (t) => {
  const ask = { ...d(8, "Login fix"), sort: "permit", what: "Run npm install", rids: [], id: "ask:8" }, went = [];
  world.decisions = [ask]; world.on_you = 1; world.lists[8] = { items: [] };
  fresh(); const page = (await mount())((tid) => went.push(tid)), { el } = page; t.after(() => { page.close(); delete world.lists[8]; world.on_you = 0; });
  await until(() => /^One thing needs you/.test($(el, "[data-tq-meta-head]")?.textContent)); assert.match($(el, "[data-tq-meta-head]").textContent, /^One thing needs you/);
  await showIt(el, ask.id);
  const said = await until(() => $(el, "[data-tq-meta-over]")); assert.match(said.textContent, /Run npm install.*in its terminal/);
  fire($(el, "[data-tq-meta-terminal]"), "click"); assert.deepEqual(went, [8]);
  world.decisions = []; push("feed-changed");
  assert.ok(await until(() => /no longer waits on you/.test($(el, "[data-tq-meta-over]")?.textContent || "")));
});
test("a settled card is read no more, and one hidden with the tab reads nothing", { timeout: 60000 }, async (t) => {
  const a = d(10, "Badges"); world.decisions = [a]; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => page.close());
  await showIt(el, a.id); await until(() => $(el, "[data-tq-review-card]"));
  world.status[10] = "rejected"; world.decisions = []; push("task-changed", { task_id: 10 }); await until(() => /not sent/i.test($(el, "[data-tq-meta-decision]").textContent)); await sleep(1500);
  world.reads = []; for (let i = 0; i < 5; i++) push("task-changed", { task_id: 10 }); await sleep(1500);
  assert.deepEqual(world.reads.filter((u) => u.includes("/tasks/10/")), []); assert.match($(el, "[data-tq-meta-decision]").textContent, /not sent/i);
});

test("a stranger's Trust covers what its line had read, and a landing press names the work he saw", { timeout: 60000 }, async (t) => {
  const T = { ...d(11, "Printer quote"), id: "11:trust:11:1", key: "trust:11:1", sort: "trust", rids: [], what: "Trust Ray", starts: [{ tid: 14, title: "Parking plan" }], people: ["Omar Keller"], hold: { line: "You have not trusted ray@other.example yet.", person: "Trust Ray", seen: "as-drawn", after: "Their next messages start an agent too." } }, L = { ...d(12, "Fix rounding"), id: "12:land:5", key: "land:5", sort: "land", rids: [], what: "the branch" };
  world.decisions = [T, L]; world.posts = []; world.rev += 1;
  world.lists[11] = { items: [], hold: { line: "You have not trusted omar@other.example yet.", person: "Trust Omar", seen: "ab12" } };
  world.lists[12] = { items: [{ kind: "turn", id: "t:1", state: "done", steps: [], cards: [{ id: "land:5", kind: "card", what: "land", status: "pending" }] }] };
  world.landing = { ask: true, own: true, ahead: 1, changed: 1, plus: 2, minus: 1, files: [], branch: "fix-rounding", base: "master", shown: "a@1", answers: [{ how: "merge", label: "Merge commit" }], proposal: { how: "merge", why: "ready" } };
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); window.close(); });
  await showIt(el, T.id); const line = await until(() => $(el, "[data-tq-held-start]")); assert.match(line.textContent, /also starts their other task:\s*Parking plan/); assert.match(line.textContent, /also trusts Omar Keller.*next messages/); press(line, "Trust Ray"); await until(() => world.posts.length);
  assert.deepEqual([world.posts[0][0], world.posts[0][2].params], ["/api/tasks/11/trust", { seen: "as-drawn", also: "14" }]);
  await showIt(el, L.id); fire(await until(() => $(el, '[data-tq-press="merge"]')), "click"); await until(() => world.posts.length > 1);
  assert.deepEqual(world.posts[1].slice(0, 2), ["/api/tasks/12/landing", { how: "merge", shown: "a@1" }]);
});

test("one start, then each thing comes by itself - never over words he is typing - and his moving on says what it did, with Reopen", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = [d(1, "Offsite agenda")]; world.status = {}; world.lists = {}; world.posts = []; world.talk = null; world.rev += 1;
  const mail = { key: "msg:11", kind: "todo", mid: 11, who: "Erin Blake", title: "Order the badges" };
  world.lists[7] = { items: [{ kind: "turn", id: "t:9", state: "done", steps: [{ k: "said", id: "x", text: "The ledger is reconciled." }], cards: [] }], asked: {}, asking: null };
  world.queue = [{ d: world.decisions[0] }, { item: { key: "task:7", kind: "agentdone", tid: 7, ref: "TQ-0007", title: "Reconcile the ledger", summary: "Done" } }, { item: mail, why: "Erin waits on them." }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.lists = {}; });
  const start = await until(() => $(el, "[data-tq-meta-begin]")); assert.equal(el.querySelectorAll("section[data-tq-meta-decision],section[data-tq-meta-item]").length, 0, "opening brings up nothing");
  fire(start, "click"); await until(() => $(el, '[data-tq-meta-decision="rv1"] [data-tq-review-card]')); assert.ok(!$(el, "[data-tq-meta-begin]"));
  // ...he presses the card while he types: nothing takes its place until his words are gone
  type(box(el), "one more th"); world.status[1] = "rejected"; world.decisions = []; push("task-changed", { task_id: 1 }); await sleep(700); assert.deepEqual(world.steps.map(([x]) => x), ["begin"]);
  type(box(el), ""); await until(() => /The ledger is reconciled/.test($(el, '[data-tq-meta-item="task:7"]')?.textContent)); assert.deepEqual(world.steps.map(([x]) => x), ["begin", "on"]); assert.deepEqual(ids(el), ["rv1"], "the card he pressed stays");
  const same = (b, word) => { assert.equal(b.textContent, word); assert.equal(b.className, "tq-ab s next", "the regular row's own Next"); }; same($(el, '[data-tq-meta-item="task:7"] [data-tq-meta-move]'), "Next");
  world.came = { did: "closed", why: "the ledger was reconciled" }; fire($(el, '[data-tq-meta-item="task:7"] [data-tq-meta-move]'), "click");
  await until(() => $(el, '[data-tq-meta-item="msg:11"]')); const was = $(el, '[data-tq-meta-item="task:7"]'); assert.match(was.textContent, /Closed: the ledger was reconciled/); assert.equal(el.querySelectorAll("[data-tq-meta-move]").length, 1);
  assert.equal($(el, '[data-tq-meta-item="msg:11"] [data-tq-meta-why]').textContent, "Order the badgesErin waits on them."); assert.equal($(was, "[data-tq-meta-why]").textContent, "Reconcile the ledger", "no empty line where it has no more to say");
  fire($(was, "[data-tq-meta-reopen]"), "click"); await until(() => /It is back\./.test(was.textContent)); assert.ok(!$(was, "[data-tq-meta-reopen]"));
  assert.ok(!$(was, "[data-tq-moved-past]"), "what an agent made stays his to read and open");
  world.came = { did: "read" }; fire($(el, "[data-tq-meta-move]"), "click"); await until(() => $(el, "[data-tq-meta-end]")); await sleep(500); assert.equal(world.steps.filter(([x]) => x === "on").length, 2, "with nothing to bring it is not asked over and over");
});

test("what only informs him stands together, a line each under what it is; one opens where it stands, and nothing is asked of the server for it", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = [d(1, "Offsite agenda")]; world.status = {}; world.talk = null; world.rev += 1;
  world.lists[7] = { items: [{ kind: "turn", id: "t:9", state: "done", steps: [{ k: "said", id: "x", text: "The ledger is reconciled." }], cards: [] }], asked: {}, asking: null };
  const news = [{ key: "a", kind: "agentdone", under: "Finished", tid: 7, turn: "t:9", title: "Reconcile the ledger", summary: "All 40 lines match" },
    { key: "b", kind: "fyi", under: "FYI", mid: 11, who: "Erin Blake", title: "The office is closed Friday", preview: "Back on Monday" }, { key: "c", kind: "fyi", under: "FYI", mid: 12, who: "Gail Moreno", title: "New badges" }];
  world.shown = [{ id: "n1", role: "shown", news, came: { did: "read", keys: ["a", "b", "c"] } }]; world.queue = [{ d: world.decisions[0] }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.lists = {}; });
  const told = await until(() => $(el, "[data-tq-meta-news]")), line = (k) => $(told, `[data-tq-meta-tell="${k}"]`);
  assert.deepEqual([...told.querySelectorAll("h2")].map((x) => x.textContent), ["Finished 1 ", "FYI 2 "]); assert.equal(told.querySelectorAll("[data-tq-meta-tell]").length, 3);
  assert.match(told.textContent, /All 40 lines match/); assert.match(told.textContent, /Erin Blake · Back on Monday/); assert.doesNotMatch(told.textContent, /The ledger is reconciled/);
  const steps = world.steps.length; fire(line("a"), "click"); await until(() => /The ledger is reconciled/.test(told.textContent)); assert.equal(line("a").getAttribute("aria-expanded"), "true");
  fire(line("a"), "click"); await until(() => !/The ledger is reconciled/.test(told.textContent)); assert.equal(world.steps.length, steps, "opening it moves nothing");
  fire($(told, "[data-tq-meta-reopen]"), "click"); await until(() => /It is back\./.test(told.textContent));
});

// ...the browser's own word on what is on his screen, given by the test
const screens = (t) => { const all = []; globalThis.IntersectionObserver = class { constructor(f) { this.f = f; this.els = new Set(); all.push(this); } observe(e) { this.els.add(e); } disconnect() { this.els.clear(); } };
  Object.defineProperty(document, "hidden", { configurable: true, value: false }); t.after(() => { delete globalThis.IntersectionObserver; delete document.hidden; }); return (sel, ratio = 1) => { for (const io of all) for (const e of io.els) if (e.matches(sel)) io.f([{ target: e, isIntersecting: ratio > 0, intersectionRatio: ratio }]); }; };
test("nothing is read by standing on his screen: his press on it reads it, and it alone", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "n1" }; const on = screens(t);
  world.shown = [{ id: "n1", role: "shown", why: "The lift is fixed, and parking changes.", news: ["a", "b", "c"].map((key) => ({ key, kind: "fyi", under: "FYI", mid: 11, who: "Paula Vance", title: key })) }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); }); const box = await until(() => $(el, "[data-tq-meta-news]")); assert.match($(box, "[data-tq-meta-why]").textContent, /^The lift is fixed, and parking changes\./);
  for (const k of ["a", "b", "c"]) on(`[data-tq-meta-line-of="${k}"]`); fire($(box, '[data-tq-meta-tell="a"]'), "click"); await sleep(1500); assert.deepEqual(world.steps, [], "looked at and opened, still unread");
  assert.equal($(box, "[data-tq-meta-move]").textContent, "All read, next", "as an FYI's is on the regular page"); world.came = { did: "read", keys: ["a", "b", "c"] }; fire($(box, "[data-tq-meta-move]"), "click"); await until(() => /Marked read\./.test(box.textContent)); assert.match(box.textContent, /Marked read\./); assert.deepEqual(world.steps[0], ["move", "n1"]);
});

test("more than his screen holds is folded, the longest first and no more than that", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1; const say = (key, under) => ({ key, kind: "fyi", under, mid: 11, who: "Paula Vance", title: key }), P = window.HTMLElement.prototype, was = Object.getOwnPropertyDescriptor(P, "offsetHeight");
  Object.defineProperty(P, "offsetHeight", { configurable: true, get() { return 25 * this.querySelectorAll("[data-tq-meta-line-of]").length; } }); Object.defineProperty(P, "clientHeight", { configurable: true, get: () => 100 }); t.after(() => { Object.defineProperty(P, "offsetHeight", was); delete P.clientHeight; });
  world.shown = [{ id: "n1", role: "shown", news: [say("a", "Reports"), say("b", "Reports"), ...[1, 2, 3, 4, 5].map((n) => say(`f${n}`, "FYI")), say("c", "Factory")] }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); }); await until(() => $(el, "[data-tq-meta-news]")); assert.deepEqual([...el.querySelectorAll("[data-tq-meta-line-of]")].map((x) => x.getAttribute("data-tq-meta-line-of")), ["a", "b", "c"]);
  // ...and his Next is no word on the lines he never opened: they are named to the server, until he opens them
  world.walk = { on: true, focus: "n1" }; push("task-changed"); fire(await until(() => $(el, "[data-tq-meta-move]")), "click"); await until(() => world.steps.length);
  assert.deepEqual(world.steps[0], ["move", "n1", { unseen: ["f1", "f2", "f3", "f4", "f5"] }]);
  world.walk = { on: true, focus: "n1" }; world.shown = world.shown.filter((x) => x.role === "shown").map(({ came, ...x }) => x); push("task-changed"); await until(() => $(el, "[data-tq-meta-move]") && !$(el, "[data-tq-meta-move]").disabled);
  fire($(el, '[data-tq-meta-under-of="FYI"]'), "click"); await until(() => $(el, '[data-tq-meta-line-of="f1"]')); const n = world.steps.length; fire($(el, "[data-tq-meta-move]"), "click"); await until(() => world.steps.length > n); assert.deepEqual(world.steps[n], ["move", "n1"]);
});
test("a line that stands for several mails names each", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1;
  world.shown = [{ id: "n1", role: "shown", news: [{ key: "a", kind: "fyi", under: "FYI", mid: 2, who: "Paula Vance", title: "Rota for May, corrected", thread_items: [{ key: "msg:1", mid: 1, who: "Erin Blake", title: "Rota for May" }] }] }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); }); assert.equal((await until(() => $(el, '[data-tq-meta-with="msg:1"]'))).textContent, "Erin Blake: Rota for May");
});

test("a choice the server had not heard yet comes with the list drawn again under an answer", { timeout: 60000 }, async (t) => {
  sessionStorage.setItem("tq-meta-chose:l0", JSON.stringify({ 1: { is: "wanted", until: "", was: [{ is: "over", until: "" }] } }));
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "l9" };
  world.shown = [{ id: "l9", role: "shown", was: "l0", sweep: [{ tid: 1, ref: "TQ-0001", title: "Order a scanner", is: "over", why: "" }] }];
  const open = await mount(), page = open(() => {}), { el } = page; t.after(() => { page.close(); fresh(); });
  assert.equal((await until(() => $(el, "[data-tq-meta-sweep] select"))).value, "wanted"); assert.equal(sessionStorage.getItem("tq-meta-chose:l0"), null);
});
test("what he chose on the list is kept as he chooses it, through a card that comes over it and a page opened anew, and another tab's choice is seen", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = [d(1, "Offsite agenda")]; world.status = {}; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "l1" };
  world.shown = [{ id: "l1", role: "shown", sweep: [{ tid: 1, ref: "TQ-0001", title: "Order a scanner", is: "over", why: "" }, { tid: 2, ref: "TQ-0002", title: "Site map", is: "over", why: "" }] }];
  const open = await mount(); let page = open(() => {}); t.after(() => { page.close(); fresh(); }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); };
  await until(() => sel(1)); world.fails = 1; set(1, "wanted"); await until(() => world.shown[0].word); assert.deepEqual(world.shown[0].word, { 1: { is: "wanted", until: "" } }); assert.equal(sel(1).value, "wanted");
  await showIt(page.el, "rv1"); world.decisions = []; world.walk = { ...world.walk, focus: "l1" }; push("task-changed");
  await until(() => sel(1)); assert.equal(sel(1).value, "wanted"); page.close(); page = open(() => {}); await until(() => sel(1)); assert.deepEqual([sel(1).value, sel(2).value], ["wanted", "over"]);
  world.shown = world.shown.map((r) => (r.id === "l1" ? { ...r, word: { ...r.word, 2: { is: "wanted", until: "" } } } : r)); push("task-changed"); await until(() => sel(2).value === "wanted"); assert.equal(sel(2).value, "wanted");
});

test("what he types is about what stood there as he began it, a thing moved on from brings no other under his words, and a late choice writes over none made since", { timeout: 60000 }, async (t) => {
  const list = (id, tid) => ({ id, role: "shown", sweep: [{ tid, ref: `TQ-000${tid}`, title: `Order ${tid}`, is: "over", why: "" }] });
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "a" }; world.shown = [list("a", 1)];
  const open = await mount(); let page = open(() => {}); t.after(() => { page.close(); fresh(); }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); };
  await until(() => sel(1)); type(box(page.el), "yes, clo"); world.shown = [{ ...list("a", 1), came: { did: "kept" } }, list("b", 2)]; world.walk = { on: true, focus: "b" }; push("task-changed"); await until(() => sel(2)); page.close(); page = open(() => {}); await until(() => sel(2));
  type(box(page.el), "yes, close them"); sendIt(page.el); await until(() => lines().length === 1); assert.equal(lines()[0].at, "a"); await until(() => !box(page.el).value && !$(page.el, "[data-tq-meta-move]").disabled);
  type(box(page.el), "yes"); sendIt(page.el); await until(() => lines().length === 2); assert.equal(lines()[1].at, "b", "a line begun since is about this one"); await until(() => !box(page.el).value && !$(page.el, "[data-tq-meta-move]").disabled);
  // ...his choice was not heard, and another tab made one since
  world.fails = 1; set(2, "wanted"); await until(() => world.steps.some(([x]) => x === "word")); world.shown = world.shown.map((r) => (r.id === "b" ? { ...r, word: { 2: { is: "later", until: "2027-03-01" } } } : r)); await until(() => sel(2).value === "later"); assert.equal(sel(2).value, "later"); assert.equal(world.shown[1].word[2].is, "later");
  type(box(page.el), "and wh"); world.queue = [{ item: { key: "msg:11", kind: "todo", mid: 11, who: "Erin Blake", title: "Order the badges" } }]; fire($(page.el, "[data-tq-meta-move]"), "click"); await until(() => $(page.el, "[data-tq-meta-came]")); await sleep(700); assert.ok(!$(page.el, '[data-tq-meta-item="msg:11"]'), "nothing comes under his words");
  assert.ok($(page.el, "[data-tq-meta-begin]"), "and the next is there to bring"); fire($(page.el, "[data-tq-meta-begin]"), "click"); await until(() => $(page.el, '[data-tq-meta-item="msg:11"]')); assert.equal(box(page.el).value, "and wh");
  assert.ok(!world.steps.some(([x]) => x === "begin"), "it goes on, and starts nothing over"); await until(() => !$(page.el, "[data-tq-meta-begin]")); assert.ok(!$(page.el, "[data-tq-meta-begin]"));
  world.queue = [{ item: { key: "msg:12", kind: "todo", mid: 12, who: "Gail Moreno", title: "Water the plants" } }]; await until(() => !$(page.el, "[data-tq-meta-move]").disabled); fire($(page.el, "[data-tq-meta-move]"), "click"); await until(() => $(page.el, "[data-tq-meta-begin]"));
  type(box(page.el), ""); await until(() => $(page.el, '[data-tq-meta-item="msg:12"]')); assert.ok($(page.el, '[data-tq-meta-item="msg:12"]')); assert.ok(!$(page.el, "[data-tq-meta-begin]"));
});

test("choices made while an earlier one is still on its way are all there before his press", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "a" }; world.shown = [{ id: "a", role: "shown", sweep: [1, 2, 3].map((tid) => ({ tid, ref: `TQ-000${tid}`, title: `Order ${tid}`, is: "over", why: "" })) }];
  const page = (await mount())(() => {}); t.after(() => { page.close(); fresh(); world.answer = world.hold = null; localStorage.clear(); sessionStorage.clear(); }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); };
  await until(() => sel(1)); let free; world.hold = new Promise((r) => { free = r; });
  set(1, "wanted"); await sleep(30); set(2, "wanted"); await sleep(30); set(3, "wanted"); await sleep(30);
  fire($(page.el, "[data-tq-meta-settle]"), "click");
  await sleep(60); assert.ok(!world.steps.filter(([x]) => x === "settle").length, "nothing goes ahead of them"); free();
  await until(() => world.steps.filter(([x]) => x === "settle").length); const at = world.steps.findIndex(([x]) => x === "settle"), last = world.steps.slice(0, at).filter(([x]) => x === "word").at(-1);
  assert.deepEqual(Object.values(world.shown[0].word).map((w) => w.is), ["wanted", "wanted", "wanted"]); assert.ok(last);
});

test("a list is approved as it stands before him or not at all: a choice not yet heard goes first and lives through a reload, and one kept in another tab is shown to him", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "l1" };
  world.shown = [{ id: "l1", role: "shown", sweep: [{ tid: 1, ref: "TQ-0001", title: "Order a scanner", is: "over", why: "" }, { tid: 2, ref: "TQ-0002", title: "Site map", is: "over", why: "" }] }];
  const open = await mount(); let page = open(() => {}); t.after(() => { page.close(); fresh(); world.refuse = null; }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); }, did = (k) => world.steps.filter(([x]) => x === k);
  await until(() => sel(1)); world.fails = 1; set(1, "wanted"); await until(() => did("word").length); page.close(); assert.ok(!world.shown[0].word, "never heard"); page = open(() => {});
  await until(() => sel(1)); assert.equal(sel(1).value, "wanted", "what he chose is there in the page opened anew"); await until(() => world.shown[0].word); assert.equal(world.shown[0].word[1].is, "wanted");
  world.refuse = "This list changed since you saw it, so nothing was done. This is how it stands now."; world.shown = world.shown.map((r) => ({ ...r, word: { ...r.word, 2: { is: "wanted", until: "" } } })); fire($(page.el, "[data-tq-meta-settle]"), "click");
  await until(() => $(page.el, "[data-tq-meta-stuck]")); assert.match($(page.el, "[data-tq-meta-stuck]").textContent, /changed since you saw it/); await until(() => sel(2).value === "wanted"); assert.equal(sel(2).value, "wanted"); assert.ok(!$(page.el, "[data-tq-meta-settle]").disabled);
  world.refuse = null; set(1, "over"); await sleep(30); fire($(page.el, "[data-tq-meta-settle]"), "click"); await until(() => did("settle").length > 1); const at = world.steps.findLastIndex(([x]) => x === "settle"); assert.equal(world.steps.slice(0, at).filter(([x]) => x === "word").at(-1)[2].word[1].is, "over"); assert.equal(world.steps[at][2].word[1].is, "over");
});

test("however long he looks, nothing comes by itself while a thing stands before him, and what is older is asked for", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "i1" }; world.queue = [{ item: { key: "msg:12", kind: "todo", mid: 12, who: "Gail Moreno", title: "Water the plants" } }];
  world.shown = [{ id: "i1", role: "shown", item: { key: "msg:11", kind: "todo", mid: 11, who: "Erin Blake", title: "Order the badges" } }]; world.earlier = 1798300000; const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.earlier = 0; });
  await until(() => $(el, "[data-tq-meta-item]")); await sleep(2500); push("feed-changed"); await sleep(600); assert.deepEqual(world.steps, []); assert.ok(!$(el, '[data-tq-meta-item="msg:12"]'));
  fire($(el, "[data-tq-meta-earlier]"), "click"); await until(() => world.since === 1798300000); assert.equal(world.since, 1798300000);
});

test("what he closed in words is said with its way back: no question, no approve, and no lit button on the closed one", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.queue = []; world.rev += 1; const closed = { did: "closed", keys: [] };
  world.shown = [{ id: "c1", role: "shown", item: { key: "task:5", kind: "todo", tid: 5, mid: 11, who: "Erin Blake", title: "Order the badges" }, came: closed },
    { id: "c2", role: "shown", sweep: [{ tid: 1, ref: "TQ-0001", title: "Order a scanner", is: "over", why: "", until: "" }, { tid: 2, ref: "TQ-0002", title: "Site map", is: "over", why: "", until: "" }], came: { did: "swept", said: true, each: { 1: closed, 2: closed } } }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); });
  const list = await until(() => $(el, "[data-tq-meta-sweep]")), item = $(el, '[data-tq-meta-item="task:5"]');
  assert.match(list.textContent, /As you asked:.*Order a scanner.*Marked done\..*Site map.*Marked done\./); assert.ok(!$(list, "select") && !$(list, "[data-tq-meta-settle]") && !/What should happen/.test(list.textContent));
  await until(() => $(item, "[data-tq-moved-past]")); assert.match(item.textContent, /Marked done\./); assert.equal(el.querySelectorAll("[data-tq-meta-reopen]").length, 3);
  fire($(list, '[data-tq-meta-old="2"] [data-tq-meta-reopen]'), "click"); await until(() => world.steps.at(-1)?.[0] === "reopen"); assert.deepEqual(world.steps.at(-1), ["reopen", "c2", { tid: 2 }]);
  fire($(item, "[data-tq-meta-reopen]"), "click"); await until(() => !$(item, "[data-tq-moved-past]"));
});

test("old open tasks stand together with the advice on each: his to change, one press for them all, and each says what came of it", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1;
  const sweep = [{ tid: 1, ref: "TQ-0001", title: "Order a scanner", is: "over", why: "Erin has it." }, { tid: 2, ref: "TQ-0002", title: "Site map", is: "later", until: "", why: "It starts in spring." }, { tid: 3, ref: "TQ-0003", title: "Badges", is: "wanted", why: "" }];
  world.queue = [{ sweep, why: "Nobody wrote on these in months." }, { item: { key: "msg:11", kind: "todo", mid: 11, who: "Erin Blake", title: "Order the badges" } }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); });
  world.walk.ready = true; fire(await until(() => $(el, "[data-tq-meta-begin]")), "click"); const list = await until(() => $(el, "[data-tq-meta-sweep]")), go = () => $(list, "[data-tq-meta-settle]"), row = (n) => $(list, `[data-tq-meta-old="${n}"]`);
  assert.deepEqual([...list.querySelectorAll("select")].map((x) => x.value), ["over", "later", "wanted"]); assert.match(list.textContent, /Nobody wrote on these/); assert.match(row(1).textContent, /TQ-0001 · Erin has it\./);
  assert.equal(go().disabled, true, "a later one with no day cannot go"); const set = (e, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), "value").set.call(e, v); fire(e, "input"); fire(e, "change"); };
  set($(row(2), "input"), "2027-03-01"); await until(() => !go().disabled); set($(row(3), "select"), "over"); await until(() => $(row(3), "select").value === "over");
  world.came = { did: "swept", each: { 1: { did: "closed", why: "Erin has it." }, 2: { did: "later", until: "Mon Mar 1" }, 3: { did: "kept", why: "it has to-dos open" } } }; fire(go(), "click");
  await until(() => $(el, '[data-tq-meta-item="msg:11"]')); assert.deepEqual(world.steps.filter(([x]) => !["word", "on"].includes(x)).at(-1), ["settle", "s0", { word: { 1: { is: "over", until: "" }, 2: { is: "later", until: "2027-03-01" }, 3: { is: "over", until: "" } } }]);
  assert.match(row(1).textContent, /Closed: Erin has it\./); assert.match(row(2).textContent, /Back Mon Mar 1\./); assert.match(row(3).textContent, /Left open: it has to-dos open\./); assert.ok(go().disabled); assert.deepEqual([...list.querySelectorAll("select")].map((x) => [x.value, x.disabled]), [["over", true], ["later", true], ["over", true]], "what he chose stands there, greyed");
  fire($(row(1), "[data-tq-meta-reopen]"), "click"); await until(() => world.steps.at(-1)[0] === "reopen"); assert.deepEqual(world.steps.at(-1), ["reopen", "s0", { tid: 1 }]); assert.equal(list.querySelectorAll("[data-tq-meta-reopen]").length, 1);
});

test("a line pressed while its file uploads moves on from what stood there then, and a card's press is said until it is heard", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.lists = {}; world.posts = []; world.talk = null; world.rev += 1;
  const idea = (n) => ({ item: { key: `idea:${n}`, kind: "idea", idea_kind: "rule", idea: n, title: `Venue ${n}`, action: { policy: { sender: "venue.example" } } } });
  world.queue = [idea(3), idea(4)]; const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.answer = null; });
  fire(await until(() => $(el, "[data-tq-meta-begin]")), "click"); await until(() => $(el, '[data-tq-meta-item="idea:3"] [data-tq-meta-move]')); const first = world.walk.focus;
  let up; world.answer = (url) => (url === "/api/prompt-file" ? new Promise((r) => { up = () => r({ path: "/tmp/plan.txt" }); }) : { ok: true });
  const pick = $(el, 'input[type="file"]'); Object.defineProperty(pick, "files", { configurable: true, value: [new window.File(["x"], "plan.txt", { type: "text/plain" })] }); pick.dispatchEvent(new window.Event("change", { bubbles: true }));
  await until(() => up); type(box(el), "Move on"); sendIt(el); await sleep(60);
  // ...another tab moves on while it uploads
  world.shown = world.shown.map((r) => (r.id === first ? { ...r, came: { did: "gone" } } : r)); put(world.queue.shift()); push("feed-changed"); await until(() => $(el, '[data-tq-meta-item="idea:4"] [data-tq-meta-move]'));
  up(); await until(() => lines().length === 1); assert.equal(lines()[0].at, first);
  world.answer = null; const now = world.walk.focus, card = $(el, '[data-tq-meta-item="idea:4"]'); await until(() => /Make it a rule/.test(card.textContent)); world.fails = 1; press(card, "Make it a rule");
  await until(() => world.steps.filter(([x]) => x === "did").length === 1); await sleep(3300); assert.deepEqual(world.steps.filter(([x]) => x === "did"), [["did", now], ["did", now]]);
});

test("a card that did what he pressed is no move on, a turn after it changes nothing shown, and a step that failed is tried again", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.lists = {}; world.posts = []; world.talk = null; world.rev += 1;
  const said = (id, text) => ({ kind: "turn", id, state: "done", steps: [{ k: "said", id: `${id}s`, text }], cards: [] });
  world.lists[7] = { items: [said("t:9", "The ledger is reconciled."), said("t:10", "The export is attached.")], asked: {}, asking: null };
  world.queue = [{ turn: "t:9", item: { key: "task:7", kind: "agentdone", tid: 7, ref: "TQ-0007", title: "Reconcile the ledger", summary: "Done" } }, { item: { key: "idea:3", kind: "idea", idea_kind: "rule", idea: 3, title: "File the venue's newsletters", action: { policy: { sender: "venue.example" } } } }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.lists = {}; });
  fire(await until(() => $(el, "[data-tq-meta-begin]")), "click"); const done = await until(() => /The ledger is reconciled/.test($(el, '[data-tq-meta-item="task:7"]')?.textContent) && $(el, '[data-tq-meta-item="task:7"]'));
  assert.doesNotMatch(done.textContent, /The export is attached/, "the turn that finished it then");
  // ...typed, his move on says which thing this tab shows
  type(box(el), "Move on"); sendIt(el); await until(() => lines().length === 1); assert.equal(lines()[0].at, world.walk.focus); await until(() => !$(el, "[data-tq-meta-move]").disabled);
  fire($(el, "[data-tq-meta-move]"), "click"); const idea = await until(() => $(el, '[data-tq-meta-item="idea:3"]')), at = world.walk.focus;
  assert.ok(await until(() => /Make it a rule/.test(idea.textContent)), idea.textContent); press(idea, "Make it a rule"); await until(() => world.steps.some(([x]) => x === "did")); assert.deepEqual(world.steps.at(-1), ["did", at]); assert.equal(world.steps.filter(([x]) => x === "move").length, 1);
  // ...the next one did not come at the first asking: asked again, with nothing written meanwhile
  world.queue = [{ item: { key: "task:8", kind: "agentdone", tid: 7, turn: "t:9", ref: "TQ-0008", title: "Send the export" } }]; world.fails = 1; world.shown = world.shown.map((r) => (r.id === at ? { ...r, came: { did: "gone" } } : r));
  push("feed-changed"); await until(() => world.steps.at(-1)[0] === "on"); assert.ok(!$(el, '[data-tq-meta-item="task:8"]')); await sleep(3300); assert.ok(await until(() => $(el, '[data-tq-meta-item="task:8"]')));
  // ...and what he left open can be walked again
  world.walk.left = true; world.came = { did: "kept" }; fire($(el, "[data-tq-meta-move]"), "click"); assert.match((await until(() => $(el, "[data-tq-meta-end]"))).textContent, /still in your inbox/); assert.ok($(el, "[data-tq-meta-begin]"));
});

test("while he talks to it on his phone the tab asks for nothing and says where, and his press brings it back", { timeout: 60000 }, async (t) => {
  world.decisions = [d(1, "Offsite agenda")]; world.posts = []; world.elsewhere = { channel: "whatsapp", label: "WhatsApp" };
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.elsewhere = null; });
  const away = await until(() => $(el, "[data-tq-meta-away]")); assert.match(away.textContent, /You are talking on WhatsApp/); assert.equal($(el, "[data-tq-meta-begin]"), null);
  // ...what was brought up here stands greyed, nothing in it to press, and so does the box; nothing is hidden
  put({ d: world.decisions[0], why: "Gail needs it today." }); world.walk.on = true; push("task-changed"); const next = await until(() => $(el, "[data-tq-meta-move]")), off = next.closest("fieldset");
  assert.ok(off?.disabled && off.contains($(el, '[data-tq-meta-decision="rv1"]')) && next.matches(":disabled"), "greyed where it stands"); assert.ok($(el, "[data-tq-box-off][inert] .tq-aui-input")); assert.ok($(el, "[data-tq-meta-new]").disabled);
  next.click(); await sleep(60); assert.equal(world.steps.length, 0); assert.ok(!$(el, "[data-tq-meta-away] button").matches(":disabled"));
  world.elsewhere = null; world.walk = { on: false, focus: null }; world.rev += 1; fire($(el, "[data-tq-meta-away] button"), "click");
  await until(() => $(el, "[data-tq-meta-begin]")); assert.ok(world.posts.some(([u]) => /handoff\/end/.test(u))); assert.ok(!world.posts.some(([u]) => /metachat\/(turn|focus)/.test(u)));
});

test("what it says is on the page as it is written, under his line, and once when it is whole", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.posts = []; fresh(); world.shown = [{ id: "q1", role: "user", text: "What is left?", at: "2026-12-30 09:00:00", state: "running" }];
  const page = (await mount())(() => {}), { el } = page, all = () => $(el, "[data-tq-meta-history]")?.textContent || ""; t.after(() => page.close());
  await until(() => /What is left/.test(all())); world.busy = true; push("task-changed"); await sleep(600);
  push("words", { line: "q0", text: "An older answer" }); await sleep(120); assert.doesNotMatch(all(), /An older answer/, "words of another line stand in no turn but its own"); push("words", { text: "Nobody's" }); await sleep(120); assert.doesNotMatch(all(), /Nobody's/);
  push("words", { line: "q1", text: "Two things" }); await until(() => /Two things/.test(all())); push("words", { line: "q1", text: "Two things need you." }); await until(() => /Two things need you\./.test(all()));
  assert.equal(all().split("Two things").length, 2, "one answer growing, not two"); assert.ok(all().indexOf("What is left") < all().indexOf("Two things"));
  world.busy = false; world.shown = [{ ...world.shown[0], state: "done" }, { id: "a1", role: "assistant", for: "q1", text: "Two things need you. Gail first.", at: "2026-12-30 09:00:02" }]; push("task-changed");
  await until(() => /Gail first/.test(all())); assert.equal(all().split("Two things").length, 2);
});

test("where nothing waits there is still a start: one press asks where everything stands, as his line", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.posts = []; const open = await mount(), page = open(() => {}), { el } = page; t.after(() => page.close());
  const up = await until(() => $(el, "[data-tq-meta-catch-up]")); assert.equal(up.textContent, "Catch me up"); assert.ok(!$(el, "[data-tq-meta-begin]"));
  fire(up, "click"); const sent = await until(() => world.posts.find(([u]) => u === "/api/metachat/turn")); assert.equal(sent[1].text, "Catch me up"); assert.ok(sent[1].line_id);
});
