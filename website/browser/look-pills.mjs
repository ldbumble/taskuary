// Throwaway: the section row on a phone. node browser/look-pills.mjs <out> <light|dark>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), theme = process.argv[3], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
const row = (page) => page.evaluate(() => { const b = document.querySelector("[data-tq-browse-chips]"), c = b?.querySelector('[aria-pressed="true"]'), f = document.querySelector("[data-tq-browse-card]"), B = b?.getBoundingClientRect(), C = c?.getBoundingClientRect();
  return b ? `${b.dataset.tqBrowseChips} h=${Math.round(B.height)} left=${Math.round(b.scrollLeft)}/${b.scrollWidth - b.clientWidth} lit=${c?.textContent} ${Math.round(C?.left)}..${Math.round(C?.right)} in ${Math.round(B.left)}..${Math.round(B.right)} firstCard=${Math.round(f?.getBoundingClientRect().top)} pageX=${document.documentElement.scrollWidth - innerWidth} body=${Math.round(document.querySelector(".tq-chat-body").scrollTop)}` : "no row"; });
const press = (page, t) => page.evaluate((x) => [...document.querySelectorAll("[data-tq-browse-chip]")].find((e) => e.textContent.startsWith(x))?.click(), t);
try { for (const [w, H, d, touch] of [[560, 800, 2, 0], [400, 800, 3, 0], [412, 915, 3, 1], [375, 667, 3, 1], [320, 568, 3, 1]]) { const page = await h.newPage(); page.on("pageerror", (e) => /localStorage/.test(e.message) || log.push(`pageerror ${e.message}`));
  await page.setViewport({ width: w, height: H, deviceScaleFactor: d, hasTouch: !!touch, isMobile: !!touch }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  const shot = async (n) => { log.push(`${w} ${n}: ${await row(page)}`); await page.screenshot({ path: path.join(OUT, `p-${w}-${n}-${theme}.png`), captureBeyondViewport: false }); };
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2500);
  await page.evaluate(() => { location.hash = "#connections"; }); await sleep(3000); await shot("a-open");
  await press(page, "Databases"); await sleep(1500); await shot("b-databases"); await press(page, "Everything else"); await sleep(1500); await shot("c-last");
  if (w === 390 || w === 1440) { await page.evaluate(() => document.querySelector("[data-tq-browse-card] [role=button], [data-tq-browse-card] button, [data-tq-browse-card] > *")?.click()); await sleep(2000); await shot("d-card"); await page.evaluate(() => history.back()); await sleep(2000); await shot("e-back");
    await page.evaluate(() => { location.hash = "#settings"; }); await sleep(2500); await shot("f-settings"); await page.evaluate(() => { location.hash = "#hub"; }); await sleep(2500); await shot("g-hub"); await page.evaluate(() => { location.hash = "#connections=Corporate%20systems"; }); await sleep(2500); await shot("h-link");
    await page.focus('[data-tq-browse-chip][aria-pressed="true"]'); await page.keyboard.press("Tab"); await page.keyboard.press("Tab"); await sleep(600); await shot("i-keys"); }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.stack}`); } finally { await writeFile(path.join(OUT, `log-p-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
