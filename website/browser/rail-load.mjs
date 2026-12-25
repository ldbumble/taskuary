// Throwaway: does the rail draw one band's rows over the next while it first fills? node browser/rail-load.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try {
  for (let i = 0; i < 6; i++) {
    const page = await h.newPage(); await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
    await page.evaluateOnNewDocument(() => { const F = window.__f = []; const see = () => {
      const heads = [...document.querySelectorAll(".tq-pile-band")].map((b) => ({ b, r: b.querySelector(".tq-pile-head")?.getBoundingClientRect() }));
      const rows = [...document.querySelectorAll(".tq-pile-row")].map((e) => ({ band: e.closest(".tq-pile-band"), r: e.getBoundingClientRect(), o: +getComputedStyle(e).opacity })).filter((x) => x.o > 0.05);
      if (rows.length) F.push({ t: performance.now(), n: rows.length, over: rows.filter((x) => heads.some((k) => k.b !== x.band && x.band.compareDocumentPosition(k.b) & 4 && x.r.bottom > k.r.top + 4)).length });
      requestAnimationFrame(see); }; requestAnimationFrame(see); });
    await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-pile-row", { timeout: 60000 }); await sleep(3000);
    const f = await page.evaluate(() => window.__f), bad = f.filter((x) => x.over);
    log.push(`${NAME} load ${i + 1}: ${f.length} frames, ${bad.length} with rows over the next band, up to ${Math.max(0, ...bad.map((x) => x.over))} rows, for ${bad.length ? Math.round(bad.at(-1).t - bad[0].t) : 0} ms`);
    if (!i) await page.screenshot({ path: path.join(OUT, `rail-settled-${NAME}.png`) });
    await page.close();
  }
} finally { await writeFile(path.join(OUT, `log-rail-${NAME}.txt`), `${log.join("\n")}\n`); console.log(log.join("\n")); await h.close(); }
