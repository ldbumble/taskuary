// Throwaway: the phone's home and its box. node browser/look-phone-home.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const [w, theme] of [[390, "light"], [390, "dark"], [320, "light"], [600, "light"], [768, "light"]]) { const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: 844, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  const shot = async (n) => { log.push(`${w} ${n} ${await page.evaluate(() => JSON.stringify({ sw: document.documentElement.scrollWidth, row: !!document.querySelector(".tq-dock .tq-arow"), box: Math.round(document.querySelector(".tq-compose-box")?.getBoundingClientRect().width || 0), pane: Math.round(document.querySelector(".tq-day-pane")?.getBoundingClientRect().width || 0) }))}`); await page.screenshot({ path: path.join(OUT, `ph-${n}-${w}-${theme}-${NAME}.png`), captureBeyondViewport: false }); };
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-welcome-head", { timeout: 60000 }); await sleep(7000); await shot("home");
  await page.evaluate(() => { const b = document.querySelector(".tq-chat-body"); b.scrollTop = b.scrollHeight; }); await sleep(500); await shot("foot");
  if (w === 390) { await page.evaluate(() => document.querySelector(".tq-compose-box textarea")?.focus()); await sleep(700); await shot("box-open"); await page.keyboard.press("Escape"); await sleep(400);
    await page.evaluate(() => [...document.querySelectorAll(".tq-welcome button")].find((b) => /walk me through/i.test(b.innerText))?.click()); await sleep(300); await shot("walk-early"); await sleep(4000); await shot("walk"); await page.evaluate(() => { location.hash = ""; }); await sleep(2500); await shot("home-again"); }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-phone-home-${NAME}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
