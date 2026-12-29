// A MADE-UP LONG DAY WALKED IN METACHAT, IN CHROME, AND RECORDED (not a test: nothing here runs in CI). node browser/metachat-day.mjs <out folder>
// The table suite's own world (tests/walkworld.py) with 200 open tasks and 150 notices more, in a disposable home, and a stand-in for the model that picks. One start, what he is told, the list
// of old tasks changed and left for a card, two tabs, the server restarted, the model down, the model slow, news while he stays on one thing, and what is older. Each is recorded to watch.
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
process.env.TASKUARY_FIXTURE_DAY = "1";
if (process.platform === "win32") { process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1"; if (existsSync(CHROME)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= CHROME; }
const { startHarness } = await import("./harness.mjs"), { record } = await import("./recorder.mjs");
const OUT = path.resolve(process.argv[2] || "metachat-day-out"), said = [], errors = [], sleep = (ms) => new Promise((r) => setTimeout(r, ms)), t0 = Date.now();
const say = (k, v) => { said.push(`${((Date.now() - t0) / 1000).toFixed(0)}s ${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`); console.log(said.at(-1)); };
await mkdir(OUT, { recursive: true });
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: body && JSON.stringify(body) }).then((r) => r.json());
const now = async () => { const r = await api("/api/metachat"); return { ...r.walk, row: r.talk.find((x) => x.id === r.walk.focus), talk: r.talk, waits: r.decisions }; };
const name = (r) => (!r ? "nothing" : r.sweep ? `a list of ${r.sweep.length}` : r.d ? `${r.d.kind} ${r.d.title}` : `${r.item.kind} ${r.item.title}`);
const tab = async () => { const p = await h.newPage(); p.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300))); await p.setViewport({ width: 1440, height: 900 });
  await p.goto(`${h.ui}#metachat`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("[data-tq-meta-words]", { timeout: 60000 }); await sleep(1500); return p; };
const screen = (p) => p.evaluate(() => { const room = document.querySelector("[data-tq-meta-history]"), l = room.getBoundingClientRect(), s = document.querySelector("[data-tq-meta-move]")?.closest("section"), at = (e) => { const r = e?.getBoundingClientRect(); return r ? [Math.round(r.top - l.top), Math.round(r.bottom - l.top)] : null; };
  return { room: Math.round(l.height), top: Math.round(room.scrollTop), told: at([...document.querySelectorAll("[data-tq-meta-news]")].at(-1)), table: at(s), linesDrawn: document.querySelectorAll("[data-tq-meta-line-of]").length, working: !!document.querySelector(".tq-aui-thinking") }; });
const read = async () => (await now()).talk.filter((r) => r.news).map((r) => `${r.came?.keys?.length || 0} of ${r.news.length}`);
const words = (p) => p.evaluate(() => [...document.querySelectorAll("[data-tq-meta-old] select")].map((x) => x.value));
let n = 0; const shot = (p, k) => p.screenshot({ path: path.join(OUT, `${String(n++).padStart(2, "0")}-${k}.png`), captureBeyondViewport: false });
const until = async (f, ms = 40000) => { const t = Date.now(); while (Date.now() - t < ms) { if (await f().catch(() => false)) return Date.now() - t; await sleep(150); } return null; };
const click = async (p, sel) => { await p.bringToFront(); await p.waitForSelector(sel, { timeout: 20000 }); await p.click(sel, { delay: 70 }); };
const calm = (p) => until(() => p.evaluate(() => { const m = document.querySelector("[data-tq-meta-move]"); return !!m && !m.disabled && !document.querySelector(".tq-aui-thinking"); }));
// ...a button just drawn under a still pointer takes no press for a moment (secondClick.js), so he waits as a person does
const move = async (p) => { await p.bringToFront(); await calm(p); await sleep(1300); const was = (await now()).focus; await click(p, "[data-tq-meta-move]"); const ms = await until(async () => (await now()).focus !== was); return [name((await now()).row), `${ms} ms`]; };
const scene = async (p, k, f) => { await p.bringToFront(); const rec = await record(p, path.join(OUT, k), { fps: 8, secs: 90 }); try { await f(rec); await sleep(1200); } finally { await rec.stop({ sheet: 12 }); } await shot(p, k); };

try {
  await api("/api/fixture/day/world", {}); await api("/api/fixture/day/tasks", { n: 200 }); await api("/api/fixture/day/notices", { subjects: Array.from({ length: 150 }, (_, i) => `Building note ${i + 1}`) }); await api("/api/fixture/day/model", { model: "on" });
  let a = await tab(), b = await tab();
  await scene(a, "start", async () => { say("opened: on the table", name((await now()).row)); await click(a, "[data-tq-meta-begin]"); say("the first thing came in ms", await until(() => a.$("[data-tq-meta-move]"))); await sleep(2500); say("on his screen", await screen(a)); say("read, before he opened a heading", await read()); });
  await scene(a, "reading", async () => { await click(a, '[data-tq-meta-under-of="FYI"]'); await sleep(1500); say("read, with FYI opened", await read());
    for (let i = 0; i < 4; i++) { await a.mouse.move(700, 400); await a.mouse.wheel({ deltaY: 500 }); await sleep(1000); } await sleep(1500); say("read, after he scrolled", await read()); });
  for (let i = 0; i < 12 && !(await now()).row?.sweep; i++) say("move on", await move(a));
  await scene(a, "list", async () => { say("the list", await words(a)); await a.select("[data-tq-meta-old] select", "wanted"); await sleep(1500); await b.bringToFront(); await sleep(1500); say("the second tab has his choice", [await words(b), (await words(a))]); await a.bringToFront();
    await click(a, "[data-tq-meta-line] [data-tq-meta-show]"); await until(async () => !!(await now()).row?.d); await sleep(1500); say("over it", [name((await now()).row), await screen(a)]);
    await click(a, "[data-tq-meta-move]"); await until(async () => !!(await now()).row?.sweep); await sleep(1500); say("back on the list, his choices", [await words(a), await screen(a)]); });
  const f = (await now()).focus; await h.restart(); await sleep(7000); await api("/api/fixture/day/model", { model: "on", swept: true }); say("restarted: the same list, his choices", [(await now()).focus === f, await words(a)]);
  await a.reload({ waitUntil: "domcontentloaded" }); await a.waitForSelector("[data-tq-meta-old]", { timeout: 40000 }); await sleep(1500); say("page opened anew, his choices", await words(a)); await shot(a, "anew");
  await scene(a, "approve", async () => { await click(a, "[data-tq-meta-settle]"); say("settled in ms", await until(async () => (await now()).focus !== f)); await sleep(2000); const r = (await now()).talk.find((x) => x.id === f); say("what came of each", Object.values(r.came.each).map((x) => x.did)); say("next", [name((await now()).row), (await now()).row?.why]); });
  await api("/api/fixture/day/model", { model: "down" }); await scene(a, "model-down", async () => { for (let i = 0; i < 3; i++) { say("model down, move on", await move(a)); await sleep(1200); } });
  await api("/api/fixture/day/model", { model: "slow" }); await scene(a, "model-slow", async () => { const m = move(a); await sleep(4000); say("4 s into a slow pick", await screen(a)); await a.type("[data-tq-meta-words]", "Is the lift fixed?"); say("he can type meanwhile", await a.$eval("[data-tq-meta-words]", (e) => e.value)); await a.$eval("[data-tq-meta-words]", (e) => { e.select(); }); await a.keyboard.press("Backspace"); say("slow, move on", await m); });
  await api("/api/fixture/day/model", { model: "on" }); await scene(a, "news-while-he-stays", async () => { const was = [(await now()).focus, await screen(a)]; await api("/api/fixture/day/notices", { subjects: ["The gate code changed", "The canteen is shut today"] });
    await sleep(3000); say("told in ms, once he paused", await until(async () => (await read()).at(-1)?.endsWith("of 2"), 30000)); await sleep(2500); const s = await screen(a); say("nothing moved under him", [(await now()).focus === was[0], was[1].top === s.top, was[1].table?.[0] === s.table?.[0], s]); say("read", await read()); await shot(a, "news-below"); if (await a.$("[data-tq-meta-below]")) { await click(a, "[data-tq-meta-below]"); await sleep(1800); } say("read, once he looked", await read()); });
  say("both tabs on the same thing", [(await screen(b)).table !== null, name((await now()).row)]);
  let t = Date.now(); const lap = (k) => { say(`phone, ${k} ms`, Date.now() - t); t = Date.now(); };
  await a.bringToFront(); await a.setViewport({ width: 430, height: 860 }); lap("width"); await a.evaluate(() => 1); lap("drawn"); await sleep(1200); await shot(a, "phone"); lap("shot"); say("wider than the phone's screen", await a.evaluate(() => document.documentElement.scrollWidth > innerWidth));
} catch (e) { say("server", h.log().slice(-1500)); say("STOPPED", String(e.stack || e).slice(0, 900)); }
say("page errors", errors); await writeFile(path.join(OUT, "README.txt"), said.join("\n")); await h.close();
