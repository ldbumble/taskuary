// WHERE A CHAT OPENS (the owner, 2026-12-11: "It should be at the most recent spot it was open to or on card approval ... Dont' want that ever"),
// recorded on the demo world: a task whose card waits, a report, and a task left mid-scroll then opened again. Every frame from the press logs
// the chat's scrollTop; a frame that moved after the first painted one is a jump. `node browser/open-where-he-was.mjs <out dir>`
import path from "node:path";
import { writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const out = path.resolve(process.argv[2] || "open-where-he-was"), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness(), page = await h.newPage();
await page.setViewport({ width: 1400, height: 900 });
await page.goto(h.ui, { waitUntil: "domcontentloaded" });
await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await sleep(2500);
const V = "[data-tq-task-page] .tq-aui-viewport";
// ...every frame for `ms` after the press: the chat's scrollTop, its height, and whether its rows are drawn
const watch = (ms, tid) => page.evaluate((V, ms) => new Promise((done) => { const log = [], t0 = performance.now();
  // A nested scroller can stay perfectly still while the entire task moves.
  // Follow one visible element in screen coordinates, including the first frame.
  let anchor;
  const tick = () => { const v = document.querySelector(V);
    if (v && !anchor) {
      const bounds = v.getBoundingClientRect();
      anchor = [...v.querySelectorAll('[data-tq-act-state="waiting"], [data-tq-step-waits], [data-tq-item]')].reverse().find(el => {
        const b = el.getBoundingClientRect();
        return b.height && b.top < bounds.bottom && b.bottom > bounds.top && !el.hasAttribute("data-tq-late");
      });
    }
    log.push({ t: Math.round(performance.now() - t0), screen: anchor?.isConnected ? anchor.getBoundingClientRect().top : null, top: v ? Math.round(v.scrollTop) : null, h: v?.scrollHeight ?? null, rows: v?.querySelectorAll("[data-tq-item]").length ?? 0,
      card: (() => { const c = v && [...v.querySelectorAll('[data-tq-act-state="waiting"], [data-tq-step-waits]')].pop(); return c ? [Math.round(c.getBoundingClientRect().top - v.getBoundingClientRect().top), Math.round(c.getBoundingClientRect().height)] : null; })() });
    if (performance.now() - t0 < ms) requestAnimationFrame(tick); else done(log); }; requestAnimationFrame(tick); }), tid.now ? `[data-tq-task-page="${tid.now}"] .tq-aui-viewport` : `[data-tq-task-page]:not([data-tq-task-page="${tid.was}"]) .tq-aui-viewport`, ms);
const open = async (words) => { const row = await page.evaluateHandle((w) => { const r = [...document.querySelectorAll("[data-tq-key]")].find((x) => x.innerText.includes(w)); return r?.querySelector(".card") || r; }, words);
  // ...the opened task's own chat, never the one still drawn from before (a report's row names no task: the page that is not the last one)
  const tid = { now: await row.evaluate((r) => r.closest("[data-tq-tid]")?.getAttribute("data-tq-tid")), was: await page.evaluate(() => document.querySelector("[data-tq-task-page]")?.getAttribute("data-tq-task-page")) };
  const seen = watch(3000, tid); await row.click(); return seen; };
// ...what moved after the first frame that drew its rows
const verdict = (name, log, want = null) => { const drawn = log.filter((f) => f.rows), first = drawn[0], moves = drawn.filter((f, i) => i && f.top !== drawn[i - 1].top);
  const positions = drawn.map(f => f.screen).filter(Number.isFinite);
  const drift = positions.length ? Math.max(...positions) - Math.min(...positions) : null;
  return { name, screen_drift_px: drift, first_ms: first?.t, opened_at: first?.top, settled_at: drawn.at(-1)?.top, want, moved_after_first_frame: moves.map((f) => `${f.t}ms -> ${f.top}`),
    // ...what HE sees move: the waiting card's place on the screen from frame to frame (a scrollTop that follows rows above is no move)
    card_on_screen: [...new Set(drawn.filter((f) => f.card).map((f) => `${f.card[0]}/${f.card[1]}`))] }; };
const rec = await record(page, out), found = [];
for (const t of ["Fairhaven safety milestone", "Invoice 88213", "Can you confirm the AP cutover"]) {
  const log = await open(t), waits = await page.evaluate(() => !!document.querySelector('[data-tq-act-state="waiting"], [data-tq-step-waits]'));
  if (!waits) continue;
  const inView = await page.evaluate((V) => { const v = document.querySelector(V), c = [...v.querySelectorAll('[data-tq-act-state="waiting"], [data-tq-step-waits]')].pop();
    const a = v.getBoundingClientRect(), b = c.getBoundingClientRect(); return { card: [Math.round(b.top - a.top), Math.round(b.bottom - a.top)], view: Math.round(a.height) }; }, V);
  found.push({ ...verdict(`a task whose card waits (${t})`, log), card_in_view: inView }); break;
}
found.push(verdict("a report (Headcount by site)", await open("Headcount by site")));
// ...a long chat scrolled to its middle by his wheel, another task opened, then it again: it opens where he left it
let long = null, most = 0;
for (const t of ["Month-end close", "New starter on Monday", "overnight import", "September overtime", "Reconcile the August", "Vendor spend", "Same-day pay", "Q3 numbers", "Trainly renewal", "Year-end audit", "Night scripts", "census sync", "Migrate the census", "schema sign-off", "Bakery"]) {
  await open(t); await sleep(400); const m = await page.evaluate((V) => { const v = document.querySelector(V); return v ? v.scrollHeight - v.clientHeight : 0; }, V);
  if (m > most) { most = m; long = t; } }
await open(long); await sleep(500);
await page.mouse.move(900, 450); for (let i = 0; i < 4; i++) { await page.mouse.wheel({ deltaY: -150 }); await sleep(120); }
await sleep(600); const left = await page.evaluate((V) => Math.round(document.querySelector(V).scrollTop), V);
await open(long === "Bakery" ? "Night scripts" : "Bakery"); await sleep(1500);
found.push(verdict(`a task left mid-scroll, opened again (${long}, ${most}px to scroll)`, await open(long), left));
await sleep(500); const frames = await rec.stop();
await writeFile(path.join(out, "verdict.json"), JSON.stringify({ found, frames: frames.length }, null, 1));
console.log(JSON.stringify(found, null, 1));
process.exit(found.some(f => f.screen_drift_px == null || f.screen_drift_px > 1) ? 1 : 0);
