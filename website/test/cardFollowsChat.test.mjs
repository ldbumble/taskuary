// A CARD IS THE CHAT'S SHARE, NEVER A PX IT REMEMBERS (locked rule 14: "every card and artifact but a dashboard is a drop wider than half the
// chat, never past it"). The owner's live app, 2026-12-11: an agent browsed with the pane open beside the chat, then raised a card; the card was
// measured in the narrow chat and held that px - ~40% of the chat once the pane folded. Drawn through the real components in jsdom, whose boxes
// say the chat is narrow at the first draw and wide after: no frame, line or turn body holds an inline width, so the CSS share (--tq-turn-item,
// cqw of the chat) is what sizes it - before the fold and after. chatLayout.test.mjs (locked) holds the share itself. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CARD, CSS_VARS, cardPx } from "../src/chatLayout.js";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };

let chat = 265;      // ...the px every box measures as: the chat beside the pane, then without it
const page = async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "MutationObserver", "getComputedStyle", "requestAnimationFrame", "cancelAnimationFrame", "localStorage", "matchMedia"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  window.HTMLElement.prototype.getBoundingClientRect = function () { return { x: 0, y: 0, top: 0, left: 0, right: chat, bottom: 120, width: chat, height: 120 }; };
  Object.defineProperty(window.HTMLElement.prototype, "offsetWidth", { configurable: true, get() { return chat; } });
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { ReviewCard, CardLine } from "./src/Artifact.jsx"; import PassedCard from "./src/PassedCard.jsx"; import { PressedLine } from "./src/GeneralWorkspace.jsx";
      const mount = (node) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el);
        const draw = (n) => flushSync(() => r.render(n)); draw(node); return { el, draw }; };
      export const card = (p) => mount(<ReviewCard {...p} />);
      export const line = (tabs) => mount(<CardLine tabs={tabs}>{tabs.map((t) => <ReviewCard key={t.key} id={t.key} kind="post" title={t.title} press={[]} />)}</CardLine>);
      export const passed = (reviews) => mount(<PassedCard reviews={reviews} />);
      export const his = (x) => mount(<PressedLine line={x} />);
      export const again = (m, node) => m.draw(node);
      export { ReviewCard, React };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-follows-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};
let P_; const P = () => (P_ ||= page());
const tick = () => new Promise((ok) => setTimeout(ok, 20));
const held = (el) => [...el.querySelectorAll(".tq-turn-frame, .tq-aui-user-bubble, .tq-aui-agent-body")].map((e) => e.style.width).filter(Boolean);

test("a card drawn while the pane made the chat narrow holds no px: the chat's share sizes it once the chat is wide again", async () => {
  const k = await P();
  chat = 265;
  const m = k.card({ id: 71, kind: "action", title: "Change routine", label: "Change routine", state: "waiting", press: [] }), l = k.line([{ key: "a1", title: "LinkedIn" }, { key: "a2", title: "X" }]);
  const p = k.passed([{ ReviewId: 72, TaskId: 7, Kind: "action", Status: "approved", DraftText: JSON.stringify({ title: "Change routine" }) }]);
  const b = k.his({ id: "l9", text: "Ask Erin Blake for the plans.", at: new Date("2026-12-11T09:00:00") });
  await tick();
  for (const [what, x] of [["a card", m], ["a card line", l], ["a settled card", p], ["his line", b]]) assert.deepEqual(held(x.el), [], `${what}: drawn beside the pane, no px held`);
  chat = 900;      // ...the pane folds: the same card, drawn again in the wide chat
  k.again(m, k.React.createElement(k.ReviewCard, { id: 71, kind: "action", title: "Change routine", label: "Change routine", state: "done", press: [] }));
  await tick();
  assert.deepEqual(held(m.el), [], "settled in the wide chat: still no px of the narrow one");
  assert.ok(m.el.querySelector(".tq-turn-frame"), "the card is the one frame (appTheme.css .tq-turn-frame: --tq-turn-item)");
});

test("the frame's width is the chat's share in CSS - a drop over half at the narrow chat and at the wide one", () => {
  const css = readFileSync(new URL("../src/appTheme.css", import.meta.url), "utf-8");
  assert.match(css, /\.tq-turn-frame\.tq-turn-frame \{ max-width: var\(--tq-turn-item\); \}/);
  assert.match(CSS_VARS["--tq-turn-item"], /cqw/, "a share of the chat column (the size container), never of a px");
  for (const w of [700, 900, 1300]) { const c = cardPx(w); assert.ok(c > w / 2 && c <= w * 0.75, `${w}px chat: card ${c}px`); }
  assert.ok(CARD.share > 0.5);
});
