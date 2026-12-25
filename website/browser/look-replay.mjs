// Throwaway: the replay in the demo app, in a real Chrome. node browser/look-replay.mjs <out> <base> <tid> <light|dark> <width>
import { mkdir, readFile, readdir, writeFile, copyFile } from "node:fs/promises";
import path from "node:path";
import puppeteer from "puppeteer-core";
const OUT = path.resolve(process.argv[2]), base = process.argv[3], tid = process.argv[4], theme = process.argv[5] || "light", W = +(process.argv[6] || 1440), H = W < 600 ? 860 : 900;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), DL = path.join(OUT, `dl-${theme}-${W}`); await mkdir(DL, { recursive: true });
const b = await puppeteer.launch({ executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox", `--window-size=${W},${H}`, "--enable-unsafe-swiftshader"], headless: true });
const page = await b.newPage(), log = []; let n = 0;
page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); page.on("console", (m) => m.type() === "error" && log.push(`console ${m.text().slice(0, 300)}`));
page.on("response", (r) => r.status() >= 400 && log.push(`${r.status()} ${r.url()}`)); page.on("request", (r) => r.method() !== "GET" && /replay|share|bug/.test(r.url()) && log.push(`SENT ${r.method()} ${r.url()}`));
await page.evaluateOnNewDocument(() => { try { if (window === window.top) localStorage.setItem("taskuary_token", "proof"); } catch { /* */ } });
await page.setViewport({ width: W, height: H, deviceScaleFactor: W < 600 ? 2 : 1.5, isMobile: W < 600, hasTouch: W < 600 });
await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
const cdp = await page.createCDPSession(); await cdp.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: DL, eventsEnabled: true });
const shot = async (name) => page.screenshot({ path: path.join(OUT, `${theme}-${W}-${String(++n).padStart(2, "0")}-${name}.jpg`), type: "jpeg", quality: 88 });
const step = async (name, f) => { const t = Date.now(); try { await f(); log.push(`ok ${name} ${Date.now() - t}ms`); } catch (e) { log.push(`FAILED ${name}: ${e.message.slice(0, 200)}`); await shot(`${name}-FAILED`).catch(() => {}); } };
const press = async (sel, words) => { const el = await page.waitForFunction((s, w) => [...document.querySelectorAll(s)].find((e) => e.getBoundingClientRect().width > 0 && (!w || (e.innerText || e.getAttribute("aria-label") || "").trim().startsWith(w) || (e.getAttribute("aria-label") || "").startsWith(w))), { timeout: 15000 }, sel, words); await el.asElement().click(); };
try {
  await page.goto(`${base}/#task=${tid}`, { waitUntil: "domcontentloaded" }); await sleep(6000); await shot("task");
  await step("share-menu", async () => { const names = await page.evaluate(() => [...document.querySelectorAll("button")].filter((e) => e.getBoundingClientRect().width > 0).map((e) => (e.innerText || e.getAttribute("aria-label") || "").trim())); log.push(`buttons ${JSON.stringify(names)}`);
    if (!names.some((x) => x.startsWith("Share"))) { await press("button", names.find((x) => /^More|actions/i.test(x))); await sleep(500); await shot("more"); await press("[role=menuitem]", "Share"); } else await press("button", "Share"); await sleep(600); await shot("share-menu"); });
  await step("open", async () => { await press("[data-tq-share=replay]"); await page.waitForSelector("[data-tq-replay-film]", { timeout: 15000 }); });
  await step("play", async () => { const t0 = Date.now(); for (const at of [400, 1500, 2600, 4200, 6200, 8200, 9600, 11200, 13000, 16500]) { await sleep(Math.max(0, at - (Date.now() - t0))); await shot(`play-${at}`); } });
  await step("fps", async () => { await press("[aria-label='Play again']"); const f = await page.evaluate(() => new Promise((res) => { let k = 0; const t = performance.now(); const go = () => { k += 1; if (performance.now() - t > 4000) res(k / 4); else requestAnimationFrame(go); }; requestAnimationFrame(go); })); log.push(`frames a second while it plays: ${f}`); });
  await step("words", async () => { const i = await page.$("[data-tq-replay] input"); await i.click(); await i.type("Fixed the budget while I was at lunch"); await sleep(500); await shot("words"); });
  await step("save", async () => { await press("[data-tq-replay] button", "Save video"); await sleep(1500); await shot("making"); await page.waitForFunction(() => /Saved|could not|cannot|Try again/.test(document.querySelector("[data-tq-replay]")?.innerText || ""), { timeout: 240000 }); await sleep(1500); await shot("saved"); log.push(`files ${JSON.stringify(await readdir(DL))}`); });
  await step("close", async () => { await press("[data-tq-replay] [aria-label=Close]"); await sleep(500); await shot("closed"); });
  await step("report", async () => { if (W < 600) return; await press("button", "Report a problem"); await sleep(1200); await page.type("[data-tq-agent-script] input", "Budget total"); await sleep(1500); await page.keyboard.press("ArrowDown"); await page.keyboard.press("Enter"); await sleep(2500);
    await page.evaluate(() => document.querySelector("[data-tq-agent-script]").scrollIntoView({ block: "end" })); await sleep(300); await shot("report"); await press("[data-tq-agent-script] button", "Play it back"); await sleep(3000); await shot("report-play"); });
} finally { await writeFile(path.join(OUT, `log-${theme}-${W}.txt`), log.join("\n")); console.log(log.join("\n")); await b.close(); }
