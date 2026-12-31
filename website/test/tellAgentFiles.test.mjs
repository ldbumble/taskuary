// THE BOARD'S "TELL THE AGENT" BOX TAKES A FILE HE DROPS, and Enter while it uploads goes once it is up, with it (ui.jsx TellAgent): the real box, the server stood in.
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
  "cancelAnimationFrame", "Event", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "CustomEvent", "localStorage", "sessionStorage"]) {
  try { globalThis[k] = typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
}
globalThis.matchMedia = window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
globalThis.WebSocket = window.WebSocket = class { close() {} send() {} }; URL.createObjectURL = () => "blob:x";
const posts = []; let up; const uploaded = new Promise((r) => { up = r; });
globalThis.__serve = async (m, url, body) => { if (m === "get") return { data: [], state: "working" }; if (/prompt-file/.test(url)) { await uploaded; return { path: "/kept/agenda.docx" }; } posts.push([url, body]); return { queued: 1, state: "held" }; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), until = async (f) => { for (let i = 0; i < 100; i++) { const v = f(); if (v) return v; await sleep(30); } return f(); };

test("a file dropped on the box is attached, and Enter while it uploads sends once, with it", { timeout: 60000 }, async (t) => {
  const { build } = await import("esbuild"), out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { createRoot } from "react-dom/client"; import { TellAgent } from "./src/ui.jsx";
      export const open = () => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el); r.render(<TellAgent taskId={7} />); return { el, close: () => r.unmount() }; };` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"', "import.meta.env.BASE_URL": '"/"' },
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
  const f = join(mkdtempSync(join(tmpdir(), "tq-tell-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text); const { el, close } = (await import(pathToFileURL(f).href)).open(); t.after(close);
  const box = await until(() => el.querySelector("textarea:not([aria-hidden])")), drop = new window.Event("drop", { bubbles: true, cancelable: true });
  Object.defineProperty(drop, "dataTransfer", { value: { files: [{ name: "agenda.docx", type: "application/msword" }], types: ["Files"] } }); box.dispatchEvent(drop); assert.ok(drop.defaultPrevented);
  await until(() => el.querySelector('[data-tq-file-pending]')); Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box, "Use this agenda"); box.dispatchEvent(new window.Event("input", { bubbles: true })); await sleep(50);
  box.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })); await sleep(150); assert.equal(posts.length, 0, "it waits for the file");
  up(); await until(() => posts.length); await sleep(100); assert.deepEqual(posts, [["/api/tasks/7/waitroom", { text: "Use this agenda", files: ["/kept/agenda.docx"] }]]);
});
