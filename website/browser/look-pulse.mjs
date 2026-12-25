// Throwaway: node browser/look-pulse.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const motion of ["no-preference", "reduce"]) { const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: 400, height: 150, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: motion }]);
  await page.goto(`${h.ui}/browser/pulse-preview.html`, { waitUntil: "domcontentloaded" }); await sleep(2500);
  log.push(`${motion} running ${await page.evaluate(() => JSON.stringify(document.getAnimations().map((a) => `${a.animationName} ${a.effect.getTiming().duration}`)))}`);
  for (let i = 0; i < 9; i++) { const t = i * 200; log.push(`${motion} ${t}ms ${await page.evaluate((t) => { document.getAnimations().forEach((a) => { a.pause(); a.currentTime = t; }); return JSON.stringify(document.getAnimations().map((a) => +getComputedStyle(a.effect.target).opacity)); }, t)}`); if (motion !== "reduce") await page.screenshot({ path: path.join(OUT, `pulse-${i}-${NAME}.png`) }); }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-pulse-${NAME}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
