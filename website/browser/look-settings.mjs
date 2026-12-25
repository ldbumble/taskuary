// Throwaway: the Settings cards. node browser/look-settings.mjs <out> <name> <theme>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const [w, H, d] of [[1440, 900, 2], [1440, 900, 1], [1024, 800, 2], [390, 844, 3]]) { const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: d }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  const shot = (n) => page.screenshot({ path: path.join(OUT, `st-${n}-${w}-${theme}-${d}-${NAME}.png`), captureBeyondViewport: false });
  await page.goto(`${h.ui}/#settings=config`, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-browse-card]", { timeout: 60000 });
  const box = () => page.evaluate(() => [...document.querySelectorAll("[data-tq-browse-card]")].map((e) => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height].map(Math.round).join(","); }).join(" "));
  const before = await box(); await sleep(3500); log.push(`${w}@${d} still ${before === await box()} ${before.split(" ").length} cards`); await shot("cards");
  log.push(await page.evaluate(() => [...document.querySelectorAll("[data-tq-browse-facts] > span")].map((e) => { const [a, b] = e.children; return `${a.textContent}=${b.textContent}${b.scrollWidth > b.clientWidth + 1 ? " CUT" : ""}`; }).join(" | ")));
  if (w === 1440 && d === 2 && NAME === "new") {
    await page.mouse.move(700, 420); await sleep(300); await shot("hover");
    await page.evaluate(() => { for (const f of document.querySelectorAll("[data-tq-browse-facts]")) { const t = [...f.children].map((r) => `${r.children[0].textContent} ${r.children[1].textContent}`).join(" · "); f.style.display = "block"; f.textContent = t; f.style.fontSize = "11.5px"; f.style.lineHeight = "1.5"; f.style.opacity = ".75"; } }); await sleep(200); await shot("sentence");
    await page.reload(); await page.waitForSelector("[data-tq-browse-facts]"); await sleep(2500);
    await page.evaluate(() => { for (const r of document.querySelectorAll("[data-tq-browse-facts] > span")) { r.style.justifyContent = "flex-start"; r.children[0].style.width = "118px"; } }); await sleep(200); await shot("column");
  }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-st-${NAME}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
