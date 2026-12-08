// The card says what is GOING, not just who it is going to.
//
// TQ-0526's draft read "Attached are the PTO accrual files for the 8/31 payroll" and the card showed
// nothing at all, because nothing could be attached - so approving it would have sent the words and
// no files (the owner, 2026-09-14: "otherwise it looks like it sends without attachment").
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { filesPromised, filesShort, sizeText } from "../src/replyFiles.js";
import { replyEnvelope } from "../src/sendState.js";

const read = (name) => readFileSync(fileURLToPath(new URL(`../src/${name}`, import.meta.url)), "utf8");

test("a file is named the way a person would say its size", () => {
  assert.equal(sizeText(900), "900 B");
  assert.equal(sizeText(1740 * 1024), "1.7 MB");
  assert.equal(sizeText(64 * 1024), "64 KB");
  assert.equal(sizeText(undefined), "0 B");
});

test("the delivery envelope carries the files up to the card", () => {
  const env = replyEnvelope({ Deliver: JSON.stringify({ kind: "reply", to: ["a@b.test"], cc: [],
    attachments: [{ name: "PTO_Raw.zip", path: "C:/x/PTO_Raw.zip", size: 1740 * 1024 }] }) });
  assert.equal(env.attachments.length, 1);
  assert.equal(env.attachments[0].name, "PTO_Raw.zip");
  // an old envelope, written before any of this existed, still reads
  assert.deepEqual(replyEnvelope({ Deliver: JSON.stringify({ kind: "reply", to: ["a@b.test"] }) }).attachments, []);
  // ...and junk in the list never reaches the render
  assert.deepEqual(replyEnvelope({ Deliver: JSON.stringify({ kind: "reply", attachments: [null, {}, 3] }) }).attachments, []);
});

// A REPLY'S FILES ROW IS THE SAME ROW WAITING AND SENT (the rule check, 2026-12-07: a reply waited with its Attach drawn only by the action row
// above the chat line, its row 0 px, and stood 28 px taller once sent). Drawn as the waiting card (`toRow`) and as the one that went (`over`)
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), delete: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const files = async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: fileURLToPath(new URL("..", import.meta.url)), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import ReplyFiles from "./src/ReplyFiles.jsx";
      export const draw = (p) => renderToStaticMarkup(<ReplyFiles reviewId={2} {...p} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-files-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};

test("a reply's files row stands as tall waiting with its Attach in the action row as once it went", async () => {
  const { draw } = await files(), tall = (html) => /min-height:28px/.test(html);
  const waits = draw({ toRow: true }), went = draw({ over: true, disabled: true });
  assert.ok(tall(waits) && tall(went), "the files row is reserved in both states");
  assert.match(waits, /Attach/, "the waiting card draws its own Attach, as it draws its Send");
  assert.doesNotMatch(went, /Attach/, "a sent email adds nothing");
});

