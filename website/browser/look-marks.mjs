// Throwaway: the rail's hand and flag at every scaling. node browser/look-marks.mjs <out> <name>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
const step = async (n, f) => { try { await f(); } catch (e) { log.push(`FAILED ${n} ${e.message}`); } };
const press = (page, words) => page.evaluate((w) => { const r = [...document.querySelectorAll(".tq-pile-row .card")].find((e) => e.textContent.includes(w)); r?.click(); return !!r; }, words);
const cases = []; for (const theme of [process.argv[4]]) { for (const d of [1, 1.25, 1.5, 2]) cases.push([1440, 900, theme, d]); cases.push([390, 844, theme, 3]); }
const one = async ([w, H, theme, d]) => { const page = await h.newPage(), at = `${w}-${theme}-${d}`; page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
  await page.setViewport({ width: w, height: H, deviceScaleFactor: d }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }]);
  const shot = (n, clip) => page.screenshot({ path: path.join(OUT, `mk-${n}-${at}-${NAME}.png`), captureBeyondViewport: false, ...(clip ? { clip } : {}) }), rail = w > 600 ? { x: 20, y: 190, width: 340, height: 460 } : undefined;
  await step("home", async () => { await page.goto(`${h.ui}/`, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-pile-row .tq-mark .badge", { timeout: 25000 }); await sleep(2500); await shot("list", rail); });
  if (w > 600) await step("hover", async () => { const b = await page.evaluate(() => { const r = document.querySelector(".tq-mark .badge.wave")?.closest(".card")?.getBoundingClientRect(); return r && { x: r.x + 120, y: r.y + 10 }; }); if (b) { await page.mouse.move(b.x, b.y); await sleep(500); await shot("hover", rail); await page.mouse.move(900, 800); } });
  for (const [n, words] of [["hand", "Fairhaven"], ["flag", "Invoice 88213"]]) await step(n, async () => { log.push(`${at} ${n} ${await press(page, words)}`); await sleep(2800); await shot(`sel-${n}`, rail); await shot(`head-${n}`, w > 600 ? { x: 360, y: 60, width: 1080, height: 120 } : { x: 0, y: 0, width: 390, height: 200 }); if (w < 600) { await page.goto(`${h.ui}/`); await sleep(3500); } });
  if (d === 1.5) await step("wave", async () => { await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "no-preference" }]); await page.goto(`${h.ui}/`); await page.waitForSelector(".tq-mark .badge.wave"); await sleep(2500);
    const b = await page.evaluate(() => { const r = document.querySelector(".tq-mark .badge.wave").closest(".tq-mark").getBoundingClientRect(); return { x: Math.round(r.x) - 8, y: Math.round(r.y) - 8, width: 40, height: 36 }; });
    for (const t of [0, 180, 360, 540, 720, 1100]) { await page.evaluate((x) => { for (const a of document.getAnimations()) if (a.animationName === "tq-badge-wave") { a.pause(); a.currentTime = x; } }, t); await sleep(80); await shot(`wave${t}`, b); } });
  if (w > 600 && (d === 1 || d === 2)) await step("sheet", async () => { await page.goto(`${h.ui}/browser/glyph-preview.html`, { waitUntil: "domcontentloaded" }); await sleep(2500); await shot("sheet"); });
  if (w > 600 && d === 1.5) { await step("tasks", async () => { await page.goto(`${h.ui}/#board`); await sleep(3500); await shot("board"); await page.evaluate(() => { location.hash = "tasks"; }); await sleep(3500); await shot("tasks"); await page.evaluate(() => { location.hash = "hub"; }); await sleep(3000); await shot("hub"); }); }
  await page.close(); };
try { const q = [...cases]; await Promise.all([0, 1].map(async () => { while (q.length) await one(q.shift()); })); } catch (e) { log.push(`FAILED ${e.message}`); }
finally { await writeFile(path.join(OUT, `log-marks-${NAME}-${process.argv[4]}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
