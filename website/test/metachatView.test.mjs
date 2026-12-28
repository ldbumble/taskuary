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
const no = (status, detail) => Object.assign(new Error(detail), { response: { status, data: { detail } } }), noAnswer = () => { throw new Error("down"); };
globalThis.__serve = (m, url, body, config) => {
  if (m !== "get") { world.posts.push([url, body, config]); if (world.answer) return world.answer(url, body); return { ok: true }; }
  if (world.down) throw new Error("no answer"); world.reads.push(url);
  if (/^\/api\/metachat\/line\//.test(url)) { if (world.there?.includes(url.split("/").pop())) return {}; throw no(404, "That line never arrived."); }
  if (url === "/api/metachat") { return { rev: `r${world.rev}`, working: world.working || [], decisions: world.decisions, on_you: world.on_you || 0, inbox: world.inbox || {}, talk: world.talk || [], busy: false, old: !!world.old }; }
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

const Q = (tid, n, text = "Which plan should I renew?") => ({ id: `${tid}:ask:${tid}:q1#${n}`, tid, ref: `TQ-000${tid}`, title: "Renew the plan", kind: "question", sort: "question", state: "pending", what: text, rids: [], request: "q1", target: `q1#${n}` });
const asked = (n, more = {}) => ({ request_id: "q1", target: `q1#${n}`, text: "Which plan should I renew?", choices: ["Basic", "Pro"], open: true, answer: null, ...more });
const turn = (tid, q, live = {}) => ({ items: [{ kind: "turn", id: "t:1", state: "done", steps: [], cards: [] }], asked: { "t:1": [q] }, asking: q.open ? { ...q, kind: "input_needed", sid: "old", ...live } : null });
const onWay = () => Object.keys(localStorage).filter((k) => k.startsWith("tq-sending:")).map((k) => JSON.parse(localStorage.getItem(k)));
const box = (el) => $(el, "textarea[data-tq-meta-words]"), to = (el) => $(el, "[data-tq-meta-to]")?.textContent || "", sendIt = (el) => fire($(el, "[data-tq-meta-send]"), "click");
const type = (e, v) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(e, v); e.dispatchEvent(new window.Event("input", { bubbles: true })); };
const press = (el, w) => fire([...el.querySelectorAll("button")].find((b) => b.textContent.trim() === w), "click");
const showIt = async (el, id) => { fire(await until(() => $(el, `[data-tq-meta-show="${id}"]`)), "click"); return until(() => $(el, `[data-tq-meta-decision="${id}"]`)); };

test("his typed words outlive another decision, a slow send and an answer given elsewhere, and go to that question alone", { timeout: 60000 }, async (t) => {
  const q = Q(4, 1), other = d(5, "Offsite agenda");
  world.decisions = [q, other]; world.lists[4] = turn(4, asked(1)); world.posts = []; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = world.talk = null; localStorage.clear(); });
  await until(() => box(el)); assert.equal(to(el), "", "to MetaChat until a question is on the table");
  await showIt(el, q.id); await until(() => /Your answer to Renew the plan/.test(to(el))); type(box(el), "Basic");
  await showIt(el, other.id); await until(() => !to(el)); assert.equal(box(el).value, "", "never carried to another");
  await showIt(el, q.id); await until(() => to(el)); assert.equal(box(el).value, "Basic", "and there as he comes back");

  // ...one refused stands with why, whole, and is his to take back into that box
  world.answer = () => { throw no(409, "Not now."); }; sendIt(el); const back = await until(() => $(el, "[data-tq-meta-back]")); assert.equal(box(el).value, ""); assert.match($(el, "[data-tq-meta-under]").textContent, /Not now\./);
  assert.deepEqual(onWay().map((l) => [l.text, l.to, l.target]), [["Basic", 4, "q1#1"]]); type(box(el), "for a year"); await showIt(el, other.id); await until(() => !to(el)); fire(back, "click"); await until(() => !onWay().length && to(el)); assert.match(to(el), /Renew the plan/, "with that question on the table again"); assert.equal(box(el).value, "Basic\nfor a year");
  // ...one that never arrived goes again by the name it had, and stands until the server's row of it is read
  type(box(el), "Basic"); world.posts = []; world.answer = noAnswer; sendIt(el); const retry = await until(() => $(el, "[data-tq-meta-again]")); assert.match($(el, "[data-tq-meta-under]").textContent, /did not arrive/);
  let done; world.answer = () => new Promise((r) => { done = r; }); fire(retry, "click"); await until(() => done);
  const [a, b] = world.posts; assert.deepEqual([b[0], b[1].text, b[1].to, b[1].target, a[1].line_id === b[1].line_id, "why" in b[1]], ["/api/metachat/turn", "Basic", 4, "q1#1", true, false]);
  assert.ok([...el.querySelectorAll("[data-tq-chat-line]")].some((x) => /Basic/.test(x.textContent)), "drawn at once");
  type(box(el), "Basic, and tell Gail"); world.talk = [{ id: b[1].line_id, role: "user", line: b[1].line_id, text: "Basic", state: "done" }]; world.rev += 1; done({}); await until(() => !onWay().length); await sleep(120); assert.equal(box(el).value, "Basic, and tell Gail");

  // ...answered in its task meanwhile: his words stay, said as not sent, and are his to move
  world.answer = null; world.lists[4] = turn(4, asked(1, { open: false, answer: "Pro" })); world.decisions = [other]; push("task-changed", { task_id: 4 });
  await until(() => $(el, "[data-tq-meta-unsent]")); assert.equal(box(el).value, "Basic, and tell Gail"); fire($(el, "[data-tq-meta-aside]"), "click");
  await until(() => !to(el)); assert.equal(box(el).value, "Basic, and tell Gail"); assert.equal(world.posts.length, 2);
});

test("MetaChat hears what he says, a receipt says who has it, and one that fits no task is his to place", { timeout: 60000 }, async (t) => {
  const his = { id: "l1", line: "l1", role: "user", text: "the totals are wrong\nOPTIONS: a | b", files: ["C:/x/20261228-101010-abcdef-totals.pdf"] };
  world.decisions = []; world.posts = []; world.talk = [{ ...his, state: "pick", among: [{ tid: 1, title: "Invoices March" }, { tid: 2, title: "Invoices April" }] }];
  world.working = [{ tid: 3, title: "Venue" }]; world.inbox = { t: { word: "Tasks", n: 3 } }; world.rev += 1; const went = [];
  const page = (await mount())((tid) => went.push(tid)), { el } = page; t.after(() => { page.close(); world.talk = world.working = world.inbox = null; localStorage.clear(); sessionStorage.clear(); });
  const pick = await until(() => $(el, '[data-tq-meta-pick="2"]')), line = $(el, "[data-tq-chat-line]").textContent; assert.ok(line.includes("OPTIONS: a | b") && line.includes("totals.pdf"), "the exact words and files that go stand over it");
  fire(pick, "click"); await until(() => world.posts.length); assert.deepEqual(world.posts[0].slice(0, 2), ["/api/metachat/line/l1", { tid: 2 }]);
  world.talk = [{ ...his, state: "has", tid: 2, title: "Invoices April" }]; push("task-changed", { task_id: 2 });
  await until(() => /Sent to the agent on Invoices April\./.test($(el, "[data-tq-meta-under]")?.textContent));
  type(box(el), "what is left?"); sendIt(el); await until(() => world.posts.length > 1); assert.deepEqual([world.posts[1][1].text, "to" in world.posts[1][1]], ["what is left?", false]);
  assert.equal($(el, "[data-tq-meta-head]").textContent, "No waiting cards. 1 agent is working."); assert.ok(!$(el, "[data-tq-meta-all]"), "one line until he opens it");
  fire($(el, "[data-tq-meta-fold]"), "click"); await until(() => $(el, "[data-tq-meta-all]")); assert.match($(el, "[data-tq-meta-left]").textContent, /Tasks 3/); fire($(el, '[data-tq-meta-open="3"]'), "click"); assert.deepEqual(went, [3]);
});

test("he turns his box to MetaChat and back to the question, and a press held for a file goes with neither", { timeout: 60000 }, async (t) => {
  const q = Q(14, 1); world.decisions = [q]; world.lists[14] = turn(14, asked(1)); world.posts = []; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = null; localStorage.clear(); });
  let up; world.answer = (url) => (/prompt-file/.test(url) ? new Promise((r) => { up = r; }) : {});
  await showIt(el, q.id); await until(() => /Your answer/.test(to(el))); type(box(el), "Pro, see the quote");
  const room = box(el).closest("div[style], .MuiBox-root").parentElement, file = new window.File(["x"], "quote.pdf", { type: "application/pdf" }), drop = new window.Event("drop", { bubbles: true, cancelable: true });
  Object.defineProperty(drop, "dataTransfer", { value: { files: [file], types: ["Files"] } }); box(el).dispatchEvent(drop); await until(() => up); sendIt(el);
  fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => /No agent gets this/.test(to(el))); up({ path: "C:/x/quote.pdf" }); await sleep(150);
  const lines = () => world.posts.filter(([u]) => /metachat\/turn/.test(u)).map(([, b]) => b);
  assert.deepEqual(lines(), [], "held for the question, and he has turned away"); assert.equal(box(el).value, "");
  type(box(el), "what does Pro cost?"); sendIt(el); await until(() => lines().length); assert.deepEqual([lines()[0].ask, "to" in lines()[0], lines()[0].attachments], [true, false, []]);
  await until(() => !$(el, "[data-tq-meta-send]").querySelector("svg.MuiCircularProgress-svg")); fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => /Your answer/.test(to(el)));
  assert.equal(box(el).value, "Pro, see the quote"); sendIt(el); await until(() => lines().length > 1); assert.deepEqual([lines()[1].to, lines()[1].attachments], [14, ["C:/x/quote.pdf"]]);
});

test("two tabs hold their own drafts: the same words sent from each are two lines, each with its own files", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; localStorage.clear(); sessionStorage.clear();
  const open = await mount(), a = open(() => {}); let b; t.after(() => { a.close(); b?.close(); world.answer = world.talk = null; localStorage.clear(); sessionStorage.clear(); });
  await until(() => box(a.el)); type(box(a.el), "tell TQ-1 to add lunch"); assert.deepEqual([Object.keys(localStorage).filter((k) => k.startsWith("tq-unsent:")), sessionStorage.getItem("tq-unsent:meta:")], [[], "tell TQ-1 to add lunch"]);
  b = open(() => {}); await until(() => box(b.el)); type(box(b.el), "tell TQ-1 to add lunch"); world.answer = (url) => (/prompt-file/.test(url) ? { path: "C:/x/menu.pdf" } : noAnswer());
  const drop = new window.Event("drop", { bubbles: true, cancelable: true }); Object.defineProperty(drop, "dataTransfer", { value: { files: [new window.File(["x"], "menu.pdf", { type: "application/pdf" })], types: ["Files"] } });
  box(b.el).dispatchEvent(drop); await until(() => world.posts.length); sendIt(a.el); sendIt(b.el); const lines = () => world.posts.filter(([u]) => /metachat\/turn/.test(u)).map(([, x]) => x); await until(() => lines().length > 1);
  assert.notEqual(lines()[0].line_id, lines()[1].line_id); assert.deepEqual(lines().map((x) => x.attachments), [[], ["C:/x/menu.pdf"]]); await until(() => onWay().length === 2);
});

test("an answer lost on its way back is asked after by its name, never sent again; the refusal it met is there with it", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = world.talk = world.there = null; localStorage.clear(); sessionStorage.clear(); });
  await until(() => box(el)); type(box(el), "tell TQ-1 to add lunch");
  world.answer = (_, b) => { world.there = [b.line_id]; world.talk = [{ id: b.line_id, line: b.line_id, role: "user", text: b.text, files: [], state: "failed", why: "That task is closed.", tid: 1, title: "Offsite", among: [{ tid: 1, title: "Offsite" }] }]; world.rev += 1; return noAnswer(); };
  sendIt(el); await until(() => /Not sent to the agent on Offsite\. That task is closed\./.test($(el, "[data-tq-meta-under]")?.textContent)); await until(() => !onWay().length);
  assert.equal(world.posts.length, 1); assert.equal(el.querySelectorAll("[data-tq-chat-line]").length, 1);
  world.answer = null; fire($(el, "[data-tq-meta-back]"), "click"); await until(() => box(el).value); assert.equal(box(el).value, "tell TQ-1 to add lunch"); assert.deepEqual(world.posts[1].slice(0, 2), [`/api/metachat/line/${world.there[0]}`, {}]);
});

test("a line a closed page left on its way is asked after as the page opens: over long ago it goes, never there it is his", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.there = ["old1"]; world.rev += 1; for (const id of ["old1", "old2"]) localStorage.setItem(`tq-sending:${id}`, JSON.stringify({ line_id: id, text: `line ${id}`, attachments: ["C:/x/a.pdf"] }));
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.talk = world.there = null; localStorage.clear(); sessionStorage.clear(); });
  await until(() => $(el, "[data-tq-meta-back]")); assert.deepEqual(onWay().map((l) => l.line_id), ["old2"]); assert.match($(el, "[data-tq-meta-history]").textContent, /line old2/); assert.equal(world.posts.length, 0);
  fire($(el, "[data-tq-meta-back]"), "click"); await until(() => box(el).value); assert.equal(box(el).value, "line old2"); assert.ok(el.textContent.includes("a.pdf") && !onWay().length, "its file with it");
});

test("a browser that keeps nothing keeps his line on the page until an answer comes, and it goes again by the same name", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; const put = window.Storage.prototype.setItem; window.Storage.prototype.setItem = () => { throw new Error("full"); };
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); window.Storage.prototype.setItem = put; world.answer = world.talk = null; });
  await until(() => box(el)); type(box(el), "what is left?"); world.answer = noAnswer; sendIt(el); const again = await until(() => $(el, "[data-tq-meta-again]")); assert.match($(el, "[data-tq-chat-line]").textContent, /what is left\?/);
  world.answer = null; fire(again, "click"); await until(() => world.posts.length > 1); assert.equal(world.posts[0][1].line_id, world.posts[1][1].line_id);
});

test("whatever the Assistant answers, the page stays where he is: what it brings up is a link he presses", { timeout: 60000 }, async (t) => {
  world.decisions = [d(1, "Offsite agenda")]; world.talk = []; world.posts = []; world.rev += 1; const went = [], page = (await mount())((tid) => went.push(tid)), { el } = page, at = window.location.hash; t.after(() => { page.close(); world.answer = world.talk = null; localStorage.clear(); sessionStorage.clear(); });
  world.answer = (_, b) => { world.talk = [{ id: b.line_id, line: b.line_id, role: "user", text: b.text, state: "done" }, { id: "c2", role: "assistant", text: "Nothing was done. [Open Offsite agenda](#task=1)" }]; world.rev += 1; return { state: "done", open: "#task=1", show: 1 }; };
  await until(() => box(el)); type(box(el), "close the offsite one"); sendIt(el); const link = await until(() => [...el.querySelectorAll("a")].find((x) => x.textContent === "Open Offsite agenda")); await sleep(300);
  assert.deepEqual([window.location.hash, went, ids(el), link.getAttribute("href")], [at, [], [], "#task=1"]);
});

test("a count that may be behind says so once it has been asked again, and nothing is said to be clear", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.old = true; world.rev += 1; const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.old = false; world.talk = null; });
  const behind = () => /Not up to date/.test($(el, "[data-tq-meta-head]")?.textContent); await sleep(2500); assert.ok(!behind(), "not said for the beat a new count takes"); assert.ok(await until(behind)); assert.equal($(el, "[data-tq-meta-unread]"), null);
  world.old = false; push("feed-changed"); await until(() => /No waiting cards/.test($(el, "[data-tq-meta-head]").textContent)); assert.match($(el, "[data-tq-meta-head]").textContent, /No waiting cards/);
});

test("asked of MetaChat alone, it stays so when the question is settled elsewhere, until he says otherwise", { timeout: 60000 }, async (t) => {
  const q = Q(24, 1); world.decisions = [q]; world.lists[24] = turn(24, asked(1)); world.posts = []; world.talk = []; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.talk = null; localStorage.clear(); });
  await showIt(el, q.id); await until(() => /Your answer/.test(to(el))); fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => /No agent gets this/.test(to(el))); type(box(el), "what does Pro cost?");
  world.lists[24] = turn(24, asked(1, { open: false, answer: "Pro" })); world.decisions = []; push("task-changed", { task_id: 24 }); await until(() => /Write to agents too/.test(to(el)));
  assert.equal(box(el).value, "what does Pro cost?"); sendIt(el); await until(() => world.posts.length); assert.equal(world.posts[0][1].ask, true); assert.match(to(el), /No agent gets this/);
  fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => !to(el));
});

test("a line that did not finish is read again by its own row", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.posts = []; world.talk = [{ id: "l9", role: "user", line: "l9", text: "clear the FYIs", state: "unfinished" }]; world.rev += 1;
  const page = (await mount())(() => {}); t.after(() => { page.close(); world.talk = null; localStorage.clear(); });
  fire(await until(() => $(page.el, "[data-tq-meta-again]")), "click"); await until(() => world.posts.length); assert.deepEqual(world.posts[0].slice(0, 2), ["/api/metachat/line/l9", { again: true }]);
});

test("a choice pressed on its card goes the one way his typed answer does, bound to the question he saw", { timeout: 60000 }, async (t) => {
  const q = Q(6, 0); world.decisions = [q]; world.lists[6] = turn(6, asked(0), { resting: true }); world.posts = []; world.rev += 1;
  const page = (await mount())(() => {}), { el } = page; t.after(() => page.close());
  await showIt(el, q.id); await until(() => [...el.querySelectorAll("button")].some((b) => b.textContent.trim() === "Pro")); press(el, "Pro"); await until(() => world.posts.length);
  assert.deepEqual(world.posts.map(([u, b]) => [u, b.text, b.to, b.target]), [["/api/metachat/turn", "Pro", 6, "q1#0"]]);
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
  world.decisions = [ask]; world.on_you = 1; world.lists[8] = { items: [] };
  const page = (await mount())((tid) => went.push(tid)), { el } = page; t.after(() => { page.close(); delete world.lists[8]; world.on_you = 0; });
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
