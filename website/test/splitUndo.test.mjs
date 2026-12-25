// A PART ITS AGENT MOVED TO A TASK OF ITS OWN IS ONE QUIET LINE WITH UNDO (proposals._broken_out, GeneralWorkspace SkillLine): nothing to open, and
// no Undo once it is undone. Invented people
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };

test("a split's line says where the part went, with Undo until it is undone", async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import { SkillLine } from "./src/GeneralWorkspace.jsx";
      export const note = (x) => renderToStaticMarkup(<SkillLine x={x} tid={7} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-split-")), "note.mjs"); writeFileSync(f, out.outputFiles[0].text);
    const { note } = await import(pathToFileURL(f).href), moved = { id: "n1", split: 12, text: "Moved 1 message to TQ-0012, \"Parking permits\"", at: new Date("2026-12-05T09:00:00") };
    assert.match(note(moved), /Moved 1 message to TQ-0012.*>Undo</s); assert.doesNotMatch(note(moved), /See it|See the change/);
    assert.doesNotMatch(note({ ...moved, undone: true }), />Undo</);
  } finally { clearInterval(hold); }
});
