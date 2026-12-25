// Throwaway: the Settings cards. node browser/look-settings.mjs <out> <name> <theme>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
try { for (const [w, H, d] of [[1440, 900, 2]]) { const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: d }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  const shot = (n) => page.screenshot({ path: path.join(OUT, `st-${n}-${w}-${theme}-${d}-${NAME}.png`), captureBeyondViewport: false });
  // the way a person gets there: home, then the Settings tab
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-welcome-head", { timeout: 60000 }); await sleep(2000);
  const by = await page.evaluate(() => { const e = document.querySelector('[data-tq-nav="settings"]') || [...document.querySelectorAll("button,[role=tab],a")].find((x) => x.textContent.trim() === "Settings" && x.getBoundingClientRect().width > 0); e?.click(); return e ? e.outerHTML.slice(0, 90) : "NO TAB"; });
  if (by === "NO TAB") await page.evaluate(() => { location.hash = "#settings"; });
  await page.waitForSelector("[data-tq-browse-card]", { timeout: 60000 }); log.push(`came by ${by} hash ${await page.evaluate(() => location.hash)}`);
  const box = () => page.evaluate(() => [...document.querySelectorAll("[data-tq-browse-card]")].map((e) => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height].map(Math.round).join(","); }).join(" "));
  const before = await box(); await sleep(3500); log.push(`${w}@${d} still ${before === await box()} ${before === await box() ? "" : `WAS ${before} NOW ${await box()} `}${before.split(" ").length} cards`); await shot("cards");
  log.push(await page.evaluate(() => [...document.querySelectorAll("[data-tq-browse-facts] > span")].map((e) => { const [a, b] = e.children; return `${a.textContent}=${b.textContent}${b.scrollWidth > b.clientWidth + 1 ? " CUT" : ""}`; }).join(" | ")));
  if (w === 1440 && d === 2 && NAME === "new") {
    await page.mouse.move(700, 420); await sleep(300); await shot("hover");
    // a change made on a section, then back: what the card says frame by frame
    await page.evaluate(() => { location.hash = "#settings=config&group=Notifications"; }); await sleep(2500); await shot("section");
    log.push(`switches ${await page.evaluate(() => { const c = [...document.querySelectorAll('input[type="checkbox"]')].filter((e) => e.closest("[data-tq-canvas-item], main, body")); c.at(-1)?.click(); return c.length; })}`); await sleep(1500);
    const seen = await page.evaluate(() => new Promise((done) => { const out = [], t = performance.now(); location.hash = "#settings=config"; const f = () => { const v = document.querySelector('[data-tq-browse-card="Notifications"] [data-tq-browse-facts]')?.textContent || "-"; if (out.at(-1)?.[1] !== v) out.push([Math.round(performance.now() - t), v]); performance.now() - t < 1500 ? requestAnimationFrame(f) : done(JSON.stringify(out)); }; f(); }));
    log.push(`after a change ${seen}`); await shot("changed");
    // an AI changed on its page (the server's answer is played here), then back
    let brain = "Claude Code"; page.removeAllListeners("request"); page.on("request", (q) => { if (/\/api\/ai\/defaults/.test(q.url())) { if (q.method() === "POST") { brain = "Codex"; return q.respond({ status: 200, contentType: "application/json", body: "{}" }); } return setTimeout(() => q.respond({ status: 200, contentType: "application/json", body: JSON.stringify({ slots: [{ key: "triage_ai", label: "Sorting new mail", desc: "x", why: "x", value: "cli:claude", model: "", choices: [], efforts: [], settings: ["triage_ai"], ready: true, runs: { brain, model: "", why: "" } }], agents: [], judge_options: [], agent_options: [] }) }), 300); } page.fixtureRequestGuard(q); });
    await sleep(500); log.push(`card before ${await page.evaluate(() => document.querySelector('[data-tq-browse-card="Which AI does what"]')?.textContent)}`); brain = "Codex";
    await page.evaluate(() => { location.hash = "#settings=config&group=Which%20AI%20does%20what"; }); await sleep(2500);
    log.push(`page ${await page.evaluate(() => document.body.innerText.match(/Sorting new mail[\s\S]{0,160}/)?.[0].replace(/\n/g, " / "))}`);
    const ai = await page.evaluate(() => new Promise((done) => { const out = [], t = performance.now(); location.hash = "#settings"; const f = () => { const v = document.querySelector('[data-tq-browse-card="Which AI does what"] [data-tq-browse-facts]')?.textContent || "-"; if (out.at(-1)?.[1] !== v) out.push([Math.round(performance.now() - t), v]); performance.now() - t < 1500 ? requestAnimationFrame(f) : done(JSON.stringify(out)); }; f(); }));
    log.push(`after an AI change (server now says ${brain}) ${ai}`);
    // with the coding agent's card, whatever this install can do
    page.removeAllListeners("request"); page.on("request", (q) => { if (/\/api\/capabilities/.test(q.url())) q.respond({ status: 200, contentType: "application/json", body: JSON.stringify({ coding: true, ai: true, mail: true, send: {}, ai_for: {} }) }); else if (/\/api\/ai\/defaults/.test(q.url())) q.respond({ status: 200, contentType: "application/json", body: JSON.stringify({ slots: [{ key: "triage_ai", runs: { brain: "Azure AI Foundry - production tenant" } }, { key: "concierge_ai", runs: { brain: "" } }, { key: "assistant_ai", runs: { brain: "Codex" } }] }) }); else page.fixtureRequestGuard(q); });
    await page.reload(); await page.waitForSelector('[data-tq-browse-card="Coding agent"]', { timeout: 20000 }); await sleep(3000); await shot("coding");
  }
  await page.close(); } } catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-st-${NAME}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
