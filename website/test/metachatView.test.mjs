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
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const go = (m) => async (url, body) => ({ data: globalThis.__serve(m, url, body), config: { url, method: m }, headers: {} });
    const a = { get: go("get"), post: go("post"), put: go("put"), patch: go("patch"), delete: go("delete"), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
const { JSDOM, VirtualConsole } = await import("jsdom");
const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
  "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage"]) {
  try { globalThis[k] = typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
}
globalThis.matchMedia = window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
const sockets = []; globalThis.WebSocket = window.WebSocket = class { constructor() { this.readyState = 1; sockets.push(this); } close() {} send() {} };

const row = (rid, Status = "pending") => ({ ReviewId: rid, TaskId: rid, Kind: "slot", DraftText: "Hi - the agenda is below. Alex", Status, CreatedAt: "2026-12-27 09:00:00",
  Deliver: JSON.stringify({ channel: "email", to: [`p${rid}@northwind.example`], cc: [], subject: `Agenda ${rid}`, slot: `s${rid}` }), After: 1, DraftBy: "agent:agent" });
const d = (rid, title) => ({ id: `rv${rid}`, tid: rid, ref: `TQ-000${rid}`, title, kind: "approval", sort: "email", what: `the email to p${rid}@northwind.example`, rids: [rid], request: null, since: 1798380000 + rid });
const world = { decisions: [], status: {}, rev: 0, posts: [] };
globalThis.__serve = (m, url, body) => {
  if (m !== "get") { world.posts.push([url, body]); return { ok: true }; }
  if (url === "/api/metachat") return { rev: `r${world.rev}`, counts: { tasks: 2, reports: 0, fyis: 0 }, agents: [], decisions: world.decisions };
  const tid = Number(url.match(/^\/api\/tasks\/(\d+)\/conversation/)?.[1]); if (!tid) return {};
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
  t.after(() => { page.close(); window.close(); });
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
