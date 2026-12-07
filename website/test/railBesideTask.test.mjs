// LOCKED (tests/contract/LOCK, the owner, 2026-12-06: "all flaws fix like this and then lock"): A TASK IS ALWAYS DRAWN WITH ITS RAIL. The owner,
// 2026-12-07: "i hit back in setup mode and it went back to task without the rail??? that's dumb.." - setup folded the rail for as long as it
// was open, so a task drawn over it (Back, Next, a row, a link, search) stood alone at full width. Only setup's own screen takes the width; one
// place decides it (pageLayout.js), and the real page (FeedView) is drawn in every state to show it. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { pageLayout } from "../src/pageLayout.js";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = async () => ({ data: {} });
    const a = { get: read, post: read, put: read, patch: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
    "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia", "ResizeObserver"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  // ...a desk-wide window: no query below md matches
  window.matchMedia = globalThis.matchMedia = () => ({ matches: false, media: "", addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import FeedView from "./src/FeedView.jsx";
      // ...the page as the Assistant draws it: the rail's rows, the stage's task, setup's steps across the top while setup is open
      export const draw = (p) => { const host = document.createElement("div"); document.body.append(host);
        const r = createRoot(host);
        flushSync(() => r.render(<FeedView top={<div data-tq-test-rows="">Erin Blake - Q3 vendor invoice</div>}
          stage={p.stage ? <div data-tq-test-task="">Reply to Erin Blake</div> : null} setupMode={p.setupMode} setupOver={p.setupOver}
          setupRail={p.setupMode ? <nav data-tq-test-steps="">Your AI · Your main source</nav> : null} />));
        const rail = host.querySelector("[data-tq-rail]").parentElement, stage = host.querySelector("[data-tq-timeline-stage]");
        const shown = (el) => getComputedStyle(el).display !== "none";
        const got = { rail: shown(rail), rows: !!host.querySelector("[data-tq-test-rows]"), stage: shown(stage), task: !!stage.querySelector("[data-tq-test-task]"),
          steps: !!stage.querySelector("[data-tq-test-steps]") };
        r.unmount(); host.remove(); return got; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-rail-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ...EVERY STATE THE PAGE CAN STAND IN: setup open or not, something over it or not, a desk or a phone, the rail asked for or not
const STATES = [false, true].flatMap((setupMode) => [false, true].flatMap((setupOver) => [false, true].flatMap((narrow) =>
  [false, true].flatMap((stage) => [false, true].map((railOnNarrow) => ({ setupMode, setupOver: setupMode && setupOver, narrow, stage, railOnNarrow }))))));

test("one place decides: only setup's own screen folds the rail - a task over setup has its rail on a desk, and something is always drawn", () => {
  for (const s of STATES) {
    const l = pageLayout(s), name = JSON.stringify(s);
    const setupOwn = s.setupMode && !s.setupOver;
    assert.equal(l.folded, setupOwn, `${name}: folded only for setup's own screen`);
    if (setupOwn) assert.ok(!l.railShown && l.stageShown, `${name}: setup takes the width`);
    else if (!s.narrow) assert.ok(l.railShown && l.stageShown, `${name}: on a desk the rail stands beside what is on the stage`);
    assert.ok(l.railShown || l.stageShown, `${name}: never a blank page`);
  }
});

test("the real page: a task opened over setup - by Back or any road - is drawn with its rail and the steps still across the top", async () => {
  const { draw } = await page();
  const over = draw({ setupMode: true, setupOver: true, stage: true });
  assert.ok(over.rail && over.rows, "the rail and its rows beside the task");
  assert.ok(over.stage && over.task && over.steps, "the task on the stage, setup's steps over it");
  const own = draw({ setupMode: true, setupOver: false, stage: true });
  assert.ok(!own.rail && own.stage && own.steps, "setup's own screen takes the width");
  const day = draw({ setupMode: false, stage: true });
  assert.ok(day.rail && day.rows && day.stage && day.task && !day.steps, "out of setup: the rail beside the task, no steps");
});
