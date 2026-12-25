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
const press = async (words, root = "[data-tq-game]") => { const at = await page.evaluate((w, r) => { const b = [...document.querySelectorAll(`${r} button, [role=menuitem], [role=tab]`)].find((e) => e.getBoundingClientRect().width > 0 && !e.disabled && (e.innerText.trim() === w || e.getAttribute("aria-label") === w)); if (!b) return null; b.scrollIntoView({ block: "nearest" }); const q = b.getBoundingClientRect(); return [q.x + q.width / 2, q.y + q.height / 2]; }, words, root); if (!at) throw new Error(`no button "${words}"`); await page.mouse.move(...at); await sleep(120); await page.mouse.click(...at); };
const who = () => page.evaluate(() => document.querySelector("[data-tq-visitor]")?.innerText.replace(/\n+/g, " | ").slice(0, 700) || document.querySelector("[data-tq-game]")?.innerText.slice(0, 500));
const upTo = async (title, max = 40) => { for (let i = 0; i < max; i++) { const w = await who(); if (w.includes(title)) return; await page.keyboard.press("w"); await sleep(420); } throw new Error(`never met ${title}`); };
try {
  if (scene === "office") await page.evaluateOnNewDocument(() => localStorage.setItem("taskuary.line.v1", JSON.stringify({ cleared: 200, day: "2026-01-01", today: 0, days: 0, best: 14 })));
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }).catch(() => {}); await sleep(1500);
  await press("Game", "body"); await page.waitForSelector("[data-tq-visitor]", { timeout: 30000 }); await sleep(3500); await shot("arrive"); log.push(`first ${await who()}`);
  if (scene === "walk") for (let i = 0; i < 12; i++) await step(`visitor-${i}`, async () => { await page.keyboard.press("w"); await sleep(1300); log.push(`v${i} ${await who()}`); await shot(`visitor-${i}`); });
  if (scene === "play") {
    await step("send", async () => { await upTo("Invoice 88213"); await sleep(1500); await shot("draft"); await press("Send"); await sleep(1500); await shot("sent-beat"); log.push(`beat ${await who()}`); await press("Mark done"); await sleep(420); await shot("stamp"); await sleep(1500); await shot("next"); });
    await step("hand", async () => { await upTo("New starter"); await sleep(900); await press("Send to agent"); await sleep(1200); await shot("agent-box"); });
    await step("reply", async () => { await page.reload(); await page.waitForSelector("[data-tq-visitor]", { timeout: 30000 }); await sleep(1500); await upTo("Same-day pay"); await sleep(900); await press("Reply"); await sleep(400); await shot("reply"); });
    await step("done", async () => { for (const t of ["Reconcile the August", "Trainly", "PhishGuard", "Night scripts", "Bakery"]) { await upTo(t); await sleep(700); if (t === "Trainly") await shot("wrapup"); await press("Mark done"); await sleep(1300); } await shot("round-over"); log.push(`over ${await who()}`); });
    await step("office-pop", async () => { await press("Your office"); await sleep(500); await shot("office-list"); await page.keyboard.press("Escape"); await sleep(300); const b = (await who()).includes("Next 5"); if (b) await press("Next 5"); await sleep(1500); await shot("round-2"); });
    await step("read", async () => { await upTo("things to know"); await sleep(800); await shot("fyis"); });
    await step("menu", async () => { await upTo("Month-end"); await press("More"); await sleep(400); await shot("more"); await page.keyboard.press("Escape"); });
  }
} catch (e) { log.push(`REJECTED ${e.message}`); await page.screenshot({ path: path.join(OUT, `REJECTED-${scene}.png`) }).catch(() => {}); }
await writeFile(path.join(OUT, `log-${scene}-${W}-${theme}.txt`), log.join("\n") + "\n"); await h.close?.(); process.exit(0);
