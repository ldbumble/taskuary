// THE FLOAT HOLDS NOTHING UP (the owner, 2026-12-25, of how his prompt lands: "not too slow that it like slows down the whole process"): his words go
// to the agent at the press, the box is empty and takes the next ones at once, and the agent's answer is drawn while they are still on their way.
// The real task chat over a stub server, no frame of the landing ever finished here. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";
import { forget } from "../src/chatStore.js";

// ...the server: every line sent is recorded with what the page held at that moment, and the chat's read answers globalThis.__LIST
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const empty = async () => ({ data: {} });
    const get = async (u) => (/^\\/api\\/tasks\\/7\\/(conversation|assistant)$/.test(u) ? { data: globalThis.__LIST() } : { data: {} });
    const post = async (u, body) => { if (/\\/assistant\\/messages$/.test(u)) globalThis.__POSTS.push(body); return { data: {} }; };
    const a = { get, post, put: empty, patch: empty, delete: empty, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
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
  globalThis.IS_REACT_ACT_ENVIRONMENT = false; globalThis.__POSTS = [];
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
    const f = join(ownTemp("tq-landing-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

const wait = (ms) => new Promise((r) => setTimeout(r, ms)), until = async (f) => { for (let i = 0; i < 200 && !f(); i++) await wait(10); return f(); };
const STATE = { messages: [], providers: [{ id: "cli:claude", label: "Claude" }], session: null, outputs: [], turnOutputs: [] };
const mail = { id: "m:1", kind: "arrival", who: "Erin Blake", words: "Can you send the October close?", channel: "email" };

test("the prompt goes at the press, the box is ready at once, and the answer does not wait for the float - two sent quickly too", async () => {
  const { mount, push } = await page();
  let rev = 1, items = [mail]; globalThis.__LIST = () => ({ rev: String(rev), n: [rev, rev], items, pending: [], working: false, chat: STATE });
  forget(7); const v = mount({ TaskId: 7, Kind: "general", Status: "open", Title: "October close" });
  const box = () => v.el.querySelector("textarea.tq-aui-input"), on = () => [...v.el.querySelectorAll(".tq-aui-viewport [data-tq-land~=typed]")].map((e) => e.textContent);
  const write = async (words) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box(), words); box().dispatchEvent(new window.Event("input", { bubbles: true })); await wait(20); assert.equal(box().value, words); };
  const enter = () => box().dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
  try {
    assert.ok(await until(() => box() && v.el.querySelector('[data-tq-item="m:1"]')), "the chat is drawn");
    await write("Send Erin the close."); enter();
    assert.deepEqual(globalThis.__POSTS.map((p) => p.text), ["Send Erin the close."], "it went in the press itself, before anything was drawn");
    await until(() => on().length); assert.deepEqual(on(), ["Send Erin the close."], "and it is on its way up");
    assert.equal(box().value, ""); assert.equal(box().disabled, false); assert.equal(v.el.querySelector("[data-tq-send]").disabled, false);
    // ...the next one, typed and sent while the first is still in the air
    await write("Copy Ray."); enter();
    assert.deepEqual(globalThis.__POSTS.map((p) => p.text), ["Send Erin the close.", "Copy Ray."]);
    await until(() => on().length === 2); assert.deepEqual(on(), ["Send Erin the close.", "Copy Ray."], "both land, neither cut short"); assert.equal(box().value, "");
    // ...and the agent answers before either has landed
    const [a, b] = globalThis.__POSTS.map((p) => p.line_id); rev = 2;
    items = [mail, { id: a, kind: "line", text: "Send Erin the close." }, { id: b, kind: "line", text: "Copy Ray." }, { id: `t:${b}:0`, kind: "turn", state: "working", steps: [{ k: "said", id: "s1", text: "On it now." }], cards: [], at: "2026-12-14 09:00:00" }];
    push({ type: "task-changed", task_id: 7 });
    assert.ok(await until(() => /On it now\./.test(v.el.textContent)), "the answer is drawn");
    assert.deepEqual(on(), ["Send Erin the close.", "Copy Ray."], "while both are still on their way, on the very rows they rose from");
  } finally { v.end(); }
});
