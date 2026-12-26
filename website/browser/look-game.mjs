// Throwaway: the game played on the demo world, photographed. node browser/look-game.mjs <out> <scene> <width> <theme>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const [, , O, scene = "walk", W = "1440", theme = "light"] = process.argv, OUT = path.resolve(O), H = +W < 600 ? 860 : 900, sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness(), page = await h.newPage(), log = []; let n = 0;
page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); page.on("console", (m) => { if (["error", "warning"].includes(m.type())) log.push(`${m.type()} ${m.text().slice(0, 300)}`); });
await page.setViewport({ width: +W, height: H, deviceScaleFactor: +W < 600 ? 2 : 1.5 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
const shot = async (name) => { await page.mouse.move(2, 2); await sleep(250); await page.screenshot({ path: path.join(OUT, `${scene}-${W}-${theme}-${String(++n).padStart(2, "0")}-${name}.png`), captureBeyondViewport: false }); };
const step = async (name, f) => { try { await f(); } catch (e) { log.push(`FAILED ${name}: ${e.message.slice(0, 260)}`); await shot(`${name}-FAILED`).catch(() => {}); } };
const press = async (words, root = "[data-tq-game]") => { const at = await page.evaluate((w, r) => { const b = [...document.querySelectorAll(`${r} button, [role=menuitem], [role=tab]`)].find((e) => e.checkVisibility({ visibilityProperty: true }) && !e.disabled && (e.innerText.trim() === w || e.getAttribute("aria-label") === w)); if (!b) return null; b.scrollIntoView({ block: "nearest" }); const q = b.getBoundingClientRect(); return [q.x + q.width / 2, q.y + q.height / 2]; }, words, root); if (!at) throw new Error(`no button "${words}"`); await page.mouse.move(...at); await sleep(120); await page.mouse.click(...at); };
const who = () => page.evaluate(() => document.querySelector("[data-tq-visitor]")?.innerText.replace(/\n+/g, " | ").slice(0, 700) || document.querySelector("[data-tq-game]")?.innerText.replace(/\n+/g, " | ").slice(0, 700));
const title = () => page.evaluate(() => document.querySelector("[data-tq-visitor] h2")?.innerText || "");
const upTo = async (t, max = 40) => { await page.evaluate(() => document.activeElement?.blur()); for (let i = 0; i < max; i++) { if ((await title()).includes(t)) return; await page.keyboard.press("w"); await sleep(300); } throw new Error(`never met ${t}`); };
const deal = async (t, words, name) => step(name || t, async () => { await upTo(t); await sleep(2600); await shot(name || "deal"); await press(words); await sleep(500); await shot("stamp"); await sleep(2200); log.push(`after ${t}: ${(await who()).slice(0, 160)}`); });
try {
  if (scene !== "walk") await page.evaluateOnNewDocument((n) => localStorage.getItem("taskuary.line.v1") || localStorage.setItem("taskuary.line.v1", JSON.stringify({ cleared: n, day: "2026-01-01", today: 0, days: 0, best: 14 })), scene === "office" ? 200 : 7);
  if (scene === "flat") await page.evaluateOnNewDocument(() => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (k, ...a) { return /webgl/.test(k) ? null : g.call(this, k, ...a); }; });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }).catch(() => {}); await sleep(1500);
  await page.click('[data-tq-view="game"]'); await page.waitForSelector("[data-tq-visitor]", { timeout: 30000 }); await sleep(3500); await shot("arrive"); log.push(`first ${await who()}`);
  if (scene === "walk") for (let i = 0; i < 2; i++) await step(`visitor-${i}`, async () => { await page.keyboard.press("w"); await sleep(700); log.push(`v${i} ${(await who()).slice(0, 260)}`); await page.evaluate(() => { const c = document.querySelector("[data-tq-visitor]"); if (c) c.dataset.seen = 1; }); await shot(`visitor-${i}`); });
  if (scene === "long") for (const [t, w, nm] of [["Vendor spend as a dashboard", "Send", "teams"], ["LinkedIn post", "Post", "post"], ["Invoice 88213", "Send", "short"]]) await step(nm, async () => {
    await upTo(t); await sleep(3000); await shot(`${nm}-top`);
    const seen = () => page.evaluate(() => { const b = document.querySelector("[data-tq-game-decision] .tq-tk-bar .MuiButton-contained"), q = b?.getBoundingClientRect(), at = q && document.elementFromPoint(q.x + q.width / 2, q.y + q.height / 2); return { word: b?.innerText, y: Math.round(q?.y || 0), bottom: innerHeight, hit: !!at && b.contains(at) }; });
    log.push(`long ${nm} top ${JSON.stringify(await seen())}`);
    await page.evaluate(() => { const s = [...document.querySelectorAll("[data-tq-visitor] > div")].find((e) => e.scrollHeight > e.clientHeight + 2); if (s) s.scrollTop = 1e6; }); await sleep(500); await shot(`${nm}-end`);
    log.push(`long ${nm} end ${JSON.stringify(await seen())}`); });
  if (scene === "play") {
    await step("send", async () => { await upTo("Invoice 88213"); await sleep(2500); await shot("draft"); await press("Send"); await sleep(3000); await shot("sent-beat"); log.push(`beat ${(await who()).slice(-200)}`); await press("Mark done"); await sleep(900); await shot("stamp"); await sleep(2500); await shot("next"); });
    await deal("Reconcile the August", "Mark done", "wrapup"); await deal("Bakery", "Mark done", "bakery");
    await step("agent", async () => { await upTo("importers#214"); await sleep(2500); await shot("agent"); });
    await deal("Same-day pay", "Mark done", "pay"); await deal("Month-end", "Mark done", "month");
    await sleep(1500); await shot("round-over"); log.push(`over ${await who()}`);
    await step("round-2", async () => { await press("Next 5"); await sleep(3000); await shot("round-2"); });
    await step("office", async () => { await press("Your office"); await sleep(900); await shot("office-list"); await page.keyboard.press("Escape"); });
    await step("bundle", async () => { await upTo("things to know"); await sleep(2000); await press("Got it"); await sleep(2500); await shot("after-read"); log.push(`read ${(await who()).slice(0, 200)}`); });
  }
} catch (e) { log.push(`REJECTED ${e.message}`); await page.screenshot({ path: path.join(OUT, `REJECTED-${scene}.png`) }).catch(() => {}); }
await writeFile(path.join(OUT, `log-${scene}-${W}-${theme}.txt`), log.join("\n") + "\n"); await h.close?.(); process.exit(0);
