/* EVERY DOOR A FILE RIDES IN BY (parity.py --bar, CLAUDE.md section 5: "everything that rides into a prompt, through every door"): one job, one door.
   Started by loop.run in real-walk.mjs's place where the scenario names a `door`, with the same arguments and the same app (harness.mjs: a copy of
   his home in capture mode, real agents). The scenario's files are saved by the box's own upload (/api/prompt-image, /api/prompt-file) and sent with
   his words through the route that door's press posts to; the task is open on the real page while its agent works, and walk.json is written in the
   replay's shape (tasks[0].task, .rounds) so parity.py reads both walkers the same way.
     new       POST /api/start                              his words and files, New's box
     chat      POST /api/tasks/<id>/assistant/messages      a line on a chat already begun
     coding    the same line, on a task of Kind coding
     send      POST /api/tasks/<id>/dispatch                Send to agent on a task of his own
     continue  POST /api/tasks/<id>/continue-work           Continue on a task whose agent has stopped
   The click path of each door (the drop on the box, the row's button) is item-start.mjs's and real-attach.mjs's to record; this proves what the door
   CARRIES reaches the agent. Not run in CI: nothing here runs without a real agent. */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const args = process.argv.slice(2), opt = (k, d = "") => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const home = path.resolve(opt("--home")), agentHome = path.resolve(opt("--agent")), out = path.resolve(opt("--out")), log = path.resolve(opt("--log"));
const sc = JSON.parse(await readFile(opt("--tasks"), "utf8"))[0].replay, TURN_MS = +opt("--turn-secs", "1500") * 1000;
const shots = path.join(out, "screens"); await mkdir(shots, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), now = () => Date.now() / 1000;
// ...the harness is the code under test's own (cwd is its website folder, as for real-walk.mjs)
const { startHarness } = await import(pathToFileURL(path.join(process.cwd(), "browser", "harness.mjs")).href);
const h = await startHarness({ capture: home, agentHome, captureLog: log });
const page = await h.newPage(); await page.setViewport({ width: 1400, height: 900, deviceScaleFactor: 1 });
const hdr = { "X-Taskuary-Token": h.token };
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", ...hdr }, body: body && JSON.stringify(body), signal: AbortSignal.timeout(120000) })
  .then(async (r) => ({ status: r.status, ...(await r.json().catch(() => ({}))) })).catch((e) => ({ error: String(e) }));
const ev = { scenario: sc.id, door: sc.door, task: null, rounds: [], presses: [], shots: [], diverged: [], started: now() }, result = { tasks: [ev], started: now() };
const save = () => writeFile(path.join(out, "walk.json"), JSON.stringify(result, null, 1));
const pick = opt("--pick") ? { pick: opt("--pick"), model: opt("--model") || undefined } : {};
const PAGE = (tid) => `[data-tq-task-page="${tid}"]`, AT_WORK = '[data-tq-turn="working"], [data-tq-turn="starting"]';

// ...his files, saved as his box saves them: a picture by the image road, anything else by the file road - the path each answers is what a door sends
async function upload(f) {
  const img = /^image\//.test(f.contentType), r = await fetch(`${h.fixtureApi}/api/prompt-${img ? "image" : "file"}`, { method: "POST", headers: { ...hdr, "Content-Type": f.contentType, "X-File-Name": encodeURIComponent(f.name) }, body: await readFile(f.path) });
  const j = await r.json().catch(() => ({})), p = j.path || j.file || j.name;
  if (!r.ok || !p) throw new Error(`${f.name} was not saved (${r.status}): ${JSON.stringify(j).slice(0, 200)}`);
  return p;
}
const look = (tid) => page.evaluate(([sel, W]) => { const P = document.querySelector(sel); if (!P) return { drawn: false };
  const waits = [...P.querySelectorAll('[data-tq-act-state="waiting"]')].filter((c) => !c.parentElement.closest("[data-tq-act-state]") && !c.closest("[inert]"));
  return { drawn: true, busy: !!P.querySelector(W), waiting: waits.length, agent: P.querySelectorAll(".tq-aui-agent").length, text: (P.querySelector(".tq-aui-viewport")?.innerText || "").slice(-4000) }; }, [PAGE(tid), AT_WORK]).catch(() => ({ drawn: false }));
const open = async (tid) => { await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid); await page.waitForSelector(`${PAGE(tid)} .tq-aui-viewport`, { timeout: 30000 }).catch(() => {}); await sleep(2000); };
// ...the turn's end, read off the page as he sees it: nothing at work for 8 s, and something of the agent's (or a card) there
async function settle(tid, ms = TURN_MS) {
  let quiet = 0, L = {};
  for (const end = Date.now() + ms; Date.now() < end; await sleep(1000)) {
    L = await look(tid); quiet = L.drawn && !L.busy && (L.agent || L.waiting) ? quiet + 1 : 0;
    if (quiet >= 8) return L;
  }
  ev.diverged.push({ at: now(), said: `no turn ended within ${ms / 1000} s` }); return L;
}
const shoot = async (tid, label) => { const f = `t${tid}-${label}.png`; await page.screenshot({ path: path.join(shots, f) }).catch(() => {}); ev.shots.push(f); };
const NOT = /dismiss|reject|cancel|edit|later|skip|back|remove|copy|open|more|stop|undo|not|^no$|deny|decline|connect/i;
// ...his press: the lit button of the card that waits, on the page (the replay's own reading of which button is the yes)
const press = (tid, no) => page.evaluate(([sel, src, no]) => { const NOT = new RegExp(src, "i"), c = [...document.querySelectorAll(`${sel} [data-tq-act-state="waiting"]`)].at(-1); if (!c) return "no card to press";
  const b = [...c.querySelectorAll("[data-tq-press]")].find((x) => !x.disabled && (no ? /dismiss|reject|^no$/i : { test: (s) => !NOT.test(s) }).test(x.getAttribute("data-tq-press")));
  if (!b) return "no button lit on the card that waits"; b.click(); return `pressed ${b.getAttribute("data-tq-press")}`; }, [PAGE(tid), NOT.source, no]);

let code = 0;
try {
  const files = []; for (const f of sc.files || []) files.push(await upload(f));
  const text = sc.origin.text, title = `Bar: ${sc.door}`; let r, tid;
  const made = async (Kind) => { const t = await api("/api/tasks", { Title: title, Kind }); if (!t.taskId) throw new Error(`no ${Kind} task was made (${t.status}): ${JSON.stringify(t).slice(0, 300)}`); return t.taskId; };
  if (sc.door === "new") { r = await api("/api/start", { text, images: files, ...pick }); tid = r.taskId; }
  else if (sc.door === "chat" || sc.door === "coding") { tid = await made(sc.door === "coding" ? "coding" : "general"); await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await open(tid);
    r = await api(`/api/tasks/${tid}/assistant/messages`, { text, attachments: files, ...pick }); }
  else if (sc.door === "send") { tid = await made("general"); r = await api(`/api/tasks/${tid}/dispatch`, { instruction: text, files, kind: "general", ...pick }); }
  else if (sc.door === "continue") { r = await api("/api/start", { text: "Say the one word ready, and stop.", ...pick }); tid = r.taskId;
    if (tid) { await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await open(tid); await settle(tid, 600000); r = await api(`/api/tasks/${tid}/continue-work`, { note: text, images: files, ...pick }); } }
  else throw new Error(`no door named ${sc.door}`);
  // ...a door that would not open says so in the server's own words, and the row reads not done - never a silent skip
  if (!tid || r.error || r.status >= 400) throw new Error(`the ${sc.door} door did not take it (${r.status ?? "no answer"}): ${JSON.stringify(r).slice(0, 400)}`);
  ev.task = tid; ev.sent = { files, at: now() }; await save();
  if (!page.url().startsWith(h.ui)) await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await open(tid); let L = await settle(tid); await shoot(tid, "door");
  // ...shown on his line: each file by his name for it, in the chat he sees
  for (const f of sc.files || []) if (!L.text?.includes(f.name) && !L.text?.includes(path.parse(f.name).name)) ev.diverged.push({ at: now(), said: `${f.name} is not on his line in the chat` });
  for (const [i, m] of (sc.moves || []).entries()) {
    const at = now(); let did = `unknown move ${m.do}`;
    if (m.do === "press") { did = await press(tid, m.act === "reject"); if (/^pressed/.test(did)) ev.presses.push({ at, did }); }
    else if (m.do === "say") { const x = await api(`/api/tasks/${tid}/assistant/messages`, { text: m.text, ...pick }); did = x.status < 400 ? "his line sent" : `his line did not go in (${x.status})`; }
    await sleep(2500); L = await settle(tid); ev.rounds.push({ round: i + 1, at, his: m, did }); await shoot(tid, `move${i + 1}`); await save();
  }
  ev.left_waiting = L.waiting || 0; ev.chat = L.text || "";
} catch (e) { ev.note = String(e.message || e); result.stopped = ev.note; console.error(ev.note); code = 1; }
ev.ended = now(); result.ended = now(); await save(); await h.close().catch(() => {});
process.exit(code);
