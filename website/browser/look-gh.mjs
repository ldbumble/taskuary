// Throwaway: the GitHub card's Agent permissions step. node browser/look-gh.mjs <out> <name> <width> <theme>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], W = +process.argv[4], theme = process.argv[5], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = []; const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
try { const H = W < 600 ? 1500 : 1300; await page.setViewport({ width: W, height: H, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2500);
  await page.evaluate(() => { location.hash = "#connections=Connected"; }); await sleep(2500);
  log.push(await page.evaluate(() => { const e = [...document.querySelectorAll("[data-tq-card]")].find((x) => x.querySelector("[data-tq-setup-label]")?.textContent.trim() === "GitHub"); e?.click(); return `card ${!!e}`; })); await sleep(3500);
  log.push(await page.evaluate(() => { const e = [...document.querySelectorAll(".MuiStepButton-root, .MuiStepLabel-root, button, [role=button]")].find((x) => /^\d*\s*Agent permissions/.test(x.textContent.trim()) && x.getBoundingClientRect().width); e?.click(); return `step ${e?.className || false}`; })); await sleep(1500);
  log.push(await page.evaluate(() => { const e = [...document.querySelectorAll("p")].find((x) => x.textContent.startsWith("Agents may push")); e?.scrollIntoView({ block: "center" }); return `row ${!!e} wide ${document.documentElement.scrollWidth}`; })); await sleep(600);
  await page.screenshot({ path: path.join(OUT, `gh-${W}-${theme}-${NAME}.png`), captureBeyondViewport: false });
} catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-gh-${W}-${theme}-${NAME}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); process.exit(0); }
