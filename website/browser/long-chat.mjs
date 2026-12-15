// A LONG CHAT OPENED (not a test: nothing here runs in CI). node browser/long-chat.mjs <out folder> [rows]
// His live app, 2026-12-15: Next onto a task of 1,271 chat rows held the page's main thread 10-14 s while the server answered in under one - every
// card's text box sized by script, every table measured cell by cell, each forcing a layout of the whole page. Here a task of the same shape
// (/api/fixture/long-chat: his lines, mail, the agent's words and commands, 20 tables, 40 post cards) is opened from a short one, as a row's
// click or Next opens it, three times: the milliseconds to it drawn, the main thread's long tasks, how many layouts the browser ran - and the
// same for a 20-row task, the cost it should be near. Then the chat is read: held at its foot, and scrolled up a screen at a time, the row at the
// top of the view must not move by itself. What it drew (every row's height) is written for two builds to be compared. Invented people
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";

const [OUT = path.resolve("long-chat-out"), N = "1200"] = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = {};
// ...a CPU profile (PROF=1) as the functions that took the time: their own, and with what they called
const top = ({ profile }) => { const self = new Map(), incl = new Map(), by = new Map(profile.nodes.map((n) => [n.id, n])), up = new Map();
  for (const n of profile.nodes) for (const c of n.children || []) up.set(c, n.id);
  const nm = (n) => `${n.callFrame.functionName || "(anon)"} ${n.callFrame.url.split("/").pop().split("?")[0]}:${n.callFrame.lineNumber + 1}`;
  profile.samples.forEach((id, i) => { const us = profile.timeDeltas[i] || 0, seen = new Set(); self.set(nm(by.get(id)), (self.get(nm(by.get(id))) || 0) + us);
    for (let x = id; x; x = up.get(x)) { const k = nm(by.get(x)); if (!seen.has(k)) { seen.add(k); incl.set(k, (incl.get(k) || 0) + us); } } });
  const list = (m, k) => [...m].sort((a, b) => b[1] - a[1]).slice(0, k).map(([n, us]) => `${Math.round(us / 1000)}ms ${n}`).join("\n");
  return `SELF\n${list(self, 40)}\nINCL\n${list(incl, 80)}`; };
try {
  await mkdir(OUT, { recursive: true });
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  const long = (await api("/api/fixture/long-chat", { rows: Number(N) })).taskId, short = (await api("/api/fixture/long-chat", { rows: 20, title: "A short chat" })).taskId;
  const { taskId: other } = await api("/api/fixture/chat-step", { start: "Book the offsite bus", line: "Book the bus for the March offsite." });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewport({ width: 1440, height: 950 });
  const cdp = await page.createCDPSession(); await cdp.send("Performance.enable");
  const metric = async () => Object.fromEntries((await cdp.send("Performance.getMetrics")).metrics.map((m) => [m.name, m.value]));
  const rowsNow = () => page.evaluate(() => document.querySelectorAll("[data-tq-task-page] .tq-conv > [data-tq-item]").length);
  await page.goto(`${h.ui}/#task=${other}`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-task-page] [data-tq-item]", { timeout: 90000 }); await sleep(3000);
  await page.evaluate(() => { window.__lt = []; new PerformanceObserver((l) => l.getEntries().forEach((e) => window.__lt.push([e.startTime, e.duration]))).observe({ type: "longtask" }); });
  // ...a task opened as a row's click opens it: its id in the address, the page drawing it - from a short task each time
  const open = async (tid, rows) => {
    await page.evaluate((t) => { location.hash = `#task=${t}`; }, other);
    await page.waitForFunction(() => !document.querySelector("[data-tq-task-page]")?.innerText.includes("rows)"), { timeout: 60000 }); await sleep(1500);
    const m0 = await metric(), t0 = await page.evaluate(() => performance.now());
    const prof = process.env.PROF && rows > 50 && !said.profiled;
    if (prof) { said.profiled = true; await cdp.send("Profiler.enable"); await cdp.send("Profiler.setSamplingInterval", { interval: 500 }); await cdp.send("Profiler.start"); }
    await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid);
    const drawn = await page.waitForFunction((n) => document.querySelectorAll("[data-tq-task-page] .tq-conv > [data-tq-item]").length >= n && performance.now(),
      { timeout: 120000, polling: "raf" }, rows).then((x) => x.jsonValue());
    await sleep(2500);
    if (prof) await writeFile(path.join(OUT, "prof.txt"), top(await cdp.send("Profiler.stop")));
    const m1 = await metric(), d = (k) => m1[k] - m0[k];
    const lt = await page.evaluate((t) => window.__lt.filter(([s]) => s >= t - 20).reduce((a, [, x]) => a + x, 0), t0);
    return { rows: await rowsNow(), drawnMs: Math.round(drawn - t0), longTaskMs: Math.round(lt), layouts: d("LayoutCount"), layoutMs: Math.round(d("LayoutDuration") * 1000),
      scriptMs: Math.round(d("ScriptDuration") * 1000) };
  };
  // ...HE TYPES IN THE CARD THAT WAITS (his live app, 2026-12-15: each key lagged in a post's words): 37 keys, a hand's pace - the main thread's
  // work per key (script, style, layout) over what runs with no key pressed, the layouts it ran, and his words exactly as he typed them after
  const typeIn = async () => {
    const box0 = await page.$("[data-tq-task-page] [data-tq-act-state=waiting] textarea[data-tq-draft]");
    if (!box0) return "no waiting card with words";
    await box0.click(); await page.keyboard.down("Control"); await page.keyboard.press("End"); await page.keyboard.up("Control"); await sleep(500);
    const before = await page.evaluate((e) => e.value, box0), words = " Thanks to Gail and Ray for the pilot", n = words.length;
    const i0 = await metric(); await sleep(n * 60 + 800); const i1 = await metric(), m0 = await metric();
    await page.evaluate(() => { window.__lt = []; window.__keys = [];
      window.__ko ||= new PerformanceObserver((l) => l.getEntries().forEach((e) => /key|input/.test(e.name) && window.__keys?.push([e.name, e.duration, e.processingEnd - e.processingStart])));
      window.__ko.observe({ type: "event", durationThreshold: 16 }); });
    if (process.env.PROF) { await cdp.send("Profiler.enable"); await cdp.send("Profiler.setSamplingInterval", { interval: 200 }); await cdp.send("Profiler.start"); }
    await page.keyboard.type(words, { delay: 60 }); await sleep(800);
    if (process.env.PROF) await writeFile(path.join(OUT, "prof-typing.txt"), top(await cdp.send("Profiler.stop")));
    const m1 = await metric(), per = (k) => Math.round(((m1[k] - m0[k]) - (i1[k] - i0[k])) * (k.endsWith("Count") ? 1 : 1000) / n * 10) / 10;
    return { keys: n, msPerKey: Math.round((per("ScriptDuration") + per("LayoutDuration") + per("RecalcStyleDuration")) * 10) / 10, scriptMs: per("ScriptDuration"),
      layoutMs: per("LayoutDuration"), styleMs: per("RecalcStyleDuration"), layoutsPerKey: per("LayoutCount"), longTasks: await page.evaluate(() => window.__lt.length),
      keptHisWords: (await page.evaluate((e) => e.value, box0)) === before + words,
      // ...each key from its press to the frame that showed it (Event Timing: only those of 16 ms or more are reported)
      keysOver16: await page.evaluate(() => { const ks = window.__keys.filter(([n]) => n === "keydown"); return { n: ks.length, maxMs: Math.round(Math.max(0, ...ks.map((k) => k[1]))) }; }) };
  };
  // ...how many rows each draws, read once at rest (steps of one turn are one row)
  const count = async (tid) => { await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid); let n = -1, m = 0;
    for (let k = 0; k < 120 && (m < 5 || n < 1); k++) { await sleep(1000); const x = await rowsNow(); m = x === n ? m + 1 : 0; n = x; } return n; };
  said.longRows = await count(long); said.shortRows = await count(short);
  said.long = []; said.short = [];
  for (let k = 0; k < 3; k++) { said.long.push(await open(long, said.longRows)); said.short.push(await open(short, said.shortRows)); }
  // ...typed in on the short one, then the long one again, typed in and read as he reads it
  await open(short, said.shortRows); said.typingShort = await typeIn();
  await open(long, said.longRows);
  const vp = "[data-tq-task-page] .tq-aui-viewport";
  said.fromFoot = await page.evaluate((s) => { const v = document.querySelector(s); return Math.round(v.scrollHeight - v.scrollTop - v.clientHeight); }, vp);
  said.textareas = await page.evaluate(() => document.querySelectorAll("[data-tq-task-page] textarea[data-tq-draft]").length);
  said.tables = await page.evaluate(() => [...document.querySelectorAll("[data-tq-task-page] table")].map((t) => t.closest("[data-tq-fit]")?.dataset.tqFit || "-").join(","));
  await page.screenshot({ path: path.join(OUT, "foot.png") });
  said.typing = await typeIn();
  // ...scrolled up a screen at a time by the wheel: what stood at the view's top must stay where the scroll put it, every frame after
  const box = await page.$eval(vp, (v) => { const r = v.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
  await page.mouse.move(...box);
  said.drift = [];
  for (let k = 0; k < 15; k++) {
    await page.mouse.wheel({ deltaY: -900 }); await sleep(150);
    said.drift.push(await page.evaluate(async (s) => { const v = document.querySelector(s), vt = v.getBoundingClientRect().top;
      const row = [...v.querySelectorAll(".tq-conv > [data-tq-item]")].find((r) => r.getBoundingClientRect().bottom > vt + 40);
      const at = () => Math.round(row.getBoundingClientRect().top - vt), a = at(), xs = [];
      for (let f = 0; f < 10; f++) { await new Promise(requestAnimationFrame); xs.push(at()); }
      return Math.max(...xs.map((x) => Math.abs(x - a))); }, vp));
  }
  await page.screenshot({ path: path.join(OUT, "scrolled.png") });
  // ...every row's height once each is drawn: scrolled through from the top
  said.heights = await page.evaluate(async (s) => { const v = document.querySelector(s), rows = [...v.querySelectorAll(".tq-conv > [data-tq-item]")];
    for (let y = 0; y < v.scrollHeight; y += v.clientHeight) { v.scrollTop = y; await new Promise(requestAnimationFrame); }
    return rows.map((r) => Math.round(r.getBoundingClientRect().height * 10) / 10); }, vp);
  said.errors = errors;
} catch (e) { said.stopped = e.message; } finally {
  await writeFile(path.join(OUT, "result.json"), JSON.stringify(said, null, 1)).catch(() => {});
  const { heights, ...rest } = said; console.log(JSON.stringify(rest)); console.log(`rows measured: ${heights?.length}, total ${heights?.reduce((a, b) => a + b, 0)}`);
  await h.close();
}
