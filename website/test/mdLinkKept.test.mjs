// A TASK LINK IN THE WORDS STAYS THE LINK HE PRESSES (rule-checks truth.links_open, 1000 px): a link to TQ-0001 in the Assistant's answer, clicked
// from another task's page, left that page open - the chat drew again between his look and his press, and Md made its link anew each time (a new
// `a` component per render, the chat's onTask wrapped in it), so the press landed on a link no longer there. Drawn through the real Md, in jsdom.
import test from "node:test";
import assert from "node:assert/strict";

// ...no network in the test: the one client the page talks through, answering nothing
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);      // ...the loop held open while esbuild works
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { createRoot } from "react-dom/client"; import { flushSync } from "react-dom"; import { Md } from "./src/md.jsx";
      export const live = (el) => { const root = createRoot(el); return (props) => flushSync(() => root.render(<Md {...props} />)); };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-mdlink-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};

test("a task link in the words is the same link through a redraw, and its press opens the task", async () => {
  const { JSDOM } = await import("jsdom");
  const dom = new JSDOM("<!doctype html><div id=r></div>", { url: "http://localhost/" });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Node", "MutationObserver", "getComputedStyle"]) globalThis[k] ??= dom.window[k];
  const { live } = await page(), draw = live(dom.window.document.getElementById("r")), opened = [];
  const at = () => dom.window.document.querySelector('a[href="#task=1"]');
  draw({ text: "Opened [TQ-0001](#task=1).", onTask: (n) => opened.push(n) });
  const a = at(); assert.ok(!!a, "the link is drawn");
  draw({ text: "Opened [TQ-0001](#task=1).", onTask: (n) => opened.push(n) });     // ...the chat's next render: a new onTask, as every render makes
  assert.ok(at() === a, "the link was thrown away and drawn anew on a redraw");
  a.dispatchEvent(new dom.window.MouseEvent("click", { bubbles: true, cancelable: true }));
  assert.deepEqual(opened, [1]);
});
