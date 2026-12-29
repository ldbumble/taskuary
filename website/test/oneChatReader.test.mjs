// THE TASK CHAT HAS ONE READER (the owner, 2026-12-09: "we made this one chat, append only, how can it not be? Do this and lock this forever
// please"). It was drawn from two reads that each redrew - the transcript (/conversation) and the agent's state beside it (/assistant), each
// with its own poll and its own listener - so one press woke both: ~10 reads in 5 s on his machine, headers drawn then gone, rows that came
// and went. Now the real task chat is mounted over a stub server and driven through an open, a press, a burst of five pokes and a turn
// streaming ten steps: each wake is ONE read of ONE route, a pushed step none, and what is drawn only ever grows - in its order - whatever order the reads land in.
// Invented people (Erin Blake, northwind.example).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";
import { chatOf, forget, put, stream } from "../src/chatStore.js";

// ...the server: every GET is recorded; the chat's read answers what the test holds (globalThis.__READ), everything else answers empty
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const empty = async () => ({ data: {} });
    const get = (u, cfg) => { globalThis.__GETS.push(u); return /^\\/api\\/tasks\\/7\\/(conversation|assistant)$/.test(u) ? globalThis.__READ(u, cfg?.params || {}) : empty(); };
    const a = { get, post: (u, b) => (globalThis.__POST || empty)(u, b), put: empty, patch: empty, delete: empty, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
    "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia", "CustomEvent", "Event"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IntersectionObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  // ...the socket is up and says nothing by itself: every wake below is one the test pushes
  globalThis.WebSocket = class { static CONNECTING = 0; static OPEN = 1; readyState = 1; close() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false; globalThis.__GETS = [];
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { GeneralWorkspace } from "./src/GeneralWorkspace.jsx"; export { __testFanout as push } from "./src/live.js";
      export const mount = (task) => { const el = document.createElement("div"); document.body.append(el); const root = createRoot(el);
        const draw = (t) => flushSync(() => root.render(<GeneralWorkspace key={t.TaskId} task={t} chat />)); draw(task);
        return { el, draw, end: () => { root.unmount(); el.remove(); } }; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(ownTemp("tq-onechatreader-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ── the task's chat as the server keeps it: Erin's mail, his line, then whatever the test adds ──
const STATE = { messages: [], providers: [{ id: "cli:claude", label: "Claude" }], session: null, outputs: [], turnOutputs: [] };
const mail = { id: "m:1", kind: "arrival", who: "Erin Blake", words: "Can you send the October close?", channel: "email" };
const line = { id: "l:1", kind: "line", text: "Send Erin the close." };
const press1 = { id: "p:1", kind: "press", text: "You approved it" }, press2 = { id: "p:2", kind: "press", text: "You sent it" };
const said = (n) => ({ k: "said", id: `s${n}`, text: `S${n} done.` });
const turn = (state, n) => ({ id: "t:l:1:0", kind: "turn", state, steps: Array.from({ length: n }, (_, i) => said(i + 1)), cards: [], at: "2026-12-09 09:00:00" });
// ...each answer at its place in the server's order (`n`, chatlog.nth)
const list = (rev, items, more = {}) => ({ rev: String(rev), n: [rev, rev], items, pending: [], working: false, chat: STATE, ...more });

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
// ...what is drawn, top to bottom: each row of the chat by its id, each streamed step by its own words
const drawn = (el) => { const out = []; if (!el) return out;
  for (const n of el.querySelectorAll("[data-tq-item]")) { const id = n.getAttribute("data-tq-item"); if (!out.includes(id)) out.push(id); }
  for (const m of el.textContent.matchAll(/S(\d+) done/g)) if (!out.includes(`s${m[1]}`)) out.push(`s${m[1]}`);
  return out; };
const grows = (was, now, when) => { let i = 0;
  for (const id of now) if (id === was[i]) i += 1;
  assert.equal(i, was.length, `${when}: a row drawn was taken away or moved - was ${was.join(" ")}, now ${now.join(" ")}`); };

test("each wake is one read of the one route, and the chat drawn only grows in its order, through an open, a press, a burst and a streamed turn", async () => {
  const { mount, push } = await page();
  let server = list(1, [mail, line]), held = false, landing = null;
  // ...a read answers the server as it stands when it is asked, unless the test holds it to land later
  globalThis.__READ = (u, p) => { const now = server;
    const answer = () => ({ data: p.rev && p.rev === now.rev ? { rev: now.rev, same: true } : now });
    if (held) { held = false; return new Promise((ok) => { landing = () => ok(answer()); }); }
    return Promise.resolve(answer()); };
  const reads = () => globalThis.__GETS.filter((u) => /^\/api\/tasks\/7\//.test(u));
  let v = null;
  const phase = async (when, act, ms = 700) => { const n = reads().length, was = drawn(v?.el); await act(); await wait(ms);
    const got = reads().slice(n);
    assert.deepEqual([...new Set(got)], got.length ? ["/api/tasks/7/conversation"] : [], `${when}: read by one route only - ${got.join(", ")}`);
    assert.equal(got.length, 1, `${when}: one wake, one read - ${got.length}`);
    grows(was, drawn(v.el), when); return got; };

  try {
    await phase("the task opened", () => { v = mount({ TaskId: 7, Kind: "general", Status: "open", Title: "October close with Erin" }); });
    assert.deepEqual(drawn(v.el), ["m:1", "l:1"], "the chat draws the transcript it read");
    // ...his press: the server writes it and says so (task-changed)
    await phase("his press", () => { server = list(2, [mail, line, press1]); push({ type: "task-changed", task_id: 7 }); });
    // ...five writes in one beat (a card settled, its turn woken, the rail moved...): one read
    await phase("a burst of five pokes", () => { server = list(3, [mail, line, press1, press2]);
      for (let i = 0; i < 5; i += 1) push({ type: "task-changed", task_id: 7 }); });
    // ...a turn starts
    await phase("a turn started", () => { server = list(4, [mail, line, press1, press2, turn("working", 0)], { working: true }); push({ type: "task-changed", task_id: 7 }); });
    // ...and streams ten steps, each pushed as it is written: a pushed step IS its row as a read serves it (chatlog.pushed), drawn with no read at
    // all (his live app, 2026-12-15: each step woke a read of a long chat, 0.2-0.4 s of the server each, every other press queued behind them)
    const step = (n, t = "t:l:1:0") => push({ type: "run-tail", task_id: 7, steps: [{ tid: 7, turn: t, step: said(n) }] });
    let n0 = reads().length;
    for (let n = 1; n <= 10; n += 1) step(n);
    // ...drawn when the page gets to it, not by a clock: a busy machine drew the tenth after 700 ms
    for (const end = Date.now() + 10000; Date.now() < end && !drawn(v.el).includes("s10");) await wait(50);
    await wait(700);
    assert.deepEqual(reads().slice(n0), [], "a streamed step on a turn the chat holds is drawn as it was pushed - never read again");
    for (let n = 1; n <= 10; n += 1) assert.ok(drawn(v.el).includes(`s${n}`), `streamed step ${n} drawn - ${drawn(v.el).join(" ")}`);
    // ...and a read taken before steps lands after them: they stay drawn
    n0 = reads().length; held = true; server = list(5, [mail, line, press1, press2, turn("working", 10)], { working: true });
    push({ type: "task-changed", task_id: 7 }); await wait(50);
    assert.ok(landing, "the read the write woke is on its way"); step(11); step(12); await wait(50); landing(); await wait(600);
    assert.equal(reads().length - n0, 1, "one write, one read - the steps streamed under it read nothing");
    const mid = drawn(v.el);
    for (let n = 1; n <= 12; n += 1) assert.ok(mid.includes(`s${n}`), `a streamed step stays drawn after a read taken before it lands - ${mid.join(" ")}`);
    // ...and a step on a turn the chat does not hold yet is read: its turn comes with the read
    await phase("a step on a turn not drawn yet", () => step(13, "t:l:1:1"));
    // ...a read with nothing in it (a store mid-restart) draws nothing away
    await phase("an empty read", () => { server = { ...list(6, []), working: true }; push({ type: "task-changed", task_id: 7 }); });
    await phase("the turn ended", () => { server = list(7, [mail, line, press1, press2, turn("done", 10)]); push({ type: "task-changed", task_id: 7 }); });
  } finally { v?.end(); }
});

// ...AND ACROSS EVERY ORDER THE READS LAND IN (an older one after a newer one, an empty one, one taken mid-stream), the rows drawn only grow and
// keep their order: the page's one copy is replaced only by an answer later in the server's order (chatStore.put), a streamed step goes in by id
test("whatever order reads land in, the rows drawn only grow and keep their order, and the highest in the server's order is what stands", () => {
  const ids = (l) => (l?.items || []).flatMap((x) => [x.id, ...(x.steps || []).map((s) => s.id)]);
  const r1 = list(1, [mail, line]), r2 = list(2, [mail, line, turn("working", 2)], { working: true }), empty = list(0, []);
  const r3 = list(3, [mail, line, turn("working", 4)], { working: true }), r4 = list(4, [mail, line, turn("done", 4), { id: "l:2", kind: "line", text: "Thanks." }]);
  const pushed = [{ tid: 7, turn: "t:l:1:0", step: said(5) }, { tid: 7, turn: "t:l:1:0", step: said(6) }];
  const reads = [r1, r2, empty, r3, r4];
  const orders = (xs) => (xs.length <= 1 ? [xs] : xs.flatMap((x, i) => orders([...xs.slice(0, i), ...xs.slice(i + 1)]).map((o) => [x, ...o])));
  for (const order of orders(reads)) {
    forget(7); let was = [];
    for (const [i, r] of order.entries()) {
      put(7, r);
      if (i === 1) stream(7, pushed);
      const now = ids(chatOf(7)); grows(was, now, order.map((x) => x.rev).join(">")); was = now;
    }
    // ...and fed in any order, what stands is the answer highest in the server's order: the turn ended, in its place
    assert.deepEqual(chatOf(7).items.map((x) => [x.id, x.state || ""]), [["m:1", ""], ["l:1", ""], ["t:l:1:0", "done"], ["l:2", ""]], order.map((x) => x.rev).join(">"));
  }
  forget(7);
});

// HIS LINE IS NEVER LOST WITH ITS CHAT: a send that failed once he had opened another task had no row left to say so, and one left standing
// failed went with the chat he left. His words are back in that task's own box, unless the server has them after all
test("a line whose send failed is back in its own task's box once he has left that chat, and never where the server has it", async () => {
  const { mount } = await page(), task = (id) => ({ TaskId: id, Kind: "general", Status: "open", Title: "Send the close" });
  let n = 50, server, line, fail; const next = (items) => { n += 1; server = list(n, items); };
  globalThis.__READ = async () => ({ data: server });
  globalThis.__POST = (u, b) => (/assistant\/messages$/.test(u) ? new Promise((_, no) => { line = b; fail = () => { no(new Error("Network Error")); return wait(80); }; }) : Promise.resolve({ data: {} }));
  const box = (v) => v.el.querySelector("textarea");
  const type = (v, text) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box(v), text); box(v).dispatchEvent(new window.Event("input", { bubbles: true })); };
  const sent = async (text) => { localStorage.clear(); next([mail]); const v = mount(task(7)); await wait(80); type(v, text); await wait(20); v.el.querySelector("[data-tq-send]").click(); await wait(20); return v; };
  const go = async (v, id) => { v.draw(task(id)); await wait(80); };
  try {
    let v = await sent("Move it to Friday"); await go(v, 8); await fail();
    assert.equal(localStorage.getItem("tq-unsent:8"), null, "never the other task's"); await go(v, 7); assert.equal(box(v).value, "Move it to Friday"); v.end();
    v = await sent("Move it to Friday"); await go(v, 8); await go(v, 7); type(v, "and tell Gail"); await fail();
    assert.equal(box(v).value, "Move it to Friday\nand tell Gail", "back before it failed: over what he typed since"); v.end();
    v = await sent("Move it to Monday"); await fail(); assert.ok(v.el.querySelector("[data-tq-try-again]"), "failed on his screen: its own row says so"); assert.equal(box(v).value, "");
    await go(v, 8); await go(v, 7); assert.equal(box(v).value, "Move it to Monday"); v.end();
    v = await sent("Move it to Sunday"); globalThis.__READ = async () => { await wait(150); return { data: server }; }; const failing = fail(); await wait(20); await go(v, 8);
    await failing; await wait(200); await go(v, 7); assert.equal(box(v).value, "Move it to Sunday", "left while the read after its failure was out: once"); v.end();
    globalThis.__READ = async () => ({ data: server });
    v = await sent("The server received it");
    let finishRead;
    globalThis.__READ = () => new Promise((resolve) => { finishRead = () => resolve({ data: server }); });
    await fail(); assert.ok(finishRead); assert.ok(v.el.querySelector("[data-tq-try-again]"));
    await go(v, 8); next([mail, { id: line.line_id, kind: "line", text: line.text }]);
    globalThis.__READ = async () => ({ data: server }); finishRead(); await wait(80);
    await go(v, 7); assert.equal(box(v).value, "", "the in-flight read found the accepted line"); v.end();
    v = await sent("Move it to Tuesday"); await go(v, 8); next([mail, { id: line.line_id, kind: "line", text: line.text }]); await fail(); await go(v, 7);
    assert.equal(box(v).value, "", "only its answer was lost: it is in the chat, not in the box too"); assert.match(v.el.textContent, /Move it to Tuesday/); v.end();
  } finally { globalThis.__POST = null; localStorage.clear(); }
});

test("an answer whose send failed and its Try again both name the one question it answers, which stands again meanwhile", async () => {
  const { mount } = await page(), posts = []; let v = null;
  const asking = { request_id: "r1", target: "q41", line: true, kind: "input_needed", text: "Which plan should I renew?", choices: ["Basic", "Pro"], open: true };
  globalThis.__READ = async () => ({ data: list(90, [mail], { asking }) });
  globalThis.__POST = (u, b) => { if (!/assistant\/messages$/.test(u)) return Promise.resolve({ data: {} }); posts.push(b); return posts.length > 1 ? Promise.resolve({ data: { kept: true } }) : Promise.reject(new Error("Network Error")); };
  const pick = () => [...v.el.querySelectorAll("button, [role=radio], [role=button], label")].find((b) => /^\W*Basic$/.test(b.textContent.trim()));
  try {
    v = mount({ TaskId: 7, Kind: "general", Status: "open", Title: "Renew the plan" }); await wait(150);
    pick().click(); await wait(60); if (!posts.length) [...v.el.querySelectorAll("button")].find((b) => /send|answer/i.test(b.textContent)).click();
    await wait(250); assert.equal(posts.length, 1); assert.ok(pick(), "it did not go: the question is his to answer again");
    v.el.querySelector("[data-tq-try-again]").click(); await wait(250);
    assert.deepEqual(posts.map((p) => [p.text, p.target]), [["Basic", "q41"], ["Basic", "q41"]]);
  } finally { globalThis.__POST = null; v?.end(); forget(7); }
});

test("Try again on a line read back from the server sends its files with it", async () => {
  const { mount } = await page(), posts = []; let v = null;
  const failed = { kind: "line", id: "l7", at: "2026-12-01 09:05:00", text: "Basic", files: ["C:/data/attachments/plans.txt"], err: "Not delivered: the agent ended first" };
  globalThis.__READ = async () => ({ data: list(91, [mail, failed]) });
  globalThis.__POST = (u, b) => { if (/assistant\/messages$/.test(u)) posts.push(b); return Promise.resolve({ data: { kept: true } }); };
  try {
    v = mount({ TaskId: 7, Kind: "general", Status: "open", Title: "Renew the plan" }); await wait(150);
    v.el.querySelector("[data-tq-try-again]").click(); await wait(250);
    assert.deepEqual(posts.map((p) => [p.line_id, p.text, p.attachments]), [["l7", "Basic", ["C:/data/attachments/plans.txt"]]]);
  } finally { globalThis.__POST = null; v?.end(); forget(7); }
});

// WHAT HIS BOX REALLY SENDS (tests/test_answer_doors.py posts this same body, tests/fixtures/box_answer.json): typed and Enter under a question names that
// question - an agent's or a review's - as he saw it when he pressed, through an upload, a failure and Try again, with that line's own files; under none, none
test("a line typed under a question names it as it stood when he pressed Enter, through an upload, a failure and Try again, and a plain line names none", async () => {
  const { mount, push } = await page(), posts = []; let v = null, rev = 200, server, fails = 0, uploaded;
  const BODY = JSON.parse(readFileSync(new URL("../../tests/fixtures/box_answer.json", import.meta.url), "utf8"));
  const ask = (target) => ({ request_id: "r1", target, line: true, kind: "input_needed", text: "Which plan should I renew?", open: true });
  const next = async (more) => { rev += 1; server = list(rev, [mail], more); push({ type: "task-changed", task_id: 7 }); await wait(700); };
  globalThis.__READ = async () => ({ data: server });
  globalThis.__POST = (u, b) => {
    if (/assistant\/messages$/.test(u)) { posts.push(b); return fails-- > 0 ? Promise.reject(new Error("Network Error")) : Promise.resolve({ data: { kept: true } }); }
    if (/prompt-file$/.test(u)) return new Promise((ok) => { uploaded = () => { ok({ data: { path: "C:/kept/plans.txt", name: "plans.txt" } }); return wait(120); }; });
    return Promise.resolve({ data: {} }); };
  const box = () => v.el.querySelector("textarea");
  const say = async (text) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box(), text); box().dispatchEvent(new window.Event("input", { bubbles: true })); await wait(30);
    box().dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })); await wait(150); };
  const file = async () => { const f = new window.File(["Basic, Pro"], "plans.txt", { type: "text/plain" }), e = new window.Event("drop", { bubbles: true, cancelable: true });
    Object.defineProperty(e, "dataTransfer", { value: { files: [f], types: ["Files"] } }); box().dispatchEvent(e); await wait(50); };
  try {
    localStorage.clear(); server = list(rev, [mail], { asking: ask("q41"), answers: "q41" }); v = mount({ TaskId: 7, Kind: "general", Status: "open", Title: "Renew the plan" }); await wait(150);
    await say("Pro"); assert.equal(posts.length, 1);
    assert.deepEqual({ ...posts[0], line_id: "l1" }, BODY, "the body the server's own cases post");
    await next({ answers: "rv12" }); await say("The blue one"); assert.equal(posts[1].target, "rv12", "a review's question, by its own name");
    await next({}); await say("And tell Gail"); assert.ok(!posts[2].target, "a line under no question is a line");
    // ...asked again while his file went up: what he pressed Enter on is what it answers
    await next({ asking: ask("q42"), answers: "q42" }); await file(); await say("Basic"); assert.equal(posts.length, 3, "it waits for its file");
    await next({ asking: ask("q43"), answers: "q43" }); fails = 1; await uploaded(); assert.deepEqual([posts[3].target, posts[3].attachments], ["q42", ["C:/kept/plans.txt"]]);
    // ...it failed: Try again is the same answer, with its own file and not what the box holds since
    await file(); await uploaded(); v.el.querySelector("[data-tq-try-again]").click(); await wait(150);
    assert.deepEqual([posts[4].text, posts[4].target, posts[4].attachments], ["Basic", "q42", ["C:/kept/plans.txt"]]);
    assert.match(v.el.textContent, /plans\.txt/, "the file he added since is still in his box");
  } finally { globalThis.__POST = null; v?.end(); forget(7); localStorage.clear(); }
});

test("an answer given straight to its agent leaves no row waiting: its question's card says what became of it, a failure keeps the row, and a question that comes back can be picked again", async () => {
  const { mount, push } = await page(), posts = []; let v = null, rev = 300, server, reply;
  const q = (target, more) => ({ request_id: "r1", target, text: "Which plan should I renew?", choices: [], open: false, answer: "", ...more });
  let said = null; const read = (asked, more) => list(rev, [mail, line, turn("done", 1), ...(said ? [said] : [])], { asked: { [turn("done", 1).id]: [asked] }, ...more });
  const put_ = async (asked, more) => { rev += 1; server = read(asked, more); push({ type: "task-changed", task_id: 7 }); await wait(700); };
  const asking = (target) => ({ asking: { request_id: "r1", target, line: true, kind: "input_needed", text: "Which plan should I renew?", open: true }, answers: target });
  globalThis.__READ = async () => ({ data: server });
  globalThis.__POST = (u, b) => (/assistant\/messages$/.test(u) ? (posts.push(b), reply()) : Promise.resolve({ data: {} }));
  const box = () => v.el.querySelector("textarea"), rows = () => (v.el.textContent.match(/The blue plan/g) || []).length;
  const say = async (text) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box(), text); box().dispatchEvent(new window.Event("input", { bubbles: true })); await wait(30);
    box().dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })); await wait(150); };
  try {
    localStorage.clear(); server = read(q("q1", { open: true }), asking("q1")); v = mount({ TaskId: 7, Kind: "coding", Status: "open", Title: "Renew the plan" }); await wait(150);
    // ...his line is his bubble, the card says it is answered, and it is said once
    const his = (more) => { said = { id: posts.at(-1).line_id, kind: "line", text: "The blue plan", at: "2026-12-28 10:00:00", target: posts.at(-1).target, ...more }; };
    reply = () => { his(); rev += 1; server = read(q("q1", { answer: "The blue plan" })); return Promise.resolve({ data: { reply: "", kept: true, state: "delivered" } }); };
    await say("The blue plan"); await wait(300);
    assert.equal(posts[0].target, "q1"); assert.match(v.el.textContent, /✓ Answered/); assert.doesNotMatch(v.el.textContent, /Sending…/); assert.equal(rows(), 1, v.el.textContent);
    // ...it did not get there after all: said under his line, and Try again is that same line, for the same question
    his({ err: "Not delivered: it was typed and never sent" }); await put_(q("q1", { open: true }), asking("q1")); assert.match(v.el.textContent, /never sent/);
    reply = () => { his(); rev += 1; server = read(q("q1", { answer: "The blue plan" })); return Promise.resolve({ data: { reply: "", kept: true, state: "delivered" } }); };
    v.el.querySelector("[data-tq-try-again]").click(); await wait(450); assert.deepEqual([posts.length, posts[1].line_id, posts[1].target], [2, posts[0].line_id, "q1"]);
    assert.equal(v.el.querySelector("[data-tq-try-again]"), null); assert.equal(rows(), 1); said = null;
    // ...failed: the row stays with Try again, and the question is still there to answer
    await put_(q("q2", { open: true }), asking("q2")); reply = () => Promise.reject(Object.assign(new Error("x"), { response: { data: { detail: "The terminal is gone" } } }));
    await say("The blue plan"); assert.ok(v.el.querySelector("[data-tq-try-again]")); assert.match(v.el.textContent, /The terminal is gone/);
    reply = () => { his(); rev += 1; server = read(q("q2", { answer: "The blue plan" })); return Promise.resolve({ data: { reply: "", kept: true, state: "delivered" } }); };
    v.el.querySelector("[data-tq-try-again]").click(); await wait(450); assert.equal(posts.at(-1).target, "q2"); assert.equal(v.el.querySelector("[data-tq-try-again]"), null); assert.equal(rows(), 1);
    // ...a pick that did not get there: the question is his again, by the same name, and his click presses again
    const picks = (more) => q("q3", { choices: ["Basic", "Pro"], ...more }), press = () => [...v.el.querySelectorAll("button")].find((b) => b.textContent.trim() === "Pro");
    await put_(picks({ open: true }), asking("q3")); let n = posts.length;
    reply = () => { rev += 1; server = read(picks({ answer: "Pro" })); return Promise.resolve({ data: { reply: "", kept: true, state: "delivered" } }); };
    press().click(); await wait(450); assert.equal(posts.length, n + 1);
    await put_(picks({ open: true }), asking("q3")); press().click(); await wait(300); assert.equal(posts.length, n + 2, "the card that came back took no press");
    // ...one given straight to a terminal, whose typing failed before any read saw it answered: open all along, and his to press again
    rev += 1; server = list(rev, [mail, line, turn("done", 1)], { asking: { request_id: "r4", target: "q4", line: false, kind: "input_needed", text: "Which plan?", choices: ["Basic", "Pro"], open: true } });
    push({ type: "task-changed", task_id: 7 }); await wait(700); n = posts.length; reply = () => Promise.resolve({ data: { state: "answered" } });
    press().click(); await wait(700); assert.equal(posts.length, n + 1); assert.ok(press(), "his question stayed hidden");
    press().click(); await wait(300); assert.deepEqual([posts.length, posts.at(-1).target], [n + 2, "q4"]);
  } finally { globalThis.__POST = null; v?.end(); forget(7); localStorage.clear(); }
});
