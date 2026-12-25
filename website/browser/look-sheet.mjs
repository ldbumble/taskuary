// Throwaway: node browser/look-sheet.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const [w, theme] of [[390, "light"], [390, "dark"]]) { const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: 290, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.goto(`${h.ui}/browser/sheet-preview.html`, { waitUntil: "domcontentloaded" }); await sleep(2500);
  for (const [n, x] of [["start", 0], ["end", 9999]]) { await page.evaluate((v) => { document.querySelector(".tq-published-table").scrollLeft = v; }, x); await sleep(300); await page.screenshot({ path: path.join(OUT, `sh-${n}-${theme}-${NAME}.png`), captureBeyondViewport: false }); }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-sheet-${NAME}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
