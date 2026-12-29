// METACHAT DRAWN AND PRESSED (MetaChatView.jsx), on the real components with the server stood in: it opens on nothing, a row opens its
// own decision though another comes in front of it while his finger is down, a card pressed elsewhere is that card with its outcome, and an update moves
// nothing on his table. Invented people.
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
// ...the server's table, stood in: what was brought up (`shown`), and what comes next (`queue`)
Object.assign(world, { shown: [], walk: { on: false, focus: null }, queue: null, steps: [] });
const waitsNow = () => { const r = world.shown.find((x) => x.id === world.walk.focus); return !!r && !r.came && (!r.d || world.decisions.some((x) => x.id === r.d.id)); };
const put = (x) => { const r = { id: `s${world.steps.length}`, role: "shown", ...x }; world.shown = [...world.shown, r]; world.walk = { ...world.walk, focus: r.id }; };
const walks = ({ do: what, id, ...more }) => { world.steps.push([what, id, ...(Object.keys(more).length ? [more] : [])]); if (world.fails-- > 0) throw no(500, "down"); world.rev += 1; if (what === "settle" && world.refuse) throw no(409, world.refuse); if (what === "did") return { ok: true };
  if (what === "on" && world.walk.news && waitsNow()) { world.walk = { ...world.walk, news: false }; return { ok: true }; }
  if (what === "told") { world.shown = world.shown.map((r) => (r.id === id ? { ...r, came: { did: "read", keys: [...(r.came?.keys || []), ...more.keys] } } : r)); push("task-changed"); return { ok: true }; }
  if (what === "word") { world.shown = world.shown.map((r) => (r.id === id ? { ...r, word: { ...r.word, ...Object.fromEntries(Object.entries(more.word).filter(([t, w]) => !w.was || [w, ...w.was].some((x) => x.is === (r.word?.[t] || r.sweep.find((s) => `${s.tid}` === t)).is)).map(([t, { is, until }]) => [t, { is, until }])) } } : r)); push("task-changed"); return { ok: true }; }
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
  if (url === "/api/metachat") { world.since = body?.params?.since; return { earlier: world.earlier || 0, since: 0, rev: `r${world.rev}`, working: world.working || [], decisions: world.decisions, on_you: world.on_you || 0, inbox: world.inbox || {}, talk: [...(world.talk || []), ...world.shown], walk: { ...world.walk, ready: !!world.queue?.length && (!world.walk.on || !waitsNow()) }, busy: false, old: !!world.old }; }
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

test("MetaChat, from nothing on the table to a card settled elsewhere", { timeout: 60000 }, async (t) => {
  world.decisions = [d(1, "Offsite agenda")];
  fresh(); const open = await mount(), page = open(() => {}), { el } = page;
  t.after(() => page.close());
  const show = await until(() => $(el, "[data-tq-meta-show]"));
  assert.deepEqual(ids(el), [], "nothing is on the table until he asks");
  assert.ok($(el, "form[data-tq-one-box] textarea[data-tq-meta-words]"), "his box here is the one box New and every task draw (AgentSummary.OneBox)");
  assert.match($(el, "[data-tq-meta-line]").textContent, /The email to p1@northwind\.example is ready to send\./);

  // ...his finger goes down on one, another comes in front of it, his finger comes up
  fire(show, "pointerdown");
  world.decisions = [d(2, "Venue"), d(1, "Offsite agenda")]; push("task-changed", { task_id: 2 });
  await until(() => /p2@northwind/.test($(el, "[data-tq-meta-line]").textContent));
  fire(show, "click");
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
const kept = (id = "") => JSON.parse(sessionStorage.getItem(`tq-meta-box:${id}`)), err = (el) => $(el, "[data-tq-meta-err]")?.textContent || "";
const lines = () => world.posts.filter(([u]) => /metachat\/turn/.test(u)).map(([, b]) => b);
const box = (el) => $(el, "textarea[data-tq-meta-words]"), to = (el) => $(el, "[data-tq-meta-to]")?.textContent || "", sendIt = (el) => fire($(el, "[data-tq-meta-send]"), "click");
const type = (e, v) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(e, v); e.dispatchEvent(new window.Event("input", { bubbles: true })); };
const press = (el, w) => fire([...el.querySelectorAll("button")].find((b) => b.textContent.trim() === w), "click");
const showIt = async (el, id) => { fire(await until(() => $(el, `[data-tq-meta-show="${id}"]`)), "click"); return until(() => $(el, `[data-tq-meta-decision="${id}"]`)); };

test("his typed words outlive another decision, a slow send and an answer given elsewhere, and go to that question alone", { timeout: 60000 }, async (t) => {
  const q = Q(4, 1), other = d(5, "Offsite agenda");
  world.decisions = [q, other]; world.lists[4] = turn(4, asked(1)); world.posts = []; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = world.talk = null; localStorage.clear(); });
  await until(() => box(el)); assert.equal(to(el), "", "to MetaChat until a question is on the table");
  await showIt(el, q.id); await until(() => /Your answer to Renew the plan/.test(to(el))); type(box(el), "Basic");
  await showIt(el, other.id); await until(() => !to(el)); assert.equal(box(el).value, "", "never carried to another");
  await showIt(el, q.id); await until(() => to(el)); assert.equal(box(el).value, "Basic", "and there as he comes back");

  // ...one refused stays in that box with why, and is said over whichever box he is at, with a press back to it
  let no1; world.answer = () => new Promise((_, r) => { no1 = () => r(no(409, "Not now.")); }); sendIt(el); await until(() => no1); assert.equal(box(el).readOnly, true); await showIt(el, other.id); await until(() => !to(el)); no1();
  const back = await until(() => $(el, "[data-tq-meta-kept] button")); assert.match($(el, "[data-tq-meta-kept]").textContent, /Your answer to Renew the plan: Not now\./); assert.equal(box(el).value, ""); assert.equal(el.querySelectorAll("[data-tq-chat-line]").length, 0, "nothing the server does not have is drawn as said");
  fire(back, "click"); await until(() => /Renew the plan/.test(to(el))); assert.deepEqual([box(el).value, err(el)], ["Basic", "Not now."]);
  // ...one that never arrived goes again by the name it had; changed, it is another line
  world.posts = []; world.answer = noAnswer; sendIt(el); await until(() => /did not arrive/.test(err(el))); let done; world.answer = () => new Promise((r) => { done = r; }); sendIt(el); await until(() => done);
  const [a, b] = lines(); assert.deepEqual([b.text, b.to, b.target, a.line_id === b.line_id], ["Basic", 4, "q1#1", true]);
  world.talk = [{ id: b.line_id, role: "user", line: b.line_id, text: "Basic", state: "running" }]; world.rev += 1; push("task-changed", { task_id: 4 }); await until(() => box(el).value === ""); type(box(el), "and tell Gail"); done({}); await sleep(200);
  assert.equal(box(el).value, "and tell Gail", "the server has the first: what he types since is his next, and stays");
  world.answer = noAnswer; sendIt(el); await until(() => err(el)); type(box(el), "Basic, and tell Gail"); sendIt(el); await until(() => lines().length === 4); assert.notEqual(lines()[2].line_id, lines()[3].line_id); await until(() => err(el));

  // ...answered in its task meanwhile: his words stay, said as not sent, and are his to move
  world.answer = null; world.lists[4] = turn(4, asked(1, { open: false, answer: "Pro" })); world.decisions = [other]; push("task-changed", { task_id: 4 });
  await until(() => $(el, "[data-tq-meta-unsent]")); assert.equal(box(el).value, "Basic, and tell Gail"); fire($(el, "[data-tq-meta-aside]"), "click");
  await until(() => !to(el)); assert.equal(box(el).value, "Basic, and tell Gail"); assert.equal(lines().length, 4);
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
  assert.equal($(el, "[data-tq-meta-head]").textContent, "No waiting cards. 2 agents are working."); const fold = $(el, "[data-tq-meta-fold]"); assert.equal(fold.getAttribute("aria-expanded"), "false"); assert.match(fold.textContent, /2 working/); assert.ok(!$(el, "[data-tq-meta-all]"), "one row until he opens it");
  fire(fold, "click"); await until(() => $(el, "[data-tq-meta-all]")); assert.equal(el.querySelectorAll("[data-tq-meta-all] [data-tq-meta-open]").length, 2); fire($(el, '[data-tq-meta-open="3"]'), "click"); assert.deepEqual(went, [3]);
});

test("he turns his box to MetaChat and back to the question, and a press held for a file goes with neither", { timeout: 60000 }, async (t) => {
  const q = Q(14, 1); world.decisions = [q]; world.lists[14] = turn(14, asked(1)); world.posts = []; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = null; localStorage.clear(); });
  let up; world.answer = (url) => (/prompt-file/.test(url) ? new Promise((r) => { up = r; }) : {});
  await showIt(el, q.id); await until(() => /Your answer/.test(to(el))); type(box(el), "Pro, see the quote");
  const room = box(el).closest("div[style], .MuiBox-root").parentElement, file = new window.File(["x"], "quote.pdf", { type: "application/pdf" }), drop = new window.Event("drop", { bubbles: true, cancelable: true });
  Object.defineProperty(drop, "dataTransfer", { value: { files: [file], types: ["Files"] } }); box(el).dispatchEvent(drop); await until(() => up); sendIt(el);
  fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => /No agent gets this/.test(to(el))); up({ path: "C:/x/quote.pdf" }); await sleep(150);
  assert.deepEqual(lines(), [], "held for the question, and he has turned away"); assert.equal(box(el).value, "");
  type(box(el), "what does Pro cost?"); sendIt(el); await until(() => lines().length); assert.deepEqual([lines()[0].ask, "to" in lines()[0], lines()[0].attachments], [true, false, []]);
  await until(() => !$(el, "[data-tq-meta-send]").querySelector("svg.MuiCircularProgress-svg")); fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => /Your answer/.test(to(el)));
  assert.equal(box(el).value, "Pro, see the quote"); sendIt(el); await until(() => lines().length > 1); assert.deepEqual([lines()[1].to, lines()[1].attachments], [14, ["C:/x/quote.pdf"]]);
});

test("two tabs hold their own drafts: the same words sent from each are two lines, each with its own files", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; localStorage.clear(); sessionStorage.clear();
  const open = await mount(), a = open(() => {}); let b; t.after(() => { a.close(); b?.close(); world.answer = world.talk = null; localStorage.clear(); sessionStorage.clear(); });
  await until(() => box(a.el)); type(box(a.el), "tell TQ-1 to add lunch"); await until(() => kept()?.text === "tell TQ-1 to add lunch"); assert.equal(Object.keys(localStorage).filter((k) => /meta/.test(k)).length, 0); sessionStorage.clear();
  b = open(() => {}); await until(() => box(b.el)); type(box(b.el), "tell TQ-1 to add lunch"); world.answer = (url) => (/prompt-file/.test(url) ? { path: "C:/x/menu.pdf" } : noAnswer());
  const drop = new window.Event("drop", { bubbles: true, cancelable: true }); Object.defineProperty(drop, "dataTransfer", { value: { files: [new window.File(["x"], "menu.pdf", { type: "application/pdf" })], types: ["Files"] } });
  box(b.el).dispatchEvent(drop); await until(() => world.posts.length); sendIt(a.el); sendIt(b.el); await until(() => lines().length > 1);
  assert.notEqual(lines()[0].line_id, lines()[1].line_id); assert.deepEqual(lines().map((x) => x.attachments).sort(), [[], ["C:/x/menu.pdf"]]);
});

test("an answer lost on its way back is that line's row, never sent again, and let go from there", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.answer = world.talk = null; sessionStorage.clear(); });
  await until(() => box(el)); type(box(el), "tell TQ-1 to add lunch"); let id;
  world.answer = (_, b) => { id = b.line_id; world.talk = [{ id, line: id, role: "user", text: b.text, files: [], state: "failed", why: "That task is closed.", tid: 1, ref: "TQ-0001", title: "Offsite", among: [{ tid: 1, ref: "TQ-0001", title: "Offsite" }] }]; world.rev += 1; return noAnswer(); };
  sendIt(el); await until(() => /Not sent to the agent on TQ-0001 Offsite\. That task is closed\./.test($(el, "[data-tq-meta-under]")?.textContent)); await until(() => box(el).value === "" && !err(el));
  assert.equal(world.posts.length, 1); assert.equal(el.querySelectorAll("[data-tq-chat-line]").length, 1);
  world.answer = null; fire($(el, "[data-tq-meta-letgo]"), "click"); await until(() => world.posts.length > 1); assert.deepEqual(world.posts[1].slice(0, 2), [`/api/metachat/line/${id}`, {}]);
});

test("closed on a line that never arrived, the page opens with it in its box, files and all, and it goes by the name it had", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; const line = { text: "what is left?", attachments: ["C:/x/a.pdf"], line_id: "old2" };
  sessionStorage.setItem("tq-meta-box:", JSON.stringify({ text: "what is left?", files: [{ path: "C:/x/a.pdf", name: "a.pdf", key: "C:/x/a.pdf", url: "" }], sent: { line, typed: "what is left?" } }));
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.talk = null; sessionStorage.clear(); });
  await until(() => box(el)?.value && el.textContent.includes("a.pdf")); await sleep(100); assert.equal(world.posts.length, 0, "nothing goes by itself"); sendIt(el); await until(() => lines().length);
  assert.deepEqual(lines()[0], line); await until(() => box(el).value === "" && !el.textContent.includes("a.pdf")); assert.equal(kept(), null);
});

test("a browser that keeps nothing keeps his line in the box until an answer comes, and it goes again by the same name", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.talk = []; world.posts = []; world.rev += 1; const put = window.Storage.prototype.setItem; window.Storage.prototype.setItem = () => { throw new Error("full"); };
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); window.Storage.prototype.setItem = put; world.answer = world.talk = null; });
  await until(() => box(el)); type(box(el), "what is left?"); world.answer = noAnswer; sendIt(el); await until(() => err(el)); assert.equal(box(el).value, "what is left?");
  world.answer = null; sendIt(el); await until(() => lines().length > 1); assert.equal(lines()[0].line_id, lines()[1].line_id); await until(() => !box(el).value);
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

test("asked of MetaChat alone, it stays so when the question is settled elsewhere, until he says otherwise", { timeout: 60000 }, async (t) => {
  const q = Q(24, 1); world.decisions = [q]; world.lists[24] = turn(24, asked(1)); world.posts = []; world.talk = []; world.rev += 1;
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); world.talk = null; localStorage.clear(); });
  await showIt(el, q.id); await until(() => /Your answer/.test(to(el))); fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => /No agent gets this/.test(to(el))); type(box(el), "what does Pro cost?");
  world.lists[24] = turn(24, asked(1, { open: false, answer: "Pro" })); world.decisions = []; push("task-changed", { task_id: 24 }); await until(() => /Write to agents too/.test(to(el)));
  assert.equal(box(el).value, "what does Pro cost?"); sendIt(el); await until(() => world.posts.length); assert.equal(world.posts[0][1].ask, true); assert.match(to(el), /No agent gets this/);
  fire($(el, "[data-tq-meta-aside]"), "click"); await until(() => !to(el));
});

test("a line that did not finish is read again by its own row", { timeout: 60000 }, async (t) => {
  world.decisions = []; world.posts = []; world.talk = [{ id: "l9", role: "user", line: "l9", text: "clear the FYIs", state: "unfinished" }]; world.rev += 1;
  fresh(); const page = (await mount())(() => {}); t.after(() => { page.close(); world.talk = null; localStorage.clear(); });
  fire(await until(() => $(page.el, "[data-tq-meta-again]")), "click"); await until(() => world.posts.length); assert.deepEqual(world.posts[0].slice(0, 2), ["/api/metachat/line/l9", { again: true }]);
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
  await until(() => $(el, "[data-tq-meta-show]")); world.cardless = true; fire($(el, "[data-tq-meta-show]"), "click");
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
  await until(() => $(el, "[data-tq-meta-show]")); world.cardless = true; await showIt(el, a.id); assert.ok(await until(() => $(el, "[data-tq-meta-decision]").contains(document.activeElement)));
  await until(() => [...$(el, "[data-tq-meta-decision]").querySelectorAll("button")].some((button) => button.textContent === "Try again"));
  const next = $(el, '[data-tq-meta-show="rv9"]'); next.focus(); world.cardless = false; press($(el, "[data-tq-meta-decision]"), "Try again");
  await until(() => $(el, "[data-tq-review-card]")); await sleep(60); assert.equal(document.activeElement, next);
});

test("a permission its terminal stands on says where he gives it, with the way there, and that it is over once it is given", { timeout: 60000 }, async (t) => {
  const ask = { ...d(8, "Login fix"), sort: "permit", what: "Run npm install", rids: [], id: "ask:8" }, went = [];
  world.decisions = [ask]; world.on_you = 1; world.lists[8] = { items: [] };
  fresh(); const page = (await mount())((tid) => went.push(tid)), { el } = page; t.after(() => { page.close(); delete world.lists[8]; world.on_you = 0; });
  assert.ok(await until(() => $(el, "[data-tq-meta-show]"))); assert.match($(el, "[data-tq-meta-head]").textContent, /^One thing needs you/);
  fire($(el, "[data-tq-meta-show]"), "click");
  const said = await until(() => $(el, "[data-tq-meta-over]")); assert.match(said.textContent, /Run npm install.*in its task/);
  fire([...el.querySelectorAll("[data-tq-meta-decision] button")].find((b) => /Open the task/.test(b.textContent)), "click"); assert.deepEqual(went, [8]);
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
  const T = { ...d(11, "Printer quote"), id: "11:trust:11:1", key: "trust:11:1", sort: "trust", rids: [], what: "Trust Ray" }, L = { ...d(12, "Fix rounding"), id: "12:land:5", key: "land:5", sort: "land", rids: [], what: "the branch" };
  world.decisions = [T, L]; world.posts = []; world.rev += 1;
  world.lists[11] = { items: [], hold: { line: "You have not trusted ray@other.example yet.", person: "Trust Ray", seen: "ab12" } };
  world.lists[12] = { items: [{ kind: "turn", id: "t:1", state: "done", steps: [], cards: [{ id: "land:5", kind: "card", what: "land", status: "pending" }] }] };
  world.landing = { ask: true, own: true, ahead: 1, changed: 1, plus: 2, minus: 1, files: [], branch: "fix-rounding", base: "master", shown: "a@1", answers: [{ how: "merge", label: "Merge commit" }], proposal: { how: "merge", why: "ready" } };
  fresh(); const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); window.close(); });
  await showIt(el, T.id); press(await until(() => $(el, "[data-tq-held-start]")), "Trust Ray"); await until(() => world.posts.length);
  assert.deepEqual([world.posts[0][0], world.posts[0][2].params], ["/api/tasks/11/trust", { seen: "ab12" }]);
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
  world.came = { did: "closed", why: "the ledger was reconciled" }; fire($(el, '[data-tq-meta-item="task:7"] [data-tq-meta-move]'), "click");
  await until(() => $(el, '[data-tq-meta-item="msg:11"]')); const was = $(el, '[data-tq-meta-item="task:7"]'); assert.match(was.textContent, /Closed: the ledger was reconciled/); assert.equal(el.querySelectorAll("[data-tq-meta-move]").length, 1);
  assert.equal($(el, '[data-tq-meta-item="msg:11"] [data-tq-meta-why]').textContent, "Erin waits on them."); assert.ok(!$(was, "[data-tq-meta-why]"));
  fire($(was, "[data-tq-meta-reopen]"), "click"); await until(() => /It is back\./.test(was.textContent)); assert.ok(!$(was, "[data-tq-meta-reopen]"));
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
  assert.deepEqual([...told.querySelectorAll("h2")].map((x) => x.textContent), ["Finished 1 \u2304", "FYI 2 \u2304"]); assert.equal(told.querySelectorAll("[data-tq-meta-tell]").length, 3);
  assert.match(told.textContent, /All 40 lines match/); assert.match(told.textContent, /Erin Blake · Back on Monday/); assert.doesNotMatch(told.textContent, /The ledger is reconciled/);
  const steps = world.steps.length; fire(line("a"), "click"); await until(() => /The ledger is reconciled/.test(told.textContent)); assert.equal(line("a").getAttribute("aria-expanded"), "true");
  fire(line("a"), "click"); await until(() => !/The ledger is reconciled/.test(told.textContent)); assert.equal(world.steps.length, steps, "opening it moves nothing");
  fire($(told, "[data-tq-meta-reopen]"), "click"); await until(() => /It is back\./.test(told.textContent));
});

// ...the browser's own word on what is on his screen, given by the test
const screens = (t) => { const all = []; globalThis.IntersectionObserver = class { constructor(f) { this.f = f; this.els = new Set(); all.push(this); } observe(e) { this.els.add(e); } disconnect() { this.els.clear(); } };
  Object.defineProperty(document, "hidden", { configurable: true, value: false }); t.after(() => { delete globalThis.IntersectionObserver; delete document.hidden; }); return (sel, ratio = 1) => { for (const io of all) for (const e of io.els) if (e.matches(sel)) io.f([{ target: e, isIntersecting: ratio > 0, intersectionRatio: ratio }]); }; };
test("only a line that was on his screen for a while is said to be read, again until it is heard, and not once he had it brought back", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1; const on = screens(t), line = (k) => `[data-tq-meta-line-of="${k}"]`, said = () => world.steps.filter(([x]) => x === "told");
  world.shown = [{ id: "n1", role: "shown", day: "The lift is fixed, and parking changes.", news: ["a", "b", "c"].map((key) => ({ key, kind: "fyi", under: "FYI", mid: 11, who: "Paula Vance", title: key })) }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); }); const box = await until(() => $(el, "[data-tq-meta-news]")); assert.match($(box, "[data-tq-meta-day]").textContent, /The lift is fixed/);
  await sleep(900); assert.deepEqual(said(), [], "drawn is not seen"); on(line("a")); on(line("b")); await sleep(200); on(line("b"), 0.02); on(line("c"), 0.02); world.fails = 1; for (let i = 0; i < 3 && said().length < 2; i++) await until(() => said().length > 1);
  assert.deepEqual(said()[0], ["told", "n1", { keys: ["a"] }]); assert.deepEqual(said()[1], said()[0], "not heard, it is said again"); await until(() => /1 of 3 marked read/.test(box.textContent));
  fire($(box, "[data-tq-meta-under-of]"), "click"); await until(() => !$(box, line("c"))); fire($(box, "[data-tq-meta-under-of]"), "click"); await until(() => $(box, line("c"))); on(line("c")); await until(() => /2 of 3 marked read/.test(box.textContent)); assert.deepEqual(said().at(-1)[2], { keys: ["c"] });
  world.shown = world.shown.map((r) => ({ ...r, came: { ...r.came, back: true, undone: true } })); push("task-changed"); await until(() => /It is back/.test(box.textContent)); const n = said().length; on(line("a")); on(line("b")); await sleep(900); assert.equal(said().length, n);
});

test("more than his screen holds is folded, the longest first and no more than that", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1; const say = (key, under) => ({ key, kind: "fyi", under, mid: 11, who: "Paula Vance", title: key }), P = window.HTMLElement.prototype, was = Object.getOwnPropertyDescriptor(P, "offsetHeight");
  Object.defineProperty(P, "offsetHeight", { configurable: true, get() { return 25 * this.querySelectorAll("[data-tq-meta-line-of]").length; } }); Object.defineProperty(P, "clientHeight", { configurable: true, get: () => 100 }); t.after(() => { Object.defineProperty(P, "offsetHeight", was); delete P.clientHeight; });
  world.shown = [{ id: "n1", role: "shown", news: [say("a", "Reports"), say("b", "Reports"), ...[1, 2, 3, 4, 5].map((n) => say(`f${n}`, "FYI")), say("c", "Advisor")] }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); }); await until(() => $(el, "[data-tq-meta-news]")); assert.deepEqual([...el.querySelectorAll("[data-tq-meta-line-of]")].map((x) => x.getAttribute("data-tq-meta-line-of")), ["a", "b", "c"]);
});

test("what he chose on the list is kept as he chooses it, through a card that comes over it and a page opened anew, and another tab's choice is seen", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = [d(1, "Offsite agenda")]; world.status = {}; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "l1" };
  world.shown = [{ id: "l1", role: "shown", sweep: [{ tid: 1, ref: "TQ-0001", title: "Order a scanner", is: "over", why: "" }, { tid: 2, ref: "TQ-0002", title: "Site map", is: "over", why: "" }] }];
  const open = await mount(); let page = open(() => {}); t.after(() => { page.close(); fresh(); }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); };
  await until(() => sel(1)); world.fails = 1; set(1, "wanted"); await until(() => world.shown[0].word); assert.deepEqual(world.shown[0].word, { 1: { is: "wanted", until: "" } }); assert.equal(sel(1).value, "wanted");
  fire(await until(() => $(page.el, "[data-tq-meta-line] [data-tq-meta-show]")), "pointerdown"); fire($(page.el, "[data-tq-meta-line] [data-tq-meta-show]"), "click"); await until(() => world.walk.focus !== "l1"); world.decisions = []; world.walk = { ...world.walk, focus: "l1" }; push("task-changed");
  await until(() => sel(1)); assert.equal(sel(1).value, "wanted"); page.close(); page = open(() => {}); await until(() => sel(1)); assert.deepEqual([sel(1).value, sel(2).value], ["wanted", "over"]);
  world.shown = world.shown.map((r) => (r.id === "l1" ? { ...r, word: { ...r.word, 2: { is: "wanted", until: "" } } } : r)); push("task-changed"); await until(() => sel(2).value === "wanted"); assert.equal(sel(2).value, "wanted");
});

test("what he types is about what stood there as he began it, a thing moved on from brings no other under his words, and a late choice writes over none made since", { timeout: 60000 }, async (t) => {
  const list = (id, tid) => ({ id, role: "shown", sweep: [{ tid, ref: `TQ-000${tid}`, title: `Order ${tid}`, is: "over", why: "" }] });
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "a" }; world.shown = [list("a", 1)];
  const open = await mount(); let page = open(() => {}); t.after(() => { page.close(); fresh(); }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); };
  await until(() => sel(1)); type(box(page.el), "yes, clo"); world.shown = [{ ...list("a", 1), came: { did: "kept" } }, list("b", 2)]; world.walk = { on: true, focus: "b" }; push("task-changed"); await until(() => sel(2)); page.close(); page = open(() => {}); await until(() => sel(2));
  type(box(page.el), "yes, close them"); sendIt(page.el); await until(() => lines().length === 1); assert.deepEqual([lines()[0].at, lines()[0].word], ["a", { 1: { is: "over", until: "" } }]); await until(() => !box(page.el).value && !$(page.el, "[data-tq-meta-move]").disabled);
  type(box(page.el), "yes"); sendIt(page.el); await until(() => lines().length === 2); assert.equal(lines()[1].at, "b", "a line begun since is about this one"); await until(() => !box(page.el).value && !$(page.el, "[data-tq-meta-move]").disabled);
  // ...his choice was not heard, and another tab made one since
  world.fails = 1; set(2, "wanted"); await until(() => world.steps.some(([x]) => x === "word")); world.shown = world.shown.map((r) => (r.id === "b" ? { ...r, word: { 2: { is: "later", until: "2027-03-01" } } } : r)); await until(() => sel(2).value === "later"); assert.equal(sel(2).value, "later"); assert.equal(world.shown[1].word[2].is, "later");
  type(box(page.el), "and wh"); world.queue = [{ item: { key: "msg:11", kind: "todo", mid: 11, who: "Erin Blake", title: "Order the badges" } }]; fire($(page.el, "[data-tq-meta-move]"), "click"); await until(() => $(page.el, "[data-tq-meta-came]")); await sleep(700); assert.ok(!$(page.el, '[data-tq-meta-item="msg:11"]'), "nothing comes under his words");
  assert.ok($(page.el, "[data-tq-meta-begin]"), "and the next is there to bring"); fire($(page.el, "[data-tq-meta-begin]"), "click"); await until(() => $(page.el, '[data-tq-meta-item="msg:11"]')); assert.equal(box(page.el).value, "and wh");
  assert.ok(!world.steps.some(([x]) => x === "begin"), "it goes on, and starts nothing over"); await until(() => !$(page.el, "[data-tq-meta-begin]")); assert.ok(!$(page.el, "[data-tq-meta-begin]"));
  world.queue = [{ item: { key: "msg:12", kind: "todo", mid: 12, who: "Gail Moreno", title: "Water the plants" } }]; await until(() => !$(page.el, "[data-tq-meta-move]").disabled); fire($(page.el, "[data-tq-meta-move]"), "click"); await until(() => $(page.el, "[data-tq-meta-begin]"));
  type(box(page.el), ""); await until(() => $(page.el, '[data-tq-meta-item="msg:12"]')); assert.ok($(page.el, '[data-tq-meta-item="msg:12"]')); assert.ok(!$(page.el, "[data-tq-meta-begin]"));
});

test("what he chooses on a list himself while he writes his yes to it is in what he says yes to, and is there first", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "a" }; world.shown = [{ id: "a", role: "shown", sweep: [1, 2].map((tid) => ({ tid, ref: `TQ-000${tid}`, title: `Order ${tid}`, is: "over", why: "" })) }];
  const page = (await mount())(() => {}); t.after(() => { page.close(); fresh(); world.answer = null; }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); };
  await until(() => sel(1)); type(box(page.el), "yes, clo"); await sleep(30); set(1, "wanted"); await sleep(30); let had; world.answer = () => { had = world.shown[0].word?.[1]?.is; return { ok: true }; }; type(box(page.el), "yes, close them"); sendIt(page.el);
  await until(() => lines().length === 1); assert.deepEqual([lines()[0].at, lines()[0].word], ["a", { 1: { is: "wanted", until: "" }, 2: { is: "over", until: "" } }]); assert.equal(had, "wanted");
});

for (const how of ["his yes", "his press"]) test(`choices made while an earlier one is still on its way are all there before ${how}`, { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "a" }; world.shown = [{ id: "a", role: "shown", sweep: [1, 2, 3].map((tid) => ({ tid, ref: `TQ-000${tid}`, title: `Order ${tid}`, is: "over", why: "" })) }];
  const page = (await mount())(() => {}); t.after(() => { page.close(); fresh(); world.answer = world.hold = null; localStorage.clear(); sessionStorage.clear(); }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); };
  await until(() => sel(1)); type(box(page.el), "yes, close them"); await sleep(30); let free, had; world.hold = new Promise((r) => { free = r; }); world.answer = () => { had = Object.values(world.shown[0].word || {}).map((w) => w.is); return { ok: true }; };
  set(1, "wanted"); await sleep(30); set(2, "wanted"); await sleep(30); set(3, "wanted"); await sleep(30);
  if (how === "his yes") sendIt(page.el); else fire($(page.el, "[data-tq-meta-settle]"), "click");
  await sleep(60); assert.equal(lines().length, 0); assert.ok(!world.steps.filter(([x]) => x === "settle").length, "nothing goes ahead of them"); free();
  if (how === "his yes") { await until(() => lines().length === 1); assert.deepEqual(had, ["wanted", "wanted", "wanted"]); assert.deepEqual(Object.values(lines()[0].word).map((w) => w.is), ["wanted", "wanted", "wanted"]); return; }
  await until(() => world.steps.filter(([x]) => x === "settle").length); const at = world.steps.findIndex(([x]) => x === "settle"), last = world.steps.slice(0, at).filter(([x]) => x === "word").at(-1);
  assert.deepEqual(Object.values(world.shown[0].word).map((w) => w.is), ["wanted", "wanted", "wanted"]); assert.ok(last);
});

test("a list is approved as it stands before him or not at all: a choice not yet heard goes first and lives through a reload, and one kept in another tab is shown to him", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.posts = []; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "l1" };
  world.shown = [{ id: "l1", role: "shown", sweep: [{ tid: 1, ref: "TQ-0001", title: "Order a scanner", is: "over", why: "" }, { tid: 2, ref: "TQ-0002", title: "Site map", is: "over", why: "" }] }];
  const open = await mount(); let page = open(() => {}); t.after(() => { page.close(); fresh(); world.refuse = null; }); const sel = (n) => $(page.el, `[data-tq-meta-old="${n}"] select`), set = (n, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(sel(n)), "value").set.call(sel(n), v); fire(sel(n), "change"); }, did = (k) => world.steps.filter(([x]) => x === k);
  await until(() => sel(1)); world.fails = 1; set(1, "wanted"); await until(() => did("word").length); page.close(); assert.ok(!world.shown[0].word, "never heard"); page = open(() => {});
  await until(() => sel(1)); assert.equal(sel(1).value, "wanted", "what he chose is there in the page opened anew"); await until(() => world.shown[0].word); assert.equal(world.shown[0].word[1].is, "wanted");
  type(box(page.el), "yes, go ahead"); sendIt(page.el); await until(() => lines().length === 1); assert.deepEqual([lines()[0].at, lines()[0].word[1].is, lines()[0].word[2].is], ["l1", "wanted", "over"], "his words go with the list as it stood"); await until(() => !$(page.el, "[data-tq-meta-settle]").disabled);
  world.refuse = "This list changed since you saw it, so nothing was done. This is how it stands now."; world.shown = world.shown.map((r) => ({ ...r, word: { ...r.word, 2: { is: "wanted", until: "" } } })); fire($(page.el, "[data-tq-meta-settle]"), "click");
  await until(() => $(page.el, "[data-tq-meta-stuck]")); assert.match($(page.el, "[data-tq-meta-stuck]").textContent, /changed since you saw it/); await until(() => sel(2).value === "wanted"); assert.equal(sel(2).value, "wanted"); assert.ok(!$(page.el, "[data-tq-meta-settle]").disabled);
  world.refuse = null; set(1, "over"); await sleep(30); fire($(page.el, "[data-tq-meta-settle]"), "click"); await until(() => did("settle").length > 1); const at = world.steps.findLastIndex(([x]) => x === "settle"); assert.equal(world.steps.slice(0, at).filter(([x]) => x === "word").at(-1)[2].word[1].is, "over"); assert.equal(world.steps[at][2].word[1].is, "over");
});

test("what is new for him to know is told as he pauses over what stands on his table, and what is older is asked for", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1; const item = { key: "msg:11", kind: "todo", mid: 11, who: "Erin Blake", title: "Order the badges" };
  world.walk = { on: true, focus: "i1", news: true }; world.shown = [{ id: "i1", role: "shown", item }]; world.earlier = 1798300000; const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.earlier = 0; });
  await until(() => $(el, "[data-tq-meta-item]")); const beat = setInterval(() => window.dispatchEvent(new window.Event("pointermove")), 500); await sleep(7000); assert.ok(!world.steps.length, "not while he is at it"); clearInterval(beat);
  for (let i = 0; i < 3 && !world.steps.length; i++) await until(() => world.steps.length); assert.deepEqual(world.steps[0], ["on", null]);
  const room = $(el, "[data-tq-meta-history]"); Object.defineProperty(room, "scrollHeight", { configurable: true, value: 900 }); Object.defineProperty(room, "clientHeight", { configurable: true, value: 500 });
  world.shown = [...world.shown, { id: "n1", role: "shown", news: [{ key: "a", kind: "fyi", under: "FYI", mid: 12, who: "Paula Vance", title: "The gate code changed" }] }]; world.walk = { ...world.walk, focus: "i1", news: false }; push("task-changed");
  await until(() => $(el, "[data-tq-meta-below]")); assert.equal(room.scrollTop, 0, "nothing moves under him"); fire($(el, "[data-tq-meta-below]"), "click"); assert.equal(room.scrollTop, 900);
  world.shown = world.shown.map((r) => (r.id === "n1" ? { ...r, came: { did: "read", keys: ["a"] } } : r)); push("task-changed"); await until(() => !$(el, "[data-tq-meta-below]")); assert.ok(!$(el, "[data-tq-meta-below]"));
  fire($(el, "[data-tq-meta-earlier]"), "click"); await until(() => world.since === 1798300000); assert.equal(world.since, 1798300000);
});

test("what came of the task he moves on from comes into view as it is said, while the next one is still being picked", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.talk = null; world.rev += 1; world.walk = { on: true, focus: "i1" };
  world.shown = [{ id: "i1", role: "shown", item: { key: "msg:11", kind: "todo", mid: 11, who: "Erin Blake", title: "Order the badges" } }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); }); await until(() => $(el, "[data-tq-meta-item]"));
  const room = $(el, "[data-tq-meta-history]"); Object.defineProperty(room, "scrollHeight", { configurable: true, value: 900 }); Object.defineProperty(room, "clientHeight", { configurable: true, value: 500 }); await sleep(300); room.scrollTop = 380; fire(room, "scroll"); await sleep(300); assert.equal(room.scrollTop, 380);
  world.shown = world.shown.map((r) => ({ ...r, came: { did: "kept" } })); world.walk = { on: true, focus: null }; push("task-changed");
  await until(() => $(el, "[data-tq-meta-came]")); await until(() => room.scrollTop === 900); assert.equal(room.scrollTop, 900);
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
  await until(() => $(el, '[data-tq-meta-item="msg:11"]')); assert.deepEqual(world.steps.filter(([x]) => !["word", "on"].includes(x)).at(-1), ["settle", "s1", { word: { 1: { is: "over", until: "" }, 2: { is: "later", until: "2027-03-01" }, 3: { is: "over", until: "" } } }]);
  assert.match(row(1).textContent, /Closed: Erin has it\./); assert.match(row(2).textContent, /Back Mon Mar 1\./); assert.match(row(3).textContent, /Stays open: it has to-dos open\./); assert.ok(go().disabled); assert.deepEqual([...list.querySelectorAll("select")].map((x) => [x.value, x.disabled]), [["over", true], ["later", true], ["over", true]], "what he chose stands there, greyed");
  fire($(row(1), "[data-tq-meta-reopen]"), "click"); await until(() => world.steps.at(-1)[0] === "reopen"); assert.deepEqual(world.steps.at(-1), ["reopen", "s1", { tid: 1 }]); assert.equal(list.querySelectorAll("[data-tq-meta-reopen]").length, 1);
});

test("a line pressed while its file uploads moves on from what stood there then, and a card's press is said until it is heard", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.lists = {}; world.posts = []; world.talk = null; world.rev += 1;
  const idea = (n) => ({ item: { key: `idea:${n}`, kind: "idea", idea_kind: "workstream", idea: n, title: `Venue ${n}`, action: { slug: "venue" } } });
  world.queue = [idea(3), idea(4)]; const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.answer = null; });
  fire(await until(() => $(el, "[data-tq-meta-begin]")), "click"); await until(() => $(el, '[data-tq-meta-item="idea:3"] [data-tq-meta-move]')); const first = world.walk.focus;
  let up; world.answer = (url) => (url === "/api/prompt-file" ? new Promise((r) => { up = () => r({ path: "/tmp/plan.txt" }); }) : { ok: true });
  const pick = $(el, 'input[type="file"]'); Object.defineProperty(pick, "files", { configurable: true, value: [new window.File(["x"], "plan.txt", { type: "text/plain" })] }); pick.dispatchEvent(new window.Event("change", { bubbles: true }));
  await until(() => up); type(box(el), "Move on"); sendIt(el); await sleep(60);
  // ...another tab moves on while it uploads
  world.shown = world.shown.map((r) => (r.id === first ? { ...r, came: { did: "gone" } } : r)); put(world.queue.shift()); push("feed-changed"); await until(() => $(el, '[data-tq-meta-item="idea:4"] [data-tq-meta-move]'));
  up(); await until(() => lines().length === 1); assert.equal(lines()[0].at, first);
  world.answer = null; const now = world.walk.focus, card = $(el, '[data-tq-meta-item="idea:4"]'); await until(() => /Add it/.test(card.textContent)); world.fails = 1; press(card, "Add it");
  await until(() => world.steps.filter(([x]) => x === "did").length === 1); await sleep(3300); assert.deepEqual(world.steps.filter(([x]) => x === "did"), [["did", now], ["did", now]]);
});

test("a card that did what he pressed is no move on, a turn after it changes nothing shown, and a step that failed is tried again", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.lists = {}; world.posts = []; world.talk = null; world.rev += 1;
  const said = (id, text) => ({ kind: "turn", id, state: "done", steps: [{ k: "said", id: `${id}s`, text }], cards: [] });
  world.lists[7] = { items: [said("t:9", "The ledger is reconciled."), said("t:10", "The export is attached.")], asked: {}, asking: null };
  world.queue = [{ turn: "t:9", item: { key: "task:7", kind: "agentdone", tid: 7, ref: "TQ-0007", title: "Reconcile the ledger", summary: "Done" } }, { item: { key: "idea:3", kind: "idea", idea_kind: "workstream", idea: 3, title: "A venue workstream", action: { slug: "venue" } } }];
  const page = (await mount())(() => {}), { el } = page; t.after(() => { page.close(); fresh(); world.lists = {}; });
  fire(await until(() => $(el, "[data-tq-meta-begin]")), "click"); const done = await until(() => /The ledger is reconciled/.test($(el, '[data-tq-meta-item="task:7"]')?.textContent) && $(el, '[data-tq-meta-item="task:7"]'));
  assert.doesNotMatch(done.textContent, /The export is attached/, "the turn that finished it then");
  // ...typed, his move on says which thing this tab shows
  type(box(el), "Move on"); sendIt(el); await until(() => lines().length === 1); assert.equal(lines()[0].at, world.walk.focus); await until(() => !$(el, "[data-tq-meta-move]").disabled);
  fire($(el, "[data-tq-meta-move]"), "click"); const idea = await until(() => $(el, '[data-tq-meta-item="idea:3"]')), at = world.walk.focus;
  assert.ok(await until(() => /Add it/.test(idea.textContent)), idea.textContent); press(idea, "Add it"); await until(() => world.steps.some(([x]) => x === "did")); assert.deepEqual(world.steps.at(-1), ["did", at]); assert.equal(world.steps.filter(([x]) => x === "move").length, 1);
  // ...the next one did not come at the first asking: asked again, with nothing written meanwhile
  world.queue = [{ item: { key: "task:8", kind: "agentdone", tid: 7, turn: "t:9", ref: "TQ-0008", title: "Send the export" } }]; world.fails = 1; world.shown = world.shown.map((r) => (r.id === at ? { ...r, came: { did: "gone" } } : r));
  push("feed-changed"); await until(() => world.steps.at(-1)[0] === "on"); assert.ok(!$(el, '[data-tq-meta-item="task:8"]')); await sleep(3300); assert.ok(await until(() => $(el, '[data-tq-meta-item="task:8"]')));
  // ...and what he left open can be walked again
  world.walk.left = true; world.came = { did: "kept" }; fire($(el, "[data-tq-meta-move]"), "click"); assert.match((await until(() => $(el, "[data-tq-meta-end]"))).textContent, /still in your inbox/); assert.ok($(el, "[data-tq-meta-begin]"));
});

test("a long text never moves the chat: all that stands on his box goes up over its end, and it keeps its height", { timeout: 60000 }, async (t) => {
  fresh(); world.decisions = []; world.status = {}; world.rev += 1; const Was = globalThis.ResizeObserver, seen = []; let tall = 74.85;
  globalThis.ResizeObserver = class { constructor(f) { this.f = f; } observe(e) { seen.push([e, this.f]); } unobserve() {} disconnect() {} }; window.CSS = { supports: () => true };
  const { offsetHeight } = Object.getOwnPropertyDescriptors(window.HTMLElement.prototype), rect = window.Element.prototype.getBoundingClientRect;
  Object.defineProperty(window.HTMLElement.prototype, "offsetHeight", { configurable: true, get() { return this.classList.contains("tq-aui-composer") ? Math.round(tall) : 0; } });
  window.Element.prototype.getBoundingClientRect = function () { return this.classList.contains("tq-aui-composer") ? { x: 0, y: 0, top: 0, left: 0, right: 0, bottom: tall, width: 500, height: tall } : rect.call(this); };
  const page = (await mount())(() => {}), { el } = page;
  t.after(() => { page.close(); fresh(); globalThis.ResizeObserver = Was; delete window.CSS; window.Element.prototype.getBoundingClientRect = rect; Object.defineProperty(window.HTMLElement.prototype, "offsetHeight", offsetHeight); });
  const foot = await until(() => $(el, ".tq-mt-foot")), grow = (h) => { tall = h; seen.filter(([e]) => e === foot).forEach(([, f]) => f([])); return parseFloat(foot.style.marginTop) || 0; };
  assert.equal(grow(74.85), 0); assert.equal(Math.round(grow(150.25)), -75, "four more lines, taken from over the chat"); assert.equal(grow(74.85), 0, "and given back");
  assert.match(readFileSync(new URL("../src/metaThreads.css", import.meta.url), "utf8"), /\.tq-mt-foot \{[^}]*background: var\(--tq-canvas/, "the chat does not show through it");
});
