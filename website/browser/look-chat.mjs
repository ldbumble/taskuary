// Throwaway: node browser/look-chat.mjs <out> <name> <versions>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], VS = (process.argv[4] || "A").split(","), sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const v of VS) for (const [w, H] of [[860, 760], [390, 844]]) for (const theme of ["light", "dark"]) for (const part of ["a", "b"]) {
  const page = await h.newPage(); page.on("pageerror", (e) => log.push(`${v} pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.goto(`${h.ui}/browser/chat-preview.html?v=${v}&part=${part}`, { waitUntil: "domcontentloaded" }); await sleep(2600);
  await page.screenshot({ path: path.join(OUT, `ch-${part}-${w}-${theme}-${NAME}${v}.png`), captureBeyondViewport: false });
  log.push(`${v} ${w} ${part} ${await page.evaluate(() => JSON.stringify([".tq-aui-user-bubble", ".tq-aui-arrived", ".tq-aui-agent-body", ".tq-aui-composer", ".tq-compose-box"].map((s) => { const r = document.querySelector(s)?.getBoundingClientRect(); return r && [s, Math.round(r.left * 10) / 10, Math.round(r.right * 10) / 10]; })))}`);
  await page.close(); }
  if (NAME === "new" || NAME === "old") for (const id of [1, 5, 6, 30, 31]) { const page = await h.newPage(); await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "light" }]);
    await page.goto(`${h.ui}/#task=${id}`, { waitUntil: "domcontentloaded" }); await sleep(6000); await page.screenshot({ path: path.join(OUT, `ch-task${id}-${NAME}.png`), captureBeyondViewport: false }); await page.close(); }
} catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-chat-${NAME}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
