// A LIST ROW'S LEADING SLOT IS ONE BOX IN EVERY STATE (the design judge, 2026-12-07, a recorded bulk card: at Send every row's words stepped
// right - the tick box a row waits with and the mark it settles with were two elements of two widths). Through the real component: every row
// of a list card, waiting, going, done, failed and set aside, opens with the one slot ([data-tq-row-lead]), and it holds the tick box or the
// mark - never a second element beside it. And the mark a pressed card says its result with stands on a small button's own line, so the row
// it shares with the kept buttons is the row the buttons stood in (PassedCard PRESS_LINE). Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), delete: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import { Items } from "./src/Artifact.jsx";
      export const rows = (items) => renderToStaticMarkup(<Items items={items} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-rowlead-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};

test("a list row's tick box and its settled mark are drawn in one leading slot, in every state", async () => {
  const { rows } = await page(), { JSDOM } = await import("jsdom");
  // ...a row as BulkCard draws it in each state (bulkCard.rowState): waiting with its tick box, locked while the run goes, then its mark
  const row = { id: 21, target: "gail@vendor.example", line: "The ledger portal is live Monday", flags: [] };
  const STATES = { waiting: { checked: true, onCheck() {}, mark: "–" }, "left out": { checked: false, onCheck() {}, mark: "–", struck: true }, going: { checked: true, locked: true, onCheck() {}, mark: "–" },
    done: { mark: "✓" }, failed: { mark: "!", failed: "The mailbox refused it." }, "set aside": { mark: "–" } };
  const kids = (e) => [...e.children].filter((c) => c.tagName !== "STYLE");
  const shape = (li) => kids(kids(li)[0]).map((e) => (e.hasAttribute("data-tq-row-lead") ? "lead" : e.tagName.toLowerCase()));
  for (const [name, s] of Object.entries(STATES)) {
    const li = new JSDOM(`<body>${rows([{ ...row, ...s }])}</body>`).window.document.querySelector("[data-tq-bulk-row]");
    assert.deepEqual(shape(li).slice(0, 3), ["lead", "p", "p"], `${name}: the slot, then whom, then its line`);
    const lead = li.querySelector("[data-tq-row-lead]");
    assert.equal(lead.querySelectorAll("input[type=checkbox]").length, s.onCheck ? 1 : 0, `${name}: its tick box while it can be ticked`);
    if (!s.onCheck) assert.equal(lead.textContent, s.mark, `${name}: its mark in the same slot`);
  }
});

test("the mark a pressed card says its result with stands on a small button's own line", () => {
  const src = readFileSync(new URL("../src/PassedCard.jsx", import.meta.url), "utf8"), theme = readFileSync(new URL("../src/theme.jsx", import.meta.url), "utf8");
  const size = +/MuiButton:[\s\S]*?fontSize: ([\d.]+)/.exec(theme)[1];
  assert.match(src, new RegExp(`PRESS_LINE = \`\\$\\{${String(size).replace(".", "\\.")} \\* 1\\.75\\}px\``), "the theme's button size, at MUI's 1.75 line");
  assert.match(src, /data-tq-pressed=[\s\S]{0,400}lineHeight: PRESS_LINE/, "the pressed mark is drawn on it");
});
