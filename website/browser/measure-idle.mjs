// WHAT THE PAGE ASKS FOR WHILE NOTHING MOVES, AND HOW LONG A ROW'S CLICK TAKES TO DRAW (the owner: "if code is running for no reason it should be
// fixed"): the demo world, idle for IDLE_MS on the rail and then on an open task, every /api request counted by its path; then each rail row
// pressed in turn and back again, the milliseconds from the press to the first frame its task's head stands on.
// node browser/measure-idle.mjs [out.json]
import { writeFileSync } from "node:fs";
import { startHarness } from "./harness.mjs";
for (const k of Object.keys(process.env)) if (/^npm_/i.test(k)) delete process.env[k];
const IDLE_MS = Number(process.env.IDLE_MS) || 60000, out = process.argv[2] || "";
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness();
const page = await h.newPage();
let counts = new Map();
const shape = (u) => new URL(u).pathname.replace(/\/\d+(?=\/|$)/g, "/<id>").replace(/\/[0-9a-f]{8,}(?=\/|$)/g, "/<id>");
page.on("request", (r) => { const u = r.url(); if (u.includes("/api/")) { const k = `${r.method()} ${shape(u)}`; counts.set(k, (counts.get(k) || 0) + 1); } });
const take = () => { const c = Object.fromEntries([...counts].sort((a, b) => b[1] - a[1])); counts = new Map(); return { total: Object.values(c).reduce((a, b) => a + b, 0), by: c }; };
await page.goto(h.ui, { waitUntil: "domcontentloaded" });
await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }).catch(() => {});
await delay(8000);
const result = { load: take() };
await delay(IDLE_MS); result.idleRail = take();
const rows = await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-tq-tid]")].map((e) => e.getAttribute("data-tq-tid")))]);
result.rows = rows.length;
const press = async (tid) => page.evaluate((id) => new Promise((done) => {
  const row = document.querySelector(`[data-tq-tid="${id}"] .card`);
  if (!row) return done(null);
  const t0 = performance.now(), shown = () => document.querySelector(`[data-tq-task-page="${id}"] [data-tq-task-head]`);
  const look = () => { if (shown()) return done(Math.round(performance.now() - t0)); if (performance.now() - t0 > 15000) return done(-1); requestAnimationFrame(look); };
  row.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true })); row.click(); look();
}), tid);
const fetched = async (f) => { const was = counts.get("GET /api/tasks/<id>/open") || 0; const ms = await f(); await delay(700); return { ms, read: (counts.get("GET /api/tasks/<id>/open") || 0) - was }; };
const first = [], again = [];
for (const tid of rows.slice(0, 12)) { first.push(await fetched(() => press(tid))); }
for (const tid of rows.slice(0, 12)) { again.push(await fetched(() => press(tid))); }
result.clickFirst = first; result.clickAgain = again; result.clicks = take();
await delay(3000); take();
await delay(IDLE_MS); result.idleTask = take();
console.log(JSON.stringify(result, null, 1));
if (out) writeFileSync(out, JSON.stringify(result, null, 1));
await h.close();
