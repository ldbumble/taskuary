// Throwaway: the chat's step rows. node browser/look-steps.mjs <out> <old|new> <light|dark>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = []; let tid = 0;
try { for (const [w, H, d] of [[1440, 1000, 2], [1100, 800, 1], [390, 844, 3]]) { const page = await h.newPage(); page.on("pageerror", (e) => /localStorage/.test(e.message) || log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: d });
  await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }]);
  const shot = (n) => page.screenshot({ path: path.join(OUT, `s-${n}-${w}-${theme}-${NAME}.png`), captureBeyondViewport: false });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2500);
  if (!tid) { await page.evaluate(() => [...document.querySelectorAll(".tq-pile-row .card")].find((e) => /Round the monthly/.test(e.textContent))?.click()); await sleep(2500); tid = await page.evaluate(() => Number((/TQ-0*(\d+)/.exec(document.querySelector(".tq-chat-body")?.textContent || "") || /task=(\d+)/.exec(location.hash) || [])[1] || 0)); } log.push(`tid ${tid}`);
  for (const lvl of ["everything", "steps", "summary"]) {
    await page.evaluate((t, l) => { localStorage.setItem(`tq-chat-detail:${t}`, l); }, tid, lvl); await page.goto(`${h.ui}/#task=${tid}`, { waitUntil: "domcontentloaded" }); await page.reload({ waitUntil: "domcontentloaded" }); await sleep(3500);
    await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid); await sleep(4500); await shot(lvl);
    log.push(`${w} ${lvl}\n` + await page.evaluate(() => [...document.querySelectorAll(".tq-aui-step summary, .tq-aui-step-line, [data-tq-fold] > summary, .tq-aui-fold > summary")].map((e) => { const b = e.getBoundingClientRect(); return `   ${Math.round(b.width)}x${Math.round(b.height * 10) / 10} ${[...e.querySelectorAll("span,code,em")].map((x) => `${x.tagName[0]}:${Math.round(x.getBoundingClientRect().width)}/${x.scrollWidth} ${x.textContent}`).join(" | ").slice(0, 330)}`; }).join("\n")));
    await page.evaluate(() => { const v = document.querySelector(".tq-aui-viewport"); if (v) v.scrollTop = 0; }); await sleep(700); await shot(`${lvl}-top`);
    if (lvl === "summary") { await page.evaluate(() => document.querySelectorAll(".tq-aui-viewport details:not([open]) > summary")[0]?.click()); await sleep(900); await shot("summary-open"); }
    if (lvl === "everything") { await page.evaluate(() => [...document.querySelectorAll(".tq-aui-step summary")].find((e) => /api\.northwind|Ran a command/.test(e.textContent))?.click()); await sleep(900); await page.evaluate(() => document.querySelector(".tq-aui-step[open]")?.scrollIntoView({ block: "center" })); await sleep(500); await shot("open"); }
  }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.stack}`); } finally { await writeFile(path.join(OUT, `log-s-${NAME}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
