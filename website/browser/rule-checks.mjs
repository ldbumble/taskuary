/* THE OWNER'S SCREEN RULES, CHECKED ON THE REAL PAGE (CI's `rule-checks` job). This file JUDGES NOTHING: the rules are the one table the walks'
   scorer reads too (evals/screenrules.py), the sampler and the probes are the ones the walk's camera uses (probes/*.js, put into the page as
   text). It plays the scenes - the demo world: invented people, recorded agents, no model - in a headless Chrome (harness.mjs) at each of
   WIDTHS, driving the page as he does, writes what the page recorded to a file and hands it to `python -m evals rules`, whose table and exit
   code are this run's.   node browser/rule-checks.mjs [rule id ...] [--out results.json] [--data scenes.json]
   A row that fails is a regression of something he ruled on: fix the product, never the row. */
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const WIDTHS = [[1400, 900], [1000, 800]];
const here = path.dirname(fileURLToPath(import.meta.url)), repo = path.resolve(here, "..", "..");
const probe = (name, ...arg) => readFileSync(path.join(here, "probes", `${name}.js`), "utf8") + (arg.length ? `(${JSON.stringify(arg[0])})` : "");

// ...the demo's one live scene: a thread whose agent works turn after turn, redraws its view and raises a card (demo._play_scene)
process.env.TASKUARY_DEMO_SCENE = "availability"; process.env.TASKUARY_DEMO_SCENE_PACE ||= "1.3";
const { startHarness } = await import("./harness.mjs");
const args = process.argv.slice(2), opt = (name) => (args.includes(name) ? args.splice(args.indexOf(name), 2)[1] : "");
const out = opt("--out"), data = opt("--data") || path.join(os.tmpdir(), `rule-checks-${process.pid}.json`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let h = await startHarness(), page = await h.newPage();
const runs = [];
await page.evaluateOnNewDocument(probe("sampler"));

const CHAT = (tid) => `[data-tq-task-page="${tid}"] .tq-aui-viewport [data-tq-item]`;
// ...until the page has painted nothing new for `ms`
const quiet = async (ms = 600, cap = 15000) => { for (let n = -1, at = Date.now(), t0 = at; Date.now() - t0 < cap; await sleep(100)) {
  const now = await page.evaluate(() => window.__tqChanged || 0); if (now !== n) { n = now; at = Date.now(); } else if (Date.now() - at >= ms) return; } };
// ...a click that lands: what React draws again between the look and the click is looked up again
const click = async (sel) => { for (let i = 0; i < 4; i++) { try { await page.click(sel); return true; } catch { await sleep(250); } } return false; };
// ...the runner's own moves are marked so (`cam`), as the walk's camera marks its own: the rows read his screen, not the way there
const cam = (on) => page.evaluate((on) => { window.__tqCam = on ? 1 : 0; }, on);
const newest = () => page.evaluate(() => window.__tqFrames.at(-1));
// the page loaded afresh; `home`: ...and where that brings back the task he was on, the Assistant's new chat - the home
const load = async () => { if (page.url().startsWith(h.ui)) { await page.evaluate(() => history.replaceState(null, "", "/")); await page.reload({ waitUntil: "domcontentloaded" }); } else await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await quiet(1000); };
// ...its New chat over: the box is shut while the server swaps the chat (AssistantView `resetting`), and words typed into it then go nowhere
const home = async () => { await load(); if (await page.$("[data-tq-task-page]")) {
  const swapped = page.waitForResponse((r) => /\/api\/assistant\/dock\/new$/.test(new URL(r.url()).pathname), { timeout: 60000 });
  await page.click("[data-tq-new-chat], [data-tq-new-chat-head]"); await page.waitForSelector("[data-tq-task-page]", { hidden: true });
  await swapped; await page.waitForSelector("textarea[disabled]", { hidden: true, timeout: 60000 }); await quiet(); } };
// a task opened by the runner, then left standing as his screen: one frame of it his, whatever the scene does next
const open = async (tid, wait = 8000) => { await cam(1); await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid); await page.waitForSelector(CHAT(tid), { timeout: wait }); await quiet();
  await cam(0); await page.waitForFunction((t) => { const f = window.__tqFrames.at(-1); return f && f.task === t && !f.cam; }, { timeout: 5000 }, tid).catch(() => {}); };
// ...a request held for `ms`, as a real server's answer takes: what the page draws meanwhile is what he would see
const hold = (path, ms) => { const on = (r) => (path.test(new URL(r.url()).pathname) && r.method() === "POST" ? setTimeout(() => page.fixtureRequestGuard(r), ms) : page.fixtureRequestGuard(r));
  page.removeAllListeners("request"); page.on("request", on); };

const SCENES = {
  // the app just started: what the page's first load selected (once: the demo's home is made afresh for a run, never relaunched)
  async home(ctx, run) {
    const first = !page.url().startsWith(h.ui);
    await load();
    ctx.tids = await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-tq-tid]")].map((r) => +r.getAttribute("data-tq-tid")))]);
    if (first) run.home = await page.evaluate(probe("home", null));
  },
  // the live scene: opened, it plays by itself until its card waits
  async live(ctx, run) {
    if (ctx.played.done) return; ctx.played.done = true;
    const tid = Math.max(...ctx.tids);
    await open(tid, 20000);
    const had = (await newest()).items.length;
    await page.waitForSelector(`[data-tq-task-page="${tid}"] [data-tq-act-state="waiting"]`, { timeout: 120000 }).catch(() => {}); await quiet(3000);
    run.played.turns = (await newest()).items.length - had;
  },
  // every task on the rail that has a chat, as it stands once opened - and what its chat offers a later scene
  async chats(ctx) {
    ctx.chats = [];
    for (const tid of ctx.tids) {
      try { await open(tid, 3000); } catch { continue; }
      ctx.chats.push({ tid, frame: await newest(), ...(await page.evaluate((tid) => { const p = document.querySelector(`[data-tq-task-page="${tid}"]`);
        return { report: !!p.querySelector('.tq-aui-viewport a[href^="#report="]'), card: !!p.querySelector(".tq-turn-frame"), box: !!p.querySelector("textarea"),
          sends: !!p.querySelector(':is([data-tq-review-kind="email"], [data-tq-review-kind="reply"])[data-tq-act-state="waiting"] [data-tq-press="approve"]') }; }, tid)) });
    }
  },
  // a card taller than the chat, scrolled to span the chat's top: where its head stands (at the widths where the demo has one so tall)
  async sticky(ctx, run) {
    const c = ctx.chats.find((c) => c.frame.cards.some((k) => k.tall)); if (!c) return;
    await open(c.tid); await cam(1);
    run.shots.push({ label: `task ${c.tid}`, cards: [{ sticky: await page.evaluate(probe("sticky", { sel: "[data-tq-review-card]" })) }] });
    await quiet(); await cam(0);
  },
  // from the home, his click on a rail row: the time to its chat, and every read of it the page made
  async open(ctx, run) {
    const tid = ctx.chats[0].tid;
    await home(); await cam(1);
    run.opens.push({ task: tid, ...(await page.evaluate(probe("open", tid))) });
    await quiet(); await cam(0);
  },
  // his line typed into the longest chat with no card waiting, its answer held a beat
  async line(ctx) {
    const c = ctx.chats.filter((c) => c.box && !c.frame.cards.some((k) => k.s === "waiting")).sort((a, b) => b.frame.boxes.length - a.frame.boxes.length)[0];
    await open(c.tid); hold(/\/assistant\/messages$/, 1200);
    await page.type(`[data-tq-task-page="${c.tid}"] textarea`, "Thank you"); await page.keyboard.press("Enter");
    await page.waitForResponse((r) => /\/assistant\/messages$/.test(new URL(r.url()).pathname)); await quiet(2000);
  },
  // Send on a letter's card, its answer held a beat
  async press(ctx) {
    const c = ctx.chats.find((c) => c.sends && !ctx.pressed.has(c.tid)); ctx.pressed.add(c.tid);
    await open(c.tid); hold(/\/api\/reviews?\/\d+\/(send|decide)$/, 800);
    await page.click(`[data-tq-task-page="${c.tid}"] [data-tq-act-state="waiting"] [data-tq-press="approve"]`);
    await page.waitForResponse((r) => /\/(send|decide)$/.test(new URL(r.url()).pathname)); await quiet(2500);
  },
  // a link to a task (the Assistant's answer on the home, from the demo's recording) and one to a report (a chat's), each clicked where it stands
  async links(ctx, run) {
    run.links = [];
    const ask = Object.keys(JSON.parse(await readFile(process.env.TASKUARY_DEMO_ANSWERS || new URL("demo_answers.json", import.meta.url), "utf8"))).find((k) => /^open TQ-\d+$/.test(k)), tid = +ask.slice(8);
    // ...from a New chat whose swap the server answers a beat late, as a busy runner's does (CI, 2026-12-11): the ask typed before it ends was lost
    hold(/\/api\/assistant\/dock\/new$/, 2000);
    await home();
    // ...its answer waited for, however long a busy runner's server takes (CI, 2026-12-13: fifteen seconds passed with none, the wait was let
    // go, and the scene went on to look for a link no answer had drawn yet) - and a link it never drew is said, never a silent "no link"
    await page.type("textarea", ask); await page.keyboard.press("Enter");
    await page.waitForSelector(`a[href="#task=${tid}"]`, { timeout: 60000 }); await quiet();
    // ...the Assistant's answer opens that task itself: the link is clicked from another task's page, where it still stands in the answer
    await open(ctx.chats.find((c) => c.tid !== tid).tid); await cam(1);
    let got = await page.evaluate(probe("links", { root: "body", href: `#task=${tid}` }));
    // ...a narrow window keeps the answer off another task's page: then the page loaded afresh, its chat read back - never home(), whose New chat
    // put the answer away before the look (CI, 2026-12-14)
    if (!got.length) { await load(); await page.waitForSelector(`a[href="#task=${tid}"]`, { timeout: 15000 }).catch(() => 0); await cam(1); got = await page.evaluate(probe("links", { root: "body", href: `#task=${tid}` })); }
    run.links.push(...got);
    const c = ctx.chats.find((c) => c.report);
    if (c) { await open(c.tid); await cam(1); run.links.push(...(await page.evaluate(probe("links", { max: 2 })))); }
    await cam(0);
  },
  // a chat with a card, drawn in each theme: the page's brightness, and a card's words against the card
  async themes(ctx, run) {
    const tid = ctx.chats.find((c) => c.card).tid; run.themes = {};
    for (const theme of ["dark", "light"]) {
      await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]); await home(); await open(tid);
      run.themes[theme] = await page.evaluate(probe("theme", tid));
    }
  },
};

// THE BROWSER BESIDE A CHAT (a real run, 2026-12-09: its view lay over the chat's side, the agent's words and its card cut off under it). The demo
// opens no browser, so this one scene is played in the fixture's own world, at each width: a chat's agent with a page open and a step on it
// handed to him - the view open beside the chat, his Hide, and its edge bringing it back. One run a width, judged by the same table.
const beside = async () => {
  await h.close(); h = await startHarness({ fresh: true }); page = await h.newPage(); await page.evaluateOnNewDocument(probe("sampler"));
  const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: JSON.stringify(body) }).then((r) => r.json());
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  const { taskId: tid } = await api("/api/fixture/page-step", { start: "Download the vendor invoice", what: "sign in to the vendor portal",
    line: "Get the November invoice from the vendor portal and tell me its total, with the date it is due and who signed it off." });
  for (const [w, hgt] of WIDTHS) {
    const run = { width: w, scene: "browser", frames: [], marks: [], opens: [], shots: [], played: {}, errors: {} };
    try {
      await cam(1).catch(() => {}); await page.setViewport({ width: w, height: hgt, deviceScaleFactor: 1 });
      await home(); await open(tid, 20000);
      await page.waitForSelector(`[data-tq-task-page="${tid}"] [data-tq-browser-layout="split"]`, { timeout: 15000 }); await quiet(1500);
      await click('[data-tq-browser-layout] button[title^="hide the browser"]'); await page.waitForSelector("[data-tq-browser-edge]", { timeout: 8000 }); await quiet(1500);
      await click("[data-tq-browser-edge]"); await page.waitForSelector('[data-tq-browser-layout="split"]', { timeout: 8000 }); await quiet(1500);
      run.played.views = (await page.evaluate(() => window.__tqFrames.filter((f) => !f.cam).length));
    } catch (e) { run.errors.browser = String(e.message || e).split("\n")[0]; }
    const [f, m] = await page.evaluate(() => [(window.__tqFrames || []).splice(0), (window.__tqMarks || []).splice(0)]).catch(() => [[], []]);
    run.frames.push(...f); run.marks.push(...m); runs.push(run);
  }
  await moves(api);
};

// NEXT AND BACK ON A LONG TASK (his live app, 2026-12-15: Next onto a long chat held the page for seconds - the whole chat sized and measured in
// one go; after the fix, 2026-12-18, the longest the page stood still was a tenth of a second on a task of 210 messages). In the fixture's
// world too: a task of LONG rows (/api/fixture/long-chat - his lines, three people's mail, the agent's words and commands, tables and cards)
// beside two short ones, opened from its rail row, then Next and Back pressed as his mouse presses them, ROUNDS times: each press's longest
// stretch the page could not answer (the browser's own long tasks, from the press until the page stands quiet). One run, judged by the same
// table - the runner's own frames are not his screen's, and none are kept.
const LONG = 220, ROUNDS = 5;
const moves = async (api) => {
  const run = { width: WIDTHS[0][0], scene: "moves", frames: [], marks: [], opens: [], shots: [], played: {}, errors: {} };
  const AT = () => (document.querySelector("[data-tq-task-page]")?.getAttribute("data-tq-task-page") || document.querySelector("[data-tq-canvas-item]")?.getAttribute("data-tq-canvas-item") || "");
  try {
    const mk = (start, line) => api("/api/fixture/chat-step", { start, line });
    await mk("Book the offsite bus", "Book the bus for the March offsite.");
    const long = (await api("/api/fixture/long-chat", { rows: LONG, title: "Posts for the quarter" })).taskId;
    await mk("Order the name badges", "Order forty name badges for the offsite.");
    await cam(1).catch(() => {}); await page.setViewport({ width: WIDTHS[0][0], height: WIDTHS[0][1], deviceScaleFactor: 1 });
    await home(); await cam(1);
    await page.click(`[data-tq-tid="${long}"]`); await page.waitForSelector(CHAT(long), { timeout: 30000 }); await quiet(1500);
    await page.evaluate(() => { window.__tqLong = []; new PerformanceObserver((l) => l.getEntries().forEach((e) => window.__tqLong.push([e.startTime, e.duration]))).observe({ type: "longtask" }); });
    const presses = [];
    const press = async (name, sel) => {
      await page.waitForSelector(sel, { visible: true, timeout: 8000 });
      const from = await page.evaluate(AT), t0 = await page.evaluate(() => performance.now());
      await page.click(sel);
      await page.waitForFunction(`(${AT})() !== ${JSON.stringify(from)}`, { timeout: 15000 }); await quiet(800);
      presses.push({ press: name, from, to: await page.evaluate(AT), blocked: await page.evaluate((t0) => Math.round(Math.max(0, ...window.__tqLong.filter(([s]) => s >= t0).map(([, d]) => d))), t0) });
    };
    for (let i = 0; i < ROUNDS; i++) { await press("next", ".tq-rail-walk [data-tq-next]"); await press("back", ".tq-rail-walk [data-tq-walk-back]"); }
    // ...`rows`: what the task holds, as it was made; `drawn`: the rows on the page at the end (the steps of one turn are one row, and a long
    // chat draws its newest stretch)
    run.moves = { task: String(long), presses, rows: LONG, drawn: await page.evaluate((t) => document.querySelectorAll(`[data-tq-task-page="${t}"] .tq-aui-viewport [data-tq-item]`).length, long) };
  } catch (e) { run.errors.moves = String(e.message || e).split("\n")[0]; }
  await page.evaluate(() => { (window.__tqFrames || []).splice(0); (window.__tqMarks || []).splice(0); }).catch(() => {});
  runs.push(run);
};

let code = 1;
try {
  const shared = { pressed: new Set(), played: {} };
  for (const [w, hgt] of WIDTHS) {
    // ...the window changes its width under whatever stood in it: the runner's move, never his screen's (the scenes begin with a fresh load)
    await cam(1).catch(() => {}); await page.setViewport({ width: w, height: hgt, deviceScaleFactor: 1 });
    const ctx = { ...shared }, run = { width: w, frames: [], marks: [], opens: [], shots: [], played: {}, errors: {} };
    // ...what the page wrote, taken after every scene: a reload starts the page's own lists again
    const take = async () => { const [f, m] = await page.evaluate(() => [(window.__tqFrames || []).splice(0), (window.__tqMarks || []).splice(0)]).catch(() => [[], []]); run.frames.push(...f); run.marks.push(...m); };
    for (const [name, scene] of Object.entries(SCENES)) {
      try { await scene(ctx, run); } catch (e) { run.errors[name] = String(e.message || e).split("\n")[0]; }
      await take();
      page.removeAllListeners("request"); page.on("request", page.fixtureRequestGuard);
    }
    runs.push(run);
  }
  await beside();
  await writeFile(data, JSON.stringify({ runs }));
  const judged = spawnSync(process.env.TASKUARY_TEST_PYTHON || (process.platform === "win32" ? "python" : "python3"),
    ["-m", "evals", "rules", data, ...(out ? ["--out", path.resolve(out)] : []), ...args], { cwd: repo, stdio: "inherit" });
  code = judged.status ?? 1;
} finally {
  await h.close();
}
process.exit(code);
