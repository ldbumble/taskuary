// THE BROWSER'S VIEW STANDS BESIDE THE CHAT, NEVER OVER IT (a real run, 2026-12-09, 1400 px: laid over the chat's side so the chat kept its
// width, the view covered the agent's words and its question card from mid-sentence on). One rule shares the slot (browserSplit.chatShare), a
// chat's and a terminal's alike: the real SessionPane drawn with its page open, hidden and closed - open, the chat's column is the rest of the
// slot and the view a column beside it; hidden, its edge is a column too; nothing of it is laid over the slot. On the real page, measured:
// browser/rule-checks.mjs (the scene `browser`, truth.on_screen). Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { CHAT_SHARE, chatShare, paneLayout, paneShare } from "../src/browserSplit.js";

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

test("the view's share comes out of the slot for a chat and a terminal alike; hidden or gone, the chat has the slot", () => {
  for (const w of [900, 1400]) {
    assert.equal(chatShare(paneLayout(w, true, false), paneShare(0.58)), 1 - paneShare(0.58), `${w}px, the page open`);
    for (const [open, folded] of [[true, true], [false, false]]) assert.equal(chatShare(paneLayout(w, open, folded), paneShare(0.58)), 1, `${w}px, open ${open}, folded ${folded}`);
  }
  for (const r of [0.3, 0.58, 0.8]) assert.ok(chatShare("split", paneShare(r)) > CHAT_SHARE - 1e-9, `dragged to ${r}: the chat keeps its share`);
});

// ...what is laid over the slot: a box taken out of its flow (the full-screen button, a terminal's own, is no part of a chat's slot)
const laidOver = (html) => { const css = [...html.matchAll(/\.(css-[\w-]+)\{([^}]*)\}/g)].filter(([, , d]) => /position:(absolute|fixed)/.test(d)).map(([, c]) => c);
  return [...html.matchAll(/<(?:div|button)[^>]*data-tq-browser-(view|edge)=""[^>]*>/g)].filter(([tag]) => css.some((c) => tag.includes(c))).map(([, k]) => k); };

test("the real pane: open, the chat's column narrows and the view is a column beside it; hidden, its edge is one; nothing is laid over the slot", async () => {
  const { pane } = await page(), cls = {};
  for (const quiet of [true, false]) for (const [name, p] of Object.entries(STATES)) {
    const html = pane({ quiet, page: p });
    cls[`${name}${quiet}`] = chatColumn(html)?.[2];
    assert.ok(cls[`${name}${quiet}`], `${name}: the chat's column is drawn`);
    assert.deepEqual(laidOver(html), [], `${name}, a ${quiet ? "chat" : "terminal"}: nothing of the browser is laid over the slot`);
    assert.equal(/data-tq-browser-view=""/.test(html), name === "open", `${name}: the view is drawn only while the page is on his screen`);
    if (name === "hidden" && quiet) assert.match(html, /data-tq-browser-edge=""/, "hidden: its edge brings it back");
  }
  assert.notEqual(cls.opentrue, cls.closedtrue, "a chat's column is the rest of the slot beside the view");
  assert.equal(cls.opentrue, cls.openfalse, "one share, a chat's and a terminal's");
  assert.equal(cls.hiddentrue, cls.closedtrue, "his Hide gives the chat the slot back");
});
