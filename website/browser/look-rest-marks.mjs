// Throwaway: the marks on a phone's list, the Tasks page and the board
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const [w, H, d] of [[390, 844, 3], [1440, 900, 2]]) { const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: d }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }]);
  const shot = (n) => page.screenshot({ path: path.join(OUT, `rm-${n}-${w}-${theme}-${d}-${NAME}.png`), captureBeyondViewport: false });
  await page.goto(`${h.ui}/`, { waitUntil: "domcontentloaded" }); await sleep(7000);
  if (w < 600) { log.push(`rail ${await page.evaluate(() => { const b = document.querySelector('[aria-label="Your work"]') || document.querySelector('[data-testid="ViewSidebarIcon"]')?.closest("button"); b?.click(); return !!b; })}`); await sleep(1800); await shot("rail"); }
  else { const row = await page.$(".tq-pile-row .tq-mark .badge.wave"); if (row) { await row.hover().catch(() => {}); await sleep(500); await shot("hover"); }
    for (const id of ["tasks", "board", "hub"]) { await page.goto(`${h.ui}/#${id}`); await page.reload({ waitUntil: "domcontentloaded" }); await sleep(6500); await shot(id); log.push(`${id} ${await page.evaluate(() => document.querySelectorAll("[data-tq-glyph]").length)} marks`); } }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-rm-${NAME}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
