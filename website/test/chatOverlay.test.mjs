// LOCKED (tests/contract/LOCK, the owner, 2026-12-06: "all flaws fix like this and then lock"): NOTHING THAT COMES AND GOES IN ANY CHAT'S FLOW.
// The task chat's turns hold no working sign (test/transientOverlay.test.mjs); this is the same rule on every other chat surface, through the one
// overlay (Transient.jsx): the Assistant's answer on its way - its "…", its clock, its Stop - and New's "Working…" under his sent line stand in a
// host of no height, never in the flow; what will stay (the answer's words as they stream, its steps) is in the flow. Walk 2, 2026-12-07.
// The real components, drawn in a page. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = async () => ({ data: {} });
    const a = { get: read, post: read, put: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
    "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia", "ResizeObserver"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { PendingAnswer } from "./src/AssistantView.jsx"; import { SentLine } from "./src/NewSheet.jsx"; import { useDotsHost } from "./src/Transient.jsx";
      // ...a chat's flow and, at its foot, the one host of what comes and goes - as each chat lays them out
      const Chat = ({ draw }) => { const [slot, host] = useDotsHost(); return <><div data-tq-flow="">{draw(slot)}</div><div data-tq-foot="">{host}</div></>; };
      export const draw = async (node) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el);
        flushSync(() => r.render(node)); await new Promise((ok) => setTimeout(ok, 0)); flushSync(() => {});
        const got = el.cloneNode(true); r.unmount(); el.remove(); return got; };
      export const assistant = (p) => <Chat draw={(slot) => <PendingAnswer {...p} slot={slot} onStop={() => {}} />} />;
      export const sent = (text) => <div data-tq-flow=""><SentLine text={text} /></div>;` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"', "import.meta.env": '{"BASE_URL":"/","MODE":"test","DEV":false,"PROD":true}' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-chatoverlay-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ...WHAT COMES AND GOES, on every chat: the dots, a working line, a clock, a Stop
const TRANSIENT = ".tq-aui-thinking, .tq-typing, [data-tq-working], [data-tq-working-line]";
// ...the flow: everything outside the hosts
const inFlow = (root) => [...root.querySelectorAll(TRANSIENT)].filter((e) => !e.closest("[data-tq-dots-host]"));
const inHost = (root) => root.querySelectorAll("[data-tq-dots-host] > .tq-aui-thinking").length;

const STEP = { id: "s1", kind: "mail", summary: "Read your mailbox for 'Erin Blake'", status: "running" };
// ...THE ASSISTANT'S ANSWER IN EVERY STATE: [state, props, does its sign show, do its words stay in the flow]
const ASSISTANT = {
  idle: [{ on: false, busy: false }, false, false],
  "asked, nothing yet": [{ on: true, busy: true, timed: true }, true, false],
  "the walk's next coming": [{ on: true, busy: false }, true, false],
  "its words streaming": [{ on: true, busy: true, words: "Erin asked for the plans - I'll attach them.", timed: true }, true, true],
  "its words streaming, no clock": [{ on: true, busy: true, words: "Erin asked for the plans." }, false, true],
  "a step at work": [{ on: true, busy: true, steps: [STEP], timed: true }, true, false],
  "its phone answering": [{ on: true, busy: false, work: ["Gail Moreno replied on the phone"] }, true, false],
};

test("the Assistant's answer on its way: what stays is in the flow, what comes and goes over the chat's foot", async () => {
  const { draw, assistant } = await page();
  for (const [name, [p, sign, said]] of Object.entries(ASSISTANT)) {
    const got = await draw(assistant(p));
    assert.deepEqual(inFlow(got).map((e) => e.outerHTML.slice(0, 80)), [], `${name}: nothing transient in the flow`);
    assert.equal(inHost(got), sign ? 1 : 0, `${name}: the sign over the foot ${sign ? "shows" : "does not show"}`);
    assert.equal(got.querySelectorAll("[data-tq-flow] [data-tq-words]").length, said ? 1 : 0, `${name}: its words ${said ? "stay" : "are not"} in the flow`);
    if (sign && p.timed) assert.ok(got.querySelector("[data-tq-dots-host] button"), `${name}: its Stop stands with the sign`);
  }
});

test("Opening a task announces navigation, then a reply can use the same overlay", async () => {
  const { draw, assistant } = await page();
  const loading = await draw(assistant({ on: true, busy: true, loadingTask: true }));
  const status = loading.querySelector("[data-tq-dots-host] [role=status]");
  assert.equal(status.textContent.trim(), "Loading task…");
  assert.equal(status.getAttribute("aria-label"), "Loading task");
  assert.equal(status.querySelector("[data-tq-pending-reply]"), null);
  const replying = await draw(assistant({ on: true, busy: true }));
  assert.equal(replying.querySelector("[role=status]").textContent.trim(), "Preparing a reply");
});

test("New's sent line: his bubble in the flow, its Working… over it, taking no room", async () => {
  const { draw, sent } = await page();
  const got = await draw(sent("Reply to Erin about the plans"));
  assert.equal(got.querySelector("[data-tq-chat-line='new']")?.textContent, "Reply to Erin about the plans");
  assert.deepEqual(inFlow(got).map((e) => e.outerHTML.slice(0, 80)), [], "nothing transient in the flow");
  assert.equal(inHost(got), 1, "its Working… in the host");
  assert.equal(got.querySelector("[data-tq-dots-host] [role=status] [data-tq-pending-reply]")?.textContent.trim(), "Preparing a reply");
});
