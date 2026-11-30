// NEXT ON A SINGLE FYI AT THE BOTTOM GOES TO THE WALK'S END, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/allread-single.mjs <out>
// The owner, 2026-11-30: "probably a bug in next on a fyi. it should always say All read, next even if only single fyi" - Next on his one FYI
// went back to the last task he had open. The shape (allread-end.mjs walks the handful): three tasks and ONE FYI below them; the first task is
// opened, and its sender writes again while it is passed (a +N on its row - a reply never moves a row); the FYI is opened from its rail row and
// its move pressed. Every frame from the press says which row the table holds, the screen is recorded (recorder.mjs), and each walk answer logged.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record, note } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("allread-single-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness();
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const shown = () => { const sel = document.querySelector("[data-tq-rail] .tq-pile-row .card[aria-selected=true]")?.closest("[data-tq-key]");
  const vis = (w) => [...document.querySelectorAll("button")].some((b) => b.getClientRects().length && b.innerText.trim() === w);
  return { ringed: sel ? (sel.dataset.tqTid ? `task ${sel.dataset.tqTid}` : sel.dataset.tqKey) : "", walkEnd: vis("Walk me through my tasks"),
    moves: [...document.querySelectorAll("button")].filter((b) => b.getClientRects().length && /^(Next|Read|All read)/.test(b.innerText.trim())).map((b) => b.innerText.trim()).join(" / ") }; };

try {
  await mkdir(OUT, { recursive: true });
  const big = await api("/api/fixture/walk/big", { tasks: 3, reports: 0, fyi: 1, ideas: 0, meetings: 0 }), { tasks } = big;
  if (!tasks) throw new Error(`no world: ${JSON.stringify(big).slice(0, 400)}`);
  const page = await h.newPage(), errors = [], walk = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", async (r) => { if (!/\/api\/walk\//.test(r.url())) return;
    const w = { url: r.url().split("/api/")[1] }; walk.push(w);
    try { const d = await r.json(); Object.assign(w, { item: d.item ? (d.item.tid ? `task ${d.item.tid}` : d.item.key) : null, over: !!d.over, below: d.walk?.below ?? null,
      ...(d.item ? { kind: `${d.item.kind}/${d.item.lane}`, chips: (d.chips || []).map((c) => c.label).join(", ") } : {}) }); } catch { /* not json */ } });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  try { await page.waitForSelector("[data-tq-rail] .tq-pile-row[data-tq-key]", { visible: true, timeout: 60000 }); }
  catch (e) { await page.screenshot({ path: path.join(OUT, "no-rail.png") }); throw e; }
  await sleep(1500);
  // ...the first task opened from its row: seen, so what lands on it after is news (+N)
  await page.evaluate((tid) => document.querySelector(`[data-tq-rail] .tq-pile-row[data-tq-tid="${tid}"] .card`)?.click(), String(tasks[0]));
  await sleep(3000);
  // ...and its sender writes again, on its thread, through the real door
  await api("/api/fixture/intake/arrive", { messages: [{ msg: { external_id: `fx-again-${Date.now()}`, channel: "email", conversation_id: "stress:T0",
    subject: "Re: Reply about the June variance #1", body: "Any news on this?", from_name: "Erin Blake", from_email: "erin@northwind.example",
    to: ["alex@northwind.example"], source_name: "alex@northwind.example" }, verdict: { intent: "fyi", why: "a follow-up" } }] });
  await api("/api/fixture/live/poke", {});
  await sleep(3000);
  // ...the one FYI, opened from its row
  const fyi = await page.evaluate(() => [...document.querySelectorAll("[data-tq-rail] .tq-pile-row[data-tq-key]")].filter((e) => !e.dataset.tqTid).at(-1)?.dataset.tqKey);
  await page.evaluate((k) => document.querySelector(`[data-tq-rail] .tq-pile-row[data-tq-key="${k}"] .card`)?.click(), fyi);
  await page.waitForFunction((k) => document.querySelector("[data-tq-rail] .tq-pile-row .card[aria-selected=true]")?.closest("[data-tq-key]")?.dataset.tqKey === k, { timeout: 30000 }, fyi);
  await sleep(1500);
  const before = await page.evaluate(shown);
  await page.screenshot({ path: path.join(OUT, "0-fyi-on-table.png") });
  const rec = await record(page, path.join(OUT, "rec"));
  await page.evaluate((src) => { const f = eval(src), w = window.__tqT = { t0: performance.now(), log: [] }; let last = "";
    const tick = () => { const s = JSON.stringify(f()); if (s !== last) { w.log.push({ ms: Math.round(performance.now() - w.t0), ...JSON.parse(s) }); last = s; } if (!w.stop) requestAnimationFrame(tick); };
    tick(); }, shown.toString());
  const pressed = await page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((x) => x.getClientRects().length && !x.disabled && /^(All read, next|Next)$/.test(x.innerText.trim()));
    b?.click(); return b?.innerText.trim() || ""; });
  let was = 0;
  for (const ms of [200, 600, 1500, 3500]) { await sleep(ms - was); was = ms; await page.screenshot({ path: path.join(OUT, `1-after-${ms}ms.png`) }); }
  const log = await page.evaluate(() => { window.__tqT.stop = true; return window.__tqT.log; });
  await rec.stop();
  const last = log.at(-1), wentToTask = /^task /.test(last?.ringed || "");
  const verdict = wentToTask ? `FAIL - the table holds ${last.ringed} after the last FYI` : pressed !== "All read, next" ? `FAIL - the FYI's move read "${pressed}"` : "PASS";
  await writeFile(path.join(OUT, "single.json"), JSON.stringify({ tasks, fyi, before, pressed, log, walk, errors }, null, 2));
  await note(rec.dir, { done: `Opened task ${tasks[0]}, its sender wrote again (+N); opened the one FYI from its row and pressed "${pressed}".`,
    expect: "The FYI's move reads All read, next; the press reads it and the walk's end draws (Walk me through my tasks) - never a task from above.",
    saw: log.map((x) => `${x.ms} ms: ringed ${x.ringed || "-"}${x.walkEnd ? " [walk's end]" : ""} moves "${x.moves}"`).join("\n") + `\nwalk answers ${JSON.stringify(walk)}`, verdict });
  console.log(JSON.stringify({ before, pressed, steps: log.map((x) => `${x.ms} ms: ${x.ringed || "-"}${x.walkEnd ? " END" : ""}`), walk, verdict, errors }, null, 2));
} finally { await h.close(); }
