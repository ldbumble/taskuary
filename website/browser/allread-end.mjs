// "ALL READ, NEXT" ON THE LAST FYI GOES TO THE WALK'S NEXT, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/allread-end.mjs <out>
// The owner, 2026-11-30: "All read next is slow; I hit All read next on the last FYI then it jumped to the bottom task instead of going to the
// walk through". On the demo world the walk is pressed through with Next to its last FYI batch, and All read, next is pressed there; every frame
// from the press on says what the table holds (its title) and which rows the rail draws, the screen is recorded (recorder.mjs), and the press's
// time to its answer is measured.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record, note } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("allread-end-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness();
const shown = () => { const t = document.querySelector(".tq-canvas-live [data-tq-task-page] h1, .tq-canvas-live h1, .tq-canvas-live [data-tq-title]");
  const sel = document.querySelector("[data-tq-rail] .tq-pile-row .card[aria-selected=true]")?.closest("[data-tq-key]");
  const walkEnd = [...document.querySelectorAll("button")].some((b) => b.getClientRects().length && b.innerText.trim() === "Walk me through my tasks");
  return { table: (t?.innerText || "").trim().slice(0, 60), ringed: sel?.dataset.tqKey || "", walkEnd,
    rows: [...document.querySelectorAll("[data-tq-rail] .tq-pile-row[data-tq-key]")].map((e) => e.dataset.tqKey).join(" ") }; };


try {
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [], walk = [];
  page.on("pageerror", (e) => errors.push(e.message));
  // ...every walk move's answer: when, how long, and what it said - the row it put up, what it read, whether it moved at all
  page.on("response", async (r) => { if (!/\/api\/walk\//.test(r.url())) return;
    const w = { at: Date.now(), url: r.url().split("/api/")[1], status: r.status(), ms: r.timing() ? Math.round(r.timing().receiveHeadersEnd) : null,
      sent: (() => { try { const b = JSON.parse(r.request().postData() || "{}"); return { key: b.key, how: b.how, from: b.from_key }; } catch { return null; } })() };
    walk.push(w);
    try { const d = await r.json(); Object.assign(w, { item: d.item?.key || null, read: d.read || null, away: !!d.away, over: !!d.over, kept: d.kept || null }); } catch { /* not json */ } });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-rail] .tq-pile-row[data-tq-key]", { visible: true, timeout: 60000 });
  await sleep(2000);
  // ...walked from the top: Next on each row, All read, next on each FYI batch, until the walk's end - the last batch's press is the owner's
  const btn = (pre) => page.evaluate((w) => { const b = [...document.querySelectorAll("button")].find((x) => x.getClientRects().length && !x.disabled && x.innerText.trim().startsWith(w));
    b?.click(); return b ? b.innerText.trim() : ""; }, pre);
  const has = (w) => page.evaluate((w) => [...document.querySelectorAll("button")].some((x) => x.getClientRects().length && x.innerText.trim() === w), w);
  if (!(await btn("Walk me through my tasks"))) throw new Error("no walk button");
  await page.waitForFunction(() => !!document.querySelector("[data-tq-rail] .tq-pile-row .card[aria-selected=true]"), { timeout: 30000 });
  const rec = await record(page, path.join(OUT, "rec"));
  await page.evaluate((src) => { const f = eval(src), w = window.__tqT = { t0: performance.now(), log: [] }; let last = "";
    const tick = () => { const s = JSON.stringify(f()); if (s !== last) { w.log.push({ ms: Math.round(performance.now() - w.t0), ...JSON.parse(s) }); last = s; } if (!w.stop) requestAnimationFrame(tick); };
    tick(); }, shown.toString());
  const presses = [];
  for (let i = 0; i < 60; i++) {
    await sleep(1800);
    const now = await page.evaluate(shown);
    if (!now.ringed && now.walkEnd) break;
    const at = await page.evaluate(() => Math.round(performance.now() - window.__tqT.t0)), batch = await has("All read, next");
    const did = batch ? (await btn("All read, next")) : (await btn("Next"));
    if (!did) break;
    presses.push({ at, did, from: now.ringed, title: now.table });
    if (batch) await page.screenshot({ path: path.join(OUT, `batch-${presses.length}-pressed.png`) });
  }
  await sleep(3000);
  await page.screenshot({ path: path.join(OUT, "end.png") });
  const log = await page.evaluate(() => { window.__tqT.stop = true; return window.__tqT.log; });
  await rec.stop();
  const lastRead = presses.filter((x) => x.did === "All read, next").at(-1), t0 = lastRead?.at ?? 0;
  const after = log.filter((x) => x.ms >= t0).map((x) => ({ ...x, ms: x.ms - t0 }));
  const answer = walk.filter((w) => w.url.startsWith("walk/leave"));
  const last = after.at(-1), wentToTask = !!last?.ringed && !/^fyis?:|^msg:/.test(last.ringed) && !last.walkEnd;
  const before = { table: lastRead?.title, ringed: lastRead?.from };
  await writeFile(path.join(OUT, "allread.json"), JSON.stringify({ presses, after, answer, errors }, null, 2));
  await note(rec.dir, { done: "Walked the demo world to its last FYI batch and pressed All read, next.", expect: "The walk's end (Walk me through my tasks), or the walk's next row - never a task from the bottom of the list.",
    saw: after.map((x) => `${x.ms} ms: table "${x.table}" ringed ${x.ringed || "-"}${x.walkEnd ? " [walk's end]" : ""}`).join("\n") + `\nleave answered ${JSON.stringify(answer)}`,
    verdict: wentToTask ? "CHECK - the table holds a task after the last FYI" : "PASS" });
  console.log(JSON.stringify({ before: { table: before.table, ringed: before.ringed }, answer, presses: presses.length, steps: after.map((x) => `${x.ms} ms: "${x.table}" ringed ${x.ringed}${x.walkEnd ? " END" : ""}`), errors }, null, 2));
} finally { await h.close(); }
