// BOXES, TICKS AND CHOICES LOOK ONE WAY (2026-12-30): theme.jsx draws a text box's edge, a checkbox and a radio once, and nothing sizes or colours their
// edge again where it is used. The look is built with the real Material components here, light and dark.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const SRC = new URL("../src/", import.meta.url), read = (f) => readFileSync(new URL(f, SRC), "utf8");

const lum = (h) => { const c = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
const long = (h) => (h.length === 4 ? h.replace(/\w/g, "$&$&") : h);
const contrast = (a, b) => { const [x, y] = [lum(long(a)), lum(long(b))].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test("only the theme draws a text box's edge, and no arrow in the game's visitor bar is a typed character", () => {
  for (const f of readdirSync(SRC).filter((n) => n.endsWith(".jsx") && n !== "theme.jsx")) assert.doesNotMatch(read(f), /MuiOutlinedInput-notchedOutline/, f);
  const bar = read("AssistantGame.jsx"); assert.doesNotMatch(bar, />[←→]</); assert.match(bar, /aria-label="Previous visitor"[^\n]*<ChevronLeft/); assert.match(bar, /aria-label="Next visitor"[^\n]*<ChevronRight/);
});

test("a box keeps one line at every state, and a tick and a choice keep their press and are told apart by shape", async () => {
  const { build } = await import("esbuild"), out = join(mkdtempSync(join(tmpdir(), "tq-boxes-")), "b.mjs");
  await build({ stdin: { contents: `import React from "react"; import { renderToStaticMarkup as html } from "react-dom/server"; import { Button, Checkbox, Radio, TextField, ThemeProvider } from "@mui/material";
      import { createAppTheme, RED } from "./src/theme.jsx";
      const at = (mode, x) => html(<ThemeProvider theme={createAppTheme(mode)}>{x}</ThemeProvider>), no = () => {};
      export const field = (mode, p) => at(mode, <TextField label="Name" {...p} />), tick = (mode, p) => at(mode, <Checkbox size="small" onChange={no} {...p} />), choice = (mode, p) => at(mode, <Radio size="small" onChange={no} {...p} />);
      export const wrong = (mode) => createAppTheme(mode).palette.error; export { RED }; export const press = (mode) => at(mode, <Button color="error" variant="contained">Delete</Button>);`,
    resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx" }, bundle: true, format: "esm", platform: "node", outfile: out, logLevel: "silent",
    banner: { js: "import { createRequire } from 'node:module'; const require = createRequire(import.meta.url);" }, define: { "process.env.NODE_ENV": '"production"' } });
  const { field, tick, choice, wrong, press, RED } = await import(pathToFileURL(out));
  const drawn = (h) => h.match(/<svg[^>]*>.*?<\/svg>/s)[0].replace(/class="[^"]*"/g, "");
  for (const mode of ["light", "dark"]) {
    const css = field(mode), last = (re) => [...css.matchAll(re)].at(-1)?.[1];
    assert.equal(last(/\.Mui-focused \.MuiOutlinedInput-notchedOutline\{[^}]*border-width:(\w+)/g), "1px", "nothing thickens once it is typed in");
    assert.ok(contrast(RED.fill, RED.words) >= 4.5 && contrast(RED.deep, RED.words) >= 4.5, "a red press reads"); assert.match(css, /border-color:color-mix\(in srgb, var\(--tq-muted, #6e685f\) 76%, var\(--tq-panel, #fffdfb\)\)/); assert.match(field(mode, { error: true }), new RegExp(wrong(mode).main));
    const looks = [tick(mode, { checked: false }), tick(mode, { checked: true }), tick(mode, { indeterminate: true, checked: false }), choice(mode, { checked: false }), choice(mode, { checked: true })];
    assert.equal(new Set(looks.map(drawn)).size, 5, "off, on, partly, unpicked and picked are five drawings");
    for (const h of looks) { assert.match(h, /padding:9px/, "the room of a press is Material's own"); assert.match(h, /Mui-focusVisible/); assert.match(h, /MuiSvgIcon-fontSizeSmall/); }
    assert.ok(contrast(wrong(mode).main, mode === "dark" ? "#33312d" : "#fffdfb") >= 4.5, "red words read"); assert.ok([...press(mode).matchAll(/background-color:(#\w+)/g)].some((m) => m[1] === RED.fill));
  }
});
