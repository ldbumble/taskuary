// A CHAT NEVER SPINS WITH NOTHING ON ITS WAY (the owner, 2026-12-30: "my taskuary seems broken" - a task he came back to stood on a spinner for
// a quarter of an hour, and its page had asked for nothing): what is held is drawn, or its read is on its way. The page's own hook, in a page.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const get = async (u) => { (globalThis.ASKED_FOR ||= []).push(u); return { data: globalThis.ANSWER?.(u) || {} }; }, none = async () => ({ data: {} });
    const a = { get, post: none, put: none, patch: none, delete: none, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
const page = async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame", "cancelAnimationFrame",
    "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia", "ResizeObserver"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ } }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  const { build } = await import("esbuild");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
    import { HELD_FOR, useConversation } from "./src/GeneralWorkspace.jsx"; import * as store from "./src/chatStore.js"; import * as detail from "./src/taskDetail.js";
    const Chat = ({ tid }) => { const c = useConversation(tid, true); return <p>{c.list ? c.list.items.map((x) => x.text).join() : "spinning"}</p>; };
    export const open = (tid) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el); flushSync(() => r.render(<Chat tid={tid} />)); return { el, close: () => r.unmount() }; };
    export { HELD_FOR, store, detail };` }, bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS],
    define: { "process.env.NODE_ENV": '"production"', "import.meta.env.BASE_URL": '"/"' }, loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
  const f = join(mkdtempSync(join(tmpdir(), "tq-no-spin-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text); return import(pathToFileURL(f).href);
};
const LIST = () => ({ items: [{ kind: "line", id: "l:1", text: "Book the hall" }], chat: {}, n: [4, 9], rev: "r9" }), beat = () => new Promise((r) => setTimeout(r, 60));

test("a task he comes back to draws its chat, read again unchanged or not in hand at all", async () => {
  const hold = setInterval(() => {}, 1000), P = await page(), real = Date.now; let ahead = 0; Date.now = () => real() + ahead;
  try {
    globalThis.ANSWER = (u) => (/conversation$/.test(u) ? LIST() : { task: { task: { TaskId: 7 } }, conversation: LIST() });
    const a = P.open(7); await beat(); assert.equal(a.el.textContent, "Book the hall"); a.close();
    ahead = P.HELD_FOR + 60000; await P.detail.prefetchTask({ get: async (u) => ({ data: globalThis.ANSWER(u) }) }, 7); await beat();          // ...a minute on, the task is read again: the very same chat
    assert.ok(P.detail.openRead(7, "conv")); globalThis.ASKED_FOR = [];
    const b = P.open(7); assert.equal(b.el.textContent, "Book the hall", "drawn on its first frame"); await beat(); assert.deepEqual(globalThis.ASKED_FOR.filter((u) => /conversation/.test(u)), [], "...and asked again for nothing"); b.close();
    P.store.forget(7); const c = P.open(7); await beat(); assert.equal(c.el.textContent, "Book the hall", "one it no longer holds is asked for, whatever the task's read says"); c.close();
  } finally { Date.now = real; clearInterval(hold); }
});
