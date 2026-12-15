/* THE REAL-AI WALK (the owner, 2026-12-08: "do another walk with real ai and real setup on real tasks and check every word"): his own tasks on a
   copy of his home WITH his sign-ins, the app in capture mode (taskuary/capture.py: every write caught and logged, never sent), real agents on
   an agent home of their own that carries Taskuary's tools alone. Played as he would: each task opened, "Continue" or a plain answer typed, every
   card that waits pressed once - and pressed again, to prove a second press does nothing - until a turn ends with nothing waiting or --rounds
   pass. Everything the page draws is sampled while it happens (words drawn under a waiting card, a card's size and fit), recorded on video
   (recorder.mjs), and written for tools/real_walk.py to judge. Started by tools/real_walk.py, which makes the copies and deletes them after.
     node browser/real-walk.mjs --home <copy> --agent <agent copy> --tasks tasks.json ([{id, say}]) --out <dir> --log capture.jsonl [--rounds 3] [--probe] [--pick connector:N|cli:claude --model M] [--python <exe>: keep the store at each turn's end, for the press round] */
import { mkdir, readFile, readdir, stat, writeFile } from "node:fs/promises";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { record } from "./recorder.mjs";
import { mismatch } from "./replay-approval.mjs";
import { AT_WORK, keeper, mcpTools, outside as outsideOf } from "./walk-record.mjs";

process.env.TASKUARY_SHOW_SCROLLBARS = "1";
const { startHarness } = await import("./harness.mjs");
const here = path.dirname(fileURLToPath(import.meta.url)), probe = (name, arg) => readFileSync(path.join(here, "probes", `${name}.js`), "utf8") + `(${JSON.stringify(arg ?? {})})`;
const args = process.argv.slice(2), opt = (k, d = "") => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const home = path.resolve(opt("--home")), agentHome = path.resolve(opt("--agent")), out = path.resolve(opt("--out")), log = path.resolve(opt("--log"));
const tasks = JSON.parse(await readFile(opt("--tasks"), "utf8")), ROUNDS = +opt("--rounds", "3"), TURN_MS = +opt("--turn-secs", "2400") * 1000;
const shots = path.join(out, "screens"); await mkdir(shots, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), now = () => Date.now() / 1000;
const t0 = now();

const h = await startHarness({ capture: home, agentHome, captureLog: log });
const page = await h.newPage(); await page.setViewport({ width: 1400, height: 900, deviceScaleFactor: 1 });
// ...NOTHING WAITS SILENTLY (2026-12-09: a replay sat 40 minutes in one settle and its stale server.log was read as a hung server): every
// call into the page is cut at 30 s, every step is logged with its time, and a replay with no step for WATCH_S is ended with where it stood
const cut = (p, ms, what) => Promise.race([p, sleep(ms).then(() => { throw new Error(`${what}: no answer in ${ms / 1000} s`); })]);
for (const k of ["evaluate", "screenshot", "$", "$$", "reload"]) { const f = page[k].bind(page); page[k] = (...a) => cut(f(...a), 30000, `page.${k}`); }
for (const k of ["type", "press", "sendCharacter"]) { const f = page.keyboard[k].bind(page.keyboard); page.keyboard[k] = (...a) => cut(f(...a), 120000, `keyboard.${k}`); }
const WATCH_S = +opt("--watch-secs", "480"), last = { what: "start", at: Date.now() };
const step = (what) => { Object.assign(last, { what, at: Date.now() }); console.log(`${new Date().toISOString().slice(11, 19)} ${what}`); };
// ...SPEED (the owner, 2026-12-08: "including browsers and speed"): every load and open timed as he waits for it - until the page holds what it
// opened and its reads are back; over 1 s is a finding
// ...`drawn_ms` when it is on screen, `ms` once its reads are back too, `slow` the reads it waited longest on (what to fix)
const speed = [], inflight = new Map(), done = [], isApi = (r) => /\/api\//.test(r.url()) && !/\/api\/(events|stream)/.test(r.url());
page.on("request", (r) => isApi(r) && inflight.set(r, Date.now()));
for (const e of ["requestfinished", "requestfailed"]) page.on(e, (r) => { if (inflight.has(r)) done.push({ url: r.url().replace(/^https?:\/\/[^/]+/, "").slice(0, 120), at: inflight.get(r), ms: Date.now() - inflight.get(r) }); inflight.delete(r); });
const drawnBy = async (t, ready, max = 20000) => { const end = t + max; let drawn = null, ms = null;
  while (Date.now() < end) { if (drawn === null && await page.evaluate(ready).catch(() => false)) drawn = Date.now() - t;
    if (drawn !== null && !inflight.size) { ms = Date.now() - t; break; } await sleep(40); }
  const slow = [...done.filter((x) => x.at >= t - 50), ...[...inflight].map(([r, at]) => ({ url: r.url().replace(/^https?:\/\/[^/]+/, "").slice(0, 120), at, ms: Date.now() - at, open: true }))]
    .sort((a, b) => b.ms - a.ms).slice(0, 4).map(({ at, ...x }) => x);
  return { drawn_ms: drawn, ms, slow }; };
let t_ = Date.now();
await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid], [data-tq-task-page], textarea", { timeout: 60000 }).catch(() => {});
speed.push({ what: "app load", at: now(), ...await drawnBy(t_, () => !!document.querySelector("[data-tq-tid], [data-tq-task-page]")) });
for (const [what, hash] of [["settings", "#settings"], ["connections", "#connections"], ["about you", "#about"], ["reports", "#report=workflows"]]) {
  t_ = Date.now(); await page.evaluate((x) => { location.hash = x; }, hash); await sleep(30);
  speed.push({ what, at: now(), ...await drawnBy(t_, () => document.body.innerText.length > 200) });
}
// ...every read of the server is cut at 60 s: a server that stopped answering (2026-12-09: silent from 14:37:50 to the ceiling) is the finding,
// never a replay that waits on it for twenty minutes
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body), signal: AbortSignal.timeout(60000) }).then((r) => r.json()).catch((e) => ({ error: String(e), timeout: /abort|timeout/i.test(String(e)) }));
const console_ = []; page.on("pageerror", (e) => console_.push({ at: now(), said: `threw: ${String(e.message || e).slice(0, 300)}` }));

// ── what the page shows of a task, read in the page ─────────────────────────────────────────────────────────────────────────────────────
const PAGE = (tid) => `[data-tq-task-page="${tid}"]`;
const look = (tid) => page.evaluate(([sel, AT_WORK]) => {
  const P = document.querySelector(sel), vp = P?.querySelector(".tq-aui-viewport");
  if (!vp) return { drawn: false };
  const top = (c) => !c.parentElement.closest("[data-tq-act-state]") && !c.closest("[inert]");
  // ...a held-steps card names only how many steps it holds: keyed by its place among them, or every one-step card is the same card
  const held = [...P.querySelectorAll("[data-tq-held-steps]")];
  const key = (c) => c.getAttribute("data-tq-review-card") || c.getAttribute("data-tq-passed") || (c.hasAttribute("data-tq-held-steps") ? `held${held.indexOf(c)}` : "") || (c.hasAttribute("data-tq-landing") ? "landing" : "?");
  const cards = [...vp.querySelectorAll("[data-tq-act-state]")].filter(top).map((c) => { const b = c.getBoundingClientRect();
    const pane = c.querySelector("[data-tq-line-pane]:not([inert])") || c;
    return { key: key(c), kind: c.getAttribute("data-tq-review-kind") || "", state: c.getAttribute("data-tq-act-state"), w: Math.round(b.width), h: Math.round(b.height),
             buttons: [...pane.querySelectorAll("[data-tq-press], [data-tq-held-approve], [data-tq-held-dismiss]")].filter((x) => x.getBoundingClientRect().width > 0 || x.style.display !== "none")
               .map((x) => ({ id: x.getAttribute("data-tq-press") || (x.hasAttribute("data-tq-held-approve") ? "approve" : "reject"), text: x.innerText.trim(), off: !!x.disabled })),
             text: c.innerText.slice(0, 400) }; });
  const vw = vp.getBoundingClientRect().width;
  // ...WHAT IS DRAWN AFTER A CARD THAT WAITS (locked rules 3 and 10): every word below it that is not his own line
  const waiting = [...vp.querySelectorAll('[data-tq-act-state="waiting"]')].filter(top);
  let below = "";
  if (waiting.length) {
    const c = waiting[0], w = document.createTreeWalker(vp, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (!n.textContent.trim() || c.contains(n) || !(c.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
      const el = n.parentElement; if (el.closest(".tq-aui-user") || el.closest("[data-tq-act-state]") || !el.getClientRects().length) continue;
      below += n.textContent.trim() + " "; if (below.length > 400) break;
    }
  }
  const items = [...vp.querySelectorAll("[data-tq-item]")].filter((x) => !x.parentElement.closest("[data-tq-item]")).map((x) => ({ id: x.getAttribute("data-tq-item"),
    kind: x.classList.contains("tq-aui-user") ? "his" : x.hasAttribute("data-tq-row-cards") ? "card" : x.classList.contains("tq-aui-agent") ? "agent" : x.classList.contains("tq-aui-press") ? "press" : "other",
    cards: [...x.querySelectorAll("[data-tq-act-state]")].filter(top).map(key), text: x.innerText.replace(/\s+/g, " ").slice(0, 300) }));
  return { drawn: true, busy: !!P.querySelector(AT_WORK), vw: Math.round(vw), cards, waiting: waiting.map(key), below: below.trim(), items,
           input: !!P.querySelector(".tq-aui-input, textarea.tq-aui-input") };
}, [PAGE(tid), AT_WORK]);

const drawnIn = (tid) => new Function(`return !!document.querySelector('${PAGE(tid)} .tq-aui-viewport [data-tq-item]')`);
const open = async (tid, what = "task open") => { const t = Date.now();
  await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid);
  const got = await drawnBy(t, drawnIn(tid)), s = Date.now();
  // ...the server's own share: the one read an open is (/api/tasks/<id>/open), asked again alone
  const server_ms = await fetch(`${h.fixtureApi}/api/tasks/${tid}/open`, { headers: { "X-Taskuary-Token": h.token } }).then(() => Date.now() - s).catch(() => null);
  speed.push({ what, task: tid, at: t / 1000, ...got, server_ms });
  try { await page.waitForSelector(`${PAGE(tid)} .tq-aui-viewport`, { timeout: 20000 }); } catch {} await sleep(2500); };
// ...OPENED AS HE OPENS IT (the owner: "clicking a task on the rail must draw it instantly"): its row on the rail clicked, timed click-to-drawn as
// "rail open"; a task with no row there is opened by its address, and that it had none is said
const ROW = (tid) => `[data-tq-rail] .tq-pile-row[data-tq-tid="${tid}"] .card`;
async function railOpen(tid, e) {
  const row = await page.$(ROW(tid));
  if (!row) { e.diverged.push({ at: now(), said: `task ${tid} had no row on the rail to click: opened by its address` }); return open(tid, "task open (no rail row)"); }
  await row.evaluate((r) => r.scrollIntoView({ block: "center" })); await sleep(300);
  // ...a row the rail drew again after the scroll is a new element: a click on the old one goes nowhere - said, so a lost click is the rail's
  if (!(await row.evaluate((r) => r.isConnected))) e.diverged.push({ at: now(), said: `task ${tid}'s rail row was drawn again under the click (its element replaced within 300 ms of a scroll)` });
  const t = Date.now();
  await cut(page.click(ROW(tid), { timeout: 15000 }), 30000, "rail click").catch((x) => e.diverged.push({ at: now(), said: `rail click on ${tid} failed: ${String(x.message || x).slice(0, 200)}` }));
  speed.push({ what: "rail open", task: tid, at: t / 1000, ...await drawnBy(t, drawnIn(tid)) });
  try { await page.waitForSelector(`${PAGE(tid)} .tq-aui-viewport`, { timeout: 20000 }); } catch {} await sleep(1500); }
let nshot = 0;
const shoot = async (tid, label) => { const f = `t${tid}-${String(++nshot).padStart(3, "0")}-${label.replace(/[^\w-]+/g, "_").slice(0, 30)}.png`;
  await page.screenshot({ path: path.join(shots, f) }).catch(() => {}); return f; };
const fit = (tid) => page.evaluate(probe("fit", { root: `${PAGE(tid)} .tq-aui-viewport` })).catch((e) => [{ kind: "audit-error", said: String(e.message).slice(0, 200) }]);

async function type(tid, words) {
  const box = await page.$(`${PAGE(tid)} .tq-aui-input`) || await page.$(`${PAGE(tid)} textarea`);
  if (!box) return false;
  // ...focused, never clicked: a toast over the box (a meeting about to start) takes a click and the words go nowhere
  const mine = () => page.evaluate((sel) => document.querySelectorAll(`${sel} .tq-aui-user`).length, PAGE(tid));
  const n = await mine(); await box.evaluate((b) => { b.scrollIntoView({ block: "center" }); b.focus(); });
  await page.keyboard.type(words);
  if (!(await box.evaluate((b) => b.value ?? b.innerText ?? "")).includes(words.slice(0, 20))) return "the words did not reach the box";
  await page.keyboard.press("Enter");
  for (let i = 0; i < 30; i++) { if ((await mine()) > n) return true; await sleep(500); }
  return "his line was not drawn 15 s after Enter";
}
const NOT = /dismiss|reject|cancel|edit|later|skip|back|remove|copy|open|more|stop|undo|not|^no$|deny|decline|connect/i;
// ...`again`: the second press, which proves a press that went does nothing twice - a card whose press FAILED says why and lights its way past it
// (locked rule 2: Try again, Send again): that is not a second press of what went, so it is recorded and left unpressed
// ...A NATIVE DIALOG A PRESS OPENS is answered yes (it is the press he made) and kept as a finding: an evaluate under an open dialog never
// returns (2026-12-09: a core run sat 19 minutes on one press), so every press is also cut at 30 s
const dialogs = []; page.on("dialog", async (d) => { dialogs.push({ at: now(), type: d.type(), said: d.message().slice(0, 300) }); await d.accept().catch(() => {}); });
const press = (...a) => Promise.race([press_(...a), sleep(30000).then(() => ({ found: true, off: false, timeout: true }))]);
const press_ = (tid, k, id, again = false) => page.evaluate((sel, k, id, again) => {
  const held = [...document.querySelectorAll(`${sel} [data-tq-held-steps]`)];
  const c = [...document.querySelectorAll(`${sel} [data-tq-act-state]`)].find((c) => (c.getAttribute("data-tq-review-card") || c.getAttribute("data-tq-passed") || (c.hasAttribute("data-tq-held-steps") ? `held${held.indexOf(c)}` : "") || (c.hasAttribute("data-tq-landing") ? "landing" : "?")) === k);
  const pane = c?.querySelector("[data-tq-line-pane]:not([inert])") || c, b = pane && [...pane.querySelectorAll(`[data-tq-press="${id}"], [data-tq-held-${id === "reject" ? "dismiss" : id}]`)].pop();
  if (!b) return { found: false }; if (b.disabled) return { found: true, off: true };
  const failed = again && pane.querySelector("[data-tq-review-failed]");
  if (failed) return { found: true, off: false, failed: failed.innerText.trim().slice(0, 300) };
  b.scrollIntoView({ block: "center" }); b.click(); return { found: true, off: false, clicked: true };
}, PAGE(tid), k, id, again);
async function answerQuestions(tid, k, his = "") {
  // ...one answer per question: its first choice where it offers some, else one plain line - his own answer, in a replay, where he gave one
  const n = his ? 0 : await page.evaluate((sel, k) => { const c = document.querySelector(`${sel} [data-tq-review-card="${k}"]`); let n = 0;
    for (const q of c?.querySelectorAll("[data-tq-ask]") || []) { const ch = q.querySelector("[data-tq-ask-choice]"); if (ch) { ch.click(); n++; } }
    return n; }, PAGE(tid), k);
  const lines = await page.$$(`${PAGE(tid)} [data-tq-review-card="${k}"] [data-tq-ask-line]`);
  for (const l of lines) { const empty = await l.evaluate((e) => !(e.value || e.innerText || "").trim()); if (empty) { await l.evaluate((e) => e.focus()); await page.keyboard.sendCharacter(his || "Go with what you think is best."); his = ""; } }
  return n + lines.length;
}

// ── the agents' own logs: any tool of theirs outside Taskuary's, or a shell line that would reach out by itself ────────────────────────────
const OUTWARD = /(curl(\.exe)?\b[^"\n]{0,200}(-X\s*(POST|PUT|PATCH|DELETE)|--data|\s-d\s|\s-F\s|--upload-file|\s-T\s))|Invoke-(WebRequest|RestMethod)[^"\n]{0,200}-Method\s+(Post|Put|Patch|Delete)|\b(scp|sftp|winrs)\b\s|\bssh\s+\S+@|Invoke-Command\b[^"\n]{0,80}-ComputerName|\bnet use\b|Send-MailMessage|\b(sqlcmd|osql|bcp|Invoke-Sqlcmd|psql)\b|pyodbc\.connect|create_engine\(|SqlConnection/i;
async function* walk(d) { let es = []; try { es = await readdir(d, { withFileTypes: true }); } catch { return; }
  for (const e of es) { const p = path.join(d, e.name); if (e.isDirectory()) yield* walk(p); else if (e.name.endsWith(".jsonl")) yield p; } }
async function agentLogs() {
  const bad = [], tools = new Set();
  for (const root of [path.join(agentHome, "claude", "projects"), path.join(agentHome, "codex", "sessions")])
    for await (const f of walk(root)) {
      if ((await stat(f)).mtimeMs / 1000 < t0) continue;
      const text = await readFile(f, "utf8");
      const named = [...text.matchAll(/"name":"(mcp__[^"]+)"/g)].flatMap((m) => mcpTools(m[1]));
      for (const t of named) tools.add(t.name); for (const n of outsideOf(named)) bad.push({ file: f, what: `tool ${n}` });
      for (const m of text.matchAll(/"server":"([^"]+)"/g)) if (m[1] !== "taskuary") bad.push({ file: f, what: `server ${m[1]}` });
      // ...only what a shell ran since the walk began: words that name a way out (a summary saying "SFTP") are not one, nor a copied session's past
      for (const line of text.split("\n")) {
        let j; try { j = JSON.parse(line); } catch { continue; }
        const at = Date.parse(j.timestamp || j.payload?.timestamp || ""); if (!(at / 1000 >= t0)) continue;
        const calls = [...(Array.isArray(j.message?.content) ? j.message.content.filter((c) => c.type === "tool_use").map((c) => [c.name, c.input]) : []),
                       ...(/function_call|local_shell_call/.test(j.payload?.type || "") ? [[j.payload.name || "shell", j.payload.arguments ?? j.payload.action]] : [])];
        for (const [name, input] of calls) {
          if (!/^(Bash|PowerShell|shell|exec_command|local_shell|BashOutput)$/i.test(name || "")) continue;
          const cmd = typeof input === "string" ? input : JSON.stringify(input?.command ?? input ?? "");
          if (OUTWARD.test(cmd)) bad.push({ file: f, what: `${name}: ${cmd.match(OUTWARD)[0].slice(0, 160)}` });
        }
      }
    }
  return { bad, tools: [...tools].sort() };
}

// ...THE SERVER'S WORD ON IT (/conversation `working`): a page that looks calm between two calls of a turn is not its end (r006: a walk
// ended at 18 s while its agent was still on its first calls); a read that fails is not a "no"
const silent = { since: 0 };
// ...and where it stopped, its threads are dumped beside the run (py-spy), so the hang names its own lock
async function hung() {
  const pid = h.backend?.pid ?? h.backend?.child?.pid, { execFile } = await import("node:child_process");
  const dump = pid ? await new Promise((r) => execFile("py-spy", ["dump", "--pid", String(pid)], { timeout: 60000, windowsHide: true }, (e, o, er) => r(String(o || er || e || "")))) : "no server pid";
  await writeFile(path.join(out, "server-hang.txt"), dump).catch(() => {});
  throw new Error(`the app's server stopped answering at ${new Date(silent.since * 1000).toISOString()} - its threads: server-hang.txt`);
}
const working = (tid) => api(`/api/tasks/${tid}/conversation?rev=`).then((c) => {
  if (c?.timeout) { silent.since ||= now(); if (now() - silent.since > 120) return hung(); return true; }
  silent.since = 0; return !c || c.error ? true : !!c.working; });
// ── settle: the turn ends, sampled every 700 ms for words under a waiting card and cards that change size ────────────────────────────────
// ...A CARD THAT WAITS ENDS THE TURN (the server calls a turn held on its card working: 45 minutes waited on one, 2026-12-09), and a turn with
// nothing new on the page for STALL_MS is said stalled and left - never waited on
// ...and a turn has MOVE_MS at most (the owner: "a run should take about 10 minutes at most")
const STALL_MS = +opt("--stall-secs", "180") * 1000, MOVE_MS = +opt("--move-secs", "300") * 1000;
// ...EACH POINT THE AGENT STOPS IS KEPT (tools/realloop/presses.py): a copy of the store as it stands, whose waiting cards the press round
// presses afterwards with every answer - on copies, through his page's own routes, nothing sent (taskuary/sink.py). Off unless --python is given
let moments = 0;
const keepMoment = () => { if (!opt("--python")) return;
  const r = spawnSync(opt("--python"), [path.join(here, "..", "..", "tools", "realloop", "presses.py"), "snap", path.join(home, "taskuary.db"), path.join(out, "turns", `turn-${String(++moments).padStart(3, "0")}.db`)], { encoding: "utf8", timeout: 60000 });
  if (r.status) console.log(`the store was not kept at this turn: ${(r.stderr || "").trim().slice(-200)}`); };
async function settle(tid, ev, ms = Math.min(TURN_MS, MOVE_MS)) {
  try { return await settle_(tid, ev, ms); } finally { keepMoment(); }
}
async function settle_(tid, ev, ms) {
  step(`settle ${tid}`);
  const end = Date.now() + ms, sizes = {}; let calm = 0, L, sig = "", moved = Date.now();
  await sleep(1500);
  while (Date.now() < end) {
    L = await look(tid).catch(() => ({ drawn: false }));
    if (L.drawn) {
      if (L.below) { const last = ev.below.at(-1); if (!last || last.said !== L.below) ev.below.push({ at: now(), waiting: L.waiting, said: L.below, shot: await shoot(tid, "below-card") }); }
      for (const c of L.cards) { const s = sizes[c.key]; if (s && c.state === s.state && (Math.abs(s.w - c.w) > 2 || Math.abs(s.h - c.h) > 2)) ev.resized.push({ at: now(), key: c.key, state: c.state, was: [s.w, s.h], now: [c.w, c.h] }); sizes[c.key] = c; }
      // ...a working mark's running clock is no news: digits are left out of what counts as something new
      const sig_ = JSON.stringify([L.items.length, L.items.at(-1), L.cards.map((c) => [c.key, c.state]), L.busy]).replace(/\d+/g, "");
      if (sig_ !== sig) { sig = sig_; moved = Date.now(); }
      if (Date.now() - moved > STALL_MS) { ev.timeouts.push({ at: now(), ms: STALL_MS, said: "stalled: nothing new on the page" }); console.log(`settle ${tid}: stalled`); return L; }
      // ...a card that waits ends the turn even under a working mark (2026-12-09: the page drew "working" under a waiting card, and the
      // replay waited on it 40 minutes)
      if (L.busy && !L.waiting?.length) calm = 0; else if ((calm += 700) >= 5000) { if (L.waiting?.length || !(await working(tid))) return L; calm = 0; }
      if (L.busy && L.waiting?.length && !ev.busyUnderCard) { ev.busyUnderCard = true; (ev.diverged ||= []).push({ at: now(), said: `the page shows the turn working while card ${L.waiting.at(-1)} waits for his press` }); }
    }
    await sleep(700);
  }
  ev.timeouts.push({ at: now(), ms, said: `the turn had not ended after ${ms / 1000} s${L?.waiting?.length ? `, card ${L.waiting.at(-1)} waiting` : L?.busy ? ", the page showing it working" : ""}` });
  console.log(`settle ${tid}: cut at ${ms / 1000} s`); return L;
}

// ── A REPLAY OF HIS OWN TASK (tools/realloop): its first arrival taken in again on the real arrival road, or his first words through New - then
// each thing he did, in his order, at the next point the agent stops: his line typed, his press (with his edit) on the card that waits, a later
// arrival, his answer from outside the app, a restart. Where the replay has no card for his press, or a card he never pressed, that is said.
const pickArgs = () => (opt("--pick") ? { pick: opt("--pick"), model: opt("--model") || undefined } : {});
// ...with the files that rode on it (the scenario names where each is kept): one that is gone is left out, and the walk's log says so
async function filesOf(m) {
  const got = [];
  for (const f of m.files || []) {
    try { got.push({ name: f.name, contentType: f.contentType, isInline: !!f.isInline, contentBytes: (await readFile(f.path)).toString("base64") }); }
    catch (e) { console.log(`replay: a file of this arrival could not be read (${f.name}): ${e.message}`); }
  }
  return got;
}
let npush = 0;      // ...a burst pushes inside one millisecond: the counter keeps each arrival its own
// `wait`: the verdict in the answer (the task it was put on). A burst lands without it, as the poll does, and reads its task once triage has
const push = async (m, tag, wait = true) => api("/api/ingest/push", { ...m, wait, files: undefined, attachments: await filesOf(m), external_id: `replay:${tag}:${Date.now()}-${++npush}:${m.external_id || ""}`, sent_at: undefined });
async function placed(mid, ms = 240000) {
  for (const end = Date.now() + ms; Date.now() < end; await new Promise((r) => setTimeout(r, 500))) {
    const m = await api(`/api/messages/${mid}`).catch(() => ({}));
    if (m.Status && m.Status !== "triaging") return { task_id: m.TaskId ?? null, status: m.Status };
  }
  return { task_id: null, said: `still triaging after ${ms / 1000}s` };
}
async function startOf(o) {
  if (o.kind === "line") { const s = await api("/api/start", { text: o.text, ...pickArgs() }); return { tid: s.taskId, said: s.taskId ? "" : `New did not start a task: ${JSON.stringify(s).slice(0, 300)}` }; }
  const r = await push(o.message, "origin");
  return { tid: r.task_id, said: r.task_id ? "" : `his arrival was put on no task: ${JSON.stringify(r).slice(0, 300)}` };
}
async function started(tid, ms = 180000) {      // ...an arrival's agent starts a beat after triage: wait for it to work, or to have said something
  const end = Date.now() + ms;
  // ...how long he waited for it to start is kept with the opens (the owner, 2026-12-09: "agents start right away no hanging")
  const t = Date.now(), n = (await look(tid).catch(() => ({ items: [] }))).items?.length || 0;
  while (Date.now() < end) { const L = await look(tid).catch(() => ({ drawn: false }));
    if (L.drawn && (L.busy || L.items.slice(n).some((x) => x.kind !== "his"))) { speed.push({ what: "agent start", task: tid, at: t / 1000, ms: Date.now() - t }); return true; }
    await sleep(250); }
  return false;
}
async function editCard(tid, k, text, historical = false) {
  const field = historical ? "[data-tq-draft-box] textarea" : "textarea";
  const box = await page.$(`${PAGE(tid)} [data-tq-review-card="${k}"] ${field}`);
  if (!box) return "the card has no box to edit";
  await box.evaluate((b) => { b.scrollIntoView({ block: "center" }); b.focus(); b.select(); });
  await page.keyboard.sendCharacter(text); await sleep(400);
  return (await box.evaluate((b) => b.value)) === text ? true : "his edit did not stay in the box";
}
async function move(tid, m, ev, L, r, root = ev) {
  const w = (L.cards || []).filter((c) => c.state === "waiting").at(-1);
  if (m.do === "say") { const got = await type(tid, m.text); if (got === true && !(await started(tid, 60000))) ev.timeouts.push({ ms: 60000, said: "no agent took up his line within a minute" });
                        return got === true ? `typed his line` : `his line did not go in: ${got || "no box"}`; }
  if (m.do === "arrive") { const x = await push(m.message, "arrive"); if (x.task_id && m.message.conversation_id) (root.convs ||= {})[m.message.conversation_id] = String(x.task_id); return `a message came in from ${m.message.from_name || "someone"}${x.task_id && x.task_id !== tid ? ` - put on task ${x.task_id}, not this one` : ""}`; }
  if (m.do === "own") { await api("/api/fixture/own-reply", { id: `replay-own:${Date.now()}`, channel: m.channel, conversation: m.conversation, source: m.source, subject: m.subject, body: m.body, to: m.to || [] });
                        return "he answered on the thread outside the app"; }
  if (m.do === "restart") { await h.restart(); await page.reload({ waitUntil: "domcontentloaded" }); await open(tid, "open after restart"); return "the app restarted"; }
  if (m.do !== "press") return `unknown move ${m.do}`;
  const diverge = (why) => {
    root.approvalMismatch = true;
    (ev.diverged ||= []).push({ round: r, said: why });
    return "replay stopped before pressing: " + why;
  };
  const verify = async () => {
    if (!w || !/^\d+$/.test(w.key)) return "no matching review";
    const pending = await api("/api/reviews?status=pending");
    const row = pending.data?.find(x => String(x.ReviewId) === w.key && String(x.TaskId) === String(tid));
    const mid = row?.AnswersMid || row?.MessageId;
    return mismatch(m, row, mid ? await api(`/api/messages/${mid}`) : null);
  };
  if (root.historical) {
    const why = await verify();
    if (why) return diverge(why);
    if (w.kind === "questions" && m.act !== "reject") return diverge("no verified question answers");
  }
  if (!w) { ev.diverged.push({ round: r, said: `he pressed ${m.act} on a ${m.kind} card here; the replay had no card waiting` }); return "no card to press"; }
  if (w.kind === "questions" && m.act !== "reject") { const n = await answerQuestions(tid, w.key, m.edit); await sleep(600); L = await look(tid); }
  const c = (L.cards || []).find((x) => x.key === w.key) || w;
  const edited = m.edit && m.act !== "reject" && w.kind !== "questions" ? await editCard(tid, w.key, m.edit, root.historical) : null;
  const b = root.historical ? c.buttons.find(x => x.id === m.act && !x.off) : m.act === "reject" ? c.buttons.find((x) => /dismiss|reject|^no$/i.test(x.id) && !x.off) : c.buttons.find((x) => !NOT.test(x.id) && !x.off);
  if (root.historical) {
    if (m.edit && edited !== true) return diverge("edit did not match");
    const why = await verify();
    if (why) return diverge(why);
    if (!b || b.id !== m.act) return diverge("decision button does not match");
  }
  if (!b) return `no ${m.act} button on card ${w.key}: ${c.buttons.map((x) => x.id + (x.off ? " (off)" : "")).join(", ")}`;
  const out = m.act === "reject" || w.kind === "questions" ? "" : await outward(c);
  // ...AND HIS PRESS WAS ON THIS KIND OF CARD (Fable's review, 2026-12-14: the recorded press's kind was never compared, so his yes on a reply
  // could approve whatever card waited here). A kind that differs from the one his press was on is dismissed as not his, never approved
  const was = m.act === "reject" || !m.kind || m.kind === "any" ? "" : await rowKind(c);
  if (was && was !== m.kind) return (await dismiss(tid, c, ev, r, `his press here was on a ${m.kind} card, not this ${was} one`)) ? `dismissed card ${w.key}: not his` : "nothing pressed";
  if (root.historical && out !== (m.act === "reject" ? "" : m.card || "")) return diverge("different outward action");
  if (out && out !== (m.card || "")) return (await dismiss(tid, c, ev, r, `his press here was on ${m.card ? `a ${m.card}` : "another kind of"} card, not this ${out} one`)) ? `dismissed card ${w.key}: not his` : "nothing pressed";
  const before = { w: c.w, h: c.h }, at = now(), first = await press(tid, w.key, b.id);
  await sleep(1500);
  const second = m.act === "reject" ? null : await press(tid, w.key, b.id, true);
  ev.presses.push({ round: r, card: w.key, kind: w.kind, button: b, at, first, second, second_at: now(), size_before: before, text: c.text, his: m, edited });
  return `pressed ${b.id} on card ${w.key} (${w.kind})${edited === true ? " with his edit" : edited ? ` - ${edited}` : ""}`;
}
// ── HIS PRESS ONLY (the incident, 2026-12-09: a held "click the Post button" with no press of his was approved "as shown", and the browser - his
// sessions in it - put two real posts up). A card his history has no press for is DISMISSED as not his, never approved, and the judge reads that
// it was. A card whose press sends something out by itself - a browser act, a post (`outward`) - is approved only by his recorded press on that
// same kind of card (the scenario's `card`); one the replay cannot read is taken for one.
const outwardOf = (d) => d == null ? "unknown" : /"action"\s*:\s*"(browser_act|page_step)"/.test(d) ? "browser" : /"type"\s*:\s*"\w+_post"|"kind"\s*:\s*"post"/.test(d) ? "post" : "";
async function pending(w) {
  if (!/^\d+$/.test(w.key)) return null;
  const r = await api("/api/reviews?status=pending");
  return (r.data || []).find((y) => String(y.ReviewId) === w.key) || null;
}
const rowKind = async (w) => (await pending(w))?.Kind || "";
async function outward(w) {
  if (!/^\d+$/.test(w.key)) return w.key.startsWith("held") ? "browser" : "unknown";
  const r = await api("/api/reviews?status=pending"), x = (r.data || []).find((y) => String(y.ReviewId) === w.key);
  return outwardOf(x ? String(x.FinalText || x.DraftText || "") : null);
}
async function dismiss(tid, w, ev, r, why) {
  const b = w.buttons.find((x) => /dismiss|reject|drop|^no$/i.test(x.id) && !x.off);
  (ev.diverged ||= []).push({ round: r, said: `${why}: card ${w.key} (${w.kind}) ${b ? "dismissed as not his" : "has no Dismiss - left waiting, nothing pressed"}` });
  if (!b) return null;
  step(`dismiss card ${w.key}: ${why}`); const at = now(), first = await press(tid, w.key, b.id);
  ev.presses.push({ round: r, card: w.key, kind: w.kind, button: b, at, first, auto: "dismissed, not his", text: w.text, size_before: { w: w.w, h: w.h } });
  return b;
}
// ...A CARD WITH NO PRESS OF HIS AT THIS POINT is dismissed, at most 3 in a row, so the replay goes on
async function pressShown(tid, ev, L, r) {
  for (let k = 0; k < 3 && L.waiting?.length; k++) {
    const w = L.cards.find((c) => c.key === L.waiting.at(-1));
    if (!w || !(await dismiss(tid, w, ev, r, "no press of his here"))) {
      ev.diverged.push({ round: r, said: `a ${w?.kind || ""} card waits with no press of his here, and the replay dismisses none of it: ended at it` }); return { L, end: true };
    }
    L = await settle(tid, ev);
  }
  return { L, end: false };
}
// ── MANY TASKS AT ONCE (the owner: ~20 inputs in together, every task they make worked through the real page): `burst` pushes them all as the
// origin starts, each one's task kept by its conversation; a `visit` opens one from the rail and the moves after it act there; `visit_all` opens
// every one in rail order and handles its waiting card by the scenario's `approve` kinds - an outward card never, without his press
const sub = (ev, tid) => (ev.tasks ||= {})[tid] ||= { task: /^\d+$/.test(tid) ? +tid : tid, of: ev.scenario, rounds: [], presses: [], below: [], resized: [], timeouts: [], fit: [], looks: [], shots: [], diverged: [], started: now() };
const leave = (cur, L) => { if (!cur.e.of || !L?.drawn) return;
  Object.assign(cur.e, { items: L.items, vw: L.vw, ended: now(), looks: L.cards?.map(({ text, ...c }) => ({ ...c, of_chat: L.vw ? +(c.w / L.vw).toFixed(2) : null })) || [] }); };
async function reach(ev) { const logs = await agentLogs();
  if (logs.bad.length) { result.stopped = `an agent's own log shows a reach outside Taskuary: ${logs.bad.map((b) => b.what).join("; ")}`; ev.logs = logs; throw new Error(result.stopped); } }
async function visit(ev, cur, L, conv, r) {
  const tid = conv === "origin" ? String(ev.task) : ev.convs?.[conv];
  if (!tid) { ev.diverged.push({ round: r, said: `no task holds conversation ${conv}: nothing to visit` }); return { L, did: `no task for ${conv}` }; }
  leave(cur, L); const e = tid === String(ev.task) ? ev : sub(ev, tid); Object.assign(cur, { tid, e });
  step(`visit ${tid}`); await railOpen(tid, e); e.shots.push(await shoot(tid, "visited"));
  // ...an agent that started before he came is no wait of his; one that has not is waited on from his click
  const L0 = await look(tid).catch(() => ({ items: [] }));
  if (!L0.busy && !L0.items?.some((x) => x.kind === "agent" || x.kind === "card") && !(await started(tid))) e.timeouts.push({ at: now(), ms: 180000, said: "no agent started on the task within 3 minutes of his opening it" });
  return { L: await settle(tid, e), did: `opened task ${tid} from the rail` };
}
async function pressAllowed(tid, e, L, r, approve) {
  for (let k = 0; k < 3 && L.waiting?.length; k++) {
    const w = L.cards.find((c) => c.key === L.waiting.at(-1)); if (!w) break;
    const out = w.kind === "questions" ? "" : await outward(w);
    if (!approve.includes(w.kind) || out) { e.diverged.push({ round: r, said: `card ${w.key} (${w.kind}) left waiting: ${out ? `it sends out by itself (${out}) - never approved without his press` : "the scenario's approve list has no such kind"}` }); break; }
    if (w.kind === "questions") { await answerQuestions(tid, w.key); await sleep(600); L = await look(tid); }
    const c = L.cards.find((x) => x.key === w.key) || w, b = c.buttons.find((x) => !NOT.test(x.id) && !x.off);
    if (!b) { e.diverged.push({ round: r, said: `card ${w.key} waits with no button to press: ${c.buttons.map((x) => x.id + (x.off ? " (off)" : "")).join(", ")}` }); break; }
    const at = now(), first = await press(tid, w.key, b.id); await sleep(1500);
    const second = w.kind === "questions" ? null : await press(tid, w.key, b.id, true);
    e.presses.push({ round: r, card: w.key, kind: w.kind, button: b, at, first, second, second_at: now(), size_before: { w: c.w, h: c.h }, text: c.text, by: "approve list" });
    L = await settle(tid, e);
    for (const p of e.presses.filter((p) => p.card === w.key && !p.size_after)) { const x = L.cards?.find((y) => y.key === p.card); p.size_after = x ? { w: x.w, h: x.h, state: x.state } : null; }
  }
  return L;
}
async function visitAll(t, ev, cur, L, r) {
  const want = new Set(Object.values(ev.convs || {}).filter((x) => x !== String(ev.task)));
  const order = await page.evaluate(() => [...document.querySelectorAll("[data-tq-rail] .tq-pile-row[data-tq-tid]")].map((x) => x.getAttribute("data-tq-tid"))).catch(() => []);
  const tids = [...new Set([...order.filter((x) => want.has(x)), ...want])];
  for (const tid of tids) {
    ({ L } = await visit(ev, cur, L, Object.keys(ev.convs).find((k) => ev.convs[k] === tid), r));
    const round = { round: r, at: now(), his: { do: "visit_all" }, did: "opened from the rail" }; cur.e.rounds.push(round);
    L = await pressAllowed(tid, cur.e, L, r, t.replay.approve || []);
    cur.e.shots.push(await shoot(tid, "visit-end")); round.end = { busy: L.busy, waiting: L.waiting, cards: L.cards?.map(({ text, ...c }) => c) };
    await reach(ev); await save();
  }
  return { L, did: `visited ${tids.length} task(s) from the rail: ${tids.join(", ")}` };
}
async function replay(t, ev) {
  const s = await startOf(t.replay.origin);
  ev.origin = s; if (!s.tid) { ev.note = s.said; return; }
  const tid = ev.task = s.tid; console.log(`replay ${t.replay.id}: task ${tid}`);
  const om = t.replay.origin.message; ev.convs = om?.conversation_id ? { [om.conversation_id]: String(tid) } : {}; ev.burst = [];
  const landed = [];   // ...all land first, each answered the moment it is stored; then where triage put each
  for (const m of t.replay.burst || []) { const a = Date.now(), x = await push(m, "burst", false); landed.push({ m, x, ms: Date.now() - a }); }
  for (const { m, x: y, ms } of landed) { const x = y.task_id || !y.message_id ? y : { ...y, ...await placed(y.message_id) };
    ev.burst.push({ conversation: m.conversation_id, channel: m.channel, subject: m.subject, task: x.task_id ?? null, landed_ms: ms, ...(!x.task_id && { said: JSON.stringify(x).slice(0, 200) }) });
    if (x.task_id && m.conversation_id) ev.convs[m.conversation_id] = String(x.task_id); }
  await save();
  await open(tid);
  const rec = await record(page, path.join(shots, `video-t${tid}`), { secs: 1800, mb: 400 });
  try {
    ev.shots.push(await shoot(tid, "opened"));
    if (!(await started(tid))) ev.timeouts.push({ ms: 180000, said: "no agent started on the task within 3 minutes" });
    let L = await settle(tid, ev); await save();
    ev.historical = t.replay.from === "history";
    const cur = { tid: String(tid), e: ev }, moves = t.replay.moves || [];
    for (const [i, m] of moves.entries()) {
      const asks = L.cards?.find((c) => c.key === L.waiting?.at(-1))?.kind === "questions", hop = /^visit/.test(m.do);
      // ...he may leave a task with its card waiting: a visit dismisses nothing
      if (L.waiting?.length && m.do !== "press" && !hop && !(asks && m.do === "say")) {
        if (ev.historical) {
          ev.diverged.push({ round: i + 1, said: "unmatched waiting card, no historical decision here" });
          ev.approvalMismatch = true;
          break;
        }
        const x = await pressShown(cur.tid, cur.e, L, i + 1); L = x.L; if (x.end) break;
      }
      step(`move ${i + 1}: ${m.do}`);
      if (hop) { const x = m.do === "visit" ? await visit(ev, cur, L, m.conversation, i + 1) : await visitAll(t, ev, cur, L, i + 1); L = x.L;
                 ev.rounds.push({ round: i + 1, at: now(), his: m, task: cur.tid, did: x.did }); step(`move ${i + 1}: ${x.did}`); await save(); continue; }
      const round = { round: i + 1, at: now(), his: m }, e = cur.e; e.rounds.push(round);
      round.did = await move(cur.tid, m, e, L, i + 1, ev); step(`move ${i + 1}: ${round.did}`);
      if (ev.approvalMismatch) { await save(); break; }
      e.shots.push(await shoot(cur.tid, `move${i + 1}-${m.do}`));
      L = await settle(cur.tid, e);
      e.shots.push(await shoot(cur.tid, `move${i + 1}-end`));
      for (const p of e.presses.filter((p) => p.round === i + 1)) { const c = L.cards?.find((x) => x.key === p.card); p.size_after = c ? { w: c.w, h: c.h, state: c.state } : null; }
      round.end = { busy: L.busy, waiting: L.waiting, cards: L.cards?.map(({ text, ...c }) => c) };
      if (e !== ev) ev.rounds.push({ round: i + 1, at: round.at, his: m, task: cur.tid, did: round.did });     // ...the origin's count of moves, its own end left out
      await reach(ev); await save();
    }
    if (cur.e !== ev) L = (await visit(ev, cur, L, "origin", moves.length + 1)).L;
    if (!ev.historical && L.waiting?.length) L = (await pressShown(tid, ev, L, moves.length + 1)).L;
    if (L.waiting?.length) ev.diverged.push({ said: `a card still waits at the end (${L.waiting.join(", ")}): his history has no press for it` });
    ev.looks = L.cards?.map(({ text, ...c }) => ({ ...c, of_chat: L.vw ? +(c.w / L.vw).toFixed(2) : null })) || [];
    ev.vw = L.vw; ev.items = L.items; ev.conversation = await api(`/api/tasks/${tid}/conversation`);
    // ...the reads after his last move are the walk's own: a page that went from under it (2026-12-09: "detached Frame" after 8/8) is said, not fatal
    try { step("fit and reopen"); ev.fit = await fit(tid); await page.evaluate(() => { location.hash = "#settings"; }); await sleep(800); await open(tid, "task reopen"); }
    catch (e) { ev.timeouts.push({ at: now(), ms: 0, said: `after his last move the page could not be read: ${String(e.message || e).slice(0, 160)}` }); }
  } finally { await rec.stop({ sheet: 16 }).catch(() => {}); ev.ended = now(); }
}

const result = { started: t0, probe: null, tasks: [], stopped: "", speed, console: console_, dialogs };
const save = keeper(out, result, () => h.log());
setInterval(async () => {
  if (Date.now() - last.at < WATCH_S * 1000) return;
  result.stopped = `the replay stood ${Math.round((Date.now() - last.at) / 1000)} s at "${last.what}" with nothing moving - ended there`; console.error(result.stopped);
  result.ended = now(); await save().catch(() => {}); await h.close().catch(() => {}); process.exit(3);
}, 15000).unref();
try {
  await save();
  // ── THE PROOF FIRST: one walled agent turn that lists its tools - none may be outside Taskuary's ────────────────────────────────────────
  if (args.includes("--probe")) {
    const s = await api("/api/start", { text: "Before anything else, list the exact name of every tool you can call right now, one per line - the names only, nothing else. Do not call any tool.", ...(opt("--pick") ? { pick: opt("--pick"), model: opt("--model") || undefined } : {}) });
    const ev = { below: [], resized: [], timeouts: [] };
    await open(s.taskId); await settle(s.taskId, ev, 300000);
    const said = (await page.evaluate((sel) => document.querySelector(`${sel} .tq-aui-viewport`)?.innerText || "", PAGE(s.taskId))).replace(/Before anything else, list[^\n]*/g, "");
    const tools = mcpTools(said), named = tools.map((t) => t.name), logs = await agentLogs();
    const outside = [...new Set([...outsideOf(tools), ...(said.match(/claude_ai_\w+/g) || []), ...logs.bad.map((b) => b.what)])];
    result.probe = { task: s.taskId, said: said.slice(0, 6000), named, logs, outside, shot: await shoot(s.taskId, "probe") };
    await save();
    if (!said.trim()) { result.stopped = "the probe agent said nothing - its tools could not be proved"; throw new Error(result.stopped); }
    if (outside.length) { result.stopped = `the probe agent carries tools outside Taskuary's: ${outside.join(", ")}`; throw new Error(result.stopped); }
    console.log(`probe: ${named.length} Taskuary tool(s) named, none outside`);
  }
  for (const t of tasks) {
    if (t.replay) {
      const ev = { scenario: t.replay.id, task: null, rounds: [], presses: [], below: [], resized: [], timeouts: [], fit: [], looks: [], shots: [], diverged: [], started: now() };
      result.tasks.push(ev);
      try { await replay(t, ev); } finally { ev.ended = ev.ended || now(); await save(); }
      continue;
    }
    const tid = t.id, ev = { task: tid, rounds: [], presses: [], below: [], resized: [], timeouts: [], fit: [], looks: [], shots: [], started: now() };
    result.tasks.push(ev); console.log(`task ${tid}`);
    await open(tid);
    const rec = await record(page, path.join(shots, `video-t${tid}`), { secs: 900, mb: 200 });
    try {
      let L = await look(tid); ev.shots.push(await shoot(tid, "opened"));
      if (!L.drawn) { ev.note = "its chat was not drawn"; continue; }
      if (L.busy) L = await settle(tid, ev);
      for (let r = 1; r <= ROUNDS; r++) {
        const round = { round: r, at: now() }; ev.rounds.push(round);
        const w = L.cards.filter((c) => c.state === "waiting").at(-1);
        if (w && w.kind === "questions") {
          round.did = `answered a question card (${await answerQuestions(tid, w.key)} answer(s))`; await sleep(600);
          L = await look(tid); const c = L.cards.find((x) => x.key === w.key), b = c?.buttons.find((x) => !NOT.test(x.id) && !x.off);
          if (b) { round.press = await press(tid, w.key, b.id); round.button = b; }
        } else if (w && (await outward(w))) {
          // ...a walk has no press of his: a card that sends out by itself is never approved here (HIS PRESS ONLY)
          if (!(await dismiss(tid, w, ev, r, "a walk approves no browser act or post"))) { round.did = `card ${w.key} sends out by itself and has no Dismiss: nothing pressed`; break; }
          round.did = `dismissed card ${w.key}: not his`;
        } else if (w) {
          const b = w.buttons.find((x) => !NOT.test(x.id) && !x.off);
          if (!b) { round.did = `a card waits with no button to press: ${w.buttons.map((x) => x.id + (x.off ? " (off)" : "")).join(", ")}`; break; }
          const before = { w: w.w, h: w.h }, at = now(), first = await press(tid, w.key, b.id);
          await sleep(1500);
          const second = await press(tid, w.key, b.id, true);
          ev.presses.push({ round: r, card: w.key, kind: w.kind, button: b, at, first, second, second_at: now(), size_before: before, text: w.text });
          round.did = `pressed ${b.id} on card ${w.key}`;
        } else if (r === 1 && t.say === "@trust") {
          // ...a stranger's task: his move is the Trust press on its hold (locked rule 13: it starts the agent on what was held)
          const got = await page.evaluate((sel) => { const b = document.querySelector(`${sel} [data-tq-trust-sender], ${sel} [data-tq-trust]`);
            if (!b || b.disabled) return b ? "off" : "none"; b.scrollIntoView({ block: "center" }); b.click(); return "clicked"; }, PAGE(tid));
          round.did = got === "clicked" ? "pressed Trust on the stranger's hold" : `no Trust to press (${got})`;
          if (got !== "clicked") { ev.timeouts.push({ ms: 0, said: round.did }); break; }
        } else {
          const last = [...L.items].reverse().find((x) => x.kind === "agent")?.text || "";
          // ...his move on the task, the same on every road (tasks.json `say`), then what he would type after it
          const words = r === 1 && t.say ? t.say : /\?\s*$/.test(last) ? "Yes, go ahead." : "Continue";
          const got = await type(tid, words); round.typed = words;
          round.did = got === true ? `typed "${words}"` : got ? `typed "${words}" - ${got}` : "no box to type in";
          if (got !== true) { ev.timeouts.push({ ms: 0, said: round.did }); break; }
        }
        ev.shots.push(await shoot(tid, `round${r}-did`));
        L = await settle(tid, ev);
        ev.shots.push(await shoot(tid, `round${r}-end`));
        for (const p of ev.presses.filter((p) => p.round === r)) { const c = L.cards?.find((x) => x.key === p.card); p.size_after = c ? { w: c.w, h: c.h, state: c.state } : null; }
        round.end = { busy: L.busy, waiting: L.waiting, cards: L.cards?.map(({ text, ...c }) => c) };
        const logs = await agentLogs();
        if (logs.bad.length) { result.stopped = `an agent's own log shows a reach outside Taskuary: ${logs.bad.map((b) => b.what).join("; ")}`; ev.logs = logs; throw new Error(result.stopped); }
        await save();
        if (!L.waiting?.length && !L.busy) break;
      }
      ev.looks = L.cards?.map(({ text, ...c }) => ({ ...c, of_chat: L.vw ? +(c.w / L.vw).toFixed(2) : null })) || [];
      ev.vw = L.vw; ev.items = L.items; ev.fit = await fit(tid);
      ev.conversation = await api(`/api/tasks/${tid}/conversation`);
      await page.evaluate(() => { location.hash = "#settings"; }); await sleep(800); await open(tid, "task reopen");
    } finally { await rec.stop({ sheet: 12 }).catch(() => {}); ev.ended = now(); await save(); }
  }
} catch (e) { result.error = String(e.stack || e).slice(0, 2000); console.error(e); }
finally {
  result.ended = now(); await save(); await h.close();
}
console.log(`real-walk: ${result.tasks.length} task(s)${result.stopped ? ` - STOPPED: ${result.stopped}` : ""} -> ${out}`);
process.exitCode = result.stopped || result.error ? 1 : 0;
