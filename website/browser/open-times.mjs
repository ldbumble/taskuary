// HOW LONG EVERY OPEN TAKES, in a real Chrome on the built app the server ships (taskuary/web), never Vite. Not a test: it prints numbers a
// person compares before and after a change. `shown`: press -> the first frame with that page's own content and no spinner; `still`: press ->
// its last change; `spin`: how long a spinner stood; `moved`: layout shift after it was shown. Medians of REPEATS, ms.
//   cd website && node browser/open-times.mjs            env: OPEN_HOME=<a home made by open-home.py> (default: the demo world) REPEATS CPU SHOTS=<folder>
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, writeFileSync, chmodSync, cpSync } from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";
const here = path.dirname(fileURLToPath(import.meta.url)), repo = path.resolve(here, "..", ".."), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const REPEATS = +(process.env.REPEATS || 5), CPU = +(process.env.CPU || 1), SHOTS = process.env.SHOTS || "", BIG = process.env.OPEN_HOME || "", ONLY = process.env.ONLY || "", HAND = process.env.HAND !== "0";
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
const tmp = path.join(os.tmpdir(), `tq-open-${process.pid}`), home = path.join(tmp, "home"), user = path.join(tmp, "user"), bin = path.join(tmp, "bin");
for (const d of [home, user, bin]) mkdirSync(d, { recursive: true });
if (BIG) cpSync(BIG, home, { recursive: true });
const py = process.env.TASKUARY_TEST_PYTHON || "python3";
writeFileSync(path.join(bin, "claude"), `#!/bin/sh\nexec "${py}" "${path.join(repo, "tests", "fake_claude.py")}" "$@"\n`); chmodSync(path.join(bin, "claude"), 0o755);
const port = await new Promise((r) => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
const token = "open-times-token", base = `http://127.0.0.1:${port}`;
const env = { ...process.env, PATH: `${bin}:${process.env.PATH}`, HOME: user, TASKUARY_HOME: home, TASKUARY_PORT: String(port), TASKUARY_TOKEN: token, PYTHONUNBUFFERED: "1", ...(BIG ? { TASKUARY_FIXTURE_FRESH: "1" } : { TASKUARY_DEMO: "1", TASKUARY_DEMO_OPENS_TOUR: "0" }) };
let log = "", server; const start = () => { server = spawn(py, [path.join(here, "fixture_server.py")], { cwd: repo, env }); server.stdout.on("data", (d) => { log += d; }); server.stderr.on("data", (d) => { log += d; }); };
const stop = () => new Promise((r) => { server.once("exit", r); server.kill("SIGKILL"); }); start();
const api = (p, body, method = body ? "POST" : "GET") => fetch(base + p, { method, headers: { "Content-Type": "application/json", "X-Taskuary-Token": token }, body: body && JSON.stringify(body) });
const isUp = async () => { for (let i = 0; i < 3000; i++) { try { if ((await api("/api/health")).ok) return; } catch { /* not up yet */ } await sleep(10); } };
await isUp();
if (BIG) { await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true }); await (await api("/api/funnel/pile?fyi=50")).text(); await sleep(1500); }
const launches = [];
await sleep(7000); for (let i = 0; i < 3; i++) { await stop(); const t = Date.now(); start(); await isUp(); const up = Date.now() - t; await (await api("/api/funnel/pile?fyi=50")).text(); launches.push([up, Date.now() - t]); await sleep(7000); }   // ...the rail it sent is kept beside the database five seconds on, as a day's use leaves it
const chrome = [process.env.TASKUARY_BROWSER_EXECUTABLE, "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => p && existsSync(p));
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, userDataDir: path.join(tmp, "chrome"), args: ["--no-first-run", "--disable-background-networking", "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });

// in the page: every frame, is the wanted thing on screen, does a spinner stand, when did the place it is in last change
const watcher = (tok) => {
  if (window !== window.top) return;
  localStorage.setItem("taskuary_token", tok);
  const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
  const at = (sel) => [...document.querySelectorAll(sel)].find(seen);
  const W = window.__w = { t0: 0, last: 0, shown: 0, spin: 0, shift: 0, want: null, frames: 0, long: 0, blank: 0 };
  new PerformanceObserver((l) => { for (const e of l.getEntries()) if (W.shown && e.startTime > W.shown) W.shift += e.value; }).observe({ type: "layout-shift", buffered: true });
  new PerformanceObserver((l) => { for (const e of l.getEntries()) if (e.startTime + e.duration > W.t0) W.long += e.duration; }).observe({ type: "longtask", buffered: true });
  let prev = 0;
  const see = (now) => { const w = W.want; if (w) { W.frames++;
    const root = at(w.root || "body"), spin = root && [...root.querySelectorAll(".MuiCircularProgress-indeterminate")].some(seen);
    if (spin && prev && [...root.querySelectorAll(".MuiCircularProgress-indeterminate")].some((e) => seen(e) && +getComputedStyle(e.querySelector("svg") || e).opacity > 0.1)) W.spin += now - prev;
    const there = root && +getComputedStyle(document.getElementById("root")).opacity > 0.9 && w.has.every((s) => at(s)) && !(w.not || []).some((s) => at(s)) && !(w.words && root.innerText.includes(w.words)) && !spin;
    if (there && !W.shown) W.shown = performance.now(); if (!there && W.shown && !W.lost) W.lost = performance.now(); }
    prev = now; requestAnimationFrame(see); };
  requestAnimationFrame(see);
  const go = () => new MutationObserver((ms) => { const w = W.want; if (!w) return; const root = document.querySelector(w.root || "body"); if (!root) return;
    if (ms.some((m) => root.contains(m.target) && !m.target.closest?.("[data-tq-sync-row]"))) W.last = performance.now(); }).observe(document, { subtree: true, childList: true, characterData: true });
  go();
  window.__want = (w) => { Object.assign(W, { t0: performance.now(), last: 0, shown: 0, lost: 0, spin: 0, shift: 0, frames: 0, long: 0, want: w }); };
  for (const k of ["click"]) addEventListener(k, () => { if (W.want && !W.pressed) { W.pressed = true; W.t0 = performance.now(); } }, true);
};
const out = new Map();
const keep = (name, r) => { if (!out.has(name)) out.set(name, []); out.get(name).push(r); };
const read = async (page, name, { max = 15000, rest = 900 } = {}) => {
  const end = Date.now() + max; let w;
  for (;;) { w = await page.evaluate(() => ({ ...window.__w, want: null, now: performance.now() })); if (w.shown && w.now - Math.max(w.last, w.shown) > rest) break; if (Date.now() > end) break; await sleep(60); }
  keep(name, w.shown ? { shown: w.shown - w.t0, still: Math.max(w.last, w.shown) - w.t0, spin: w.spin, moved: w.shift, long: w.long, lost: w.lost ? 1 : 0 } : { fail: 1 });
  if (!w.shown) await page.screenshot({ path: path.join(SHOTS || tmp, `FAILED-${name.replace(/\W+/g, "-")}.png`) }).catch(() => {});
  return w;
};
const fresh = async (cache = true) => { const page = await browser.newPage(); await page.setViewport({ width: 1440, height: 900 }); await page.setCacheEnabled(cache); await page.evaluateOnNewDocument(watcher, token);
  page.on("pageerror", (e) => console.log("pageerror", e.message.slice(0, 200))); if (CPU > 1) await page.emulateCPUThrottling(CPU); return page; };
const click = async (page, sel, n = 0) => { const p = await page.evaluate((s, k) => { const e = [...document.querySelectorAll(s)].filter((x) => { const r = x.getBoundingClientRect(); return r.width > 0 && r.height > 0; })[k]; if (!e) return null; e.scrollIntoView({ block: "nearest" }); const r = e.getBoundingClientRect(); return [r.x + Math.min(r.width / 2, 120), r.y + r.height / 2]; }, sel, n);
  if (!p) throw new Error(`nothing to press: ${sel}`); if (!HAND) { await page.evaluate((s, k) => { window.__w.pressed = false; [...document.querySelectorAll(s)].filter((x) => { const r = x.getBoundingClientRect(); return r.width > 0 && r.height > 0; })[k].focus(); }, sel, n); await page.keyboard.press("Enter"); return; }
  await page.mouse.move(p[0], p[1]); await sleep(50); await page.mouse.down(); await sleep(60); await page.mouse.up(); };
const press = async (page, name, want, sel, n = 0) => { if (ONLY && !name.match(ONLY)) return; try { await page.evaluate((w) => { window.__w.pressed = false; window.__want(w); }, want); await click(page, sel, n); await read(page, name); if (SHOTS) await page.screenshot({ path: path.join(SHOTS, `${name.replace(/\W+/g, "-")}.png`) }); } catch (e) { keep(name, { fail: 1 }); console.log(name, e.message.slice(0, 160)); } };
const HOME = { has: [".tq-pile-row"], root: "[data-tq-rail]" };
const load = async (name, { cache, hash = "", want = HOME }) => { const page = await fresh(cache); await page.evaluateOnNewDocument((w) => { if (window === window.top) window.__want({ ...w }); window.__w.t0 = 0; }, want);
  await page.goto(`${base}/${hash}`, { waitUntil: "domcontentloaded" }); await read(page, name, { max: 30000, rest: 1500 }); const fp = await page.evaluate(() => performance.getEntriesByName("first-contentful-paint")[0]?.startTime || 0); keep(`${name}: first paint`, { shown: fp, still: fp, spin: 0, moved: 0, long: 0 }); return page; };
const area = (k, has, more = {}) => ({ root: `[data-tq-browse="${k}"]`, has: has.map((s) => `[data-tq-browse="${k}"] ${s}`), ...more });
const PAGES = { reports: area("reports", ["[data-tq-browse-chip]", "[data-tq-browse-card]"]), connections: area("connections", ["[data-tq-browse-chip]"]), hub: area("hub", ["[data-tq-browse-chip]", "[data-tq-browse-card]"], { words: "loading…" }),
  settings: area("settings", ["[data-tq-browse-chip]"]), new: area("new", ["[data-tq-new]"]) };
const TASK = { root: "[data-tq-task-page]", has: ["[data-tq-task-page]"], not: ["[data-tq-chat-reading]", "[data-tq-task-loading]"] };
try {
  const warmUp = await load("(warm up)", { cache: true }); await sleep(2500); await warmUp.close();
  for (let i = 0; i < REPEATS; i++) {
    (await load("start, nothing cached", { cache: false })).close();
    (await load("start", { cache: true })).close();
    (await load("start on Settings", { cache: true, hash: "#settings", want: PAGES.settings })).close();
    (await load("start on Connections", { cache: true, hash: "#connections", want: PAGES.connections })).close();
    const page = await load("(open)", { cache: true }); await sleep(3500);
    if (!i) await api("/api/settings", { name: "developer_mode", value: "1" }, "PATCH").catch(() => {});
    for (const round of ["first", "again"]) {
      await press(page, `New, ${round}`, PAGES.new, '[data-tq-sidenav] [data-tq-nav="new"]');
      for (const k of ["reports", "connections", "hub", "settings"]) await press(page, `${k[0].toUpperCase()}${k.slice(1)}, ${round}`, PAGES[k], `[role=tab][data-tq-nav="${k}"]`);
      await press(page, `Settings: one group, ${round}`, area("settings", ["[data-tq-browse-one] [data-tq-knob]"]), '[data-tq-browse="settings"] [data-tq-browse-card]', 1);
      await press(page, `About you, ${round}`, area("about", ["[data-tq-browse-one]"]), "[data-tq-profile]");
      await press(page, `Back to work, ${round}`, { root: "[data-tq-timeline-stage]", has: ["[data-tq-timeline-stage]"], not: ["[data-tq-browse]"] }, '[data-tq-sidenav] [data-tq-nav="back"]');
      await press(page, `Task, ${round}`, TASK, "[data-tq-rail] .tq-pile-row[data-tq-tid]", 2);
      await press(page, `Another task, ${round}`, TASK, "[data-tq-rail] .tq-pile-row[data-tq-tid]", 4);
      await press(page, `Game, ${round}`, { root: "body", has: ["canvas"] }, '[data-tq-view="game"]');
      await press(page, `Chat from Game, ${round}`, { root: "body", has: ["[data-tq-rail] .tq-pile-row"] }, '[data-tq-view="chat"]');
      if (await page.$('[data-tq-view="board"]')) { await press(page, `Board, ${round}`, { root: '[data-tq-browse="board"]', has: ['[data-tq-browse="board"]'] }, '[data-tq-view="board"]'); await press(page, `Chat from Board, ${round}`, { root: "body", has: ["[data-tq-rail] .tq-pile-row"] }, '[data-tq-view="chat"]'); }
    }
    if (BIG) { await page.evaluate((w) => { window.__want(w); location.hash = "#task=2461"; }, TASK); await read(page, "Long task by link"); }
    await page.close();
  }
} catch (e) { console.log("STOPPED", e.stack); console.log(log.slice(-3000)); }
const med = (xs) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : 0; };
console.log(`TIMES ${process.env.TAG || ""} ${BIG ? "big home" : "demo"} cpu ${CPU}x, ${REPEATS} runs`);
const l = launches.sort((a, b) => a[0] - b[0])[1]; console.log(`Taskuary launched -> answering ${l[0]}, -> its list ready ${l[1]}`);
console.log(`${"open".padEnd(34)} shown  still   spin  moved   busy  worst`);
for (const [name, rs] of out) { const ok = rs.filter((r) => !r.fail), f = (k) => med(ok.map((r) => r[k]));
  console.log(`${name.padEnd(34)} ${f("shown").toFixed(0).padStart(5)} ${f("still").toFixed(0).padStart(6)} ${f("spin").toFixed(0).padStart(6)} ${f("moved").toFixed(3).padStart(6)} ${f("long").toFixed(0).padStart(6)} ${Math.max(0, ...ok.map((r) => r.shown)).toFixed(0).padStart(6)}${ok.length < rs.length ? `  FAILED ${rs.length - ok.length}` : ""}`); }
await browser.close().catch(() => {}); server.kill("SIGKILL");
process.exit(0);
