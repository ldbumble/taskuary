import { mkdir } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]); await mkdir(OUT, { recursive: true }); const h = await startHarness();
try { for (const theme of ["light", "dark"]) for (const d of [1, 2]) { const p = await h.newPage(); await p.setViewport({ width: 700, height: 200, deviceScaleFactor: d }); await p.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await p.goto(`${h.ui}/browser/chips-preview.html`); await new Promise((r) => setTimeout(r, 3500)); await p.screenshot({ path: path.join(OUT, `chips-${theme}-${d}-new.png`) }); await p.close(); } } finally { await h.close(); }
