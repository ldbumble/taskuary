// Throwaway: node browser/look-gray.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const theme of ["light", "dark"]) { const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: 950, height: 570, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  for (const [n, s] of [["empty", "empty=1"], ["drive", "drive=1"], ["heads", "heads=1"]]) { await page.goto(`${h.ui}/browser/gray-preview.html?${s}`, { waitUntil: "domcontentloaded" }); await sleep(3500);
    if (n === "drive") log.push(await page.evaluate(() => [...document.querySelectorAll("button")].map((b) => `${b.innerText || b.title}: ${getComputedStyle(b).color}`).join(" | ")));
    await page.screenshot({ path: path.join(OUT, `gray-${n}-${theme}-${NAME}.png`), captureBeyondViewport: false }); } 
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 2 }); await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await sleep(2500);
  const ids = await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-tq-tid]")].map((e) => e.getAttribute("data-tq-tid")))]);
  for (const id of ids.slice(0, 5)) { await page.evaluate((x) => { location.hash = `task=${x}`; }, id); await sleep(2600); await page.mouse.move(1, 1); await page.screenshot({ path: path.join(OUT, `gray-task-${id}-${theme}-${NAME}.png`), captureBeyondViewport: false }); }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-gray-${NAME}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
