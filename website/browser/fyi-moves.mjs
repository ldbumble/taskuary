// EVERY FYI HAS REPLY AND MAKE IT A TASK, AND THE TASK GOES UNDER TASKS (the owner, 2026-12-22) - pressed on the real page, not a test: nothing
// here runs in CI. node browser/fyi-moves.mjs <out>. One FYI opened from its row, then the handful the walk puts up; each press recorded, and
// every frame says which rail section holds the row.
import path from "node:path";
import { mkdir } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("fyi-moves-out"), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness(), bad = [], ok = (is, what) => { console.log(is ? "ok " : "BAD", what); if (!is) bad.push(what); };
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const vis = (w) => [...document.querySelectorAll("button")].filter((b) => b.getClientRects().length && b.innerText.trim() === w);
try {
  await mkdir(OUT, { recursive: true });
  await api("/api/fixture/walk/big", { tasks: 2, reports: 0, fyi: 4, ideas: 0, meetings: 0 });
  const page = await h.newPage(), errors = []; page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewport({ width: Number(process.env.W || 1440), height: 900 });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-rail] .tq-pile-row[data-tq-key]", { visible: true, timeout: 60000 }); await sleep(1500);
  await page.evaluate((src) => { window.vis = eval(src); }, vis.toString());
  const items = async () => (await api("/api/funnel/pile?force=1")).items;
  // a row's place, as drawn: is it under the first FYI heading or over it, and how often is it there
  const drawn = (key) => page.evaluate((k) => { const rows = [...document.querySelectorAll(`[data-tq-rail] .tq-pile-row[data-tq-key="${k}"]`)];
    return rows.map((r) => ({ tid: r.dataset.tqTid || "", y: Math.round(r.getBoundingClientRect().y), text: r.innerText.replace(/\s+/g, " ").slice(0, 70) })); }, key);
  const rail = () => page.evaluate(() => document.querySelector("[data-tq-rail]").innerText.replace(/\n+/g, " | ").slice(0, 700));
  const fyis = (await items()).filter((i) => i.kind === "fyi" && i.mid && !i.tid);
  console.log(fyis.length, "fyi:", fyis.map((i) => i.who).join(", "));
  const one = fyis[0];
  await page.evaluate((k) => document.querySelector(`[data-tq-rail] .tq-pile-row[data-tq-key="${k}"] .card`)?.click(), one.key); await sleep(2500);
  await page.screenshot({ path: path.join(OUT, "1-one.png") });
  ok(!await page.$("[data-tq-item-sections=fyi] [data-tq-item-reading]"), "single FYI omits triage commentary");
  for (const w of ["Reply", "Make it a task", "Send to agent"]) ok((await page.evaluate((x) => window.vis(x).length, w)) === 1, `one FYI shows ${w} once`);
  await page.evaluate(() => window.vis("Reply")[0]?.click()); await sleep(1500); await page.screenshot({ path: path.join(OUT, "2-reply.png") });
  ok(await page.evaluate(() => window.vis("Send").length === 1 && window.vis("Send")[0].disabled), "its Reply opens his box, Send waiting for words");
  await page.type("[data-tq-draft-box] textarea", "Thanks, seen."); await sleep(300);
  ok(await page.evaluate(() => !window.vis("Send")[0].disabled), "his words light Send");
  let rec = await record(page, path.join(OUT, "one")); await sleep(300);
  await page.evaluate(() => window.vis("Make it a task")[0]?.click()); await sleep(5000); await rec.stop?.();
  await page.screenshot({ path: path.join(OUT, "3-made.png") });
  const made = (await items()).find((i) => i.mid === one.mid), rows = await drawn(one.key);
  ok(!!made?.tid && made.lane !== "fyi", `the server has it as task ${made?.tid} (${made?.lane})`);
  ok(rows.length === 1 && rows[0].tid === String(made?.tid), `one row of it on the rail, the task's: ${JSON.stringify(rows)}`);
  const under = (await Promise.all(fyis.slice(1).map((i) => drawn(i.key)))).flat();
  ok(rows[0] && under.every((r) => r.y > rows[0].y), "it stands above every FYI still there");
  console.log("RAIL", await rail());
  // the handful: walked to, one of its lines opened and made a task
  for (let n = 0; n < 12 && !(await page.$("[data-tq-item-sections=fyis]")); n++) { await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.getClientRects().length && /^Next/.test(b.innerText.trim()) && !b.disabled)?.click()); await sleep(1200); }
  if (!(await page.$("[data-tq-item-sections=fyis]"))) { ok(false, "the walk put up the handful"); await page.screenshot({ path: path.join(OUT, "4-none.png") }); }
  else for (const [n, line] of (await page.$$eval("[data-tq-fyi-msg]", (es) => es.map((e) => e.dataset.tqFyiMsg))).entries()) {
    await page.evaluate((k) => document.querySelector(`[data-tq-fyi-msg="${k}"] .tq-item-msg-h`)?.click(), line); await sleep(900);
    const has = await page.evaluate((k) => { const m = document.querySelector(`[data-tq-fyi-msg="${k}"]`); return [...m.querySelectorAll(".tq-fyi-acts button")].map((b) => b.innerText.trim()); }, line);
    ok(has.join() === "Reply,Make it a task,Send to agent", `line ${n + 1} of the handful has ${has.join(", ")}`);
    if (n) continue;
    await page.screenshot({ path: path.join(OUT, "4-handful.png") });
    rec = await record(page, path.join(OUT, "handful")); await sleep(300);
    await page.click(`[data-tq-make-task="${line}"]`); await sleep(5000); await rec.stop?.();
    await page.screenshot({ path: path.join(OUT, "5-handful-made.png") });
    const after = await items();
    ok(after.some(i => i.key === line && i.tid) && fyis.filter(i => ![one.key, line].includes(i.key)).every(i =>
      after.some(row => row.key === i.key && row.kind === "fyi" && !row.tid)), "only the selected FYI became a task");
    const r = await drawn(line), rest = (await Promise.all(fyis.filter((i) => ![one.key, line].includes(i.key)).map((i) => drawn(i.key)))).flat();
    ok(r.length === 1 && !!r[0].tid && rest.every((x) => x.y > r[0].y), `the line moved under Tasks: ${JSON.stringify(r)}`);
    ok(await page.evaluate((k) => /Moved to Tasks/.test(document.querySelector(`[data-tq-fyi-msg="${k}"]`)?.innerText || ""), line), "and its line on the card says so");
  }
  ok(!errors.length, `no page errors ${errors.join("; ")}`);
} finally { await h.close(); }
if (bad.length) { console.log(`${bad.length} BAD`); process.exitCode = 1; }
