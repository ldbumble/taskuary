import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "HTMLElement", "HTMLTextAreaElement", "Element", "Node", "Event", "getComputedStyle"]) {
    globalThis[k] = typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k];
  }
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  const { build } = await import("esbuild");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
    import { GrowBox } from "./src/growBox.jsx";
    function Box() { const [v, setV] = React.useState(""); return <GrowBox value={v} onChange={(e) => setV(e.target.value)} />; }
    export const draw = () => { const el = document.createElement("div"); document.body.append(el); flushSync(() => createRoot(el).render(<Box />)); return el.querySelector("textarea"); };
    export const put = (el, v) => flushSync(() => { Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(el, v);
      el.setSelectionRange(v.length, v.length); el.dispatchEvent(new Event("input", { bubbles: true })); });` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", define: { "process.env.NODE_ENV": '"production"' },
    loader: { ".css": "empty" } });
  const f = join(mkdtempSync(join(tmpdir(), "tq-grow-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
  return import(pathToFileURL(f).href);
})());
const lines = (n) => Array.from({ length: n }, (_, i) => `line ${i + 1} of what he typed`).join("\n");


test("typing, wrapping, pasting and clearing do not measure or resize the live prompt", async () => {
  const P = await page(), box = P.draw();
  assert.equal(box.rows, 2);
  assert.ok(box.classList.contains("tq-grow"));
  let reads = 0;
  Object.defineProperty(box, "scrollHeight", { get() { reads++; return 900; } });
  const mutations = new window.MutationObserver(() => {});
  mutations.observe(box.parentElement, { attributes: true, attributeFilter: ["style"], subtree: true });
  for (const value of ["a", "a".repeat(400), lines(2), lines(40), ""]) {
    box.scrollTop = 12;
    P.put(box, value);
    assert.equal(box.value, value);
    assert.equal(box.scrollTop, 12, "leave caret scrolling to the browser");
  }
  assert.equal(reads, 0);
  assert.equal(mutations.takeRecords().length, 0);
  mutations.disconnect();
});

test("the prompt keeps the same room for its contents and scrollbar", () => {
  const css = readFileSync(new URL("../src/growBox.css", import.meta.url), "utf8");
  assert.match(css, /height: calc\(2lh \+ 10px\)/);
  assert.match(css, /scrollbar-gutter: stable/);
  assert.match(css, /overflow-y: auto/);
  assert.match(css, /overscroll-behavior-y: contain/);
});

test("the box grows with his words by CSS alone, up over the chat from a seat that keeps its height", () => {
  const css = readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8"), src = readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8");
  assert.match(css, /@supports \(field-sizing: content\) \{ \.tq-aui-composer > \.tq-aui-input \{ field-sizing: content; height: auto; min-height: 1lh; max-height: 6lh; \} \}/);
  assert.match(css, /\n\.tq-box-seat \{[^}]*justify-content: flex-end;[^}]*height: calc\(56px \+ 13px \* 1\.45\)/, "one line tall whatever stands in it: the chat over it is never pushed");
  assert.match(src, /<div className="tq-box-seat"><OneBox root=\{ComposerPrimitive\.Root\}/);
});
