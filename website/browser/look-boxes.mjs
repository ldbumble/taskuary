// Throwaway: the boxes on the right of the chat, three looks. node browser/look-boxes.mjs <out> <light|dark>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), theme = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const IN = ".tq-aui-chat .tq-aui-arrived:not(.tq-aui-arrived-own):not(.tq-aui-arrived-press), .tq-aui-chat [data-tq-auto-line] .tq-aui-user-bubble", HIS = ".tq-aui-chat .tq-aui-user:not([data-tq-auto-line]) .tq-aui-user-bubble, .tq-aui-chat .tq-aui-arrived.tq-aui-arrived-own, .tq-aui-chat .tq-aui-arrived.tq-aui-arrived-press";
const line = "background:var(--tq-panel,#fff)!important;border-color:var(--tq-border-strong,#c9c2b5)!important";
const LOOKS = {
  h: `${IN},${HIS}{background:color-mix(in srgb,${theme === "dark" ? "rgb(170,165,157)" : "rgb(110,104,95)"} 11%,var(--tq-panel,#fff))!important;border-color:transparent!important}`,
  i: `${IN},${HIS}{background:color-mix(in srgb,${theme === "dark" ? "rgb(170,165,157)" : "rgb(110,104,95)"} 14%,var(--tq-panel,#fff))!important;border-color:transparent!important}`,
  j: `${IN},${HIS}{background:color-mix(in srgb,${theme === "dark" ? "rgb(170,165,157)" : "rgb(110,104,95)"} 17%,var(--tq-panel,#fff))!important;border-color:transparent!important}` };
const h = await startHarness(), log = []; let tid = 0;
try { for (const [w, H, d] of [[1440, 1150, 2], [390, 1100, 3]]) { const page = await h.newPage(); page.on("pageerror", (e) => /localStorage/.test(e.message) || log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: d });
  await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }]);
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2500);
  if (!tid) { await page.evaluate(() => [...document.querySelectorAll(".tq-pile-row .card")].find((e) => /February price/.test(e.textContent))?.click()); await sleep(2500); tid = await page.evaluate(() => Number((/TQ-0*(\d+)/.exec(document.querySelector(".tq-chat-body")?.textContent || "") || /task=(\d+)/.exec(location.hash) || [])[1] || 0)); log.push(`tid ${tid}`); }
  await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid); await sleep(5000);
  await page.evaluate(() => document.head.append(Object.assign(document.createElement("style"), { id: "look" })));
  for (const [n, css] of Object.entries(LOOKS)) { await page.evaluate((c) => { document.getElementById("look").textContent = c; const v = document.querySelector(".tq-aui-viewport"); v.scrollTop = 0; }, css); await sleep(500);
    await page.screenshot({ path: path.join(OUT, `x-${n}-${w}-${theme}-top.png`), captureBeyondViewport: false });
    await page.evaluate(() => { const v = document.querySelector(".tq-aui-viewport"); v.scrollTop = v.scrollHeight; }); await sleep(500); await page.screenshot({ path: path.join(OUT, `x-${n}-${w}-${theme}-end.png`), captureBeyondViewport: false }); }
  log.push(await page.evaluate(() => { const v = document.querySelector(".tq-aui-viewport").getBoundingClientRect(); return `viewport ${JSON.stringify(v)}\n` + [...document.querySelectorAll(".tq-aui-user-bubble, .tq-aui-arrived, .tq-aui-press-line")].map((e) => { const s = getComputedStyle(e); return `${e.className} | ${s.backgroundColor} | ${s.borderColor} | ${e.textContent.slice(0, 70)}`; }).join("\n"); }));
  await page.close(); } } catch (e) { log.push(`FAILED ${e.stack}`); } finally { await writeFile(path.join(OUT, `log-x-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
