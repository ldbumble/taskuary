// A TASK PUT DOWN LEAVES THE RAIL IN ONE STEP, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/putdown-rail.mjs <out>
// The owner, 2026-11-30 ("Not acceptable"): Mark done on his routine's task sent its row to the BOTTOM of the list, then it went. Each shape -
// a routine's task (two runs, the first folded, its post card greyed), a plain task, a task whose card waits - is opened from its rail row and
// put down; every frame's rail is sampled (which rows, in what order) from the press on, and the screen is recorded (recorder.mjs).
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record, note } from "./recorder.mjs";

// flags: --walk reaches each task by the walk's Next (else its rail row is clicked); --closed: the routine's first day was done, its post sent
const args = process.argv.slice(2), flags = new Set(args.filter((a) => a.startsWith("--"))), [OUT0, ONLY = ""] = args.filter((a) => !a.startsWith("--"));
const OUT = OUT0 || path.resolve("putdown-rail-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
// every rail change from the press on: the rows' tids top to bottom, at its time
const SAMPLE = () => { const w = window.__tqRail = { t0: performance.now(), log: [] }; let last = "";
  const tick = () => { const rows = [...document.querySelectorAll("[data-tq-rail] .tq-pile-row[data-tq-key]")].map((e) => e.dataset.tqTid || e.dataset.tqKey).join(" ");
    if (rows !== last) { w.log.push({ ms: Math.round(performance.now() - w.t0), rows }); last = rows; }
    if (!w.stop) requestAnimationFrame(tick); };
  tick(); };
const press = (page, word) => page.evaluate((w) => { const b = [...document.querySelectorAll("button")].find((x) => x.getClientRects().length && x.innerText.trim() === w && !x.disabled);
  b?.click(); return !!b; }, word);
const results = {};
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await mkdir(OUT, { recursive: true });
  for (const t of ["Budget for Gail", "Vendor contract for Ray", "Quarterly numbers for Paula"]) await api("/api/fixture/mail-task", { title: t });
  const plain = (await api("/api/fixture/mail-task", { title: "Plain task for Marcus" })).taskId;
  const card = (await api("/api/fixture/act-card", { title: "Ledger ticket comment" })).taskId;
  const routine = (await api("/api/fixture/routine-runs", { closed: flags.has("--closed") })).taskId;
  // ...and two arrivals after the routine's run, so its row stands mid-list - a jump to the bottom shows
  const now = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 19).replace("T", " ");
  // --last: none - the routine's is the last task the walk has, two rows under For later below it (Remind me), so no row is drawn ahead at the press
  if (!flags.has("--last")) for (const t of ["Offsite plan for Omar", "Invoice question from Erin"]) { await sleep(1100); await api("/api/fixture/mail-task", { title: t, sent: now() }); }
  else for (const t of ["Offsite plan for Omar", "Invoice question from Erin"]) {
    const { taskId } = await api("/api/fixture/mail-task", { title: t });
    await api("/api/walk/leave", { key: `task:${taskId}`, how: "remind", until: "2026-12-20" });
  }
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  // --slow: a close's answer comes 4 s late, as one behind a live session's write-up does, while rail reads come at once
  // --older: the walk the page holds names another row than the table (pressOnto: "a walk older than the row on the table names nothing") - each
  // walk word on its way to the page has its `on` changed, so the press draws no row ahead, as when the walk's word is a move behind the table
  const slow = flags.has("--slow"), older = flags.has("--older");
  if (slow || older) {
    const guard = page.fixtureRequestGuard; page.off("request", guard);
    const stale = (w) => (w && typeof w === "object" ? { ...w, on: "stale:row" } : w);
    page.on("request", async (r) => {
      const leave = r.method() === "POST" && /\/api\/walk\/leave/.test(r.url()), walky = /\/api\/(walk\/|funnel\/pile)/.test(r.url());
      if (!(slow && leave) && !(older && walky)) return guard(r);
      // ...the close itself runs now: its answer is what waits
      const got = await fetch(r.url(), { method: r.method(), headers: r.headers(), body: r.postData() });
      let body = await got.text();
      if (older) try { const d = JSON.parse(body);
        if (d.walk) d.walk = stale(d.walk); if (d.set?.walk) d.set.walk = stale(d.set.walk); if (d.pile?.walk) d.pile.walk = stale(d.pile.walk);
        if (d.pile?.set?.walk) d.pile.set.walk = stale(d.pile.set.walk); body = JSON.stringify(d); } catch { /* not json */ }
      if (slow && leave) await sleep(4000);
      r.respond({ status: got.status, contentType: got.headers.get("content-type") || "application/json", body });
    });
  }
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-rail] .tq-pile-row[data-tq-key]", { visible: true, timeout: 60000 });
  for (const [name, tid] of Object.entries({ routine, plain, card })) {
    if (ONLY && ONLY !== name) continue;
    const onTable = () => page.evaluate(() => document.querySelector("[data-tq-rail] .tq-pile-row .card[aria-selected=true]")?.closest("[data-tq-tid]")?.dataset.tqTid || "");
    // --link: opened by its address (a notification, a link in a chat) - the walk is not on it
    if (flags.has("--link")) await page.evaluate((tid) => { location.hash = `task=${tid}`; }, String(tid));
    else if (!flags.has("--walk")) await page.evaluate((tid) => document.querySelector(`[data-tq-rail] .tq-pile-row[data-tq-tid="${tid}"] .card`)?.click(), String(tid));
    else { if (!(await onTable())) { await press(page, "Walk me through my tasks"); await sleep(3000); }
      for (let i = 0; i < 12 && (await onTable()) !== String(tid); i++) { await press(page, "Next"); await sleep(2500); } }
    try { await page.waitForFunction(() => [...document.querySelectorAll("button")].some((x) => x.getClientRects().length && x.innerText.trim() === "Mark done"), { timeout: 30000 }); }
    catch (e) { await page.screenshot({ path: path.join(OUT, `${name}-no-mark-done.png`) });
      console.log(await page.evaluate(() => JSON.stringify({ rows: [...document.querySelectorAll("[data-tq-rail] .tq-pile-row[data-tq-key]")].map((e) => `${e.dataset.tqTid}:${e.innerText.slice(0, 40)}`),
        buttons: [...document.querySelectorAll("button")].filter((x) => x.getClientRects().length).map((x) => x.innerText.trim()).filter(Boolean) })));
      throw e; }
    await sleep(2500);
    const dir = path.join(OUT, name), rec = await record(page, dir);
    await page.screenshot({ path: path.join(OUT, `${name}-0-before.png`) });
    await page.evaluate(SAMPLE);
    if (!(await press(page, "Mark done"))) throw new Error(`${name}: no Mark done`);
    let was = 0;
    for (const ms of [150, 400, 800, 1500, 3000]) { await sleep(ms - was); was = ms; await page.screenshot({ path: path.join(OUT, `${name}-${ms}ms.png`) }); }
    await sleep(3000);
    const log = await page.evaluate(() => { window.__tqRail.stop = true; return window.__tqRail.log; });
    await rec.stop();
    const seen = log.map((x) => ({ ...x, pos: x.rows.split(" ").indexOf(String(tid)), n: x.rows.split(" ").length }));
    const steps = seen.map((x) => `${x.ms} ms: ${x.pos < 0 ? "gone" : `row ${x.pos + 1} of ${x.n}`}`);
    const moved = seen.some((x, i) => i && x.pos >= 0 && seen[0].pos >= 0 && x.pos !== seen[0].pos);
    results[name] = { tid, steps, moved, log };
    await note(dir, { done: `Opened ${name} task TQ-${tid} from its rail row and pressed Mark done.`, expect: "Its row leaves the rail in one step; nothing above or below jumps.",
      saw: steps.join("\n"), verdict: moved ? "FAIL - the row moved before it went" : "PASS" });
  }
  await writeFile(path.join(OUT, "rail.json"), JSON.stringify({ results, errors }, null, 2));
  for (const [k, v] of Object.entries(results)) console.log(k, v.moved ? "MOVED" : "ok", "\n  " + v.steps.join("\n  "));
} finally { await h.close(); }
