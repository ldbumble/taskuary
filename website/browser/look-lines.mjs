// Throwaway: every Connections card, any line cut. node browser/look-lines.mjs <out> <name> <theme>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const SEC = ["Connected", "AI — agents & models", "AI — voice", "AI — images", "AI — video", "Email", "Messaging", "Social", "Agent tools", "Sign-ins", "Developer", "Project management", "Databases", "Cloud & infrastructure", "Corporate systems", "Markets & finance", "Wallets & onchain", "Observability", "Agentic web", "Files & sheets", "Everything else"];
const h = await startHarness(), log = [];
const read = (page) => page.evaluate(() => [...document.querySelectorAll("[data-tq-card]")].map((c) => { const p = c.lastElementChild, t = c.querySelector("[data-tq-setup-label]"), r = document.createRange(); r.selectNodeContents(p);
  return { k: c.dataset.tqCard, t: t?.textContent, tcut: t ? t.scrollWidth > t.clientWidth : false, d: p.textContent, cut: p.scrollHeight > p.clientHeight + 1, n: Math.round(p.scrollHeight / 17.25), w: p.clientWidth }; }));
try { for (const [w, H, d] of [[1440, 900, 2], [1180, 800, 1], [900, 800, 1], [390, 844, 3]]) { const page = await h.newPage(); page.on("pageerror", (e) => /localStorage/.test(e.message) || log.push(`pageerror ${e.message}`));
  await page.setViewport({ width: w, height: H, deviceScaleFactor: d }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2500); let n = 0, cut = 0;
  for (const s of SEC) { await page.evaluate((x) => { location.hash = x; }, `#connections=${encodeURIComponent(s)}`); await sleep(1300); const cs = await read(page); n += cs.length;
    log.push(`## ${w} ${s} ${cs.length} width ${cs[0]?.w}`); for (const c of cs) { if (c.cut) { cut++; log.push(`CUT ${c.t}: ${c.d}`); } if (c.tcut) log.push(`NAMECUT ${c.t}`); if (w === 1440 && NAME === "new") log.push(`   ${c.n} ${c.t}: ${c.d}`); }
    if (/^(Connected|AI — agents|AI — voice|Corporate|Agent tools|Databases|Everything|Messaging|Markets)/.test(s)) await page.screenshot({ path: path.join(OUT, `l-${s.replace(/\W+/g, "")}-${w}-${theme}-${NAME}.png`), captureBeyondViewport: false }); }
  log.push(`TOTAL ${w} cards ${n} cut ${cut}`); await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-l-${NAME}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
