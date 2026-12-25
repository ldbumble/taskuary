// Throwaway: the app's own screens in the demo world, photographed. node browser/look-app.mjs <out> <width:theme>
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), [w, theme] = (process.argv[3] || "1440:light").split(":"), W = +w, H = 900;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness(), page = await h.newPage(), log = [];
page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
await page.setViewport({ width: W, height: H, deviceScaleFactor: 2 });
await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
let n = 0;
const shot = async (name) => { await page.screenshot({ path: path.join(OUT, `${String(++n).padStart(2, "0")}-${name}-${W}-${theme}.png`), captureBeyondViewport: false }); };
const step = async (name, f) => { try { await f(); } catch (e) { log.push(`${name}: ${e.message.slice(0, 200)}`); await shot(`${name}-FAILED`).catch(() => {}); } };
const go = async (hash, wait = 1800) => { await page.evaluate((x) => { location.hash = x; }, hash); await sleep(wait); await page.mouse.move(1, 1); await sleep(200); };
const firstRow = () => page.evaluate(() => { const e = [...document.querySelectorAll("[data-tq-tid]")].find((x) => x.getBoundingClientRect().width > 0); const r = e.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
const railDown = () => page.evaluate(() => { for (let e = document.querySelector("[data-tq-tid]")?.parentElement; e; e = e.parentElement)
  if (e.scrollHeight > e.clientHeight + 4 && ["auto", "scroll"].includes(getComputedStyle(e).overflowY)) { e.scrollTop = e.scrollHeight; return; } });
try {
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await sleep(600); await shot("loading");
  await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }).catch(() => {}); await sleep(3000); await shot("home");
  const rows = await page.evaluate(() => [...document.querySelectorAll("[data-tq-tid]")].filter((r) => r.getBoundingClientRect().width > 0)
    .map((r) => ({ id: r.getAttribute("data-tq-tid"), t: r.innerText.slice(0, 90).replace(/\n/g, " / ") })));
  log.push(`rows ${JSON.stringify(rows)}`);
  await step("row-hover", async () => { const b = await firstRow(); await page.mouse.move(b.x, b.y); await sleep(700); await shot("row-hover"); });
  await step("focus", async () => { for (let i = 0; i < 6; i++) await page.keyboard.press("Tab"); await sleep(300); await shot("focus"); });
  await step("focus-more", async () => { for (let k = 0; k < 3; k++) { for (let i = 0; i < 5; i++) await page.keyboard.press("Tab"); await sleep(250); await shot(`focus-more-${k}`); } });
  await step("focus-new", async () => { await go("new-task"); for (let k = 0; k < 4; k++) { await page.keyboard.press("Tab"); await sleep(200); await shot(`focus-new-${k}`); } });
  await step("rail-down", async () => { await railDown(); await sleep(500); await shot("rail-down"); });
  for (const r of [...new Set(rows.map((x) => x.id))].slice(0, 9)) await step(`task-${r}`, async () => { await go(`task=${r}`, 2600); await shot(`task-${r}`); });
  await step("task-menu", async () => { for (const b of await page.$$("[data-tq-task-page] button")) {
    const a = await b.evaluate((e) => `${e.getAttribute("aria-label") || e.innerText || ""}|${e.getBoundingClientRect().width > 0}`);
    if (/^(More|Task actions|More actions).*\|true/.test(a)) { await b.click(); await sleep(500); await shot("task-menu"); await page.keyboard.press("Escape"); await sleep(300); break; } } });
  await step("new-task", async () => { await go("new-task"); await shot("new-task"); await page.keyboard.press("Escape"); await sleep(400); });
  for (const s of ["", "=config", "=policies", "=notes", "=agents", "=audit", "=updates", "=about", "=docs", "=learned", "=usage"])
    await step(`settings${s}`, async () => { await go(`settings${s}`); await shot(`settings${s.replace("=", "-")}`); });
  log.push(`nav ${JSON.stringify(await page.evaluate(() => [...document.querySelectorAll("[data-tq-nav]")].map((e) => e.getAttribute("data-tq-nav") + (e.getBoundingClientRect().width > 0 ? "" : " (hidden)"))))}`);
  for (const k of ["connections", "reports", "hub", "docs", "settings", "board", "tasks", "calendar"]) await step(`nav-${k}`, async () => {
    const e = await page.$(`[data-tq-nav="${k}"]`); if (!e) return; await e.click(); await sleep(1500); await page.mouse.move(1, 1); await shot(`nav-${k}`); });
  for (const s of ["report=new-agent", "connector=intacct", "connector=github", "board"]) await step(s, async () => { await go(s); await shot(s.replace(/=/g, "-")); });
} finally { await writeFile(path.join(OUT, `log-${W}-${theme}.txt`), `${log.join("\n")}\n`); console.log(log.join("\n")); await h.close(); }
