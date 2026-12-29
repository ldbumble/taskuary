// NOTES, SWITCHES AND PICK LISTS LOOK ONE WAY (2026-12-29): theme.jsx draws a note and a switch once, PickList.jsx a short pick list - and no use
// sizes its own again. The look itself is built with the real Material components here, light and dark.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const SRC = new URL("../src/", import.meta.url), read = (f) => readFileSync(new URL(f, SRC), "utf8");
const jsx = readdirSync(SRC).filter((f) => f.endsWith(".jsx"));

test("no note sizes its own words, and no switch or picker is the browser's or Material's own", () => {
  for (const f of jsx) for (const m of read(f).matchAll(/<Alert\b[^>\n]*?sx=\{\{([^}]*)\}/g)) assert.doesNotMatch(m[1], /fontSize|\bpy:/, `${f}: ${m[0].slice(0, 120)}`);
  for (const f of ["Workstream.jsx", "ProposalCard.jsx", "ConnectionTabs.jsx", "DebatePicker.jsx", "MetaChatView.jsx"]) assert.doesNotMatch(read(f), /<select\b/, f);
});

test("a note is told by its sign, a switch keeps the room of its press, and a pick list hands back the value itself", async () => {
  const { build } = await import("esbuild"), out = join(mkdtempSync(join(tmpdir(), "tq-notes-")), "n.mjs");
  await build({ stdin: { contents: `import React from "react"; import { renderToStaticMarkup as html } from "react-dom/server"; import { Alert, Switch, ThemeProvider } from "@mui/material";
      import { createAppTheme } from "./src/theme.jsx"; import PickList from "./src/PickList.jsx";
      const at = (mode, x) => html(<ThemeProvider theme={createAppTheme(mode)}>{x}</ThemeProvider>);
      export const note = (mode, severity) => at(mode, <Alert severity={severity}>Words</Alert>), flip = (mode, p) => at(mode, <Switch checked onChange={() => {}} {...p} />);
      export const list = () => at("light", <PickList name="Which" value={0} onPick={() => {}} options={[{ value: 0, label: "None" }, { value: 7, label: "Seven" }]} />);`,
    resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx" }, bundle: true, format: "esm", platform: "node", outfile: out, logLevel: "silent",
    banner: { js: "import { createRequire } from 'node:module'; const require = createRequire(import.meta.url);" }, define: { "process.env.NODE_ENV": '"production"' } });
  const { note, flip, list } = await import(pathToFileURL(out));
  for (const mode of ["light", "dark"]) {
    const signs = ["error", "warning", "info", "success"].map((s) => note(mode, s).match(/<path d="([^"]+)"/)[1]);
    assert.equal(new Set(signs).size, 4, "four shapes, so it is told without its colour");
    assert.match(note(mode, "error"), /border-radius:10px/); assert.match(note(mode, "error"), /--tq-edge-red/); assert.doesNotMatch(note(mode, "warning"), /--tq-edge-red/);
    const s = flip(mode); assert.match(s, /width:40px;height:24px/); assert.match(s, /translateX\(16px\)/); assert.match(s, /prefers-reduced-motion: ?reduce/);
  }
  assert.match(list(), /aria-label="Which"/); assert.match(list(), />None</);
});
