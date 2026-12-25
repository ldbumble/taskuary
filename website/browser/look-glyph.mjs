// Throwaway: the marks. node browser/look-glyph.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
const step = async (n, f) => { try { await f(); } catch (e) { log.push(`FAILED ${n} ${e.message}`); } };
try { for (const [w, H, theme] of [[1440, 900, "light"], [1440, 900, "dark"], [390, 844, "light"], [390, 844, "dark"]]) {
  const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }]);
  const shot = (n, clip) => page.screenshot({ path: path.join(OUT, `gl-${n}-${w}-${theme}-${NAME}.png`), captureBeyondViewport: false, ...(clip ? { clip } : {}) });
  await step("sheet", async () => { await page.goto(`${h.ui}/browser/glyph-preview.html`, { waitUntil: "domcontentloaded" }); await sleep(2600); await shot("sheet"); });
  await step("list", async () => { await page.goto(`${h.ui}/`, { waitUntil: "domcontentloaded" }); await sleep(7000); await shot("list", w > 600 ? { x: 0, y: 40, width: 400, height: 640 } : undefined); });
  for (const id of w > 600 ? [1, 3, 5, 8, 12, 30] : [1, 3, 30]) await step(`task${id}`, async () => { await page.evaluate((x) => { location.hash = `task=${x}`; }, id); await sleep(3000); await shot(`task${id}`, w > 600 ? { x: 360, y: 30, width: 1080, height: 330 } : { x: 0, y: 0, width: 390, height: 300 }); });
  if (w > 600) { await step("hub", async () => { await page.evaluate(() => { location.hash = "hub"; }); await sleep(3000); await shot("hub"); });
    for (const t of ["Tasks", "Board"]) await step(t, async () => { const ok = await page.evaluate((x) => { const b = [...document.querySelectorAll("button, [role=tab], a")].find((e) => e.textContent.trim() === x && e.getBoundingClientRect().width); b?.click(); return !!b; }, t); log.push(`${t} ${ok}`); if (!ok) { await page.evaluate((x) => { location.hash = x; }, t.toLowerCase()); } await sleep(2500); await shot(t.toLowerCase()); }); }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-glyph-${NAME}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
