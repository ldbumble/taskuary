// THE ONE PROMPT BOX GROWS TO A CAP, THEN SCROLLS (the owner, 2026-12-11: "the prompt box expands when you type in it ... after a while it looks
// ridiculous. it should just be a scroll no?"). growBox.GrowBox is every door's box (PromptBox, a task's chat, the Assistant's composer): a few
// lines grow it a row each; many lines stop it at growBox.css's max-height, scrolled to the newest line; a long paste lands at the cap.
// jsdom lays nothing out, so a line is 20px here and the CSS's cap (six lines and its padding) is its max-height inline
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const LINE = 20, PAD = 13, CAP = 6 * LINE + PAD;
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "HTMLElement", "HTMLTextAreaElement", "Element", "Node", "Event", "getComputedStyle"]) {
    globalThis[k] = typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k];
  }
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  // ...a textarea's content is its lines: scrollHeight from its value, as a browser lays it out at height:auto
  Object.defineProperty(window.HTMLTextAreaElement.prototype, "scrollHeight", { configurable: true, get() { return Math.max(1, this.value.split("\n").length) * LINE + PAD; } });
  const { build } = await import("esbuild");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
    import { GrowBox } from "./src/growBox.jsx";
    function Box() { const [v, setV] = React.useState(""); return <GrowBox value={v} onChange={(e) => setV(e.target.value)} style={{ maxHeight: "${CAP}px" }} />; }
    export const draw = () => { const el = document.createElement("div"); document.body.append(el); flushSync(() => createRoot(el).render(<Box />)); return el.querySelector("textarea"); };
    export const put = (el, v) => flushSync(() => { Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(el, v);
      el.setSelectionRange(v.length, v.length); el.dispatchEvent(new Event("input", { bubbles: true })); });` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", define: { "process.env.NODE_ENV": '"production"' },
    loader: { ".css": "empty" } });
  const f = join(mkdtempSync(join(tmpdir(), "tq-grow-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
  return import(pathToFileURL(f).href);
})());
const lines = (n) => Array.from({ length: n }, (_, i) => `line ${i + 1} of what he typed`).join("\n");

test("a few lines grow the box a row each, as before", async () => {
  const P = await page(), box = P.draw();
  assert.equal(box.style.height, `${LINE + PAD}px`, "empty, it is one row");
  P.put(box, lines(2)); assert.equal(box.style.height, `${2 * LINE + PAD}px`);
  P.put(box, lines(3)); assert.equal(box.style.height, `${3 * LINE + PAD}px`);
  assert.ok(box.classList.contains("tq-grow"), "the one box's cap and scroll apply (growBox.css)");
});

test("many lines typed stop the box at its cap, scrolled to the newest line - the height never passes it, one line at a time", async () => {
  const P = await page(), box = P.draw(), seen = [];
  for (let n = 1; n <= 12; n += 1) { P.put(box, lines(n)); seen.push(parseFloat(box.style.height)); }
  assert.deepEqual(seen, [1, 2, 3, 4, 5, 6, 6, 6, 6, 6, 6, 6].map((n) => n * LINE + PAD), "grows to six lines, then holds - no jump at the cap");
  assert.equal(box.scrollTop, box.scrollHeight, "the line he is typing stays in view");
});

test("a paste of a long text lands at the cap with a scrollbar, and emptying the box takes it back to one row", async () => {
  const P = await page(), box = P.draw();
  P.put(box, lines(40));
  assert.equal(box.style.height, `${CAP}px`);
  assert.ok(box.scrollHeight > CAP, "what is past the cap is scrolled to inside the box");
  P.put(box, ""); assert.equal(box.style.height, `${LINE + PAD}px`);
});

test("the cap is one CSS rule in lines, scrolling inside - and no other copy grows a box or caps it", () => {
  const css = readFileSync(new URL("../src/growBox.css", import.meta.url), "utf8");
  assert.match(css, /\.tq-grow\s*\{[^}]*max-height:\s*calc\(6lh[^}]*overflow-y:\s*auto/);
  const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
  assert.doesNotMatch(src("AssistantView.jsx"), /style\.height = `\$\{el\.scrollHeight\}px`/, "the Assistant's composer grows by the one box");
  assert.doesNotMatch(src("generalWorkspace.css"), /field-sizing|\.tq-aui-input \{[^}]*max-height/, "PromptBox and the chat's box grow by the one box");
  assert.match(src("GeneralWorkspace.jsx"), /ComposerPrimitive\.Input asChild[^>]*><GrowBox/, "a task's chat is the one box, not assistant-ui's autosize");
});

test("while the box is measured, the room it stands in keeps its height, so the chat over it never hops at a key", async () => {
  const P = await page(), box = P.draw(), room = box.parentElement, held = [];
  Object.defineProperty(room, "offsetHeight", { configurable: true, get: () => 90 });
  Object.defineProperty(box, "scrollHeight", { configurable: true, get() { held.push([box.style.height, room.style.minHeight]); return 2 * LINE + PAD; } });
  P.put(box, lines(2));
  assert.ok(held.some(([h, m]) => h === "auto" && m === "90px"), "held while the box is empty for a beat");
  assert.equal(room.style.minHeight, "", "and let go of straight after");
});
