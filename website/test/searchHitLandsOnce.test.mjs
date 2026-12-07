// LOCKED (tests/contract/LOCK, the owner, 2026-12-07): A SEARCH HIT LANDS ON ITS ROW IN ONE MOVE, AND THE ROW IS FRAMED AS IT STANDS. He searched
// Settings and pressed the hit "Suggestions by": "the whole thing jumped 3 times" - the card scrolled to its top, the row was scrolled to before
// the panel above it stood up, brought back as it did, then lost to the card's own hold - and the frame was a "weird fit": an outline 4px outside
// the row ran past the settings column, the row's words flush at its edge. Recorded on the demo world: three moves, the row off screen at the end.
// Now the place a link names is scrolled to once, when nothing is on its way from the server and it has stood still (appLinks.focusPlace), the
// frame that opened it moves nothing (CanvasBrowse `lands`), and a row's frame is drawn on its inside edge over the padding every row has.
// The real code, drawn in a page. Invented settings.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

// ...the server, answering two settings of one group and nothing else
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `
    const ROWS = [{ Name: "vision_enabled", Value: "1", Default: "1", Description: "" }, { Name: "report_images_enabled", Value: "0", Default: "0", Description: "" }];
    const read = async (u) => ({ data: { data: /\\/api\\/settings$/.test(u) ? ROWS : [] } });
    const a = { get: read, post: read, put: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "EventTarget", "Event", "SVGElement", "MutationObserver", "getComputedStyle",
    "requestAnimationFrame", "cancelAnimationFrame", "DOMParser", "Blob", "localStorage", "sessionStorage", "matchMedia", "CSSMediaRule"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= window.matchMedia ||= () => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver = window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { focusPlace } from "./src/appLinks.js"; import { asked, answered } from "./src/wrote.js";
      import { BrowseFrame } from "./src/CanvasBrowse.jsx"; import SettingsView from "./src/SettingsView.jsx";
      export { focusPlace, asked, answered };
      const mount = (node) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el); flushSync(() => r.render(node));
        return { el, done: () => { r.unmount(); el.remove(); } }; };
      export const frame = (lands) => mount(<BrowseFrame title="Settings" sections={[{ key: "config", label: "Configuration" }]} section="config" onSection={() => {}}
        detail={<div data-tq-detail="">the group</div>} openLabel="the settings group (Settings)" lands={lands} />);
      export const group = () => mount(<SettingsView browse={(p) => p.detail} browseState={{ section: "config", open: "Attachments & images", knob: "vision_enabled", at: 1 }} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-lands-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());
const frames = (n) => new Promise((r) => { let i = 0; const f = () => (++i >= n ? r() : requestAnimationFrame(f)); requestAnimationFrame(f); });

test("a place a link names is scrolled to once - after the page above it has stopped standing up - and only then held", async () => {
  const P = await page();
  const row = document.createElement("div"); document.body.append(row);
  let top = 300; const moves = [];
  row.getBoundingClientRect = () => ({ top, bottom: top + 80, left: 0, right: 600, width: 600, height: 80 });
  row.scrollIntoView = (o) => moves.push({ top, ...o });
  P.asked();                                                  // ...the panel above it is still being read
  P.focusPlace(row, () => row);
  for (const t of [300, 1700, 1700, 2350]) { top = t; await frames(3); }   // ...and stands up over a few frames, pushing the row down
  assert.deepEqual(moves, [], "nothing moves while the page is still drawing what it read");
  assert.equal(row.hasAttribute("data-tq-held"), false, "nor is the row held where it stands mid-way");
  P.answered(); await frames(14);
  assert.equal(moves.length, 1, `one move once it stands still - it moved ${moves.length} times`);
  assert.equal(moves[0].top, 2350, "to where the row finally stands");
  assert.equal(row.hasAttribute("data-tq-held"), true, "held from there");
  await frames(10);
  assert.equal(moves.length, 1, "and nothing after it while nothing moves");
  window.dispatchEvent(new window.Event("pointerdown")); row.remove();
});

test("the frame a hit opened moves nothing where the detail lands on its own place; otherwise it brings the card into view", async () => {
  const P = await page(), calls = [], was = window.HTMLElement.prototype.scrollIntoView;
  window.HTMLElement.prototype.scrollIntoView = function () { calls.push(this.getAttribute("data-tq-browse-one") != null ? "card" : "frame"); };
  try {
    const a = P.frame(true); await frames(2); a.done();
    assert.deepEqual(calls, [], "a hit that names a setting: the card and the frame stay where they are - the setting is the one move");
    const b = P.frame(false); await frames(2); b.done();
    assert.ok(calls.length > 0, "a card opened by itself is brought into view as before");
  } finally { window.HTMLElement.prototype.scrollIntoView = was; }
});

// ...the CSS a row is drawn with: every rule (and @media rule) its classes are in
const rulesOf = (el) => {
  const cls = [...el.classList].map((c) => `.${c}`), out = [];
  const take = (list) => { for (const r of list) { if (r.cssRules && !r.selectorText) take(r.cssRules); else if (cls.some((c) => (r.selectorText || "").split(/[\s,:>]/).includes(c))) out.push(r.style.cssText); } };
  for (const s of document.styleSheets) take(s.cssRules);
  return out.join(" ");
};
const pads = (css) => { const d = document.createElement("div"); d.style.cssText = css; return [d.style.paddingLeft, d.style.paddingRight]; };

test("the row a hit lands on is framed on its own inside edge: it stands exactly as its unframed neighbour, inside the column, words off the frame", async () => {
  const P = await page(), g = P.group();
  for (let i = 0; i < 60 && !g.el.querySelector('[data-tq-knob="report_images_enabled"]'); i++) await frames(1);
  const lit = g.el.querySelector('[data-tq-knob="vision_enabled"]'), plain = g.el.querySelector('[data-tq-knob="report_images_enabled"]');
  assert.ok(lit && plain, "both rows drawn");
  assert.equal(lit.hasAttribute("data-tq-asked"), true);
  const a = rulesOf(lit), b = rulesOf(plain);
  assert.doesNotMatch(a, /outline/, "no ring drawn outside the row, past the column");
  assert.match(a, /box-shadow: inset 0 0 0 2px/, "the frame is on the row's inside edge");
  assert.deepEqual(pads(a), pads(b), "framed or not, a row has the same padding - nothing moves for the frame");
  assert.ok(pads(a).every((p) => parseFloat(p) > 0), `the words stand off the frame by the row's own padding (${pads(a).join(", ")})`);
  g.done();
});
