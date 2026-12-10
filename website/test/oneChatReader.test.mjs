// THE TASK CHAT HAS ONE READER (the owner, 2026-12-09: "we made this one chat, append only, how can it not be? Do this and lock this forever
// please"). It was drawn from two reads that each redrew - the transcript (/conversation) and the agent's state beside it (/assistant), each
// with its own poll and its own listener - so one press woke both: ~10 reads in 5 s on his machine, headers drawn then gone, rows that came
// and went. Now the real task chat is mounted over a stub server and driven through an open, a press, a burst of five pokes and a turn
// streaming ten steps: each wake is ONE read of ONE route, and what is drawn only ever grows - in its order - whatever order the reads land in.
// Invented people (Erin Blake, northwind.example).
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";
import { chatOf, forget, put, stream } from "../src/chatStore.js";

// ...the server: every GET is recorded; the chat's read answers what the test holds (globalThis.__READ), everything else answers empty
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const empty = async () => ({ data: {} });
    const get = (u, cfg) => { globalThis.__GETS.push(u); return /^\\/api\\/tasks\\/7\\/(conversation|assistant)$/.test(u) ? globalThis.__READ(u, cfg?.params || {}) : empty(); };
    const a = { get, post: empty, put: empty, patch: empty, delete: empty, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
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
        flushSync(() => root.render(<GeneralWorkspace task={task} chat />));
        return { el, end: () => { root.unmount(); el.remove(); } }; };` },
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
    // ...and streams ten steps, each pushed as it is written; the read they wake was taken before them and lands after them
    await phase("a turn streaming ten steps", () => { held = true;
      for (let n = 1; n <= 10; n += 1) push({ type: "run-tail", task_id: 7, steps: [{ tid: 7, turn: "t:l:1:0", step: said(n) }] }); }, 100);
    await wait(50); assert.ok(landing, "the read the steps woke is on its way"); landing(); await wait(600);
    const mid = drawn(v.el);
    for (let n = 1; n <= 10; n += 1) assert.ok(mid.includes(`s${n}`), `a streamed step stays drawn after a read taken before it lands - ${mid.join(" ")}`);
    // ...a read with nothing in it (a store mid-restart) draws nothing away
    await phase("an empty read", () => { server = { ...list(5, []), working: true }; push({ type: "task-changed", task_id: 7 }); });
    await phase("the turn ended", () => { server = list(6, [mail, line, press1, press2, turn("done", 10)]); push({ type: "task-changed", task_id: 7 }); });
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

// ...AND EVERY ROW THE SERVER SERVES AS WAITING IS A CARD WITH ONE LIT PRESS (design gap 2: "a waiting state with no button" - a served pending
// card could draw nothing). The chat as the real routes serve it with a post waiting (fixtures/servedPendingCard.json: written by the python
// world - his line, the agent's turn, its card `waits`, `component` act) is mounted as it is: each waiting row draws exactly one card that
// waits, with exactly one press that does the act, lit
test("every served row that waits draws exactly one card with one lit press", async () => {
  const { readFileSync } = await import("node:fs");
  const served = JSON.parse(readFileSync(new URL("./fixtures/servedPendingCard.json", import.meta.url), "utf8"));
  const waits = served.items.flatMap((x) => (x.kind === "card" ? [x] : x.cards || [])).filter((k) => k.waits);
  assert.equal(waits.length, 1, "the fixture serves one row that waits");
  const { mount } = await page();
  forget(7);
  globalThis.__READ = (u, p) => Promise.resolve({ data: p.rev && p.rev === served.rev ? { rev: served.rev, same: true } : served });
  const v = mount({ TaskId: 7, Kind: "general", Status: "open", Title: "Announce the ledger portal" });
  try {
    await wait(700);
    for (const k of waits) {
      const cards = [...v.el.querySelectorAll(`[data-tq-review-card="${k.review}"][data-tq-act-state="waiting"]`)];
      assert.equal(cards.length, 1, `row r:${k.review} waits: one card that waits is drawn - ${cards.length}; drawn: ${[...new Set(v.el.innerHTML.match(/data-tq-[a-z-]+="[^"]*"/g) || [])].slice(0, 40).join(" ")}`);
      const lit = [...cards[0].querySelectorAll("button:not([disabled])")].filter((b) => /^Post\b/.test(b.textContent.trim()));
      assert.equal(lit.length, 1, `...with one lit press - ${[...cards[0].querySelectorAll("button")].map((b) => `${b.textContent.trim()}${b.disabled ? " (off)" : ""}`).join(" | ")}`);
    }
    assert.equal(v.el.querySelectorAll('[data-tq-act-state="waiting"]').length, waits.length, "and nothing else waits on the page");
  } finally { v.end(); forget(7); }
});
