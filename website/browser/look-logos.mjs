// Throwaway: every logo on the page's panel and on its card's disc. node browser/look-logos.mjs <out> <old|new> <light|dark>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; import { build } from "esbuild"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const b = await build({ stdin: { contents: 'import React from "react"; import { renderToStaticMarkup as m } from "react-dom/server"; import { LOGOS } from "./src/logos.jsx"; globalThis.__l = Object.keys(LOGOS).map((k) => [k, m(LOGOS[k]({ sx: { fontSize: 40 } }))]);', resolveDir: process.cwd(), loader: "jsx" }, bundle: true, write: false, platform: "node", format: "cjs", loader: { ".png": "dataurl", ".svg": "dataurl", ".webp": "dataurl", ".jpg": "dataurl" } });
new Function("require", b.outputFiles[0].text)((await import("node:module")).createRequire(import.meta.url)); const logos = globalThis.__l;
const h = await startHarness();
try { const page = await h.newPage(); await page.setViewport({ width: 1320, height: 900, deviceScaleFactor: 1 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await sleep(1500);
  const N = 20, bg = ["var(--tq-panel, #fff)", "var(--tq-inset, #eae4d8)"], rows = Math.ceil(logos.length / N);
  await page.evaluate((ls, N, bg) => { document.body.innerHTML = `<div id="sheet" style="position:absolute;left:0;top:0;width:1200px;z-index:99999">${bg.map((c) => `<div style="background:${c};display:grid;grid-template-columns:repeat(${N},60px);grid-auto-rows:60px">${ls.map(([, s]) => `<div style="display:grid;place-items:center">${s}</div>`).join("")}</div>`).join("")}</div>`; }, logos, N, bg);
  await sleep(800); await page.setViewport({ width: 1320, height: rows * 120, deviceScaleFactor: 1 }); await sleep(500);
  await page.screenshot({ path: path.join(OUT, `logos-${theme}-${NAME}.png`), clip: { x: 0, y: 0, width: 1200, height: rows * 120 }, captureBeyondViewport: true });
  await writeFile(path.join(OUT, `log-logos-${theme}-${NAME}.txt`), logos.map(([k], i) => `${i} ${k}`).join("\n") + "\n");
} finally { await h.close(); }
