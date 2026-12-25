// Throwaway: the forms and lists whose labels change. node browser/look-words.mjs <out> <name> <theme>
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4] || "light", sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness(), page = await h.newPage(), log = [];
page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
await page.setViewport({ width: 1440, height: 1100, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
const shot = async (n) => page.screenshot({ path: path.join(OUT, `w-${n}-${theme}-${NAME}.png`), captureBeyondViewport: false });
try {
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await sleep(2500);
  for (const [n, x] of [["send", "new-task&kind=send"], ["goal", "new-task&kind=goal"], ["note", "new-task&kind=note"], ["meeting", "new-task&kind=meeting"], ["learned", "settings=docs&doc=learned&view=viz"],
    ["outlook", "connector=outlook"], ["gmail", "connector=gmail"], ["gitinbound", "connector=github"], ["audit", "settings=config&group=audit"]]) {
    try { await page.evaluate((v) => { location.hash = v; }, x); await sleep(2600); await page.mouse.move(1, 1); await shot(n);
      const tall = await page.evaluate(() => { let best = null; for (const e of document.querySelectorAll("*")) if (e.scrollHeight > e.clientHeight + 40 && e.clientWidth > 500 && ["auto", "scroll"].includes(getComputedStyle(e).overflowY) && (!best || e.clientWidth > best.clientWidth)) best = e; if (best) best.scrollTop = 900; return !!best; });
      if (tall) { await sleep(500); await shot(`${n}-down`); } } catch (e) { log.push(`${n}: ${e.message}`); }
  }
  await page.evaluate(() => { location.hash = ""; }); await sleep(800);
  for (const b of await page.$$("button")) if (/filter/i.test(await b.evaluate((e) => `${e.getAttribute("aria-label")} ${e.title}`))) { await b.click(); await sleep(700); await shot("filter"); break; }
} finally { await writeFile(path.join(OUT, `log-words-${NAME}-${theme}.txt`), `${log.join("\n")}\n`); console.log(log.join("\n")); await h.close(); }
