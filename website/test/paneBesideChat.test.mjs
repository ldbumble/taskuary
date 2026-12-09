// THE BROWSER PANE NEVER CHANGES A CHAT'S WIDTH (the owner, 2026-12-09: "all cards are the same code why are they different?" - a standing card
// went 614 x 229 -> 355 x 248 px and back while the agent browsed: the pane opened beside the chat, the chat narrowed, and the card's frame cap
// narrowed with it). The real SessionPane drawn with its page open, hidden and closed: beside a chat the view lies over the slot's side and the
// chat's column is the slot's whole width in every state; beside a terminal it still shares the slot. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { chatShare, paneLayout, paneShare } from "../src/browserSplit.js";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const r = async () => ({ data: {} }); const a = { get: r, post: r, put: r, delete: r, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import { SessionPane } from "./src/TerminalView.jsx";
      export const pane = (props) => renderToStaticMarkup(<SessionPane sid="s1" height="100%" stack taskId={7} {...props}><div data-tq-chat="">Erin asked for the plans.</div></SessionPane>);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-panechat-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

const OPEN = { sid: "s1", open: true, url: "https://portal.example/sign-in", shown: true };
const STATES = { open: OPEN, hidden: { ...OPEN, shown: false }, closed: { sid: "s1", open: false, url: "" } };
// ...the column the chat is drawn in: the slot's first child, by the flex it is given
const chatColumn = (html) => /<div[^>]*data-tq-browser-layout="([^"]*)"[^>]*>(?:<style[^>]*>[^<]*<\/style>)*<div class="([^"]*)"/.exec(html);

test("beside a chat the chat's share of the slot is whole whether the pane is open, hidden or gone; beside a terminal it shares", () => {
  for (const w of [0, 900, 1400]) for (const [open, folded] of [[true, false], [true, true], [false, false]]) {
    assert.equal(chatShare(paneLayout(w, open, folded), true, paneShare(0.58)), 1, `a chat ${w}px, open ${open}, folded ${folded}`);
  }
  assert.ok(chatShare("split", false, paneShare(0.58)) < 1, "a terminal still gives the view its share");
});

test("the real pane: a chat's column is drawn the same in every state of the page, the view over its side; a terminal's narrows for it", async () => {
  const { pane } = await page(), cls = {};
  for (const [name, p] of Object.entries(STATES)) {
    const html = pane({ quiet: true, page: p });
    cls[name] = chatColumn(html)?.[2];
    assert.ok(cls[name], `${name}: the chat's column is drawn`);
    if (name === "open") assert.match(html, /data-tq-browser-over=""/, "open: the view lies over the slot's side");
    if (name === "hidden") assert.match(html, /data-tq-browser-edge=""/, "hidden: its edge brings it back");
  }
  assert.equal(new Set(Object.values(cls)).size, 1, `the chat's column changed with the page: ${JSON.stringify(cls)}`);
  const term = pane({ quiet: false, page: OPEN });
  assert.doesNotMatch(term, /data-tq-browser-over/);
  assert.notEqual(chatColumn(term)?.[2], cls.open, "beside a terminal the view still takes its share");
});
