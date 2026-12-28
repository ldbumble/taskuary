// A MADE-UP DAY WALKED IN METACHAT, IN CHROME (not a test: nothing here runs in CI). node browser/metachat-day.mjs <out folder>
// The table suite's own world (tests/walkworld.py) in a disposable home with no AI connected: one start, then a thing at a time to the end. On the way: mail landing as he moves on, a
// finished task opened again before he moves on from it, a second tab on the same table, and the server restarted. What each step found is printed and kept in README.txt.
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
process.env.TASKUARY_FIXTURE_DAY = "1";
if (process.platform === "win32") { process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1"; if (existsSync(CHROME)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= CHROME; }
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2] || "metachat-day-out"), said = [], errors = [], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const say = (k, v) => { said.push(`${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`); console.log(said.at(-1)); };
await mkdir(OUT, { recursive: true });
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: body && JSON.stringify(body) }).then((r) => r.json());
const now = async () => { const r = await api("/api/metachat"); return { ...r.walk, row: r.talk.find((x) => x.id === r.walk.focus), talk: r.talk }; };
const name = (r) => (r?.d ? `${r.d.kind} ${r.d.title}` : r ? `${r.item.kind} ${r.item.title}` : "nothing");
const tab = async () => { const p = await h.newPage(); p.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300))); await p.setViewport({ width: 1440, height: 900 });
  await p.goto(`${h.ui}#metachat`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("[data-tq-meta-words]", { timeout: 60000 }); await sleep(1500); return p; };
const table = (p) => p.evaluate(() => { const m = document.querySelector("[data-tq-meta-move]"), s = m?.closest("section"), l = document.querySelector("[data-tq-meta-history]")?.getBoundingClientRect(), r = s?.getBoundingClientRect();
  return s ? { on: s.getAttribute("data-tq-meta-item") || s.getAttribute("data-tq-meta-decision"), tall: Math.round(r.height), headInView: r.top >= l.top - 2 && r.top < l.bottom, words: s.innerText.replace(/\s+/g, " ").slice(0, 110) } : null; });
let n = 0; const shot = (p, k) => p.screenshot({ path: path.join(OUT, `${String(n++).padStart(2, "0")}-${k}.png`), captureBeyondViewport: false });
const press = async (p) => { const was = (await now()).focus; await p.bringToFront(); await p.click("[data-tq-meta-move]", { delay: 70 });   // ...held as long as a finger does: a press of no length is one Chrome sometimes drops
  for (let i = 0; i < 60 && (await now()).focus === was; i++) await sleep(100); if ((await now()).focus === was) say("its press", await p.evaluate(() => { const m = document.querySelector("[data-tq-meta-move]"); return [m?.disabled, m?.innerText, document.querySelector("[data-tq-meta-stuck]")?.innerText || ""]; })); await sleep(900); return (await now()).talk.find((x) => x.id === was)?.came; };

try {
  await api("/api/fixture/day/world", {}); const a = await tab(), b = await tab(); await a.bringToFront();
  say("opened: on the table", name((await now()).row)); await shot(a, "opened"); await a.click("[data-tq-meta-begin]"); await a.waitForSelector("[data-tq-meta-move]", { timeout: 20000 }).catch(() => {}); await sleep(1500);
  say("begun", await a.evaluate(() => [document.querySelector("[data-tq-meta-stuck]")?.innerText || "", document.querySelector("[data-tq-meta-begin]")?.innerText || ""]));
  const seen = []; let landed, again, restarted;
  for (let i = 0; i < 45; i++) {
    const w = await now(); if (!w.focus) break;
    const t = await table(a), kind = w.row.d ? "decision" : w.row.item.kind; if (!seen.some((x) => x.kind === kind)) await shot(a, kind); seen.push({ kind, key: t?.on });
    if (!t || t.tall < 40 || !t.headInView) say("LOOK", [name(w.row), t]);
    if (i === 1) { await b.bringToFront(); await sleep(800); say("the second tab is on the same thing", (await table(b))?.on === t.on); await a.bringToFront(); }
    if (i === 2 && !landed) { landed = true; const [, came] = await Promise.all([api("/api/fixture/day/arrive", { sym: "T9" }), press(a)]); say("mail landed as he moved on", came); continue; }
    if (i === 4 && !restarted) { restarted = true; await h.restart(); await sleep(6000); say("restarted: the same thing on the table", [(await now()).focus === w.focus, (await table(a))?.on === t.on]); }
    if (kind === "agentdone" && !again) { again = true; const op = await api("/api/operations", { kind: "task.reopen", target: w.row.item.tid }); say("reopened", (await api(`/api/operations/${op.id}/execute`, { version: op.version })).status || op); say("opened again before he moved on", await press(a)); const x = await now(); say("...and it is on the table as it is now", [name(x.row), x.row?.note]); await shot(a, "opened-again"); continue; }
    const came = await press(a); say(`${i} ${name(w.row)}`, came || "NOT MOVED");
  }
  await sleep(1500); say("at the end", await a.evaluate(() => [document.querySelector("[data-tq-meta-end]")?.innerText || "", document.querySelector("[data-tq-meta-line]")?.innerText.replace(/\s+/g, " ") || "", !!document.querySelector("[data-tq-meta-begin]")])); await shot(a, "end");
  say("kinds brought up", [...new Set(seen.map((x) => x.kind))]); say("what his moving on closed, with no AI", (await now()).talk.filter((r) => r.came?.did === "closed").length);
  await a.click("[data-tq-meta-reopen]").then(() => sleep(1500), () => say("no Reopen to press", "")); say("Reopen", await a.evaluate(() => [...document.querySelectorAll("[data-tq-meta-came]")].map((e) => e.innerText).filter((x) => /It is back/.test(x)).length));
  await a.setViewport({ width: 430, height: 860 }); await sleep(800); await shot(a, "phone"); say("wider than the phone's screen", await a.evaluate(() => document.documentElement.scrollWidth > innerWidth));
} catch (e) { say("server", h.log().slice(-1500)); say("STOPPED", String(e.stack || e).slice(0, 900)); }
say("page errors", errors); await writeFile(path.join(OUT, "README.txt"), said.join("\n")); await h.close();
