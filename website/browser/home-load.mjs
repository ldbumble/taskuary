// Throwaway: how far does the home page's open tasks card move while the page loads, on a second visit? node browser/home-load.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try {
  for (const W of [1440, 430]) for (let i = 0; i < 4; i++) {
    const page = await h.newPage(); await page.setViewport({ width: W, height: 900, deviceScaleFactor: 2 });
    page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
    await page.evaluateOnNewDocument(() => { const F = window.__f = []; let was = ""; const see = () => {
      const p = [...document.querySelectorAll(".tq-day-pane")].map((e) => { const r = e.getBoundingClientRect(); return `${(e.className.match(/tq-(activity|agenda|day-wait)/) || ["", "?"])[1]}@${Math.round(r.top)}+${Math.round(r.height)}`; }).join(" ");
      if (p && p !== was) F.push(`${Math.round(performance.now())}ms ${was = p}`); requestAnimationFrame(see); }; requestAnimationFrame(see); });
    await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-day-pane", { timeout: 60000 });
    if (i === 3) await page.screenshot({ path: path.join(OUT, `home-early-${W}-${NAME}.png`) });
    await sleep(9000);
    log.push(`${NAME} ${W} load ${i + 1}: ${(await page.evaluate(() => window.__f)).join(" | ")}`);
    if (i === 3) await page.screenshot({ path: path.join(OUT, `home-settled-${W}-${NAME}.png`) });
    await page.close();
  }
} finally { await writeFile(path.join(OUT, `log-home-${NAME}.txt`), `${log.join("\n")}\n`); console.log(log.join("\n")); await h.close(); }
