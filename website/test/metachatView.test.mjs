// METACHAT DRAWN AND PRESSED (MetaChatView.jsx), on the real components with the server stood in: it opens on nothing, Show opens the decision it
// advertised though another comes first while his finger is down, a card pressed elsewhere is that card with its outcome, and an update moves
// nothing on his table. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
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
  "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "CustomEvent", "localStorage", "sessionStorage"]) {
  try { globalThis[k] = typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
}
globalThis.matchMedia = window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
const sockets = []; globalThis.WebSocket = window.WebSocket = class { constructor() { this.readyState = 1; sockets.push(this); } close() {} send() {} };

const row = (rid, Status = "pending") => ({ ReviewId: rid, TaskId: rid, Kind: "slot", DraftText: "Hi - the agenda is below. Alex", Status, CreatedAt: "2026-12-27 09:00:00",
  Deliver: JSON.stringify({ channel: "email", to: [`p${rid}@northwind.example`], cc: [], subject: `Agenda ${rid}`, slot: `s${rid}` }), After: 1, DraftBy: "agent:agent" });
const d = (rid, title) => ({ id: `rv${rid}`, tid: rid, ref: `TQ-000${rid}`, title, kind: "approval", sort: "email", state: "pending", what: `the email to p${rid}@northwind.example`, rids: [rid], request: null, since: 1798380000 + rid });
const world = { decisions: [], status: {}, lists: {}, reads: [], rev: 0, posts: [] };
globalThis.__serve = (m, url, body, config) => {
  if (m !== "get") { world.posts.push([url, body, config]); if (world.answer) return world.answer(url, body); return { ok: true }; }
  if (world.down) throw new Error("no answer"); world.reads.push(url);
  if (url === "/api/metachat") { const rows = !!body?.params?.rows, all = world.agents || []; (world.asked ||= []).push(rows);
    return { rev: `r${world.rev}${rows}`, working: all.filter((a) => a.state === "working").length, decisions: world.decisions, ...(rows ? { agents: all } : {}) }; }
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
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } })
    .then((out) => { const f = join(mkdtempSync(join(tmpdir(), "tq-metachat-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text); return import(pathToFileURL(f).href); });
  return (await P_).open;
};
const $ = (el, s) => el.querySelector(s), ids = (el) => [...el.querySelectorAll("[data-tq-meta-decision]")].map((e) => e.getAttribute("data-tq-meta-decision"));
const fire = (e, type) => e.dispatchEvent(new window.MouseEvent(type, { bubbles: true }));

test("MetaChat, from nothing on the table to a card settled elsewhere", { timeout: 60000 }, async (t) => {
  world.decisions = [d(1, "Offsite agenda")];
  const open = await mount(), page = open(() => {}), { el } = page;
  t.after(() => page.close());
  const show = await until(() => $(el, "[data-tq-meta-show]"));
  assert.deepEqual(ids(el), [], "nothing is on the table until he asks");
  assert.match($(el, "[data-tq-meta-line]").textContent, /Approve the email to p1@northwind\.example/);

  // ...his finger goes down on one, another comes in front of it, his finger comes up
  fire(show, "pointerdown");
  world.decisions = [d(2, "Venue"), d(1, "Offsite agenda")]; push("task-changed", { task_id: 2 });
  await until(() => /p2@northwind/.test($(el, "[data-tq-meta-line]").textContent));
  fire($(el, "[data-tq-meta-show]"), "click");
  await until(() => $(el, '[data-tq-meta-decision="rv1"] [data-tq-review-card]'));
  assert.deepEqual(ids(el), ["rv1"], "the decision he pressed on, not the one that came first by then");
  assert.ok([...el.querySelectorAll("button")].some((b) => /^Don.t send$/.test(b.textContent.trim())), "the task's own card, every press of it");

  // ...a hundred updates: no line added, the table and the focus where they were
  const at = document.activeElement, before = $(el, "[data-tq-meta-history]").textContent;
  for (let i = 0; i < 100; i++) push("task-changed", { task_id: 2 });
  await sleep(1500);
  assert.equal($(el, "[data-tq-meta-history]").textContent, before); assert.equal(document.activeElement, at); assert.deepEqual(ids(el), ["rv1"]);

  // ...settled in its task while the other is on the table: the same card, with what came of it
  world.status[1] = "rejected"; world.decisions = [d(2, "Venue")]; push("task-changed", { task_id: 1 });
  await until(() => /not sent/i.test($(el, '[data-tq-meta-decision="rv1"]').textContent));
  assert.match($(el, '[data-tq-meta-decision="rv1"]').textContent, /not sent/i);
  fire($(el, "[data-tq-meta-show]"), "click"); await until(() => $(el, '[data-tq-meta-decision="rv2"] [data-tq-review-card]'));
  assert.deepEqual(ids(el), ["rv1", "rv2"], "the settled card stays above it");
});

test("the top is one line until he opens it, and only then are the agents read; a row that needs him opens its card, on what stood under his finger, and any other opens its task", { timeout: 60000 }, async (t) => {
  const a = (tid, title, state) => ({ tid, title, state, word: "agent working", hint: "", since: 1798380000, runs: [], marks: [], step: null }), opened = [];
  world.decisions = [d(1, "Offsite agenda")]; world.status = {}; world.agents = [a(1, "Offsite agenda", "you"), a(3, "March invoices", "working")]; world.rev += 1;
  const page = (await mount())((tid) => opened.push(tid)), { el } = page; t.after(() => { page.close(); world.agents = null; });
  world.asked = []; await until(() => /needs/.test($(el, "[data-tq-meta-head]")?.textContent));
  assert.equal($(el, "[data-tq-meta-head]").textContent, "One thing needs you. 1 agent is working."); push("task-changed", { task_id: 3 }); await sleep(600);
  assert.ok(!$(el, "[data-tq-meta-thread]") && !world.asked.includes(true), "folded: no row drawn, and none asked for");
  const fold = $(el, "[data-tq-meta-fold]"); assert.equal(fold.getAttribute("aria-expanded"), "false"); fire(fold, "click");
  const row = await until(() => $(el, '[data-tq-meta-thread="1"]')); assert.equal(fold.getAttribute("aria-expanded"), "true"); assert.match(row.getAttribute("aria-label"), /^Offsite agenda\. Needs you: Approve the email/);
  fire(row, "click"); await until(() => $(el, '[data-tq-meta-decision="rv1"] [data-tq-review-card]')); assert.equal($(el, '[data-tq-meta-thread="1"]').getAttribute("aria-current"), "true");
  assert.equal($(el, "[data-tq-meta-line]").textContent, "", "the one on his table is not waiting a second time below it");
  fire($(el, '[data-tq-meta-thread="3"]'), "click"); assert.deepEqual([opened, ids(el)], [[3], ["rv1"]]);
  fire(fold, "click"); await until(() => !$(el, "[data-tq-meta-thread]")); assert.deepEqual(ids(el), ["rv1"], "folded again, his card stays");
});

const Q = (tid, n, text = "Which plan should I renew?") => ({ id: `${tid}:ask:${tid}:q1#${n}`, tid, ref: `TQ-000${tid}`, title: "Renew the plan", kind: "question", sort: "question", state: "pending", what: text, rids: [], request: "q1", target: `q1#${n}` });
const asked = (n, more = {}) => ({ request_id: "q1", target: `q1#${n}`, text: "Which plan should I renew?", choices: ["Basic", "Pro"], open: true, answer: null, ...more });
const turn = (tid, q, live = {}) => ({ items: [{ kind: "turn", id: "t:1", state: "done", steps: [], cards: [] }], asked: { "t:1": [q] }, asking: q.open ? { ...q, kind: "input_needed", sid: "old", ...live } : null });
const box = (el, id) => $(el, `[data-tq-meta-decision="${id}"] [data-tq-meta-words]`);
const type = (e, v) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(e, v); e.dispatchEvent(new window.Event("input", { bubbles: true })); };
const press = (el, w) => fire([...el.querySelectorAll("button")].find((b) => b.textContent.trim() === w), "click");
const showIt = async (el, id) => { fire(await until(() => $(el, `[data-tq-meta-show="${id}"]`)), "click"); return until(() => $(el, `[data-tq-meta-decision="${id}"]`)); };

test("his typed words outlive another decision, a slow send and an answer given elsewhere, and go to that question alone", { timeout: 60000 }, async (t) => {
  const q = Q(4, 1), other = d(5, "Offsite agenda");
  world.decisions = [q, other]; world.lists[4] = turn(4, asked(1)); world.posts = []; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = null; });
  await showIt(el, q.id); type(await until(() => box(el, q.id)), "Basic");
  await showIt(el, other.id); assert.equal(box(el, q.id).value, "Basic", "both stand open");

  // ...a slow send: what he types meanwhile is not what was taken
  let done; world.answer = () => new Promise((r) => { done = r; });
  fire($(el, `[data-tq-meta-decision="${q.id}"] [data-tq-meta-words]`).closest("section").querySelector("button.MuiButton-contained"), "click");
  await until(() => done); assert.deepEqual([world.posts[0][0], world.posts[0][1].text, world.posts[0][1].target], ["/api/tasks/4/assistant/messages", "Basic", "q1#1"]);
  type(box(el, q.id), "Basic, and tell Gail"); done({ ok: true }); await sleep(80);
  assert.equal(box(el, q.id).value, "Basic, and tell Gail");

  // ...answered in its task meanwhile: his words stand beside the settled question, said as not sent
  world.answer = null; world.lists[4] = turn(4, asked(1, { open: false, answer: "Pro" })); world.decisions = [other]; push("task-changed", { task_id: 4 });
  await until(() => $(el, "[data-tq-meta-unsent]")); assert.equal(box(el, q.id).value, "Basic, and tell Gail");
});

test("several cards stand open, pressed in any order; a Reply goes to its own card as he saw it, and one that changed since keeps his words", { timeout: 60000 }, async (t) => {
  const R = (rid, revision) => ({ ...d(rid, `Letter ${rid}`), reply: { review: rid, revision } });
  world.decisions = [R(21, "a"), R(22, "b")]; world.posts = []; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = null; });
  await showIt(el, "rv21"); await showIt(el, "rv22"); await until(() => el.querySelectorAll("[data-tq-review-card]").length === 2);
  const of = (id, s) => $(el, `[data-tq-meta-decision="${id}"] ${s}`);
  assert.ok(!box(el, "rv21"), "no box until he asks for one");
  fire(await until(() => of("rv21", "[data-tq-meta-reply]")), "click"); type(await until(() => box(el, "rv21")), "make it shorter");
  assert.match($(el, '[data-tq-meta-decision="rv21"]').textContent, /sets the card aside/);
  world.decisions = [R(21, "a2"), R(22, "b")]; push("task-changed", { task_id: 21 }); await sleep(600);
  world.answer = () => { throw Object.assign(new Error("409"), { response: { data: { detail: "That card changed or is over, so nothing was sent." } } }); };
  press(of("rv21", ""), "Send reply"); await until(() => /changed or is over/.test(of("rv21", "[role=alert]")?.textContent));
  assert.deepEqual([world.posts[0][0], world.posts[0][1].forward], ["/api/tasks/21/assistant/messages", { review: 21, revision: "a" }], "the card he was reading as he began");
  assert.equal(box(el, "rv21").value, "make it shorter"); world.answer = null;
  press(of("rv21", ""), "Send reply"); await until(() => world.posts.length === 2); assert.equal(world.posts[1][1].forward.revision, "a2", "looked at again, and sent again");
  assert.ok(of("rv22", "[data-tq-review-card]"), "the other stands as it was");
});

test("a choice of an agent at rest starts its next turn, as in its own chat, bound to the question he saw", { timeout: 60000 }, async (t) => {
  const q = Q(6, 0); world.decisions = [q]; world.lists[6] = turn(6, asked(0), { resting: true }); world.posts = []; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => page.close());
  await showIt(el, q.id); await until(() => [...el.querySelectorAll("button")].some((b) => b.textContent.trim() === "Pro")); press(el, "Pro"); await until(() => world.posts.length);
  assert.deepEqual(world.posts.map(([u, b]) => [u, b.text, b.target]), [["/api/tasks/6/assistant/messages", "Pro", "q1#0"]]);
});

test("a card that cannot be read says so and offers Try again; what waits is asked for until it is read", { timeout: 60000 }, async (t) => {
  const a = d(7, "Venue"); world.decisions = [a]; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.down = false; });
  await until(() => $(el, "[data-tq-meta-show]")); world.down = true; fire($(el, "[data-tq-meta-show]"), "click");
  await until(() => $(el, '[data-tq-meta-decision] [data-tq-meta-unread]')); assert.equal($(el, "[data-tq-meta-over]"), null, "never said to be over");
  world.down = false; press($(el, "[data-tq-meta-decision]"), "Try again"); await until(() => $(el, "[data-tq-review-card]"));
});

test("a card not in the list yet is read for until it is, and one held whose list no longer comes says so", { timeout: 60000 }, async (t) => {
  const a = d(13, "Signage"); world.decisions = [a]; world.lists[13] = { items: [] }; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.down = false; });
  await showIt(el, a.id); await sleep(400); delete world.lists[13]; world.rev += 1;
  assert.ok(await until(() => $(el, "[data-tq-review-card]")) || (await sleep(1500), $(el, "[data-tq-review-card]")), "asked again with no write to say so");
  world.down = true; push("task-changed", { task_id: 13 }); await until(() => $(el, "[data-tq-meta-decision] [data-tq-meta-unread]"));
  assert.ok($(el, "[data-tq-meta-decision] [data-tq-meta-unread]") && $(el, "[data-tq-review-card]"), "the card stays, said as not read again");
});

test("a slow card takes the keyboard once: he has moved on, and it stays where he is", { timeout: 60000 }, async (t) => {
  const a = d(8, "Catering"); world.decisions = [a, d(9, "Parking")]; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.down = false; });
  await until(() => $(el, "[data-tq-meta-show]")); world.down = true; await showIt(el, a.id); assert.ok($(el, "[data-tq-meta-decision]").contains(document.activeElement));
  const next = $(el, "[data-tq-meta-show]"); next.focus(); world.down = false; press($(el, "[data-tq-meta-decision]"), "Try again");
  await until(() => $(el, "[data-tq-review-card]")); await sleep(60); assert.equal(document.activeElement, next);
});

test("a permission its terminal stands on says where he gives it, with the way there, and that it is over once it is given", { timeout: 60000 }, async (t) => {
  const ask = { ...d(8, "Login fix"), sort: "permit", what: "Run npm install", rids: [], id: "ask:8" }, went = [];
  world.decisions = [ask]; world.lists[8] = { items: [] };
  const page = (await mount())((tid) => went.push(tid)), { el } = page; t.after(() => { page.close(); delete world.lists[8]; });
  assert.ok(await until(() => $(el, "[data-tq-meta-show]"))); assert.match($(el, "[data-tq-meta-head]").textContent, /^One thing needs you/);
  fire($(el, "[data-tq-meta-show]"), "click");
  const said = await until(() => $(el, "[data-tq-meta-over]")); assert.match(said.textContent, /Run npm install.*in its task/);
  fire([...el.querySelectorAll("[data-tq-meta-decision] button")].find((b) => /Open the task/.test(b.textContent)), "click"); assert.deepEqual(went, [8]);
  world.decisions = []; push("feed-changed");
  assert.ok(await until(() => /no longer waits on you/.test($(el, "[data-tq-meta-over]")?.textContent || "")));
});
test("a settled card is read no more, and one hidden with the tab reads nothing", { timeout: 60000 }, async (t) => {
  const a = d(10, "Badges"); world.decisions = [a]; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => page.close());
  await showIt(el, a.id); await until(() => $(el, "[data-tq-review-card]"));
  world.status[10] = "rejected"; world.decisions = []; push("task-changed", { task_id: 10 }); await until(() => /not sent/i.test($(el, "[data-tq-meta-decision]").textContent)); await sleep(1500);
  world.reads = []; for (let i = 0; i < 5; i++) push("task-changed", { task_id: 10 }); await sleep(1500);
  assert.deepEqual(world.reads.filter((u) => u.includes("/tasks/10/")), []); assert.match($(el, "[data-tq-meta-decision]").textContent, /not sent/i);
});

test("a stranger's Trust covers what its line had read, and a landing press names the work he saw", { timeout: 60000 }, async (t) => {
  const T = { ...d(11, "Printer quote"), id: "11:trust:11:1", key: "trust:11:1", sort: "trust", rids: [], what: "Trust Ray" }, L = { ...d(12, "Fix rounding"), id: "12:land:5", key: "land:5", sort: "land", rids: [], what: "the branch" };
  world.decisions = [T, L]; world.posts = []; world.rev += 1;
  world.lists[11] = { items: [], hold: { line: "You have not trusted ray@other.example yet.", person: "Trust Ray", seen: "ab12" } };
  world.lists[12] = { items: [{ kind: "turn", id: "t:1", state: "done", steps: [], cards: [{ id: "land:5", kind: "card", what: "land", status: "pending" }] }] };
  world.landing = { ask: true, own: true, ahead: 1, changed: 1, plus: 2, minus: 1, files: [], branch: "fix-rounding", base: "master", shown: "a@1", answers: [{ how: "merge", label: "Merge commit" }], proposal: { how: "merge", why: "ready" } };
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); window.close(); });
  await showIt(el, T.id); press(await until(() => $(el, "[data-tq-held-start]")), "Trust Ray"); await until(() => world.posts.length);
  assert.deepEqual([world.posts[0][0], world.posts[0][2].params], ["/api/tasks/11/trust", { seen: "ab12" }]);
  await showIt(el, L.id); fire(await until(() => $(el, '[data-tq-press="merge"]')), "click"); await until(() => world.posts.length > 1);
  assert.deepEqual(world.posts[1].slice(0, 2), ["/api/tasks/12/landing", { how: "merge", shown: "a@1" }]);
});
